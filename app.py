from __future__ import annotations

import copy
from datetime import date, datetime, timezone
from typing import Any

import streamlit as st

from src.charts import build_comparison_chart, build_vehicle_trajectory_chart
from src.formatting import format_date_at, format_eur, format_km, format_percent
from src.market_data import refresh_market_snapshot
from src.valuation import evaluate_vehicle, load_vehicles_config

st.set_page_config(
    page_title="Wertverlust-Tracker Österreich",
    page_icon="🚘",
    layout="wide",
    initial_sidebar_state="collapsed",
)

CUSTOM_CSS = """
<style>
    .stApp {
        background: radial-gradient(circle at top right, #161B24 0%, #0B0D10 55%);
        color: #F2F4F7;
    }
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 3rem;
        max-width: 1380px;
    }
    .hero-header {
        display: flex;
        flex-wrap: wrap;
        justify-content: space-between;
        align-items: flex-end;
        gap: 1rem;
        border-bottom: 1px solid rgba(255, 255, 255, 0.08);
        padding-bottom: 1rem;
        margin-bottom: 1.5rem;
    }
    .hero-kicker {
        font-size: 0.75rem;
        letter-spacing: 0.14em;
        text-transform: uppercase;
        color: #C9A86A;
        font-weight: 600;
        margin-bottom: 0.25rem;
    }
    .hero-title {
        font-size: clamp(1.5rem, 2.5vw, 2.2rem);
        font-weight: 700;
        color: #F2F4F7;
        margin: 0;
        line-height: 1.15;
    }
    .hero-sub {
        color: #98A2B3;
        font-size: 0.92rem;
        margin-top: 0.25rem;
    }
    .vehicle-card {
        background: linear-gradient(180deg, #161B23 0%, #11151C 100%);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 14px;
        padding: 0.75rem;
        transition: border-color 0.2s ease, transform 0.2s ease;
        margin-bottom: 0.45rem;
    }
    .vehicle-card.selected {
        border: 1.5px solid #C9A86A;
        box-shadow: 0 0 24px rgba(201, 168, 106, 0.16);
        background: linear-gradient(180deg, #1B212B 0%, #13171F 100%);
    }
    .card-img-wrap {
        width: 100%;
        height: 120px;
        border-radius: 10px;
        overflow: hidden;
        background: #0D1015;
        margin-bottom: 0.65rem;
    }
    .card-img-wrap img {
        width: 100%;
        height: 100%;
        object-fit: cover;
        display: block;
    }
    .card-title {
        font-size: 0.95rem;
        font-weight: 600;
        color: #F2F4F7;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .card-meta {
        font-size: 0.78rem;
        color: #98A2B3;
        margin-bottom: 0.55rem;
    }
    .card-metric-row {
        display: flex;
        justify-content: space-between;
        font-size: 0.8rem;
        margin-top: 0.2rem;
    }
    .card-metric-label { color: #98A2B3; }
    .card-metric-val {
        color: #F2F4F7;
        font-weight: 600;
        font-variant-numeric: tabular-nums;
    }
    .card-metric-loss {
        color: #E58B6D;
        font-weight: 600;
        font-variant-numeric: tabular-nums;
    }
    .detail-panel {
        background: linear-gradient(145deg, #161B23 0%, #10141B 100%);
        border: 1px solid rgba(201, 168, 106, 0.28);
        border-radius: 16px;
        padding: 1.4rem;
        margin-top: 0.75rem;
        margin-bottom: 1.25rem;
    }
    .counter-label {
        font-size: 0.78rem;
        letter-spacing: 0.12em;
        text-transform: uppercase;
        color: #98A2B3;
        margin-bottom: 0.25rem;
    }
    .counter-value {
        font-size: clamp(2rem, 4.2vw, 3.3rem);
        font-weight: 700;
        color: #C9A86A;
        font-variant-numeric: tabular-nums;
        line-height: 1.1;
        letter-spacing: -0.02em;
    }
    .counter-rate {
        font-size: 0.92rem;
        color: #E58B6D;
        font-variant-numeric: tabular-nums;
        margin-top: 0.35rem;
    }
    .kpi-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(165px, 1fr));
        gap: 0.75rem;
        margin-top: 1.1rem;
    }
    .kpi-box {
        background: rgba(255, 255, 255, 0.03);
        border: 1px solid rgba(255, 255, 255, 0.07);
        border-radius: 10px;
        padding: 0.7rem 0.85rem;
    }
    .kpi-label {
        font-size: 0.75rem;
        color: #98A2B3;
        margin-bottom: 0.2rem;
    }
    .kpi-val {
        font-size: 1.05rem;
        font-weight: 600;
        color: #F2F4F7;
        font-variant-numeric: tabular-nums;
    }
    .badge {
        display: inline-block;
        padding: 0.18rem 0.55rem;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 600;
        margin-right: 0.35rem;
    }
    .badge-high { background: rgba(92, 214, 179, 0.15); color: #5CD6B3; border: 1px solid rgba(92, 214, 179, 0.35); }
    .badge-medium { background: rgba(201, 168, 106, 0.15); color: #C9A86A; border: 1px solid rgba(201, 168, 106, 0.35); }
    .badge-low { background: rgba(229, 139, 109, 0.15); color: #E58B6D; border: 1px solid rgba(229, 139, 109, 0.35); }
    .badge-warn { background: rgba(244, 201, 93, 0.12); color: #F4C95D; border: 1px solid rgba(244, 201, 93, 0.3); }
    .detail-hero-img {
        width: 100%;
        max-height: 230px;
        object-fit: cover;
        border-radius: 12px;
        border: 1px solid rgba(255,255,255,0.08);
    }
</style>
"""

