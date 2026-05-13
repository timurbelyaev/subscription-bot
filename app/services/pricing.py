from decimal import Decimal, ROUND_HALF_UP

from app.db.models import PlanEnum

PLAN_MULTIPLIERS: dict[PlanEnum, Decimal] = {
    PlanEnum.monthly: Decimal("1"),
    PlanEnum.quarterly: Decimal("3") * Decimal("0.9"),
    PlanEnum.yearly: Decimal("12") * Decimal("0.8"),
}

PLAN_LABELS: dict[PlanEnum, str] = {
    PlanEnum.monthly: "1 месяц",
    PlanEnum.quarterly: "3 месяца (−10%)",
    PlanEnum.yearly: "1 год (−20%)",
}

PLAN_DURATION_DAYS: dict[PlanEnum, int] = {
    PlanEnum.monthly: 30,
    PlanEnum.quarterly: 90,
    PlanEnum.yearly: 365,
}


def calculate_price(plan: PlanEnum, base_price_rub: int | Decimal) -> int:
    """Возвращает целое число рублей для отображения и счёта."""
    base = Decimal(base_price_rub)
    raw = base * PLAN_MULTIPLIERS[plan]
    return int(raw.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
