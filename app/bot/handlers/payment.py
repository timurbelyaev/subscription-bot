import logging
import uuid

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from arq import ArqRedis
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import back_to_menu_keyboard
from app.config import get_settings
from app.db.models import PlanEnum, Transaction, TransactionKind, TransactionStatus
from app.services.audit import write_event
from app.services.invites import InviteError, issue_invite
from app.services.pricing import PLAN_LABELS, calculate_price
from app.services.subscriptions import create_subscription, get_default_channel
from app.services.users import get_active_subscription, get_or_create_user
from app.services.yookassa_client import create_payment
from app.web.payment_webhook import store_intent

logger = logging.getLogger(__name__)
router = Router(name="payment")


@router.callback_query(F.data.startswith("buy:"))
async def buy_plan(
    callback: CallbackQuery,
    session: AsyncSession,
    bot: Bot,
    arq_pool: ArqRedis,
) -> None:
    try:
        plan = PlanEnum(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer("Неизвестный тариф.", show_alert=True)
        return

    tg_id: int = callback.from_user.id

    existing = await get_active_subscription(session, tg_id)
    if existing is not None:
        await callback.answer("У тебя уже есть активная подписка.", show_alert=True)
        return

    channel = await get_default_channel(session)
    if channel is None:
        await callback.answer("Канал не настроен. Обратись к администратору.", show_alert=True)
        return

    await get_or_create_user(session, tg_id=tg_id)
    settings = get_settings()
    amount = calculate_price(plan, settings.base_price_rub)

    if not settings.payments_enabled:
        # Dev bypass: create subscription directly without real payment
        sub = await create_subscription(
            session,
            arq_pool,
            user_id=tg_id,
            channel_id=channel.id,
            plan=plan,
        )
        session.add(
            Transaction(
                subscription_id=sub.id,
                amount=amount,
                status=TransactionStatus.success,
                kind=TransactionKind.manual,
            )
        )
        try:
            invite = await issue_invite(bot, session, sub)
        except InviteError as exc:
            await session.rollback()
            await callback.answer(str(exc), show_alert=True)
            return
        await write_event(
            session,
            action="payment_received",
            target_user_id=tg_id,
            payload={"plan": plan.value, "amount": str(amount), "dev_bypass": True},
        )
        await session.commit()

        label = PLAN_LABELS[plan]
        text = (
            f"✅ <b>Оплата прошла успешно!</b>\n\n"
            f"Тариф: {label}\n"
            f"Действует до: <code>{sub.expiry_date:%Y-%m-%d %H:%M}</code> UTC\n\n"
            f"🔗 Инвайт-ссылка (действует 24 часа):\n{invite.invite_link}"
        )
        await callback.message.edit_text(text, reply_markup=back_to_menu_keyboard(), parse_mode="HTML")
        await callback.answer()
        return

    # Real payment via ЮKassa
    await session.commit()  # flush user creation before leaving DB context
    try:
        payment_id, confirmation_url = await create_payment(
            amount_rub=amount,
            description=f"Подписка «{PLAN_LABELS[plan]}»",
            return_url=settings.yookassa_return_url or "https://t.me",
            idempotency_key=str(uuid.uuid4()),
            shop_id=settings.yookassa_shop_id,
            secret_key=settings.yookassa_secret_key,
        )
    except Exception as exc:
        logger.error("yookassa create_payment error: %s", exc)
        await callback.answer("Ошибка платёжной системы, попробуй позже.", show_alert=True)
        return

    await store_intent(
        arq_pool,
        payment_id,
        user_id=tg_id,
        plan=plan.value,
        channel_id=str(channel.id),
    )

    label = PLAN_LABELS[plan]
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"💳 Оплатить {amount} ₽", url=confirmation_url)],
            [InlineKeyboardButton(text="« Назад", callback_data="menu:back")],
        ]
    )
    text = (
        f"💳 <b>{label}</b>\n\n"
        f"Сумма: <b>{amount} ₽</b>\n\n"
        "Нажми кнопку ниже для оплаты. "
        "После успешной оплаты инвайт-ссылка придёт в этот чат автоматически."
    )
    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    await callback.answer()
