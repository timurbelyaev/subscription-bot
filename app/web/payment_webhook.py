import json
import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from aiohttp import web
from arq import ArqRedis

from app.db.models import PlanEnum, Subscription, SubscriptionStatus, Transaction, TransactionKind, TransactionStatus
from app.db.session import async_session_factory
from app.queue import schedule_subscription_jobs
from app.services.audit import write_event
from app.services.invites import InviteError, issue_invite
from app.services.pricing import PLAN_DURATION_DAYS, PLAN_LABELS, calculate_price
from app.services.subscriptions import create_subscription

logger = logging.getLogger(__name__)

_INTENT_PREFIX = "yk_intent:"
_RECURRENT_PREFIX = "yk_recurrent_intent:"
_INTENT_TTL = 86_400  # 24 h


async def store_intent(
    redis: ArqRedis, payment_id: str, *, user_id: int, plan: str, channel_id: str
) -> None:
    payload = json.dumps({"user_id": user_id, "plan": plan, "channel_id": channel_id})
    await redis.set(f"{_INTENT_PREFIX}{payment_id}", payload, ex=_INTENT_TTL)


async def store_recurrent_intent(redis: ArqRedis, payment_id: str, *, subscription_id: str) -> None:
    payload = json.dumps({"subscription_id": subscription_id})
    await redis.set(f"{_RECURRENT_PREFIX}{payment_id}", payload, ex=_INTENT_TTL)


async def _pop_intent(redis: ArqRedis, payment_id: str) -> dict | None:
    key = f"{_INTENT_PREFIX}{payment_id}"
    raw = await redis.get(key)
    if raw is None:
        return None
    await redis.delete(key)
    return json.loads(raw)


async def _pop_recurrent_intent(redis: ArqRedis, payment_id: str) -> dict | None:
    key = f"{_RECURRENT_PREFIX}{payment_id}"
    raw = await redis.get(key)
    if raw is None:
        return None
    await redis.delete(key)
    return json.loads(raw)


async def _handle_recurrent_succeeded(
    bot,
    redis: ArqRedis,
    subscription_id: str,
    payment_id: str,
    payment_method_id: str | None,
) -> None:
    sub_uuid = UUID(subscription_id)
    async with async_session_factory() as session:
        sub: Subscription | None = await session.get(Subscription, sub_uuid)
        if sub is None or sub.status != SubscriptionStatus.grace:
            logger.warning("recurrent succeeded but sub=%s not in grace, skipping", subscription_id)
            return

        from app.config import get_settings
        settings = get_settings()
        amount = calculate_price(sub.plan, settings.base_price_rub)
        new_expiry = datetime.now(UTC) + timedelta(days=PLAN_DURATION_DAYS[sub.plan])

        sub.expiry_date = new_expiry
        sub.status = SubscriptionStatus.active
        if payment_method_id:
            sub.payment_method_id = payment_method_id

        session.add(Transaction(
            subscription_id=sub.id,
            payment_id=payment_id,
            amount=amount,
            status=TransactionStatus.success,
            kind=TransactionKind.recurrent,
            extra={"yookassa_payment_id": payment_id},
        ))
        await write_event(
            session,
            action="subscription_renewed",
            target_user_id=sub.user_id,
            payload={"plan": sub.plan.value, "amount": str(amount), "payment_id": payment_id},
        )
        await session.commit()

    await schedule_subscription_jobs(redis, sub.id, new_expiry)
    try:
        label = PLAN_LABELS[sub.plan]
        await bot.send_message(
            sub.user_id,
            f"✅ <b>Подписка продлена!</b>\n\nТариф: {label}\n"
            f"Действует до: <code>{new_expiry:%Y-%m-%d %H:%M}</code> UTC",
            parse_mode="HTML",
        )
    except Exception as exc:
        logger.warning("recurrent: send_message failed for user=%s: %s", sub.user_id, exc)


