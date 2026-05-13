import logging

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from arq.connections import RedisSettings

from app.config import get_settings
from app.queue import make_pool
from app.worker.tasks import charge_recurrent, kick_user, notify_expiring, process_expiry

logger = logging.getLogger(__name__)
_settings = get_settings()


async def startup(ctx) -> None:
    ctx["bot"] = Bot(
        token=_settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    ctx["arq_pool"] = await make_pool()
    logger.info("worker startup: bot ready")


async def shutdown(ctx) -> None:
    bot: Bot = ctx.get("bot")
    if bot is not None:
        await bot.session.close()
    pool = ctx.get("arq_pool")
    if pool is not None:
        await pool.close()
    logger.info("worker shutdown")


class WorkerSettings:
    functions = [notify_expiring, process_expiry, kick_user, charge_recurrent]
    redis_settings = RedisSettings(
        host=_settings.redis_host,
        port=_settings.redis_port,
        password=_settings.redis_password or None,
    )
    on_startup = startup
    on_shutdown = shutdown
    keep_result = 3600
    max_jobs = 10
