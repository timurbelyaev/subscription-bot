from datetime import UTC, datetime

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import consent_keyboard, main_menu_keyboard, plans_keyboard
from app.config import get_settings
from app.services.users import get_or_create_user

router = Router(name="start")

WELCOME_TEXT = (
    "👋 Привет, {name}!\n\n"
    "Это бот доступа к закрытому каналу <b>{channel}</b>.\n"
    "Чтобы продолжить, подтверди согласие на обработку персональных данных (152-ФЗ)."
)

MENU_TEXT = "Главное меню. Выбери что нужно:"


@router.message(CommandStart())
async def cmd_start(message: Message, session: AsyncSession) -> None:
    settings = get_settings()
    user = await get_or_create_user(
        session,
        tg_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
        last_name=message.from_user.last_name,
    )
    if user.consent_personal_data_at is None:
        await message.answer(
            WELCOME_TEXT.format(
                name=message.from_user.first_name or "друг",
                channel=settings.channel_title,
            ),
            reply_markup=consent_keyboard(settings.privacy_policy_url),
            parse_mode="HTML",
        )
        return
    await message.answer(MENU_TEXT, reply_markup=main_menu_keyboard(settings.miniapp_url))


@router.callback_query(F.data == "consent:accept")
async def consent_accept(callback: CallbackQuery, session: AsyncSession) -> None:
    user = await get_or_create_user(session, tg_id=callback.from_user.id)
    user.consent_personal_data_at = datetime.now(UTC)
    await session.commit()
    settings = get_settings()
    await callback.message.edit_text(
        "Спасибо! Согласие зафиксировано. " + MENU_TEXT,
        reply_markup=main_menu_keyboard(settings.miniapp_url),
    )
    await callback.answer()


@router.callback_query(F.data == "menu:back")
async def menu_back(callback: CallbackQuery) -> None:
    settings = get_settings()
    await callback.message.edit_text(MENU_TEXT, reply_markup=main_menu_keyboard(settings.miniapp_url))
    await callback.answer()


@router.callback_query(F.data == "menu:plans")
async def menu_plans(callback: CallbackQuery) -> None:
    settings = get_settings()
    text = (
        f"<b>Тарифы — канал «{settings.channel_title}»</b>\n\n"
        "1 месяц — базовая цена\n"
        "3 месяца — скидка 10%\n"
        "12 месяцев — скидка 20%"
    )
    await callback.message.edit_text(
        text,
        reply_markup=plans_keyboard(settings.base_price_rub),
        parse_mode="HTML",
    )
    await callback.answer()
