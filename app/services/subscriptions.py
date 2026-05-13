from datetime import UTC, datetime, timedelta
from uuid import UUID

from arq import ArqRedis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Channel, PlanEnum, Subscription, SubscriptionStatus
from app.queue import schedule_subscription_jobs
from app.services.pricing import PLAN_DURATION_DAYS


async def get_default_channel(session: AsyncSession) -> Channel | None:
    stmt = select(Channel).where(Channel.is_active.is_(True)).order_by(Channel.created_at).limit(1)
    return (await session.execute(stmt)).scalar_one_or_none()


async def create_subscription(
    session: AsyncSession,
    pool: ArqRedis,
    *,
    user_id: int,
    channel_id: UUID,
    plan: PlanEnum,
) -> Subscription:
    now = datetime.now(UTC)
    expiry = now + timedelta(days=PLAN_DURATION_DAYS[plan])
    sub = Subscription(
        user_id=user_id,
        channel_id=channel_id,
        plan=plan,
        status=SubscriptionStatus.active,
        started_at=now,
        expiry_date=expiry,
        auto_renew=False,
    )
    session.add(sub)
    await session.flush()
    await schedule_subscription_jobs(pool, sub.id, sub.expiry_date)
    return sub


async def cancel_subscription(subscription: Subscription) -> None:
    """Отмена работает через смену статуса — отложенные задачи в arq
    отработают как no-op (см. проверки в worker.tasks)."""
    subscription.status = SubscriptionStatus.cancelled
    subscription.auto_renew = False


async def toggle_auto_renew(subscription: Subscription) -> bool:
    subscription.auto_renew = not subscription.auto_renew
    return subscription.auto_renew
