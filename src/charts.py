from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import plotly.graph_objects as go

from src.formatting import format_eur
from src.mileage import SECONDS_PER_YEAR, compute_mileage_at, parse_date_as_utc
from src.valuation import ValuationResult, evaluate_vehicle

DARK_BG = "#0B0D10"
SURFACE_BG = "#14181F"
GRID_COLOR = "rgba(255, 255, 255, 0.07)"
TEXT_PRIMARY = "#F2F4F7"
TEXT_MUTED = "#98A2B3"
ACCENT_GOLD = "#C9A86A"
ACCENT_BLUE = "#7FA8D8"

COMPARISON_COLORS = [
    "#C9A86A",
    "#7FA8D8",
    "#5CD6B3",
    "#E58B6D",
    "#B692F6",
    "#F4C95D",
    "#8FA3B8",
]


def _base_layout(title: str, xaxis_title: str, yaxis_title: str) -> dict[str, Any]:
    return {
        "title": {
            "text": title,
            "font": {"size": 16, "color": TEXT_PRIMARY, "family": "Inter, sans-serif"},
            "x": 0.0,
        },
        "paper_bgcolor": "rgba(0,0,0,0)",
        "plot_bgcolor": SURFACE_BG,
        "font": {"color": TEXT_PRIMARY, "family": "Inter, sans-serif"},
        "margin": {"l": 16, "r": 16, "t": 48, "b": 44},
        "xaxis": {
            "title": xaxis_title,
            "gridcolor": GRID_COLOR,
            "zerolinecolor": GRID_COLOR,
            "tickfont": {"color": TEXT_MUTED},
        },
        "yaxis": {
            "title": yaxis_title,
            "gridcolor": GRID_COLOR,
            "zerolinecolor": GRID_COLOR,
            "tickfont": {"color": TEXT_MUTED},
            "tickformat": ",.0f",
            "ticksuffix": " €",
            "rangemode": "tozero",
        },
        "legend": {
            "orientation": "h",
            "yanchor": "bottom",
            "y": -0.28,
            "xanchor": "left",
            "x": 0.0,
            "font": {"size": 12, "color": TEXT_PRIMARY},
        },
        "hovermode": "x unified",
    }


def build_vehicle_trajectory_chart(
    vehicle: dict[str, Any],
    valuation: ValuationResult,
    projection_years: float = 5.0,
) -> go.Figure:
    """Create historical + 5-year projected depreciation chart for one vehicle."""
    now_dt = valuation.timestamp
    reg_dt = parse_date_as_utc(vehicle["first_registration"])
    current_age = max(0.0, (now_dt - reg_dt).total_seconds() / SECONDS_PER_YEAR)

    fig = go.Figure()

    # Historical curve (0 .. current_age)
    if current_age > 0.001:
        hist_ages = np.linspace(0.0, current_age, 80)
        hist_vals = []
        for a in hist_ages:
            dt = reg_dt + timedelta(seconds=float(a) * SECONDS_PER_YEAR)
            km = compute_mileage_at(
                vehicle["first_registration"],
                float(vehicle["current_mileage_km"]),
                vehicle["mileage_reference_date"],
                float(vehicle["expected_annual_mileage_km"]),
                dt,
            )
            hist_vals.append(valuation.model.estimate_value(float(a), km))

        fig.add_trace(
            go.Scatter(
                x=hist_ages,
                y=hist_vals,
                mode="lines",
                name="Historische Wertentwicklung (Schätzung)",
                line={"color": ACCENT_GOLD, "width": 3},
                fill="tozeroy",
                fillcolor="rgba(201, 168, 106, 0.12)",
                hovertemplate="Alter: %{x:.2f} Jahre<br>Schätzwert: %{y:,.0f} €<extra></extra>",
            )
        )

    # Future 5-year projection (current_age .. current_age + 5)
    proj_ages = np.linspace(current_age, current_age + projection_years, 80)
    proj_vals = []
    for a in proj_ages:
        dt = reg_dt + timedelta(seconds=float(a) * SECONDS_PER_YEAR)
        km = compute_mileage_at(
            vehicle["first_registration"],
            float(vehicle["current_mileage_km"]),
            vehicle["mileage_reference_date"],
            float(vehicle["expected_annual_mileage_km"]),
            dt,
        )
        proj_vals.append(valuation.model.estimate_value(float(a), km))

    fig.add_trace(
        go.Scatter(
            x=proj_ages,
            y=proj_vals,
            mode="lines",
            name="5-Jahres-Prognose (Modell)",
            line={"color": ACCENT_BLUE, "width": 2.5, "dash": "dash"},
            hovertemplate="Alter: %{x:.2f} Jahre<br>Prognose: %{y:,.0f} €<extra></extra>",
        )
    )

    # Start point (original list price)
    fig.add_trace(
        go.Scatter(
            x=[0.0],
            y=[valuation.original_list_price_eur],
            mode="markers",
            name="Listenpreis (Neu)",
            marker={"color": "#FFFFFF", "size": 9, "line": {"color": ACCENT_GOLD, "width": 2}},
            hovertemplate=f"Erstzulassung (0 Jahre)<br>Listenpreis: {format_eur(valuation.original_list_price_eur)}<extra></extra>",
        )
    )

    # Current value marker
    fig.add_trace(
        go.Scatter(
            x=[current_age],
            y=[valuation.estimated_value_eur],
            mode="markers",
            name="Aktueller Schätzwert",
            marker={"color": ACCENT_GOLD, "size": 12, "line": {"color": "#0B0D10", "width": 2}},
            hovertemplate=(
                f"Aktuell ({current_age:.2f} Jahre)<br>"
                f"Marktwert: {format_eur(valuation.estimated_value_eur)}<extra></extra>"
            ),
        )
    )

    # Optional market observations
    if valuation.snapshot.listings:
        obs_x = [item.age_years for item in valuation.snapshot.listings]
        obs_y = [item.asking_price_eur for item in valuation.snapshot.listings]
        fig.add_trace(
            go.Scatter(
                x=obs_x,
                y=obs_y,
                mode="markers",
                name="Beobachtete Angebotspreise",
                marker={"color": "#5CD6B3", "size": 7, "symbol": "circle-open", "line": {"width": 1.5}},
                hovertemplate="Inserat<br>Alter: %{x:.2f} J.<br>Angebotspreis: %{y:,.0f} €<extra></extra>",
            )
        )

    layout = _base_layout(
        title=f"Wertverlauf & 5-Jahres-Prognose: {vehicle['model']}",
        xaxis_title="Fahrzeugalter seit Erstzulassung (Jahre)",
        yaxis_title="Geschätzter Marktwert (€)",
    )
    fig.update_layout(**layout)
    return fig


