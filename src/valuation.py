from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.depreciation import (
    DepreciationModel,
    build_base_parameters,
    calibrate_from_market_observations,
    calibrate_to_anchor,
)
from src.market_data import (
    MarketSnapshot,
    load_snapshot_file,
    refresh_market_snapshot,
)
from src.mileage import (
    SECONDS_PER_YEAR,
    compute_mileage_at,
    mileage_rate_km_per_year,
    parse_date_as_utc,
)

DEFAULT_VEHICLES_PATH = Path(__file__).resolve().parent.parent / "vehicles.json"
DEFAULT_TRACKING_START_DATE = "2026-12-01"

CONFIDENCE_LABELS_DE = {
    "high": "Hoch",
    "medium": "Mittel",
    "low": "Niedrig",
}

DATA_BASIS_LABELS_DE = {
    "exact_model": "Exakte Modell-Marktdaten (Angebotspreise)",
    "comparable_models": "Vergleichsmodelle (Segment & Hersteller)",
    "calibration_anchor": "Marktwert-Kalibrierungsanker + Segmentmodell",
    "generic_fallback": "Mathematisches Basismodell (Antriebs- & Segment-Fallback)",
}


@dataclass(frozen=True)
class ValuationResult:
    """Point-in-time valuation output for a single vehicle."""

    vehicle_id: str
    timestamp: datetime
    tracking_start_date: datetime
    age_years: float
    projected_mileage_km: float
    original_list_price_eur: float
    baseline_value_eur: float
    estimated_value_eur: float
    accumulated_depreciation_eur: float
    total_depreciation_since_registration_eur: float
    depreciation_percent: float
    depreciation_per_second_eur: float
    confidence: str
    confidence_label_de: str
    data_basis: str
    data_basis_label_de: str
    snapshot: MarketSnapshot
    model: DepreciationModel


def load_vehicles_config(path: Path = DEFAULT_VEHICLES_PATH) -> dict[str, Any]:
    """Load central vehicles.json configuration."""
    return json.loads(path.read_text(encoding="utf-8"))


def build_model_for_vehicle(
    vehicle: dict[str, Any],
    snapshot: MarketSnapshot,
) -> DepreciationModel:
    """Construct and calibrate the depreciation model for a vehicle."""
    list_price = float(vehicle["original_list_price_eur"])
    base_params = build_base_parameters(
        powertrain=vehicle.get("powertrain", "petrol"),
        segment=vehicle.get("segment", "compact_suv"),
    )

    calibrated_params = base_params
    if snapshot.listings:
        obs = [
            (item.age_years, item.mileage_km, item.asking_price_eur)
            for item in snapshot.listings
        ]
        calibrated_params = calibrate_from_market_observations(list_price, base_params, obs)

    anchor_val = vehicle.get("calibrated_current_value_eur")
    if anchor_val is not None and float(anchor_val) > 0.0:
        ref_date_str = (
            vehicle.get("calibration_reference_date")
            or vehicle.get("mileage_reference_date")
            or datetime.now(timezone.utc).date().isoformat()
        )
        ref_dt = parse_date_as_utc(ref_date_str)
        reg_dt = parse_date_as_utc(vehicle["first_registration"])
        anchor_age = max(0.01, (ref_dt - reg_dt).total_seconds() / SECONDS_PER_YEAR)
        anchor_mileage = compute_mileage_at(
            first_registration=vehicle["first_registration"],
            current_mileage_km=float(vehicle["current_mileage_km"]),
            mileage_reference_date=vehicle["mileage_reference_date"],
            expected_annual_mileage_km=float(vehicle["expected_annual_mileage_km"]),
            at_datetime=ref_dt,
        )
        calibrated_params = calibrate_to_anchor(
            list_price_eur=list_price,
            base_params=calibrated_params,
            anchor_age_years=anchor_age,
            anchor_mileage_km=anchor_mileage,
            anchor_value_eur=float(anchor_val),
        )

    return DepreciationModel(list_price_eur=list_price, params=calibrated_params)


