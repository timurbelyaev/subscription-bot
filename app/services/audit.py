from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog


async def write_event(
    session: AsyncSession,
    *,
    action: str,
    actor_id: int | None = None,
    target_user_id: int | None = None,
    payload: dict | None = None,
) -> None:
    session.add(
        AuditLog(
            actor_id=actor_id,
            target_user_id=target_user_id,
            action=action,
            payload=payload,
        )
    )
