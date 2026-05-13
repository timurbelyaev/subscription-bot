from dataclasses import dataclass

from aiohttp import web

from app.config import get_settings
from app.db.models import Admin, AdminRole
from app.db.session import async_session_factory
from app.web.twa_auth import validate_init_data


@dataclass
class AdminContext:
    user: dict
    admin: Admin

    @property
    def is_owner(self) -> bool:
        return self.admin.role == AdminRole.owner


async def require_admin(request: web.Request) -> AdminContext:
    settings = get_settings()

    tg_id: int | None = None
    user: dict | None = None

    if settings.app_env == "dev":
        dev_uid = request.headers.get("X-Dev-User-Id")
        if dev_uid:
            tg_id = int(dev_uid)
            user = {"id": tg_id, "first_name": "Dev"}
        elif settings.owner_tg_id:
            # Browser fallback: authenticate as owner in dev mode
            tg_id = settings.owner_tg_id
            user = {"id": tg_id, "first_name": "Owner"}

    if tg_id is None:
        init_data = request.headers.get("X-Telegram-Init-Data", "")
        if not init_data:
            raise web.HTTPUnauthorized(reason="unauthorized")
        user = validate_init_data(init_data, settings.bot_token)
        if user is None:
            raise web.HTTPUnauthorized(reason="unauthorized")
        tg_id = int(user["id"])

    async with async_session_factory() as session:
        admin = await session.get(Admin, tg_id)

    if admin is None:
        raise web.HTTPForbidden(reason="forbidden")

    return AdminContext(user=user, admin=admin)


_CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type, X-Telegram-Init-Data, X-Dev-User-Id",
}


async def _admin_ctx(request: web.Request) -> tuple[AdminContext | None, web.Response | None]:
    """Returns (ctx, None) on success or (None, error_response) on auth failure."""
    try:
        return await require_admin(request), None
    except web.HTTPUnauthorized:
        return None, web.json_response({"error": "unauthorized"}, status=401, headers=_CORS)
    except web.HTTPForbidden:
        return None, web.json_response({"error": "forbidden"}, status=403, headers=_CORS)
