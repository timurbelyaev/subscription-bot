from datetime import datetime, timedelta
from uuid import UUID

from arq import ArqRedis, create_pool
from arq.connections import RedisSettings

from app.config import get_settings


async def make_pool() -> ArqRedis:
    s = get_settings()
    return await create_pool(
        RedisSettings(
            host=s.redis_host,
            port=s.redis_port,
            password=s.redis_password or None,
        )
    )


def _job_id(prefix: str, sub_id: UUID, expiry: datetime) -> str:
    # Include expiry timestamp so each renewal cycle gets unique job IDs.
    return f"{prefix}:{sub_id}:{int(expiry.timestamp())}"


async def schedule_subscription_jobs(
    pool: ArqRedis, subscription_id: UUID, expiry_date: datetime
) -> None:
    """Schedules 3 expiry notifications + process_expiry job with deterministic IDs.

    Cancellation is done at status-check time inside tasks (arq has no public
    job-deletion API). Including expiry timestamp in IDs ensures renewal cycles
    don't collide with previous cycle's jobs.
    """
    now = datetime.now(expiry_date.tzinfo)
    targets = [
        ("notify_3d", "notify_expiring", expiry_date - timedelta(days=3), 72),
        ("notify_24h", "notify_expiring", expiry_date - timedelta(hours=24), 24),
        ("notify_1h", "notify_expiring", expiry_date - timedelta(hours=1), 1),
        ("expiry", "process_expiry", expiry_date, None),
    ]
    for prefix, fn_name, eta, hours_left in targets:
        if eta <= now:
            continue
        kwargs: dict = {"subscription_id": str(subscription_id)}
        if hours_left is not None:
            kwargs["hours_left"] = hours_left
        await pool.enqueue_job(
            fn_name,
            _job_id=_job_id(prefix, subscription_id, expiry_date),
            _defer_until=eta,
            **kwargs,
        )
