from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np

SNAPSHOT_DIR = Path(__file__).resolve().parent.parent / "data" / "market_snapshots"
WEEKLY_REFRESH_DAYS = 7


@dataclass(frozen=True)
class MarketListing:
    """Single observed vehicle listing (explicitly an asking price, not a transaction price)."""

    listing_id: str
    source: str
    country: str
    model: str
    generation: str
    engine: str
    age_years: float
    mileage_km: float
    asking_price_eur: float
    retrieved_at: str
    price_type: str = "asking_price"


@dataclass
class MarketSnapshot:
    """Latest market-data snapshot for a vehicle."""

    vehicle_id: str
    retrieved_at: str | None
    sources: list[str] = field(default_factory=list)
    data_basis: str = "generic_fallback"  # exact_model | comparable_models | calibration_anchor | generic_fallback
    confidence: str = "low"  # high | medium | low
    listing_count: int = 0
    listings: list[MarketListing] = field(default_factory=list)
    provider_notes: list[str] = field(default_factory=list)
    is_outdated: bool = False

    def is_stale(self, now: datetime | None = None, max_age_days: int = WEEKLY_REFRESH_DAYS) -> bool:
        if not self.retrieved_at:
            return True
        now_dt = now or datetime.now(timezone.utc)
        ts = datetime.fromisoformat(self.retrieved_at.replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        return (now_dt - ts) > timedelta(days=max_age_days)


def _get_secret(key: str) -> str | None:
    """Read credential from environment or Streamlit secrets without failing outside Streamlit."""
    if val := os.environ.get(key):
        return val
    try:
        import streamlit as st

        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return None


class MarketDataProvider(ABC):
    """Modular interface for used-car market data providers."""

    name: str
    country: str
    priority: int

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if required API credentials or local files are available."""

    @abstractmethod
    def status_note(self) -> str:
        """Human-readable German explanation of provider availability."""

    @abstractmethod
    def fetch_listings(self, vehicle: dict[str, Any]) -> list[MarketListing]:
        """Fetch raw market listings for the given vehicle specification."""


class AutoScout24AustriaProvider(MarketDataProvider):
    """AutoScout24 Austria (AT) adapter — requires official partner API credentials."""

    name = "AutoScout24 AT"
    country = "AT"
    priority = 1

    def is_configured(self) -> bool:
        return bool(_get_secret("AUTOSCOUT24_API_KEY"))

    def status_note(self) -> str:
        if self.is_configured():
            return "AutoScout24 AT API konfiguriert."
        return "AutoScout24 AT: Keine API-Zugangsdaten (AUTOSCOUT24_API_KEY) hinterlegt; kein unautorisiertes Scraping."

    def fetch_listings(self, vehicle: dict[str, Any]) -> list[MarketListing]:
        if not self.is_configured():
            return []
        # Partner API endpoint integration point when credentials are provisioned.
        return []


class WillhabenProvider(MarketDataProvider):
    """willhaben.at adapter — no public unauthenticated vehicle-listing API."""

    name = "willhaben.at"
    country = "AT"
    priority = 2

    def is_configured(self) -> bool:
        return False

    def status_note(self) -> str:
        return "willhaben.at: Keine öffentliche Fahrzeug-API verfügbar; Scraping gemäß Nutzungsbedingungen deaktiviert."

    def fetch_listings(self, vehicle: dict[str, Any]) -> list[MarketListing]:
        return []


class MobileDeProvider(MarketDataProvider):
    """mobile.de (DE) supplementary adapter — requires Mobile.de Search API credentials."""

    name = "mobile.de"
    country = "DE"
    priority = 3

    def is_configured(self) -> bool:
        return bool(_get_secret("MOBILE_DE_USERNAME") and _get_secret("MOBILE_DE_PASSWORD"))

    def status_note(self) -> str:
        if self.is_configured():
            return "mobile.de API konfiguriert."
        return "mobile.de: Keine API-Zugangsdaten (MOBILE_DE_USERNAME / MOBILE_DE_PASSWORD) hinterlegt."

    def fetch_listings(self, vehicle: dict[str, Any]) -> list[MarketListing]:
        if not self.is_configured():
            return []
        return []


class LocalSnapshotProvider(MarketDataProvider):
    """Loads committed market-data snapshots from data/market_snapshots/<vehicle_id>.json."""

    name = "Lokaler Snapshot"
    country = "AT"
    priority = 4

    def __init__(self, snapshot_dir: Path = SNAPSHOT_DIR) -> None:
        self.snapshot_dir = snapshot_dir

    def is_configured(self) -> bool:
        return self.snapshot_dir.exists()

    def status_note(self) -> str:
        return "Lokaler Snapshot-Speicher (GitHub-basiert) aktiv."

    def fetch_listings(self, vehicle: dict[str, Any]) -> list[MarketListing]:
        path = self.snapshot_dir / f"{vehicle['id']}.json"
        if not path.exists():
            return []
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            return [MarketListing(**item) for item in raw.get("listings", [])]
        except Exception:
            return []


def clean_and_deduplicate_listings(
    listings: Iterable[MarketListing],
    list_price_eur: float,
) -> list[MarketListing]:
    """Filter invalid values, deduplicate similar listings, and remove IQR price outliers."""
    seen: set[tuple[str, float, float, float]] = set()
    valid: list[MarketListing] = []

    for item in listings:
        if item.asking_price_eur <= 500.0 or item.age_years < 0.0 or item.mileage_km < 0.0:
            continue
        if list_price_eur > 0 and item.asking_price_eur > list_price_eur * 1.15:
            continue
        dedup_key = (
            item.source,
            round(item.age_years, 2),
            round(item.mileage_km, -2),
            round(item.asking_price_eur, -1),
        )
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        valid.append(item)

    if len(valid) < 4:
        return valid

    prices = np.array([x.asking_price_eur for x in valid], dtype=float)
    q1, q3 = np.percentile(prices, [25, 75])
    iqr = q3 - q1
    if iqr <= 0:
        return valid
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    return [x for x in valid if lower <= x.asking_price_eur <= upper]


def default_providers() -> list[MarketDataProvider]:
    """Return market-data providers ordered by regional & data priority."""
    return [
        AutoScout24AustriaProvider(),
        WillhabenProvider(),
        MobileDeProvider(),
        LocalSnapshotProvider(),
    ]


def load_snapshot_file(vehicle_id: str, snapshot_dir: Path = SNAPSHOT_DIR) -> MarketSnapshot | None:
    """Load persisted snapshot JSON if present."""
    path = snapshot_dir / f"{vehicle_id}.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        listings = [MarketListing(**item) for item in data.get("listings", [])]
        snap = MarketSnapshot(
            vehicle_id=data.get("vehicle_id", vehicle_id),
            retrieved_at=data.get("retrieved_at"),
            sources=data.get("sources", []),
            data_basis=data.get("data_basis", "generic_fallback"),
            confidence=data.get("confidence", "low"),
            listing_count=len(listings),
            listings=listings,
            provider_notes=data.get("provider_notes", []),
        )
        snap.is_outdated = snap.is_stale()
        return snap
    except Exception:
        return None


def refresh_market_snapshot(
    vehicle: dict[str, Any],
    providers: list[MarketDataProvider] | None = None,
    existing_snapshot: MarketSnapshot | None = None,
    now: datetime | None = None,
) -> MarketSnapshot:
    """Attempt to collect market observations; gracefully fall back without failing."""
    now_dt = now or datetime.now(timezone.utc)
    active_providers = providers if providers is not None else default_providers()
    collected: list[MarketListing] = []
    used_sources: list[str] = []
    notes: list[str] = []

    for provider in active_providers:
        notes.append(provider.status_note())
        if not provider.is_configured():
            continue
        try:
            items = provider.fetch_listings(vehicle)
            if items:
                collected.extend(items)
                if provider.name not in used_sources:
                    used_sources.append(provider.name)
        except Exception as exc:
            notes.append(f"{provider.name}: Abruf fehlgeschlagen ({exc}).")

    cleaned = clean_and_deduplicate_listings(
        collected, float(vehicle.get("original_list_price_eur", 0.0))
    )

    if cleaned:
        confidence = "high" if len(cleaned) >= 8 else "medium"
        return MarketSnapshot(
            vehicle_id=vehicle["id"],
            retrieved_at=now_dt.isoformat(),
            sources=used_sources,
            data_basis="exact_model",
            confidence=confidence,
            listing_count=len(cleaned),
            listings=cleaned,
            provider_notes=notes,
            is_outdated=False,
        )

    if existing_snapshot and existing_snapshot.listing_count > 0:
        existing_snapshot.is_outdated = existing_snapshot.is_stale(now=now_dt)
        existing_snapshot.provider_notes = notes
        return existing_snapshot

    if vehicle.get("calibrated_current_value_eur") is not None:
        return MarketSnapshot(
            vehicle_id=vehicle["id"],
            retrieved_at=vehicle.get("calibration_reference_date") or now_dt.date().isoformat(),
            sources=["Manueller Marktwert-Anker"],
            data_basis="calibration_anchor",
            confidence="medium",
            listing_count=0,
            listings=[],
            provider_notes=notes,
            is_outdated=False,
        )

    return MarketSnapshot(
        vehicle_id=vehicle["id"],
        retrieved_at=None,
        sources=["Mathematisches Basismodell"],
        data_basis="generic_fallback",
        confidence="low",
        listing_count=0,
        listings=[],
        provider_notes=notes,
        is_outdated=True,
    )


def snapshot_to_dict(snapshot: MarketSnapshot) -> dict[str, Any]:
    """Serialize MarketSnapshot to JSON-compatible dict."""
    data = asdict(snapshot)
    return data
