from __future__ import annotations

from datetime import date, datetime


def format_eur(amount: float, decimals: int = 2) -> str:
    """Format a monetary amount in Austrian EUR style (e.g. '42.583,27 €')."""
    if abs(amount) < 10 ** (-(decimals + 1)):
        amount = 0.0
    sign = "-" if amount < 0 else ""
    formatted = f"{abs(amount):,.{decimals}f}"
    # Swap US thousands/decimal separators (1,234.56 -> 1.234,56)
    austrian = formatted.replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{sign}{austrian} €"


def format_km(km: float) -> str:
    """Format mileage in Austrian style (e.g. '7.000 km')."""
    rounded = int(round(km))
    formatted = f"{rounded:,}".replace(",", ".")
    return f"{formatted} km"


def format_date_at(value: date | datetime | str) -> str:
    """Format a date or ISO string as DD.MM.YYYY."""
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.strftime("%d.%m.%Y")
    return value.strftime("%d.%m.%Y")


def format_percent(ratio: float, decimals: int = 1) -> str:
    """Format a ratio (0..1) or percentage value as Austrian percent string."""
    pct = ratio * 100.0
    formatted = f"{pct:.{decimals}f}".replace(".", ",")
    return f"{formatted} %"
