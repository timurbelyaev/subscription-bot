import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from aiohttp import web
from sqlalchemy import func, or_, select

from app.db.models import (
    Admin,
    AdminRole,
    AuditLog,
    Channel,
    PlanEnum,
    Subscription,
    SubscriptionStatus,
    Transaction,
    TransactionKind,
    TransactionStatus,
    User,
)
from app.db.session import async_session_factory
from app.services.audit import write_event
from app.services.invites import InviteError, issue_invite
from app.services.pricing import PLAN_DURATION_DAYS, PLAN_LABELS, calculate_price
from app.services.subscriptions import create_subscription, get_default_channel
from app.web.admin_auth import _admin_ctx

logger = logging.getLogger(__name__)

_CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type, X-Telegram-Init-Data, X-Dev-User-Id",
}

_PLAN_MONTHS: dict[PlanEnum, int] = {
    PlanEnum.monthly: 1,
    PlanEnum.quarterly: 3,
    PlanEnum.yearly: 12,
}


def _json(data: object, status: int = 200) -> web.Response:
    return web.json_response(data, status=status, headers=_CORS)


async def admin_cors(_: web.Request) -> web.Response:
    return web.Response(
        status=204,
        headers={**_CORS, "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS"},
    )


# ─── Stats ────────────────────────────────────────────────────────────────────

async def admin_stats(request: web.Request) -> web.Response:
    ctx, err = await _admin_ctx(request)
    if err:
        return err

    from app.config import get_settings
    settings = get_settings()
    now = datetime.now(UTC)
    thirty_days_ago = now - timedelta(days=30)
    six_months_ago = now - timedelta(days=180)

    async with async_session_factory() as session:
        active_count: int = (await session.execute(
            select(func.count()).select_from(Subscription).where(
                Subscription.status.in_([SubscriptionStatus.active, SubscriptionStatus.grace])
            )
        )).scalar_one()

        new_count: int = (await session.execute(
            select(func.count()).select_from(Subscription).where(
                Subscription.created_at >= thirty_days_ago
            )
        )).scalar_one()

        revenue_month: Decimal = (await session.execute(
            select(func.sum(Transaction.amount)).where(
                Transaction.status == TransactionStatus.success,
                Transaction.created_at >= thirty_days_ago,
            )
        )).scalar_one() or Decimal("0")

        total_revenue: Decimal = (await session.execute(
            select(func.sum(Transaction.amount)).where(
                Transaction.status == TransactionStatus.success
            )
        )).scalar_one() or Decimal("0")

        total_users: int = (await session.execute(
            select(func.count()).select_from(User)
        )).scalar_one()

        paying_users: int = (await session.execute(
            select(func.count(func.distinct(Subscription.user_id))).where(
                Subscription.id.in_(
                    select(Transaction.subscription_id).where(
                        Transaction.status == TransactionStatus.success
                    )
                )
            )
        )).scalar_one()

        active_plans = (await session.execute(
            select(Subscription.plan).where(
                Subscription.status.in_([SubscriptionStatus.active, SubscriptionStatus.grace])
            )
        )).scalars().all()

        churn_count: int = (await session.execute(
            select(func.count()).select_from(AuditLog).where(
                AuditLog.action.in_(["subscription_expired", "subscription_cancelled"]),
                AuditLog.created_at >= thirty_days_ago,
            )
        )).scalar_one()

        # Growth by calendar month (last 6 months)
        growth_rows = (await session.execute(
            select(
                func.date_trunc("month", Subscription.created_at).label("month"),
                func.count().label("count"),
            )
            .where(Subscription.created_at >= six_months_ago)
            .group_by(func.date_trunc("month", Subscription.created_at))
            .order_by(func.date_trunc("month", Subscription.created_at))
        )).all()

        revenue_rows = (await session.execute(
            select(
                func.date_trunc("month", Transaction.created_at).label("month"),
                func.sum(Transaction.amount).label("revenue"),
            )
            .where(
                Transaction.status == TransactionStatus.success,
                Transaction.created_at >= six_months_ago,
            )
            .group_by(func.date_trunc("month", Transaction.created_at))
            .order_by(func.date_trunc("month", Transaction.created_at))
        )).all()

    mrr = sum(
        calculate_price(plan, settings.base_price_rub) / _PLAN_MONTHS[plan]
        for plan in active_plans
    )
    ltv = float(total_revenue / paying_users) if paying_users > 0 else 0
    conversion = round(paying_users / total_users * 100, 1) if total_users > 0 else 0
    churn_base = active_count + churn_count
    churn_rate = round(churn_count / churn_base * 100, 1) if churn_base > 0 else 0

    return _json({
        "active_subscribers": active_count,
        "mrr": round(mrr),
        "arr": round(mrr * 12),
        "new_this_month": new_count,
        "revenue_this_month": float(revenue_month),
        "total_revenue": float(total_revenue),
        "ltv": round(ltv, 2),
        "conversion_rate": conversion,
        "churn_rate": churn_rate,
        "growth": [
            {"month": r.month.strftime("%b %Y"), "subscribers": r.count}
            for r in growth_rows
        ],
        "revenue_by_month": [
            {"month": r.month.strftime("%b %Y"), "revenue": float(r.revenue)}
            for r in revenue_rows
        ],
    })


