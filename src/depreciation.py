from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

import numpy as np
from scipy.optimize import brentq, least_squares

from src.mileage import SECONDS_PER_YEAR


@dataclass(frozen=True)
class DepreciationParameters:
    """Parameters for the bi-exponential + mileage depreciation curve."""

    k1: float  # Fast early depreciation rate (1/year)
    k2: float  # Slower long-term depreciation rate (1/year)
    w: float  # Weight of fast component (0..1)
    residual_floor: float  # Asymptotic minimum residual value ratio (e.g. 0.08)
    mileage_floor: float  # Asymptotic mileage retention floor (e.g. 0.50)
    k_mileage: float  # Mileage decay rate per 100,000 km
    calibration_alpha: float = 1.0  # Multiplier on (k1, k2) from market/anchor calibration


# Segment + powertrain priors calibrated to European/Austrian automotive market behavior
POWERTRAIN_PRIORS: dict[str, dict[str, float]] = {
    "bev": {
        "k1": 0.42,
        "k2": 0.11,
        "w": 0.52,
        "residual_floor": 0.08,
        "mileage_floor": 0.52,
        "k_mileage": 0.24,
    },
    "hybrid": {
        "k1": 0.32,
        "k2": 0.095,
        "w": 0.44,
        "residual_floor": 0.10,
        "mileage_floor": 0.50,
        "k_mileage": 0.22,
    },
    "diesel": {
        "k1": 0.30,
        "k2": 0.085,
        "w": 0.42,
        "residual_floor": 0.10,
        "mileage_floor": 0.48,
        "k_mileage": 0.20,
    },
    "petrol": {
        "k1": 0.31,
        "k2": 0.09,
        "w": 0.43,
        "residual_floor": 0.10,
        "mileage_floor": 0.50,
        "k_mileage": 0.22,
    },
}

SEGMENT_MULTIPLIERS: dict[str, float] = {
    "premium_midsize_suv": 0.94,  # Slightly stronger value retention
    "premium_compact_suv": 0.97,
    "compact_suv": 1.00,
    "compact_mpv": 1.03,
}


def build_base_parameters(powertrain: str, segment: str) -> DepreciationParameters:
    """Create segment- and powertrain-specific prior parameters."""
    base = POWERTRAIN_PRIORS.get(powertrain, POWERTRAIN_PRIORS["petrol"])
    seg_mult = SEGMENT_MULTIPLIERS.get(segment, 1.0)
    return DepreciationParameters(
        k1=base["k1"] * seg_mult,
        k2=base["k2"] * seg_mult,
        w=base["w"],
        residual_floor=base["residual_floor"],
        mileage_floor=base["mileage_floor"],
        k_mileage=base["k_mileage"],
        calibration_alpha=1.0,
    )


class DepreciationModel:
    """Monotonic, smooth, non-negative depreciation model V(t, mileage)."""

    def __init__(self, list_price_eur: float, params: DepreciationParameters) -> None:
        self.list_price_eur = max(0.0, float(list_price_eur))
        self.params = params

    def age_retention(self, age_years: float) -> float:
        """Return age-based retention ratio in [residual_floor, 1.0]."""
        t = max(0.0, float(age_years))
        if t == 0.0:
            return 1.0
        p = self.params
        a = max(0.05, p.calibration_alpha)
        core = p.w * np.exp(-a * p.k1 * t) + (1.0 - p.w) * np.exp(-a * p.k2 * t)
        return float(p.residual_floor + (1.0 - p.residual_floor) * core)

    def age_retention_derivative(self, age_years: float) -> float:
        """Return d(age_retention)/dt in 1/year (<= 0)."""
        t = max(0.0, float(age_years))
        p = self.params
        a = max(0.05, p.calibration_alpha)
        dcore_dt = (
            -p.w * a * p.k1 * np.exp(-a * p.k1 * t)
            - (1.0 - p.w) * a * p.k2 * np.exp(-a * p.k2 * t)
        )
        return float((1.0 - p.residual_floor) * dcore_dt)

    def mileage_retention(self, mileage_km: float) -> float:
        """Return mileage-based retention factor in [mileage_floor, 1.0]."""
        m = max(0.0, float(mileage_km))
        if m == 0.0:
            return 1.0
        p = self.params
        return float(p.mileage_floor + (1.0 - p.mileage_floor) * np.exp(-p.k_mileage * (m / 100_000.0)))

    def mileage_retention_derivative(self, mileage_km: float) -> float:
        """Return d(mileage_retention)/dm in 1/km (<= 0)."""
        m = max(0.0, float(mileage_km))
        p = self.params
        return float(
            -(1.0 - p.mileage_floor)
            * (p.k_mileage / 100_000.0)
            * np.exp(-p.k_mileage * (m / 100_000.0))
        )

    def estimate_value(self, age_years: float, mileage_km: float) -> float:
        """Estimate market value V(t, mileage) in EUR (>= 0, <= list_price)."""
        if self.list_price_eur <= 0.0:
            return 0.0
        if age_years <= 0.0:
            return self.list_price_eur
        r_age = self.age_retention(age_years)
        r_km = self.mileage_retention(mileage_km)
        value = self.list_price_eur * r_age * r_km
        return max(0.0, min(self.list_price_eur, float(value)))

    def depreciation_per_second(
        self,
        age_years: float,
        mileage_km: float,
        mileage_rate_km_per_year: float,
    ) -> float:
        """Instantaneous depreciation rate in EUR/second (>= 0) via analytical derivative."""
        if self.list_price_eur <= 0.0 or age_years < 0.0:
            return 0.0
        r_age = self.age_retention(age_years)
        dr_age_dt = self.age_retention_derivative(age_years)
        r_km = self.mileage_retention(mileage_km)
        dr_km_dm = self.mileage_retention_derivative(mileage_km)
        dm_dt = max(0.0, float(mileage_rate_km_per_year))

        dv_dt_per_year = self.list_price_eur * (dr_age_dt * r_km + r_age * dr_km_dm * dm_dt)
        dep_per_sec = max(0.0, -dv_dt_per_year / SECONDS_PER_YEAR)
        return float(dep_per_sec)