FALLBACK_SVG_DATA_URI = (
    "data:image/svg+xml;utf8,"
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 640 360'>"
    "<rect width='640' height='360' fill='%2312161E'/>"
    "<text x='50%' y='50%' fill='%2398A2B3' font-family='sans-serif' font-size='20' "
    "text-anchor='middle' dominant-baseline='middle'>Fahrzeugbild nicht verfügbar</text>"
    "</svg>"
)


def _init_state() -> None:
    if (
        "base_config" not in st.session_state
        or st.session_state["base_config"].get("schema_version") != "1.1"
    ):
        st.session_state["base_config"] = load_vehicles_config()
        st.session_state.pop("session_vehicles", None)
    if "session_vehicles" not in st.session_state:
        base_start = st.session_state["base_config"].get("tracking_start_date", "2026-12-01")
        vehicles_copy = copy.deepcopy(st.session_state["base_config"]["vehicles"])
        for item in vehicles_copy:
            item.setdefault("tracking_start_date", base_start)
        st.session_state["session_vehicles"] = vehicles_copy
    if "rate_unit" not in st.session_state:
        st.session_state["rate_unit"] = "Tag"
    if "selected_vehicle_id" not in st.session_state:
        st.session_state["selected_vehicle_id"] = st.session_state["session_vehicles"][0]["id"]
    if "market_snapshots" not in st.session_state:
        st.session_state["market_snapshots"] = {}


def _get_snapshot_for(vehicle: dict[str, Any], force_refresh: bool = False):
    vid = vehicle["id"]
    snaps = st.session_state["market_snapshots"]
    if force_refresh or vid not in snaps:
        snaps[vid] = refresh_market_snapshot(vehicle, existing_snapshot=snaps.get(vid))
    return snaps[vid]


RATE_UNITS: dict[str, tuple[float, int]] = {
    "Sekunde": (1.0, 5),
    "Minute": (60.0, 4),
    "Stunde": (3600.0, 2),
    "Tag": (86400.0, 2),
    "Woche": (604800.0, 2),
}