def build_comparison_chart(
    vehicles: list[dict[str, Any]],
    selected_vehicle_id: str,
    at_datetime: datetime | None = None,
    horizon_years: float = 12.0,
) -> go.Figure:
    """Create interactive multi-vehicle depreciation comparison chart over vehicle age."""
    now_dt = at_datetime or datetime.now(timezone.utc)
    fig = go.Figure()

    ages = np.linspace(0.0, horizon_years, 96)

    for idx, vehicle in enumerate(vehicles):
        val = evaluate_vehicle(vehicle, at_datetime=now_dt)
        reg_dt = parse_date_as_utc(vehicle["first_registration"])
        is_selected = vehicle["id"] == selected_vehicle_id
        color = COMPARISON_COLORS[idx % len(COMPARISON_COLORS)]

        y_vals = []
        for a in ages:
            dt = reg_dt + timedelta(seconds=float(a) * SECONDS_PER_YEAR)
            km = compute_mileage_at(
                vehicle["first_registration"],
                float(vehicle["current_mileage_km"]),
                vehicle["mileage_reference_date"],
                float(vehicle["expected_annual_mileage_km"]),
                dt,
            )
            y_vals.append(val.model.estimate_value(float(a), km))

        fig.add_trace(
            go.Scatter(
                x=ages,
                y=y_vals,
                mode="lines",
                name=f"{vehicle['model']} ({vehicle['first_registration'][:4]})",
                line={
                    "color": color,
                    "width": 3.8 if is_selected else 1.8,
                },
                opacity=1.0 if is_selected else 0.72,
                hovertemplate=(
                    f"<b>{vehicle['model']}</b><br>"
                    "Alter: %{x:.1f} Jahre<br>"
                    "Wert: %{y:,.0f} €<extra></extra>"
                ),
            )
        )

    layout = _base_layout(
        title="Vergleich aller sieben Fahrzeuge (über Fahrzeugalter)",
        xaxis_title="Fahrzeugalter (Jahre)",
        yaxis_title="Geschätzter Marktwert (€)",
    )
    layout["legend"]["itemclick"] = "toggle"
    layout["legend"]["itemdoubleclick"] = "toggleothers"
    fig.update_layout(**layout)
    return fig
