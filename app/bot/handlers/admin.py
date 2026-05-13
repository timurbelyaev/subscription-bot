from aiogram import Bot, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message
from arq import ArqRedis
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Admin, AdminRole, PlanEnum, Subscription
from app.services.audit import write_event
from app.services.invites import InviteError, issue_invite
from app.services.subscriptions import (
    cancel_subscription,
    create_subscription,
    get_default_channel,
)
from app.services.users import get_active_subscription
from app.services.users import get_or_create_user

router = Router(name="admin")

GRANT_USAGE = (
    "Использование: <code>/grant &lt;tg_id&gt; &lt;monthly|quarterly|yearly&gt;</code>"
)
REVOKE_USAGE = "Использование: <code>/revoke &lt;tg_id&gt;</code>"
RESET_USAGE = "Использование: <code>/reset_sub &lt;tg_id&gt;</code>"


async def _is_admin(session: AsyncSession, tg_id: int) -> Admin | None:
    return await session.get(Admin, tg_id)


@router.message(Command("grant"))
async def cmd_grant(
    message: Message,
    command: CommandObject,
    session: AsyncSession,
    bot: Bot,
    arq_pool: ArqRedis,
) -> None:
    admin = await _is_admin(session, message.from_user.id)
    if admin is None:
        await message.answer("Доступ только для админов.")
        return
    if not command.args:
        await message.answer(GRANT_USAGE)
        return
    parts = command.args.split()
    if len(parts) != 2:
        await message.answer(GRANT_USAGE)
        return
    try:
        target_id = int(parts[0])
        plan = PlanEnum(parts[1])
    except (ValueError, KeyError):
        await message.answer(GRANT_USAGE)
        return

    channel = await get_default_channel(session)
    if channel is None:
        await message.answer("Канал не настроен в БД (CHANNEL_TG_ID в .env).")
        return

    target_user = await get_or_create_user(session, tg_id=target_id)
    sub = await create_subscription(
        session, arq_pool, user_id=target_user.tg_id, channel_id=channel.id, plan=plan
    )
    try:
        invite = await issue_invite(bot, session, sub)
    except InviteError as e:
        await session.rollback()
        await message.answer(f"Ошибка выдачи инвайта: {e}")
        return

    await write_event(
        session,
        action="subscription_granted",
        actor_id=message.from_user.id,
        target_user_id=target_user.tg_id,
        payload={"subscription_id": str(sub.id), "plan": plan.value},
    )
    await session.commit()

    try:
        await bot.send_message(
            target_user.tg_id,
            f"🎉 Тебе выдан доступ ({plan.value}).\nИнвайт: {invite.invite_link}\n"
            f"Действует до: {sub.expiry_date:%Y-%m-%d %H:%M} UTC",
        )
    except Exception:  # noqa: BLE001
        pass

    await message.answer(
        f"✓ Подписка выдана юзеру <code>{target_user.tg_id}</code>, "
        f"тариф <b>{plan.value}</b>, до <code>{sub.expiry_date:%Y-%m-%d %H:%M}</code>"
    )


@router.message(Command("revoke"))
async def cmd_revoke(
    message: Message,
    command: CommandObject,
    session: AsyncSession,
) -> None:
    admin = await _is_admin(session, message.from_user.id)
    if admin is None or admin.role != AdminRole.owner:
        await message.answer("Только для owner.")
        return
    if not command.args:
        await message.answer(REVOKE_USAGE)
        return
    try:
        target_id = int(command.args.strip())
    except ValueError:
        await message.answer(REVOKE_USAGE)
        return

    sub = await get_active_subscription(session, target_id)
    if sub is None:
        await message.answer("У юзера нет активной подписки.")
        return
    await cancel_subscription(sub)
    await write_event(
        session,
        action="subscription_revoked",
        actor_id=message.from_user.id,
        target_user_id=target_id,
        payload={"subscription_id": str(sub.id)},
    )
    await session.commit()
    await message.answer(f"✓ Подписка <code>{sub.id}</code> отменена.")


@router.message(Command("reset_sub"))
async def cmd_reset_sub(
    message: Message,
    command: CommandObject,
    session: AsyncSession,
    bot: Bot,
) -> None:
    admin = await _is_admin(session, message.from_user.id)
    if admin is None:
        await message.answer("Доступ только для админов.")
        return
    if not command.args:
        await message.answer(RESET_USAGE)
        return
    try:
        target_id = int(command.args.strip())
    except ValueError:
        await message.answer(RESET_USAGE)
        return

    sub = await get_active_subscription(session, target_id)
    if sub is None:
        await message.answer("У юзера нет активной подписки.")
        return

    channel = await get_default_channel(session)

    await cancel_subscription(sub)

    if channel is not None:
        try:
            await bot.ban_chat_member(channel.tg_id, target_id)
            await bot.unban_chat_member(channel.tg_id, target_id, only_if_banned=True)
        except Exception as e:  # noqa: BLE001
            await message.answer(f"Подписка отменена, но кик не удался: {e}")

    await write_event(
        session,
        action="subscription_reset",
        actor_id=message.from_user.id,
        target_user_id=target_id,
        payload={"subscription_id": str(sub.id)},
    )
    await session.commit()

    try:
        await bot.send_message(target_id, "❌ Твоя подписка была сброшена администратором.")
    except Exception:  # noqa: BLE001
        pass

    await message.answer(
        f"✓ Подписка <code>{sub.id}</code> сброшена, юзер <code>{target_id}</code> выгнан из канала."
    )