def calibrate_to_anchor(
    list_price_eur: float,
    base_params: DepreciationParameters,
    anchor_age_years: float,
    anchor_mileage_km: float,
    anchor_value_eur: float,
) -> DepreciationParameters:
    """Calibrate `calibration_alpha` so V(anchor_age, anchor_mileage) == anchor_value_eur."""
    if list_price_eur <= 0.0 or anchor_age_years <= 0.0 or anchor_value_eur <= 0.0:
        return base_params

    min_possible = list_price_eur * base_params.residual_floor * DepreciationModel(
        list_price_eur, base_params
    ).mileage_retention(anchor_mileage_km)
    max_possible = list_price_eur * DepreciationModel(
        list_price_eur, base_params
    ).mileage_retention(anchor_mileage_km)

    target = float(np.clip(anchor_value_eur, min_possible * 1.001, max_possible * 0.999))

    def objective(alpha: float) -> float:
        candidate = DepreciationParameters(
            k1=base_params.k1,
            k2=base_params.k2,
            w=base_params.w,
            residual_floor=base_params.residual_floor,
            mileage_floor=base_params.mileage_floor,
            k_mileage=base_params.k_mileage,
            calibration_alpha=alpha,
        )
        return DepreciationModel(list_price_eur, candidate).estimate_value(
            anchor_age_years, anchor_mileage_km
        ) - target

    alpha_opt = brentq(objective, 0.05, 8.0, xtol=1e-6)
    return DepreciationParameters(
        k1=base_params.k1,
        k2=base_params.k2,
        w=base_params.w,
        residual_floor=base_params.residual_floor,
        mileage_floor=base_params.mileage_floor,
        k_mileage=base_params.k_mileage,
        calibration_alpha=float(alpha_opt),
    )


def calibrate_from_market_observations(
    list_price_eur: float,
    base_params: DepreciationParameters,
    observations: Sequence[tuple[float, float, float]],
    prior_weight: float = 0.25,
) -> DepreciationParameters:
    """Fit `calibration_alpha` to (age_years, mileage_km, asking_price_eur) observations.

    Includes a regularization term toward alpha=1.0 to avoid overfitting sparse data.
    """
    if list_price_eur <= 0.0 or len(observations) < 2:
        return base_params

    ages = np.array([max(0.0, float(o[0])) for o in observations], dtype=float)
    mileages = np.array([max(0.0, float(o[1])) for o in observations], dtype=float)
    prices = np.array([max(0.0, float(o[2])) for o in observations], dtype=float)

    def residuals(x: np.ndarray) -> np.ndarray:
        alpha = float(x[0])
        cand = DepreciationParameters(
            k1=base_params.k1,
            k2=base_params.k2,
            w=base_params.w,
            residual_floor=base_params.residual_floor,
            mileage_floor=base_params.mileage_floor,
            k_mileage=base_params.k_mileage,
            calibration_alpha=alpha,
        )
        model = DepreciationModel(list_price_eur, cand)
        preds = np.array([model.estimate_value(a, m) for a, m in zip(ages, mileages)], dtype=float)
        rel_err = (preds - prices) / list_price_eur
        reg = np.array([prior_weight * (alpha - 1.0)], dtype=float)
        return np.concatenate([rel_err, reg])

    res = least_squares(residuals, x0=np.array([1.0]), bounds=(0.25, 3.5))
    return DepreciationParameters(
        k1=base_params.k1,
        k2=base_params.k2,
        w=base_params.w,
        residual_floor=base_params.residual_floor,
        mileage_floor=base_params.mileage_floor,
        k_mileage=base_params.k_mileage,
        calibration_alpha=float(res.x[0]),
    )