def resolve_snapshot(
    vehicle: dict[str, Any],
    force_refresh: bool = False,
) -> MarketSnapshot:
    """Load persisted snapshot or refresh via providers with safe fallback."""
    existing = load_snapshot_file(vehicle["id"])
    if existing and not force_refresh and not existing.is_stale():
        return existing
    return refresh_market_snapshot(vehicle, existing_snapshot=existing)


def evaluate_vehicle(
    vehicle: dict[str, Any],
    at_datetime: datetime | None = None,
    snapshot: MarketSnapshot | None = None,
    model: DepreciationModel | None = None,
) -> ValuationResult:
    """Evaluate vehicle value, accumulated depreciation, and instantaneous rate at `at_datetime`."""
    now_dt = at_datetime or datetime.now(timezone.utc)
    if now_dt.tzinfo is None:
        now_dt = now_dt.replace(tzinfo=timezone.utc)

    snap = snapshot or resolve_snapshot(vehicle)
    dep_model = model or build_model_for_vehicle(vehicle, snap)

    reg_dt = parse_date_as_utc(vehicle["first_registration"])
    age_years = max(0.0, (now_dt - reg_dt).total_seconds() / SECONDS_PER_YEAR)

    projected_km = compute_mileage_at(
        first_registration=vehicle["first_registration"],
        current_mileage_km=float(vehicle["current_mileage_km"]),
        mileage_reference_date=vehicle["mileage_reference_date"],
        expected_annual_mileage_km=float(vehicle["expected_annual_mileage_km"]),
        at_datetime=now_dt,
    )
    dm_dt = mileage_rate_km_per_year(
        first_registration=vehicle["first_registration"],
        current_mileage_km=float(vehicle["current_mileage_km"]),
        mileage_reference_date=vehicle["mileage_reference_date"],
        expected_annual_mileage_km=float(vehicle["expected_annual_mileage_km"]),
        at_datetime=now_dt,
    )

    list_price = float(vehicle["original_list_price_eur"])
    est_value = dep_model.estimate_value(age_years, projected_km)

    track_start_str = vehicle.get("tracking_start_date") or DEFAULT_TRACKING_START_DATE
    track_start_dt = parse_date_as_utc(track_start_str)
    # Effective start is never before first registration
    effective_start_dt = max(reg_dt, track_start_dt)
    start_age_years = max(0.0, (effective_start_dt - reg_dt).total_seconds() / SECONDS_PER_YEAR)
    start_km = compute_mileage_at(
        first_registration=vehicle["first_registration"],
        current_mileage_km=float(vehicle["current_mileage_km"]),
        mileage_reference_date=vehicle["mileage_reference_date"],
        expected_annual_mileage_km=float(vehicle["expected_annual_mileage_km"]),
        at_datetime=effective_start_dt,
    )
    baseline_value = dep_model.estimate_value(start_age_years, start_km)

    acc_dep = max(0.0, baseline_value - est_value) if now_dt >= effective_start_dt else 0.0
    total_dep_since_reg = max(0.0, list_price - est_value)
    dep_pct = (acc_dep / baseline_value) if baseline_value > 0.0 else 0.0
    dep_per_sec = (
        dep_model.depreciation_per_second(age_years, projected_km, dm_dt)
        if now_dt >= reg_dt
        else 0.0
    )

    return ValuationResult(
        vehicle_id=vehicle["id"],
        timestamp=now_dt,
        tracking_start_date=effective_start_dt,
        age_years=age_years,
        projected_mileage_km=projected_km,
        original_list_price_eur=list_price,
        baseline_value_eur=baseline_value,
        estimated_value_eur=est_value,
        accumulated_depreciation_eur=acc_dep,
        total_depreciation_since_registration_eur=total_dep_since_reg,
        depreciation_percent=dep_pct,
        depreciation_per_second_eur=dep_per_sec,
        confidence=snap.confidence,
        confidence_label_de=CONFIDENCE_LABELS_DE.get(snap.confidence, "Niedrig"),
        data_basis=snap.data_basis,
        data_basis_label_de=DATA_BASIS_LABELS_DE.get(
            snap.data_basis, DATA_BASIS_LABELS_DE["generic_fallback"]
        ),
        snapshot=snap,
        model=dep_model,
    )
