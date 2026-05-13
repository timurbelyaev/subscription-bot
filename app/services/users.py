from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Subscription, SubscriptionStatus, User


async def get_or_create_user(
    session: AsyncSession,
    *,
    tg_id: int,
    username: str | None = None,
    first_name: str | None = None,
    last_name: str | None = None,
) -> User:
    user = await session.get(User, tg_id)
    if user is None:
        user = User(
            tg_id=tg_id,
            username=username,
            first_name=first_name,
            last_name=last_name,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user

    changed = False
    if username and user.username != username:
        user.username = username
        changed = True
    if first_name and user.first_name != first_name:
        user.first_name = first_name
        changed = True
    if last_name and user.last_name != last_name:
        user.last_name = last_name
        changed = True
    if changed:
        await session.commit()
    return user


async def get_active_subscription(session: AsyncSession, tg_id: int) -> Subscription | None:
    stmt = (
        select(Subscription)
        .where(
            Subscription.user_id == tg_id,
            Subscription.status.in_([SubscriptionStatus.active, SubscriptionStatus.grace]),
            Subscription.expiry_date > datetime.utcnow(),
        )
        .order_by(Subscription.expiry_date.desc())
        .limit(1)
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()
