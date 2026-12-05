from __future__ import annotations

from datetime import date, datetime, timezone

SECONDS_PER_YEAR: float = 365.2425 * 24.0 * 3600.0


def parse_date_as_utc(value: str | date | datetime) -> datetime:
    """Parse an ISO date/datetime string or date object into a UTC-aware datetime."""
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)
    cleaned = value.strip()
    if len(cleaned) == 10:
        d = date.fromisoformat(cleaned)
        return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
    dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def compute_mileage_at(
    first_registration: str | date | datetime,
    current_mileage_km: float,
    mileage_reference_date: str | date | datetime,
    expected_annual_mileage_km: float,
    at_datetime: datetime,
) -> float:
    """Estimate vehicle mileage at a given timestamp.

    - Before or at first registration: 0 km.
    - Between first registration and mileage reference date: linear interpolation
      from 0 km to `current_mileage_km` (or extrapolated backwards if ref <= reg).
    - After mileage reference date: `current_mileage_km` plus linear progression
      at `expected_annual_mileage_km`.
    """
    reg_dt = parse_date_as_utc(first_registration)
    ref_dt = parse_date_as_utc(mileage_reference_date)
    target_dt = at_datetime if at_datetime.tzinfo is not None else at_datetime.replace(tzinfo=timezone.utc)

    if target_dt <= reg_dt:
        return 0.0

    annual_km = max(0.0, float(expected_annual_mileage_km))
    base_km = max(0.0, float(current_mileage_km))

    if target_dt >= ref_dt:
        elapsed_years = (target_dt - ref_dt).total_seconds() / SECONDS_PER_YEAR
        return max(0.0, base_km + annual_km * elapsed_years)

    # Historical point between registration and reference date
    span_seconds = (ref_dt - reg_dt).total_seconds()
    if span_seconds <= 0.0:
        return 0.0
    fraction = (target_dt - reg_dt).total_seconds() / span_seconds
    return max(0.0, base_km * fraction)


def mileage_rate_km_per_year(
    first_registration: str | date | datetime,
    current_mileage_km: float,
    mileage_reference_date: str | date | datetime,
    expected_annual_mileage_km: float,
    at_datetime: datetime,
) -> float:
    """Return instantaneous dm/dt in km/year at `at_datetime`."""
    reg_dt = parse_date_as_utc(first_registration)
    ref_dt = parse_date_as_utc(mileage_reference_date)
    target_dt = at_datetime if at_datetime.tzinfo is not None else at_datetime.replace(tzinfo=timezone.utc)

    if target_dt < reg_dt:
        return 0.0
    if target_dt >= ref_dt:
        return max(0.0, float(expected_annual_mileage_km))

    span_years = (ref_dt - reg_dt).total_seconds() / SECONDS_PER_YEAR
    if span_years <= 0.0:
        return max(0.0, float(expected_annual_mileage_km))
    return max(0.0, float(current_mileage_km)) / span_years