# ─── Users ────────────────────────────────────────────────────────────────────

async def admin_users(request: web.Request) -> web.Response:
    ctx, err = await _admin_ctx(request)
    if err:
        return err

    q: str = request.rel_url.query.get("q", "").strip()
    limit: int = min(int(request.rel_url.query.get("limit", 50)), 100)
    offset: int = int(request.rel_url.query.get("offset", 0))

    async with async_session_factory() as session:
        stmt = select(User).order_by(User.created_at.desc())
        if q:
            stmt = stmt.where(
                or_(
                    User.username.ilike(f"%{q}%"),
                    User.first_name.ilike(f"%{q}%"),
                    User.tg_id == int(q) if q.lstrip("-").isdigit() else User.tg_id.is_(None),
                )
            )
        total: int = (await session.execute(
            select(func.count()).select_from(stmt.subquery())
        )).scalar_one()
        users = (await session.execute(stmt.limit(limit).offset(offset))).scalars().all()

        tg_ids = [u.tg_id for u in users]
        active_subs_stmt = (
            select(Subscription)
            .where(
                Subscription.user_id.in_(tg_ids),
                Subscription.status.in_([SubscriptionStatus.active, SubscriptionStatus.grace]),
            )
        )
        active_subs = {
            s.user_id: s
            for s in (await session.execute(active_subs_stmt)).scalars().all()
        }

    result = []
    for u in users:
        sub = active_subs.get(u.tg_id)
        result.append({
            "tg_id": u.tg_id,
            "username": u.username,
            "first_name": u.first_name,
            "created_at": u.created_at.isoformat(),
            "subscription": {
                "plan": sub.plan.value,
                "status": sub.status.value,
                "expiry_date": sub.expiry_date.isoformat(),
                "auto_renew": sub.auto_renew,
            } if sub else None,
        })

    return _json({"users": result, "total": total})


async def admin_user_card(request: web.Request) -> web.Response:
    ctx, err = await _admin_ctx(request)
    if err:
        return err

    tg_id = int(request.match_info["tg_id"])

    async with async_session_factory() as session:
        user = await session.get(User, tg_id)
        if user is None:
            return _json({"error": "user not found"}, 404)

        subs = (await session.execute(
            select(Subscription)
            .where(Subscription.user_id == tg_id)
            .order_by(Subscription.created_at.desc())
            .limit(10)
        )).scalars().all()

        sub_ids = [s.id for s in subs]
        txns = (await session.execute(
            select(Transaction)
            .where(Transaction.subscription_id.in_(sub_ids))
            .order_by(Transaction.created_at.desc())
            .limit(20)
        )).scalars().all()

    return _json({
        "user": {
            "tg_id": user.tg_id,
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "email": user.email,
            "created_at": user.created_at.isoformat(),
        },
        "subscriptions": [
            {
                "id": str(s.id),
                "plan": s.plan.value,
                "status": s.status.value,
                "started_at": s.started_at.isoformat(),
                "expiry_date": s.expiry_date.isoformat(),
                "auto_renew": s.auto_renew,
            }
            for s in subs
        ],
        "transactions": [
            {
                "id": str(t.id),
                "amount": str(t.amount),
                "status": t.status.value,
                "kind": t.kind.value,
                "created_at": t.created_at.isoformat(),
            }
            for t in txns
        ],
    })


async def admin_grant(request: web.Request) -> web.Response:
    ctx, err = await _admin_ctx(request)
    if err:
        return err

    tg_id = int(request.match_info["tg_id"])
    try:
        body = await request.json()
        plan = PlanEnum(body["plan"])
    except Exception:
        return _json({"error": "invalid request"}, 400)

    bot = request.app["bot"]
    arq_pool = request.app["arq_pool"]

    async with async_session_factory() as session:
        user = await session.get(User, tg_id)
        if user is None:
            from app.services.users import get_or_create_user
            user = await get_or_create_user(session, tg_id=tg_id)

        channel = await get_default_channel(session)
        if channel is None:
            return _json({"error": "channel not configured"}, 503)

        from app.config import get_settings
        settings = get_settings()
        amount = calculate_price(plan, settings.base_price_rub)

        sub = await create_subscription(session, arq_pool, user_id=tg_id, channel_id=channel.id, plan=plan)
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
            return _json({"error": str(exc)}, 409)

        await write_event(
            session,
            actor_id=ctx.admin.tg_id,
            action="admin_grant",
            target_user_id=tg_id,
            payload={"plan": plan.value, "granted_by": ctx.admin.tg_id},
        )
        await session.commit()

    try:
        label = PLAN_LABELS[plan]
        await bot.send_message(
            tg_id,
            f"✅ Вам выдан доступ!\n\nТариф: {label}\n"
            f"Действует до: <code>{sub.expiry_date:%Y-%m-%d %H:%M}</code> UTC\n\n"
            f"🔗 {invite.invite_link}",
            parse_mode="HTML",
        )
    except Exception:
        pass

    return _json({"ok": True, "expiry_date": sub.expiry_date.isoformat()})


