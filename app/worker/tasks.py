import logging
import uuid as uuid_mod
from datetime import UTC, datetime
from uuid import UUID

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from sqlalchemy import select

from app.db.models import (
    Channel,
    Subscription,
    SubscriptionStatus,
    Transaction,
    TransactionKind,
    TransactionStatus,
)
from app.db.session import async_session_factory
from app.services.audit import write_event

logger = logging.getLogger(__name__)


async def _load_subscription(session, sub_id: UUID) -> Subscription | None:
    return await session.get(Subscription, sub_id)


async def notify_expiring(ctx, subscription_id: str, hours_left: int) -> None:
    bot = ctx["bot"]
    sub_id = UUID(subscription_id)
    async with async_session_factory() as session:
        sub = await _load_subscription(session, sub_id)
        if sub is None or sub.status not in {SubscriptionStatus.active, SubscriptionStatus.grace}:
            logger.info("notify_expiring skipped: sub=%s missing/inactive", subscription_id)
            return
        if hours_left >= 48:
            text = "⏳ Подписка истекает через ~3 дня. Включи автопродление или продли вручную."
        elif hours_left >= 12:
            text = "⏳ Подписка истекает завтра."
        else:
            text = "⚠️ Подписка истекает через час. Если не продлить — будешь удалён из канала."
        try:
            await bot.send_message(sub.user_id, text)
        except (TelegramBadRequest, TelegramForbiddenError) as e:
            logger.warning("notify_expiring: send failed for %s: %s", sub.user_id, e)


async def process_expiry(ctx, subscription_id: str) -> None:
    sub_id = UUID(subscription_id)
    async with async_session_factory() as session:
        sub = await _load_subscription(session, sub_id)
        if sub is None:
            return
        if sub.status == SubscriptionStatus.cancelled:
            return
        if sub.expiry_date > datetime.now(UTC):
            logger.info("process_expiry early call: sub=%s, skipped", subscription_id)
            return

        if sub.auto_renew and sub.payment_method_id:
            sub.status = SubscriptionStatus.grace
            await write_event(
                session,
                action="subscription_grace",
                target_user_id=sub.user_id,
                payload={"subscription_id": str(sub.id)},
            )
            await session.commit()
            arq_pool = ctx["arq_pool"]
            await arq_pool.enqueue_job(
                "charge_recurrent",
                _job_id=f"charge_recurrent:{sub_id}",
                subscription_id=subscription_id,
            )
        else:
            sub.status = SubscriptionStatus.expired
            await write_event(
                session,
                action="subscription_expired",
                target_user_id=sub.user_id,
                payload={"subscription_id": str(sub.id)},
            )
            await session.commit()
            await kick_user(ctx, subscription_id)


async def charge_recurrent(ctx, subscription_id: str) -> None:
    """Attempts YooKassa auto-renewal charge for a grace-period subscription."""
    from app.config import get_settings
    from app.services.pricing import calculate_price
    from app.services.yookassa_client import create_recurrent_payment
    from app.web.payment_webhook import store_recurrent_intent

    sub_id = UUID(subscription_id)
    bot = ctx["bot"]
    arq_pool = ctx["arq_pool"]

    async with async_session_factory() as session:
        sub = await _load_subscription(session, sub_id)
        if sub is None or sub.status != SubscriptionStatus.grace:
            return
        if not sub.auto_renew or not sub.payment_method_id:
            sub.status = SubscriptionStatus.expired
            await session.commit()
            await kick_user(ctx, subscription_id)
            return

        settings = get_settings()
        amount = calculate_price(sub.plan, settings.base_price_rub)
        payment_method_id: str = sub.payment_method_id

    try:
        payment_id = await create_recurrent_payment(
            amount_rub=amount,
            description="Автопродление подписки",
            payment_method_id=payment_method_id,
            idempotency_key=str(uuid_mod.uuid4()),
            shop_id=settings.yookassa_shop_id,
            secret_key=settings.yookassa_secret_key,
        )
    except Exception as exc:
        logger.error("charge_recurrent: payment create failed for sub=%s: %s", subscription_id, exc)
        async with async_session_factory() as session:
            sub = await _load_subscription(session, sub_id)
            if sub and sub.status == SubscriptionStatus.grace:
                sub.status = SubscriptionStatus.expired
                await write_event(
                    session,
                    action="subscription_expired",
                    target_user_id=sub.user_id,
                    payload={"subscription_id": subscription_id, "reason": "recurrent_charge_error"},
                )
                await session.commit()
        await kick_user(ctx, subscription_id)
        try:
            async with async_session_factory() as session:
                sub2 = await _load_subscription(session, sub_id)
                uid = sub2.user_id if sub2 else None
            if uid:
                await bot.send_message(uid, "❌ Не удалось списать оплату. Подписка отменена. Нажми /start.")
        except Exception:
            pass
        return

    await store_recurrent_intent(arq_pool, payment_id, subscription_id=subscription_id)
    logger.info("charge_recurrent: payment=%s created for sub=%s", payment_id, subscription_id)


async def kick_user(ctx, subscription_id: str) -> None:
    bot = ctx["bot"]
    sub_id = UUID(subscription_id)
    async with async_session_factory() as session:
        sub = await _load_subscription(session, sub_id)
        if sub is None:
            return
        channel = await session.get(Channel, sub.channel_id)
        if channel is None or channel.tg_chat_id == 0:
            logger.warning("kick_user: channel missing for sub=%s", subscription_id)
            return
        try:
            await bot.ban_chat_member(channel.tg_chat_id, sub.user_id)
            await bot.unban_chat_member(channel.tg_chat_id, sub.user_id, only_if_banned=True)
        except TelegramBadRequest as e:
            logger.warning("kick_user: ban failed for sub=%s: %s", subscription_id, e)
        await write_event(
            session,
            action="user_kicked",
            target_user_id=sub.user_id,
            payload={"subscription_id": str(sub.id)},
        )
        await session.commit()
        try:
            await bot.send_message(
                sub.user_id,
                "❌ Подписка истекла, доступ к каналу закрыт. "
                "Нажми /start, чтобы оформить заново.",
            )
        except (TelegramBadRequest, TelegramForbiddenError):
            pass
