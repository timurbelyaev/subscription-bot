import asyncio
import logging
import sys
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import MenuButtonWebApp, WebAppInfo
from aiohttp import web
from aiohttp.web_fileresponse import FileResponse

from app.bot.handlers import setup_routers
from app.bot.middlewares import ArqPoolMiddleware, DbSessionMiddleware
from app.config import get_settings
from app.db.session import async_session_factory
from app.queue import make_pool
from app.services.seed import ensure_seed
from app.web.admin_api import (
    admin_add_admin,
    admin_audit,
    admin_cors,
    admin_grant,
    admin_kick,
    admin_list_admins,
    admin_remove_admin,
    admin_stats,
    admin_user_card,
    admin_users,
)
from app.web.payment_webhook import handle_payment_webhook
from app.web.twa_api import (
    cors_preflight,
    twa_buy,
    twa_me,
    twa_toggle_auto_renew,
    twa_transactions,
)

WEBHOOK_PATH = "/webhook/bot"
PAYMENT_WEBHOOK_PATH = "/webhook/payment"
MINIAPP_DIST = Path(__file__).parent.parent / "miniapp" / "dist"
ADMIN_DIST = Path(__file__).parent.parent / "admin" / "dist"


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stdout,
    )


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)

    async with async_session_factory() as session:
        await ensure_seed(session, settings)

    arq_pool = await make_pool()

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()

    db_mw = DbSessionMiddleware()
    arq_mw = ArqPoolMiddleware(arq_pool)
    for observer in (dp.message, dp.callback_query):
        observer.middleware(db_mw)
        observer.middleware(arq_mw)

    dp.include_router(setup_routers())

    aio_app = web.Application()
    aio_app["bot"] = bot
    aio_app["arq_pool"] = arq_pool

    # Payment webhook
    aio_app.router.add_post(PAYMENT_WEBHOOK_PATH, handle_payment_webhook)

    # TWA API
    aio_app.router.add_options("/api/twa/{path:.*}", cors_preflight)
    aio_app.router.add_get("/api/twa/me", twa_me)
    aio_app.router.add_post("/api/twa/buy", twa_buy)
    aio_app.router.add_patch("/api/twa/auto_renew", twa_toggle_auto_renew)
    aio_app.router.add_get("/api/twa/transactions", twa_transactions)

    # Admin API
    aio_app.router.add_options("/api/admin/{path:.*}", admin_cors)
    aio_app.router.add_get("/api/admin/stats", admin_stats)
    aio_app.router.add_get("/api/admin/users", admin_users)
    aio_app.router.add_get("/api/admin/users/{tg_id}", admin_user_card)
    aio_app.router.add_post("/api/admin/users/{tg_id}/grant", admin_grant)
    aio_app.router.add_post("/api/admin/users/{tg_id}/kick", admin_kick)
    aio_app.router.add_get("/api/admin/audit", admin_audit)
    aio_app.router.add_get("/api/admin/admins", admin_list_admins)
    aio_app.router.add_post("/api/admin/admins", admin_add_admin)
    aio_app.router.add_delete("/api/admin/admins/{tg_id}", admin_remove_admin)

    # Serve admin static files (only when dist is built)
    if ADMIN_DIST.exists():
        admin_assets = ADMIN_DIST / "assets"
        if admin_assets.exists():
            aio_app.router.add_static("/admin/assets", admin_assets, name="admin_assets")

        async def serve_admin(_: web.Request) -> FileResponse:
            return FileResponse(ADMIN_DIST / "index.html")

        aio_app.router.add_get("/admin", serve_admin)
        aio_app.router.add_get("/admin/", serve_admin)
        logging.info("Serving admin panel from %s", ADMIN_DIST)

    # Serve miniapp static files (only when dist is built)
    if MINIAPP_DIST.exists():
        assets_path = MINIAPP_DIST / "assets"
        if assets_path.exists():
            aio_app.router.add_static("/app/assets", assets_path, name="miniapp_assets")

        async def serve_miniapp(_: web.Request) -> FileResponse:
            return FileResponse(MINIAPP_DIST / "index.html")

        aio_app.router.add_get("/app", serve_miniapp)
        aio_app.router.add_get("/app/", serve_miniapp)
        logging.info("Serving miniapp from %s", MINIAPP_DIST)

    if settings.bot_mode == "webhook":
        from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application

        secret: str | None = settings.webhook_secret or None

        async def on_startup(_bot: Bot) -> None:
            url = f"{settings.webhook_base_url}{WEBHOOK_PATH}"
            await _bot.set_webhook(url, secret_token=secret, drop_pending_updates=True)
            logging.info("Webhook registered: %s", url)

        async def on_shutdown(_bot: Bot) -> None:
            await _bot.delete_webhook()
            await arq_pool.close()
            await _bot.session.close()

        dp.startup.register(on_startup)
        dp.shutdown.register(on_shutdown)
        SimpleRequestHandler(dp, bot, secret_token=secret).register(aio_app, path=WEBHOOK_PATH)
        setup_application(aio_app, dp, bot=bot)

    runner = web.AppRunner(aio_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", 8000)
    await site.start()
    logging.info("HTTP server listening on :8000 (payment: %s, miniapp: /app)", PAYMENT_WEBHOOK_PATH)

    if settings.miniapp_url:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(
                text="Launch",
                web_app=WebAppInfo(url=settings.miniapp_url),
            )
        )
        logging.info("Menu button set to WebApp: %s", settings.miniapp_url)

    if settings.bot_mode == "polling":
        logging.info("Starting bot in POLLING mode (env=%s)", settings.app_env)
        try:
            await bot.delete_webhook(drop_pending_updates=True)
            await dp.start_polling(bot)
        finally:
            await arq_pool.close()
            await bot.session.close()
            await runner.cleanup()
    else:
        logging.info("Starting bot in WEBHOOK mode (env=%s)", settings.app_env)
        try:
            await asyncio.Event().wait()
        finally:
            await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
