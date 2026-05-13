import logging
import uuid as uuid_mod

from aiohttp import web
from sqlalchemy import select

from app.config import get_settings
from app.db.models import PlanEnum, Subscription, SubscriptionStatus, Transaction
from app.db.session import async_session_factory
from app.db.models import TransactionKind, TransactionStatus
from app.services.audit import write_event
from app.services.invites import InviteError, issue_invite
from app.services.pricing import PLAN_LABELS, calculate_price
from app.services.subscriptions import create_subscription, get_default_channel, toggle_auto_renew
from app.services.users import get_or_create_user
from app.services.yookassa_client import create_payment
from app.web.payment_webhook import store_intent
from app.web.twa_auth import validate_init_data

logger = logging.getLogger(__name__)

_CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type, X-Telegram-Init-Data, X-Dev-User-Id",
}


def _json(data: object, status: int = 200) -> web.Response:
    return web.json_response(data, status=status, headers=_CORS)


def _auth(request: web.Request) -> dict | None:
    settings = get_settings()
    # Dev mode bypass: allows testing in browser without Telegram
    if settings.app_env == "dev":
        dev_uid = request.headers.get("X-Dev-User-Id")
        if dev_uid:
            return {"id": int(dev_uid), "first_name": "Dev"}
    init_data = request.headers.get("X-Telegram-Init-Data", "")
    if not init_data:
        return None
    return validate_init_data(init_data, settings.bot_token)


async def cors_preflight(_: web.Request) -> web.Response:
    return web.Response(
        status=204,
        headers={**_CORS, "Access-Control-Allow-Methods": "GET, POST, PATCH, OPTIONS"},
    )


async def twa_me(request: web.Request) -> web.Response:
    user = _auth(request)
    if user is None:
        return _json({"error": "unauthorized"}, 401)

    tg_id = int(user["id"])
    settings = get_settings()

    async with async_session_factory() as session:
        stmt = (
            select(Subscription)
            .where(
                Subscription.user_id == tg_id,
                Subscription.status.in_([SubscriptionStatus.active, SubscriptionStatus.grace]),
            )
            .order_by(Subscription.started_at.desc())
            .limit(1)
        )
        sub = (await session.execute(stmt)).scalar_one_or_none()
        channel = await get_default_channel(session)

    plans = [
        {"id": p.value, "label": PLAN_LABELS[p], "price": calculate_price(p, settings.base_price_rub)}
        for p in PlanEnum
    ]

    return _json({
        "user": {"id": tg_id, "first_name": user.get("first_name", "")},
        "channel": {"title": channel.title if channel else settings.channel_title},
        "subscription": {
            "plan": sub.plan.value,
            "status": sub.status.value,
            "expiry_date": sub.expiry_date.isoformat(),
            "auto_renew": sub.auto_renew,
        } if sub else None,
        "plans": plans,
    })


async def twa_buy(request: web.Request) -> web.Response:
    user = _auth(request)
    if user is None:
        return _json({"error": "unauthorized"}, 401)

    tg_id = int(user["id"])
    try:
        body = await request.json()
        plan = PlanEnum(body["plan"])
    except Exception:
        return _json({"error": "invalid plan"}, 400)

    settings = get_settings()

    if not settings.payments_enabled:
        if settings.app_env not in {"dev", "staging"}:
            return _json({"error": "payments not enabled"}, 503)
        # Dev bypass: create subscription without real payment
        bot = request.app["bot"]
        arq = request.app["arq_pool"]
        amount = calculate_price(plan, settings.base_price_rub)
        async with async_session_factory() as session:
            channel = await get_default_channel(session)
            if channel is None:
                return _json({"error": "channel not configured"}, 503)
            await get_or_create_user(session, tg_id=tg_id)
            sub = await create_subscription(
                session, arq, user_id=tg_id, channel_id=channel.id, plan=plan
            )
            from app.db.models import Transaction
            session.add(Transaction(
                subscription_id=sub.id,
                amount=amount,
                status=TransactionStatus.success,
                kind=TransactionKind.manual,
            ))
            try:
                invite = await issue_invite(bot, session, sub)
            except InviteError as exc:
                await session.rollback()
                return _json({"error": str(exc)}, 502)
            await write_event(
                session,
                action="payment_received",
                target_user_id=tg_id,
                payload={"plan": plan.value, "amount": str(amount), "dev_bypass": True},
            )
            await session.commit()
        return _json({"payment_url": invite.invite_link, "dev_bypass": True})

    async with async_session_factory() as session:
        channel = await get_default_channel(session)
        if channel is None:
            return _json({"error": "channel not configured"}, 503)
        channel_id = channel.id

    amount = calculate_price(plan, settings.base_price_rub)
    try:
        payment_id, confirmation_url = await create_payment(
            amount_rub=amount,
            description=f"Подписка «{PLAN_LABELS[plan]}»",
            return_url=settings.yookassa_return_url or "https://t.me",
            idempotency_key=str(uuid_mod.uuid4()),
            shop_id=settings.yookassa_shop_id,
            secret_key=settings.yookassa_secret_key,
        )
    except Exception as exc:
        logger.error("twa_buy: yookassa error: %s", exc)
        return _json({"error": "payment system error"}, 502)

    redis = request.app["arq_pool"]
    await store_intent(redis, payment_id, user_id=tg_id, plan=plan.value, channel_id=str(channel_id))
    return _json({"payment_url": confirmation_url})


async def twa_toggle_auto_renew(request: web.Request) -> web.Response:
    user = _auth(request)
    if user is None:
        return _json({"error": "unauthorized"}, 401)

    tg_id = int(user["id"])
    async with async_session_factory() as session:
        stmt = (
            select(Subscription)
            .where(
                Subscription.user_id == tg_id,
                Subscription.status.in_([SubscriptionStatus.active, SubscriptionStatus.grace]),
            )
            .limit(1)
        )
        sub = (await session.execute(stmt)).scalar_one_or_none()
        if sub is None:
            return _json({"error": "no active subscription"}, 404)
        new_val = await toggle_auto_renew(sub)
        await write_event(
            session,
            action="auto_renew_toggled",
            target_user_id=tg_id,
            payload={"auto_renew": new_val},
        )
        await session.commit()

    return _json({"auto_renew": new_val})


async def twa_transactions(request: web.Request) -> web.Response:
    user = _auth(request)
    if user is None:
        return _json({"error": "unauthorized"}, 401)

    tg_id = int(user["id"])
    async with async_session_factory() as session:
        stmt = (
            select(Transaction)
            .join(Subscription, Transaction.subscription_id == Subscription.id)
            .where(Subscription.user_id == tg_id)
            .order_by(Transaction.created_at.desc())
            .limit(20)
        )
        txns = (await session.execute(stmt)).scalars().all()

    return _json({
        "transactions": [
            {
                "id": str(t.id),
                "amount": str(t.amount),
                "status": t.status.value,
                "kind": t.kind.value,
                "created_at": t.created_at.isoformat(),
            }
            for t in txns
        ]
    })