@st.fragment(run_every="1s")
def render_live_counter_panel(vehicle: dict[str, Any], snapshot: Any, rate_unit: str) -> None:
    """Continuously updated valuation & depreciation counter recalculated from current UTC time."""
    now_dt = datetime.now(timezone.utc)
    res = evaluate_vehicle(vehicle, at_datetime=now_dt, snapshot=snapshot)
    prov_badge = (
        "<span class='badge badge-warn'>Erstzulassung vorläufig (01.07.)</span>"
        if vehicle.get("first_registration_is_provisional")
        else ""
    )

    mult, dec = RATE_UNITS.get(rate_unit, (86400.0, 2))
    selected_rate = res.depreciation_per_second_eur * mult
    start_date_str = format_date_at(res.tracking_start_date)

    rate_summary = " &nbsp;·&nbsp; ".join(
        f"<b>{u}:</b> {format_eur(res.depreciation_per_second_eur * m, d)}"
        for u, (m, d) in RATE_UNITS.items()
    )

    col_img, col_counter = st.columns([1.05, 1.95], gap="large")
    with col_img:
        img_url = vehicle.get("image_url") or FALLBACK_SVG_DATA_URI
        st.markdown(
            f"""
            <img class="detail-hero-img" src="{img_url}"
                 onerror="this.onerror=null;this.src='{FALLBACK_SVG_DATA_URI}';"
                 alt="{vehicle['model']}" />
            <div style="margin-top:0.55rem;font-size:0.8rem;color:#98A2B3;">
                <b>{vehicle['model']}</b> · {vehicle['generation']}<br/>
                {vehicle['engine']}
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_counter:
        st.markdown(
            f"""
            <div class="counter-label">Kumulierter Wertverlust seit {start_date_str} {prov_badge}</div>
            <div class="counter-value">{format_eur(res.accumulated_depreciation_eur, decimals=4)}</div>
            <div class="counter-rate">
                Aktuelle Verlustrate: <b>{format_eur(selected_rate, decimals=dec)} / {rate_unit}</b>
            </div>
            <div style="font-size:0.78rem;color:#98A2B3;margin-top:0.3rem;font-variant-numeric:tabular-nums;">
                {rate_summary}
            </div>
            <div class="kpi-grid">
                <div class="kpi-box">
                    <div class="kpi-label">Startwert ({start_date_str})</div>
                    <div class="kpi-val">{format_eur(res.baseline_value_eur, 2)}</div>
                </div>
                <div class="kpi-box">
                    <div class="kpi-label">Geschätzter Marktwert</div>
                    <div class="kpi-val">{format_eur(res.estimated_value_eur, 2)}</div>
                </div>
                <div class="kpi-box">
                    <div class="kpi-label">Listenpreis (Neu)</div>
                    <div class="kpi-val">{format_eur(res.original_list_price_eur, 2)}</div>
                </div>
                <div class="kpi-box">
                    <div class="kpi-label">Wertverlust (seit {start_date_str})</div>
                    <div class="kpi-val">{format_percent(res.depreciation_percent, 2)}</div>
                </div>
                <div class="kpi-box">
                    <div class="kpi-label">Erstzulassung</div>
                    <div class="kpi-val">{format_date_at(vehicle['first_registration'])}</div>
                </div>
                <div class="kpi-box">
                    <div class="kpi-label">Aktueller Kilometerstand</div>
                    <div class="kpi-val">{format_km(res.projected_mileage_km)}</div>
                </div>
                <div class="kpi-box">
                    <div class="kpi-label">Erwartete Fahrleistung</div>
                    <div class="kpi-val">{format_km(vehicle['expected_annual_mileage_km'])} / Jahr</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_overview_cards(vehicles: list[dict[str, Any]], selected_id: str) -> None:
    """Level A: Compact selectable overview cards for all seven vehicles."""
    st.markdown("### Fahrzeugübersicht")
    now_dt = datetime.now(timezone.utc)
    cols = st.columns(4, gap="medium")
    for idx, v in enumerate(vehicles):
        col = cols[idx % 4]
        snap = _get_snapshot_for(v)
        val = evaluate_vehicle(v, at_datetime=now_dt, snapshot=snap)
        is_selected = v["id"] == selected_id
        card_cls = "vehicle-card selected" if is_selected else "vehicle-card"
        img_url = v.get("image_url") or FALLBACK_SVG_DATA_URI
        reg_year = v["first_registration"][:4]

        with col:
            st.markdown(
                f"""
                <div class="{card_cls}">
                    <div class="card-img-wrap">
                        <img src="{img_url}"
                             onerror="this.onerror=null;this.src='{FALLBACK_SVG_DATA_URI}';"
                             alt="{v['model']}" />
                    </div>
                    <div class="card-title">{v['model']}</div>
                    <div class="card-meta">EZ {reg_year} · {v['engine']}</div>
                    <div class="card-metric-row">
                        <span class="card-metric-label">Schätzwert</span>
                        <span class="card-metric-val">{format_eur(val.estimated_value_eur, 2)}</span>
                    </div>
                    <div class="card-metric-row">
                        <span class="card-metric-label">Wertverlust (ab 01.12.)</span>
                        <span class="card-metric-loss">-{format_eur(val.accumulated_depreciation_eur, 2)}</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            btn_label = "✓ Ausgewählt" if is_selected else "Details anzeigen"
            if st.button(
                btn_label,
                key=f"select_{v['id']}",
                use_container_width=True,
                type="primary" if is_selected else "secondary",
            ):
                st.session_state["selected_vehicle_id"] = v["id"]
                st.rerun()


def render_transparency_section(vehicle: dict[str, Any], snapshot: Any, valuation: Any) -> None:
    """Display data sources, freshness, confidence indicator, and manual refresh."""
    conf = valuation.confidence
    badge_cls = f"badge-{conf}" if conf in ("high", "medium", "low") else "badge-low"
    last_upd = (
        format_date_at(snapshot.retrieved_at)
        if snapshot.retrieved_at
        else "Noch kein externer Marktdaten-Abruf"
    )
    outdated_html = (
        "<span class='badge badge-warn'>Marktdaten veraltet / Fallback aktiv</span>"
        if snapshot.is_outdated
        else ""
    )

    col_info, col_btn = st.columns([3.2, 1.0], gap="medium")
    with col_info:
        st.markdown(
            f"""
            <div style="font-size:0.86rem;color:#98A2B3;line-height:1.6;">
                <span class="badge {badge_cls}">Konfidenz: {valuation.confidence_label_de}</span>
                {outdated_html}<br/>
                <b>Datenbasis:</b> {valuation.data_basis_label_de} ·
                <b>Vergleichsinserate:</b> {snapshot.listing_count} ·
                <b>Quellen:</b> {', '.join(snapshot.sources) if snapshot.sources else 'Basismodell'} ·
                <b>Letzte Aktualisierung:</b> {last_upd}<br/>
                <i>Hinweis: Angebotspreise aus Inseraten entsprechen nicht zwingend tatsächlichen Transaktionspreisen.
                Zukünftige Werte sind mathematische Modellprojektionen.</i>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col_btn:
        if st.button("🔄 Marktdaten aktualisieren", use_container_width=True):
            _get_snapshot_for(vehicle, force_refresh=True)
            st.rerun()

    if vehicle.get("list_price_note"):
        st.caption(f"Listenpreis-Hinweis: {vehicle['list_price_note']}")

    with st.expander("Schnittstellenstatus der Marktdaten-Quellen (AT / DE)"):
        for note in snapshot.provider_notes:
            st.markdown(f"- {note}")


def render_settings_section(vehicles: list[dict[str, Any]], selected_idx: int) -> None:
    """Session-scoped parameter editor with explicit notice about GitHub/vehicles.json."""
    v = vehicles[selected_idx]
    with st.expander(f"⚙️ Fahrzeugeinstellungen für {v['model']} (nur aktuelle Sitzung)"):
        st.info(
            "Änderungen hier gelten ausschließlich für Ihre aktuelle Browser-Sitzung und überschreiben "
            "nicht die geteilte Konfiguration für andere Besucher. Dauerhafte Änderungen werden über "
            "`vehicles.json` im GitHub-Repository gepflegt."
        )

        with st.form(key=f"settings_form_{v['id']}"):
            c1, c2, c3 = st.columns(3)
            model_val = c1.text_input("Modell", value=v["model"])
            gen_val = c2.text_input("Generation", value=v["generation"])
            engine_val = c3.text_input("Motorisierung", value=v["engine"])

            c4, c5, c6 = st.columns(3)
            reg_date_val = c4.date_input(
                "Erstzulassungsdatum",
                value=date.fromisoformat(v["first_registration"]),
            )
            is_prov_val = c4.checkbox(
                "Datum ist vorläufig (01.07.-Annahme)",
                value=bool(v.get("first_registration_is_provisional", False)),
            )
            list_price_val = c5.number_input(
                "Original-Listenpreis (€)",
                min_value=1000.0,
                max_value=500000.0,
                value=float(v["original_list_price_eur"]),
                step=500.0,
            )
            current_km_val = c6.number_input(
                "Aktueller Kilometerstand (km)",
                min_value=0,
                max_value=1000000,
                value=int(v["current_mileage_km"]),
                step=500,
            )

            c7, c8, c9 = st.columns(3)
            ref_date_val = c7.date_input(
                "Kilometerstand-Stichtag",
                value=date.fromisoformat(v["mileage_reference_date"]),
            )
            annual_km_val = c8.number_input(
                "Erwartete Jahresfahrleistung (km/Jahr)",
                min_value=0,
                max_value=150000,
                value=int(v["expected_annual_mileage_km"]),
                step=500,
            )
            cal_val_raw = v.get("calibrated_current_value_eur")
            cal_val = c9.number_input(
                "Optionaler Marktwert-Anker (€, 0 = deaktiviert)",
                min_value=0.0,
                max_value=500000.0,
                value=float(cal_val_raw) if cal_val_raw else 0.0,
                step=500.0,
            )

            img_val = st.text_input("Bild-URL (optional)", value=v.get("image_url", ""))

            b1, b2 = st.columns([1, 1])
            submitted = b1.form_submit_button("Für diese Sitzung übernehmen", type="primary")
            reset_clicked = b2.form_submit_button("Auf Standardkonfiguration zurücksetzen")

            if submitted:
                v["model"] = model_val
                v["generation"] = gen_val
                v["engine"] = engine_val
                v["first_registration"] = reg_date_val.isoformat()
                v["first_registration_is_provisional"] = is_prov_val
                v["original_list_price_eur"] = float(list_price_val)
                v["current_mileage_km"] = int(current_km_val)
                v["mileage_reference_date"] = ref_date_val.isoformat()
                v["expected_annual_mileage_km"] = int(annual_km_val)
                v["calibrated_current_value_eur"] = float(cal_val) if cal_val > 0 else None
                if cal_val > 0 and not v.get("calibration_reference_date"):
                    v["calibration_reference_date"] = ref_date_val.isoformat()
                v["image_url"] = img_val
                st.rerun()

            if reset_clicked:
                base_list = st.session_state["base_config"]["vehicles"]
                for base_v in base_list:
                    if base_v["id"] == v["id"]:
                        vehicles[selected_idx] = copy.deepcopy(base_v)
                        break
                st.rerun()


def main() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    _init_state()

    vehicles: list[dict[str, Any]] = st.session_state["session_vehicles"]
    selected_id: str = st.session_state["selected_vehicle_id"]
    selected_idx = next(
        (i for i, v in enumerate(vehicles) if v["id"] == selected_id),
        0,
    )
    selected_vehicle = vehicles[selected_idx]

    st.markdown(
        """
        <div class="hero-header">
            <div>
                <div class="hero-kicker">Automotive Valuation Analytics · Österreich</div>
                <h1 class="hero-title">Echtzeit-Wertverlust-Tracker</h1>
                <div class="hero-sub">
                    Marktkalibrierte Restwert- & Wertverlustanalyse für sieben konfigurierte Fahrzeuge in EUR
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Level A: Vehicle overview
    render_overview_cards(vehicles, selected_vehicle["id"])

    # Level B: Selected vehicle detail + live 1-second counter
    st.markdown("---")
    hdr_col, unit_col = st.columns([2.0, 1.5], vertical_alignment="center")
    with hdr_col:
        st.markdown(f"### Detailanalyse: {selected_vehicle['model']}")
    with unit_col:
        rate_unit = st.radio(
            "Anzeige der Verlustrate pro",
            options=list(RATE_UNITS.keys()),
            index=list(RATE_UNITS.keys()).index(st.session_state["rate_unit"]),
            horizontal=True,
            key="rate_unit_selector",
        )
        st.session_state["rate_unit"] = rate_unit

    snapshot = _get_snapshot_for(selected_vehicle)
    st.markdown('<div class="detail-panel">', unsafe_allow_html=True)
    render_live_counter_panel(selected_vehicle, snapshot, rate_unit)
    st.markdown("</div>", unsafe_allow_html=True)

    initial_val = evaluate_vehicle(selected_vehicle, snapshot=snapshot)
    render_transparency_section(selected_vehicle, snapshot, initial_val)

    # Level C: Charts & multi-vehicle comparison
    st.markdown("---")
    st.markdown("### Verlauf, Prognose & Fahrzeugvergleich")
    tab_traj, tab_comp = st.tabs(
        ["📈 Historie & 5-Jahres-Prognose", "📊 Vergleich aller sieben Fahrzeuge"]
    )
    with tab_traj:
        fig_traj = build_vehicle_trajectory_chart(selected_vehicle, initial_val)
        st.plotly_chart(fig_traj, use_container_width=True, config={"displayModeBar": False})
    with tab_comp:
        fig_comp = build_comparison_chart(vehicles, selected_vehicle["id"])
        st.plotly_chart(fig_comp, use_container_width=True, config={"displayModeBar": False})

    # Settings
    st.markdown("---")
    render_settings_section(vehicles, selected_idx)


if __name__ == "__main__":
    main()