async def _handle_recurrent_failed(bot, subscription_id: str) -> None:
    sub_uuid = UUID(subscription_id)
    async with async_session_factory() as session:
        sub: Subscription | None = await session.get(Subscription, sub_uuid)
        if sub is None:
            return
        if sub.status != SubscriptionStatus.grace:
            return
        sub.status = SubscriptionStatus.expired
        await write_event(
            session,
            action="subscription_expired",
            target_user_id=sub.user_id,
            payload={"subscription_id": subscription_id, "reason": "recurrent_charge_failed"},
        )
        await session.commit()
    try:
        await bot.send_message(
            sub.user_id,
            "❌ Не удалось списать оплату за автопродление. "
            "Доступ к каналу закрыт. Нажми /start, чтобы оформить заново.",
        )
    except Exception:
        pass
    # Kick is handled by the existing kick_user pattern — reuse via bot directly
    async with async_session_factory() as session:
        sub2: Subscription | None = await session.get(Subscription, sub_uuid)
        if sub2 is None:
            return
        from app.db.models import Channel
        channel = await session.get(Channel, sub2.channel_id)
        if channel and channel.tg_chat_id != 0:
            try:
                await bot.ban_chat_member(channel.tg_chat_id, sub2.user_id)
                await bot.unban_chat_member(channel.tg_chat_id, sub2.user_id, only_if_banned=True)
            except Exception as exc:
                logger.warning("recurrent failed kick error for sub=%s: %s", subscription_id, exc)


async def handle_payment_webhook(request: web.Request) -> web.Response:
    body = await request.read()
    try:
        from yookassa.domain.notification import PaymentWebhookNotification  # type: ignore[import]

        notification = PaymentWebhookNotification(json.loads(body))
        event: str = notification.event
        payment_id: str = notification.object.id
        payment_method_id: str | None = getattr(
            getattr(notification.object, "payment_method", None), "id", None
        )
    except Exception as exc:
        logger.warning("payment webhook parse error: %s", exc)
        return web.Response(status=400)

    redis: ArqRedis = request.app["arq_pool"]
    bot = request.app["bot"]

    # Check recurrent intent first (auto-renewal flow)
    recurrent = await _pop_recurrent_intent(redis, payment_id)
    if recurrent is not None:
        if event == "payment.succeeded":
            await _handle_recurrent_succeeded(bot, redis, recurrent["subscription_id"], payment_id, payment_method_id)
        elif event == "payment.canceled":
            await _handle_recurrent_failed(bot, recurrent["subscription_id"])
        return web.Response(status=200)

    intent = await _pop_intent(redis, payment_id)
    if intent is None:
        logger.debug("payment webhook: unknown or already processed payment_id=%s", payment_id)
        return web.Response(status=200)

    user_id: int = int(intent["user_id"])
    plan = PlanEnum(intent["plan"])
    channel_id = UUID(intent["channel_id"])

    if event == "payment.succeeded":
        from app.config import get_settings

        settings = get_settings()
        amount = calculate_price(plan, settings.base_price_rub)

        async with async_session_factory() as session:
            sub = await create_subscription(
                session,
                redis,
                user_id=user_id,
                channel_id=channel_id,
                plan=plan,
            )
            if payment_method_id:
                sub.payment_method_id = payment_method_id

            session.add(
                Transaction(
                    subscription_id=sub.id,
                    payment_id=payment_id,
                    amount=amount,
                    status=TransactionStatus.success,
                    kind=TransactionKind.initial,
                    extra={"yookassa_payment_id": payment_id},
                )
            )

            try:
                invite = await issue_invite(bot, session, sub)
            except InviteError as exc:
                await session.rollback()
                logger.error("payment webhook: invite error for user=%s: %s", user_id, exc)
                try:
                    await bot.send_message(
                        user_id,
                        "✅ Оплата прошла, но инвайт не удалось создать. Напишите в поддержку.",
                    )
                except Exception:
                    pass
                return web.Response(status=200)

            await write_event(
                session,
                action="payment_received",
                target_user_id=user_id,
                payload={"plan": plan.value, "amount": str(amount), "payment_id": payment_id},
            )
            await session.commit()

        label = PLAN_LABELS[plan]
        text = (
            f"✅ <b>Оплата прошла!</b>\n\n"
            f"Тариф: {label}\n"
            f"Действует до: <code>{sub.expiry_date:%Y-%m-%d %H:%M}</code> UTC\n\n"
            f"🔗 Инвайт-ссылка (действует 24 часа):\n{invite.invite_link}"
        )
        try:
            await bot.send_message(user_id, text, parse_mode="HTML")
        except Exception as exc:
            logger.warning("payment webhook: send_message failed for user=%s: %s", user_id, exc)

    elif event == "payment.canceled":
        try:
            await bot.send_message(
                user_id,
                "❌ Оплата отменена. Нажми /start, чтобы попробовать снова.",
            )
        except Exception:
            pass

    return web.Response(status=200)
