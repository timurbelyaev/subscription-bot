import logging
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models import Admin, AdminRole, Channel

logger = logging.getLogger(__name__)


async def ensure_seed(session: AsyncSession, settings: Settings) -> None:
    """Создаёт канал и owner-админа из .env при первом старте."""
    if settings.channel_tg_id != 0:
        existing = (
            await session.execute(select(Channel).where(Channel.tg_chat_id == settings.channel_tg_id))
        ).scalar_one_or_none()
        if existing is None:
            session.add(
                Channel(
                    tg_chat_id=settings.channel_tg_id,
                    title=settings.channel_title,
                    base_price=Decimal(settings.base_price_rub),
                )
            )
            logger.info("Seeded channel: %s (%s)", settings.channel_title, settings.channel_tg_id)

    if settings.owner_tg_id != 0:
        existing_owner = await session.get(Admin, settings.owner_tg_id)
        if existing_owner is None:
            session.add(Admin(tg_id=settings.owner_tg_id, role=AdminRole.owner))
            logger.info("Seeded owner: %s", settings.owner_tg_id)

    await session.commit()
