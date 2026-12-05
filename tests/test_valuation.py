from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from src.formatting import format_date_at, format_eur, format_km
from src.market_data import clean_and_deduplicate_listings, MarketListing, refresh_market_snapshot
from src.valuation import evaluate_vehicle, load_vehicles_config


def test_all_seven_predefined_vehicles_load() -> None:
    cfg = load_vehicles_config()
    vehicles = cfg["vehicles"]
    assert len(vehicles) == 7
    assert cfg["default_annual_mileage_km"] == 7000
    for v in vehicles:
        assert v["expected_annual_mileage_km"] == 7000
        assert v["original_list_price_eur"] > 0


def test_renault_scenic_2015_calibrated_to_12000_eur() -> None:
    cfg = load_vehicles_config()
    scenic_2015 = next(v for v in cfg["vehicles"] if v["id"] == "renault_scenic_2015")
    start_dt = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
    later_dt = datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc)

    res_start = evaluate_vehicle(scenic_2015, at_datetime=start_dt)
    assert res_start.baseline_value_eur == pytest.approx(12000.0, abs=2.0)
    assert res_start.estimated_value_eur == pytest.approx(12000.0, abs=2.0)
    assert res_start.accumulated_depreciation_eur == pytest.approx(0.0, abs=1e-6)

    res_later = evaluate_vehicle(scenic_2015, at_datetime=later_dt)
    assert res_later.estimated_value_eur < res_start.estimated_value_eur
    assert 0.0 < res_later.accumulated_depreciation_eur < 100.0
    assert res_later.accumulated_depreciation_eur == pytest.approx(
        res_later.baseline_value_eur - res_later.estimated_value_eur, abs=1e-6
    )


def test_austrian_formatting() -> None:
    assert format_eur(42583.27) == "42.583,27 €"
    assert format_eur(1234.5678, decimals=4) == "1.234,5678 €"
    assert format_km(7000) == "7.000 km"
    assert format_date_at("2026-12-05") == "05.12.2026"


def test_timestamp_consistency_across_restarts() -> None:
    cfg = load_vehicles_config()
    bmw = next(v for v in cfg["vehicles"] if v["id"] == "bmw_ix3_2026")
    t1 = datetime(2026, 12, 5, 10, 0, 0, tzinfo=timezone.utc)
    t2 = t1 + timedelta(seconds=60)

    res_a = evaluate_vehicle(bmw, at_datetime=t1)
    res_b = evaluate_vehicle(bmw, at_datetime=t1)
    res_later = evaluate_vehicle(bmw, at_datetime=t2)

    assert res_a.accumulated_depreciation_eur == pytest.approx(res_b.accumulated_depreciation_eur)
    assert res_later.accumulated_depreciation_eur > res_a.accumulated_depreciation_eur
    assert res_later.estimated_value_eur < res_a.estimated_value_eur


def test_missing_market_data_falls_back_gracefully() -> None:
    cfg = load_vehicles_config()
    tiguan = next(v for v in cfg["vehicles"] if v["id"] == "vw_id_tiguan_2026")
    snap = refresh_market_snapshot(tiguan, providers=[])
    assert snap.data_basis == "generic_fallback"
    assert snap.confidence == "low"
    res = evaluate_vehicle(tiguan, snapshot=snap)
    assert res.estimated_value_eur > 0.0


def test_listing_cleaning_removes_duplicates_and_outliers() -> None:
    listings = [
        MarketListing("1", "AT", "AT", "M", "G", "E", 2.0, 20000, 30000, "2026-12-05"),
        MarketListing("2", "AT", "AT", "M", "G", "E", 2.0, 20000, 30000, "2026-12-05"),  # dup
        MarketListing("3", "AT", "AT", "M", "G", "E", 2.1, 21000, 31000, "2026-12-05"),
        MarketListing("4", "AT", "AT", "M", "G", "E", 2.2, 22000, 29500, "2026-12-05"),
        MarketListing("5", "AT", "AT", "M", "G", "E", 2.0, 23000, 30500, "2026-12-05"),
        MarketListing("6", "AT", "AT", "M", "G", "E", 2.0, 20000, 1000, "2026-12-05"),  # outlier
    ]
    cleaned = clean_and_deduplicate_listings(listings, list_price_eur=45000.0)
    assert len(cleaned) == 4
