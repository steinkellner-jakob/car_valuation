from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.depreciation import DepreciationModel, build_base_parameters
from src.mileage import compute_mileage_at


def test_mileage_at_registration_is_zero() -> None:
    dt = datetime(2026, 7, 1, 0, 0, tzinfo=timezone.utc)
    km = compute_mileage_at("2026-07-01", 0, "2026-12-05", 7000, dt)
    assert km == pytest.approx(0.0)


def test_mileage_at_reference_date_matches_current_mileage() -> None:
    dt = datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc)
    km = compute_mileage_at("2025-07-01", 30000, "2026-12-05", 7000, dt)
    assert km == pytest.approx(30000.0)


def test_mileage_progresses_after_reference_date() -> None:
    dt = datetime(2027, 12, 5, 6, 0, tzinfo=timezone.utc)
    km = compute_mileage_at("2026-07-01", 0, "2026-12-05", 7000, dt)
    assert 6950.0 < km < 7050.0


def test_higher_mileage_reduces_estimated_value() -> None:
    params = build_base_parameters("diesel", "premium_midsize_suv")
    model = DepreciationModel(50000.0, params)
    low_km_val = model.estimate_value(age_years=2.0, mileage_km=10000.0)
    high_km_val = model.estimate_value(age_years=2.0, mileage_km=80000.0)
    assert high_km_val < low_km_val
