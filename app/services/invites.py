from datetime import UTC, datetime, timedelta
from uuid import UUID

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Channel, Invite, Subscription

INVITE_TTL = timedelta(hours=24)
REISSUE_LIMIT_PER_DAY = 3


class InviteError(Exception):
    pass


async def issue_invite(
    bot: Bot,
    session: AsyncSession,
    subscription: Subscription,
) -> Invite:
    channel = await session.get(Channel, subscription.channel_id)
    if channel is None or not channel.is_active:
        raise InviteError("Канал не настроен или неактивен")

    expires_at = datetime.now(UTC) + INVITE_TTL
    link = await bot.create_chat_invite_link(
        chat_id=channel.tg_chat_id,
        member_limit=1,
        expire_date=expires_at,
        name=f"sub:{subscription.id}",
    )
    invite = Invite(subscription_id=subscription.id, invite_link=link.invite_link)
    session.add(invite)
    await session.flush()
    return invite


async def reissue_invite(
    bot: Bot,
    session: AsyncSession,
    subscription: Subscription,
) -> Invite:
    channel = await session.get(Channel, subscription.channel_id)
    if channel is None:
        raise InviteError("Канал не найден")

    member = None
    try:
        member = await bot.get_chat_member(channel.tg_chat_id, subscription.user_id)
    except TelegramBadRequest:
        member = None
    if member is not None and member.status in {"member", "administrator", "creator"}:
        raise InviteError("Ты уже в канале — перевыпуск не нужен")

    since = datetime.now(UTC) - timedelta(hours=24)
    count_stmt = select(func.count()).select_from(Invite).where(
        Invite.subscription_id == subscription.id,
        Invite.created_at >= since,
    )
    count = (await session.execute(count_stmt)).scalar_one()
    if count >= REISSUE_LIMIT_PER_DAY:
        raise InviteError(
            f"Лимит перевыпуска: {REISSUE_LIMIT_PER_DAY} раза в сутки. Попробуй позже."
        )

    active_stmt = select(Invite).where(
        Invite.subscription_id == subscription.id,
        Invite.used_at.is_(None),
        Invite.revoked_at.is_(None),
    )
    for old in (await session.execute(active_stmt)).scalars():
        try:
            await bot.revoke_chat_invite_link(channel.tg_chat_id, old.invite_link)
        except TelegramBadRequest:
            pass
        old.revoked_at = datetime.now(UTC)

    return await issue_invite(bot, session, subscription)
