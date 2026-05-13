from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.db.models import PlanEnum, Subscription
from app.services.pricing import PLAN_LABELS, calculate_price


def consent_keyboard(privacy_url: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Политика конфиденциальности", url=privacy_url)
    builder.button(text="Согласен с обработкой ПДн", callback_data="consent:accept")
    builder.adjust(1)
    return builder.as_markup()


def main_menu_keyboard(miniapp_url: str = "") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if miniapp_url:
        builder.button(text="📱 Открыть приложение", web_app=WebAppInfo(url=miniapp_url))
    builder.button(text="Тарифы", callback_data="menu:plans")
    builder.button(text="Личный кабинет", callback_data="menu:account")
    builder.adjust(1)
    return builder.as_markup()


def plans_keyboard(base_price: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for plan in PlanEnum:
        price = calculate_price(plan, base_price)
        label = f"{PLAN_LABELS[plan]} — {price} ₽"
        builder.button(text=label, callback_data=f"buy:{plan.value}")
    builder.button(text="« Назад", callback_data="menu:back")
    builder.adjust(1)
    return builder.as_markup()


def back_to_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="« В меню", callback_data="menu:back")]]
    )


def account_keyboard(subscription: Subscription | None) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if subscription is not None:
        builder.button(text="🔁 Перевыпустить инвайт", callback_data="account:reissue")
        toggle_label = (
            "Автопродление: ВКЛ ✅" if subscription.auto_renew else "Автопродление: ВЫКЛ ❌"
        )
        builder.button(text=toggle_label, callback_data="account:toggle_renew")
    builder.button(text="« В меню", callback_data="menu:back")
    builder.adjust(1)
    return builder.as_markup()
