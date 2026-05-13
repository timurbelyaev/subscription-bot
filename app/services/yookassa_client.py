import asyncio
import logging

logger = logging.getLogger(__name__)


async def create_recurrent_payment(
    *,
    amount_rub: int,
    description: str,
    payment_method_id: str,
    idempotency_key: str,
    shop_id: str,
    secret_key: str,
) -> str:
    """Charges a saved payment method (auto-renewal). Returns payment_id."""
    from yookassa import Configuration, Payment  # type: ignore[import]

    Configuration.account_id = shop_id
    Configuration.secret_key = secret_key

    payload = {
        "amount": {"value": f"{amount_rub}.00", "currency": "RUB"},
        "payment_method_id": payment_method_id,
        "description": description,
        "capture": True,
    }

    def _call() -> object:
        return Payment.create(payload, idempotency_key)

    payment = await asyncio.to_thread(_call)
    return str(payment.id)


async def create_payment(
    *,
    amount_rub: int,
    description: str,
    return_url: str,
    idempotency_key: str,
    shop_id: str,
    secret_key: str,
) -> tuple[str, str]:
    """Creates a ЮKassa payment. Returns (payment_id, confirmation_url)."""
    from yookassa import Configuration, Payment  # type: ignore[import]

    Configuration.account_id = shop_id
    Configuration.secret_key = secret_key

    payload = {
        "amount": {"value": f"{amount_rub}.00", "currency": "RUB"},
        "confirmation": {"type": "redirect", "return_url": return_url},
        "description": description,
        "save_payment_method": True,
        "capture": True,
    }

    def _call() -> object:
        return Payment.create(payload, idempotency_key)

    payment = await asyncio.to_thread(_call)
    return str(payment.id), str(payment.confirmation.confirmation_url)
