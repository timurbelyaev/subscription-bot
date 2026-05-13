from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import account_keyboard
from app.config import get_settings
from app.db.models import Subscription
from app.services.invites import InviteError, reissue_invite
from app.services.subscriptions import cancel_subscription, toggle_auto_renew
from app.services.users import get_active_subscription

router = Router(name="account")


def _format_account(subscription: Subscription | None) -> str:
    if subscription is None:
        return (
            "<b>Личный кабинет</b>\n\n"
            "Активной подписки нет.\n"
            "Зайди в «Тарифы», чтобы оформить."
        )
    return (
        "<b>Личный кабинет</b>\n\n"
        f"Тариф: <code>{subscription.plan.value}</code>\n"
        f"Статус: <code>{subscription.status.value}</code>\n"
        f"Действует до: <code>{subscription.expiry_date:%Y-%m-%d %H:%M}</code> UTC\n"
        f"Автопродление: {'вкл.' if subscription.auto_renew else 'выкл.'}"
    )


async def _send_account(target, session: AsyncSession, tg_id: int) -> None:
    sub = await get_active_subscription(session, tg_id)
    text = _format_account(sub)
    kb = account_keyboard(sub)
    if isinstance(target, CallbackQuery):
        await target.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        await target.answer()
    else:
        await target.answer(text, reply_markup=kb, parse_mode="HTML")


@router.message(Command("account"))
async def cmd_account(message: Message, session: AsyncSession) -> None:
    await _send_account(message, session, message.from_user.id)


@router.callback_query(F.data == "menu:account")
async def menu_account(callback: CallbackQuery, session: AsyncSession) -> None:
    await _send_account(callback, session, callback.from_user.id)


@router.callback_query(F.data == "account:reissue")
async def cb_reissue(callback: CallbackQuery, session: AsyncSession, bot: Bot) -> None:
    sub = await get_active_subscription(session, callback.from_user.id)
    if sub is None:
        await callback.answer("Нет активной подписки.", show_alert=True)
        return
    try:
        invite = await reissue_invite(bot, session, sub)
    except InviteError as e:
        await callback.answer(str(e), show_alert=True)
        return
    await session.commit()
    await callback.message.answer(
        f"🔗 Новый инвайт: {invite.invite_link}\n(старый отозван)"
    )
    await callback.answer("Готово")


@router.message(Command("cancel_sub"))
async def cmd_cancel_sub(message: Message, session: AsyncSession) -> None:
    settings = get_settings()
    if settings.app_env not in {"dev", "staging"}:
        await message.answer("Команда доступна только в dev/staging.")
        return
    sub = await get_active_subscription(session, message.from_user.id)
    if sub is None:
        await message.answer("Нет активной подписки.")
        return
    await cancel_subscription(sub)
    await session.commit()
    await message.answer("✓ Подписка отменена. Теперь можно оформить заново.")


@router.callback_query(F.data == "account:toggle_renew")
async def cb_toggle_renew(callback: CallbackQuery, session: AsyncSession) -> None:
    sub = await get_active_subscription(session, callback.from_user.id)
    if sub is None:
        await callback.answer("Нет активной подписки.", show_alert=True)
        return
    new_state = await toggle_auto_renew(sub)
    await session.commit()
    await callback.answer(
        "Автопродление: " + ("ВКЛ ✅" if new_state else "ВЫКЛ ❌"), show_alert=False
    )
    await _send_account(callback, session, callback.from_user.id)