async def admin_kick(request: web.Request) -> web.Response:
    ctx, err = await _admin_ctx(request)
    if err:
        return err

    tg_id = int(request.match_info["tg_id"])
    bot = request.app["bot"]

    async with async_session_factory() as session:
        sub = (await session.execute(
            select(Subscription)
            .where(
                Subscription.user_id == tg_id,
                Subscription.status.in_([SubscriptionStatus.active, SubscriptionStatus.grace]),
            )
            .limit(1)
        )).scalar_one_or_none()

        if sub is None:
            return _json({"error": "no active subscription"}, 404)

        channel = await session.get(Channel, sub.channel_id)
        sub.status = SubscriptionStatus.cancelled
        sub.auto_renew = False

        await write_event(
            session,
            actor_id=ctx.admin.tg_id,
            action="admin_kick",
            target_user_id=tg_id,
            payload={"kicked_by": ctx.admin.tg_id},
        )
        await session.commit()

    if channel and channel.tg_chat_id != 0:
        try:
            await bot.ban_chat_member(channel.tg_chat_id, tg_id)
            await bot.unban_chat_member(channel.tg_chat_id, tg_id, only_if_banned=True)
        except Exception as exc:
            logger.warning("admin_kick: ban error for user=%s: %s", tg_id, exc)
    try:
        await bot.send_message(
            tg_id,
            "❌ Ваш доступ к каналу был отозван администратором. Нажми /start для оформления.",
        )
    except Exception:
        pass

    return _json({"ok": True})


# ─── Audit ────────────────────────────────────────────────────────────────────

async def admin_audit(request: web.Request) -> web.Response:
    ctx, err = await _admin_ctx(request)
    if err:
        return err

    limit: int = min(int(request.rel_url.query.get("limit", 50)), 200)
    offset: int = int(request.rel_url.query.get("offset", 0))

    async with async_session_factory() as session:
        total: int = (await session.execute(
            select(func.count()).select_from(AuditLog)
        )).scalar_one()
        rows = (await session.execute(
            select(AuditLog)
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
            .offset(offset)
        )).scalars().all()

    return _json({
        "total": total,
        "events": [
            {
                "id": r.id,
                "actor_id": r.actor_id,
                "target_user_id": r.target_user_id,
                "action": r.action,
                "payload": r.payload,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    })


# ─── Admins management ────────────────────────────────────────────────────────

async def admin_list_admins(request: web.Request) -> web.Response:
    ctx, err = await _admin_ctx(request)
    if err:
        return err

    async with async_session_factory() as session:
        admins = (await session.execute(select(Admin).order_by(Admin.tg_id))).scalars().all()

    return _json({
        "admins": [
            {"tg_id": a.tg_id, "role": a.role.value, "added_by": a.added_by}
            for a in admins
        ],
        "viewer_role": ctx.admin.role.value,
    })


async def admin_add_admin(request: web.Request) -> web.Response:
    ctx, err = await _admin_ctx(request)
    if err:
        return err
    if not ctx.is_owner:
        return _json({"error": "owner only"}, 403)

    try:
        body = await request.json()
        new_tg_id = int(body["tg_id"])
        role = AdminRole(body.get("role", "manager"))
    except Exception:
        return _json({"error": "invalid request"}, 400)

    async with async_session_factory() as session:
        existing = await session.get(Admin, new_tg_id)
        if existing:
            return _json({"error": "already an admin"}, 409)
        session.add(Admin(tg_id=new_tg_id, role=role, added_by=ctx.admin.tg_id))
        await write_event(
            session,
            actor_id=ctx.admin.tg_id,
            action="admin_added",
            target_user_id=new_tg_id,
            payload={"role": role.value},
        )
        await session.commit()

    return _json({"ok": True})


async def admin_remove_admin(request: web.Request) -> web.Response:
    ctx, err = await _admin_ctx(request)
    if err:
        return err
    if not ctx.is_owner:
        return _json({"error": "owner only"}, 403)

    target_tg_id = int(request.match_info["tg_id"])
    if target_tg_id == ctx.admin.tg_id:
        return _json({"error": "cannot remove yourself"}, 400)

    async with async_session_factory() as session:
        admin = await session.get(Admin, target_tg_id)
        if admin is None:
            return _json({"error": "not found"}, 404)
        if admin.role == AdminRole.owner:
            return _json({"error": "cannot remove owner"}, 403)
        await session.delete(admin)
        await write_event(
            session,
            actor_id=ctx.admin.tg_id,
            action="admin_removed",
            target_user_id=target_tg_id,
            payload={},
        )
        await session.commit()

    return _json({"ok": True})
