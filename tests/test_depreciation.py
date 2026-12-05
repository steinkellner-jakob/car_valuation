from __future__ import annotations

import pytest

from src.depreciation import (
    DepreciationModel,
    build_base_parameters,
    calibrate_from_market_observations,
    calibrate_to_anchor,
)


def test_initial_value_equals_list_price() -> None:
    params = build_base_parameters("bev", "compact_suv")
    model = DepreciationModel(50000.0, params)
    assert model.estimate_value(0.0, 0.0) == pytest.approx(50000.0)


def test_value_decreases_monotonically_over_time() -> None:
    for powertrain in ("bev", "hybrid", "diesel", "petrol"):
        params = build_base_parameters(powertrain, "compact_suv")
        model = DepreciationModel(45000.0, params)
        ages = [0.0, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0]
        values = [model.estimate_value(a, a * 7000.0) for a in ages]
        for earlier, later in zip(values, values[1:]):
            assert later < earlier


def test_value_never_becomes_negative() -> None:
    params = build_base_parameters("bev", "compact_mpv")
    model = DepreciationModel(28900.0, params)
    extreme_val = model.estimate_value(age_years=80.0, mileage_km=2_000_000.0)
    assert extreme_val > 0.0


def test_anchor_calibration_matches_target() -> None:
    base = build_base_parameters("diesel", "compact_mpv")
    calibrated = calibrate_to_anchor(
        list_price_eur=28900.0,
        base_params=base,
        anchor_age_years=11.43,
        anchor_mileage_km=68000.0,
        anchor_value_eur=12000.0,
    )
    model = DepreciationModel(28900.0, calibrated)
    assert model.estimate_value(11.43, 68000.0) == pytest.approx(12000.0, abs=1.0)
    assert model.estimate_value(0.0, 0.0) == pytest.approx(28900.0)


def test_market_observation_calibration() -> None:
    base = build_base_parameters("hybrid", "compact_suv")
    observations = [
        (1.0, 10000.0, 35500.0),
        (2.0, 20000.0, 30000.0),
        (3.0, 30000.0, 26000.0),
    ]
    fitted = calibrate_from_market_observations(45000.0, base, observations)
    model = DepreciationModel(45000.0, fitted)
    assert 0.25 <= fitted.calibration_alpha <= 3.5
    assert model.estimate_value(1.0, 10000.0) > model.estimate_value(3.0, 30000.0)


def test_instantaneous_depreciation_rate_is_positive() -> None:
    params = build_base_parameters("bev", "premium_midsize_suv")
    model = DepreciationModel(70000.0, params)
    rate = model.depreciation_per_second(age_years=0.5, mileage_km=3500.0, mileage_rate_km_per_year=7000.0)
    assert rate > 0.0
