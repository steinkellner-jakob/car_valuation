# Echtzeit-Wertverlust-Tracker (Car Depreciation Tracker)

Eine öffentlich zugängliche Streamlit-Webanwendung zur Echtzeit-Visualisierung des kumulierten Wertverlusts von sieben vorkonfigurierten Fahrzeugen in EUR – mit marktkalibriertem, monotonem Abschreibungsmodell, interaktiven Plotly-Diagrammen und österreichischer Formatierung.

## Features

- **Echtzeit-Wertverlustzähler (1-Sekunden-Intervall via `@st.fragment`)**: Berechnet den kumulierten Wertverlust auf 4 Nachkommastellen, den aktuellen Marktwert sowie die momentane Verlustrate pro Sekunde direkt aus dem aktuellen Zeitstempel und der analytischen Ableitung der Bewertungsfunktion.
- **Marktkalibriertes mathematisches Modell**: Bi-exponentielle Altersabschreibung kombiniert mit einer monotonen Kilometerstands-Funktion (`V(t, mileage)`), segment- und antriebsspezifischen Parametern (`bev`, `hybrid`, `diesel`) sowie SciPy-Kalibrierung für Marktdaten und Kalibrierungsanker.
- **Sieben vorkonfigurierte Fahrzeuge** in `vehicles.json`:
  - **Renault Austral** (EZ 2026, 0 km, 45.000 €)
  - **Renault Scénic E-Tech** (EZ 2026, 0 km, 50.000 €)
  - **BMW iX3** (EZ 2026, 0 km, 70.000 €)
  - **VW ID. Tiguan** (EZ 2026, kommendes Elektromodell – eigenständig, nicht ID.4, 0 km, 50.000 €)
  - **BMW X3 20d** (EZ 2025, 30.000 km, 50.000 €)
  - **Mercedes-Benz EQA** (EZ 2026, 0 km, 52.000 €)
  - **Renault Scénic 1.6 dCi, 120 PS** (EZ 2015, 68.000 km, recherchierter österreichischer Listenpreis 2015: 28.900 € inkl. NoVA & MwSt., aktueller Marktwert-Kalibrierungsanker: 12.000 €)
- **Interaktive Plotly-Analysen**:
  - Historische Wertentwicklung + 5-Jahres-Prognose für das ausgewählte Fahrzeug
  - Vergleichsdiagramm aller sieben Fahrzeuge mit interaktiver Legendenauswahl
- **Transparenz & Konfidenz**: Ausweisung der Datenbasis, Vergleichsinserate, Datenquellen, Aktualität und Konfidenzstufe (`Hoch`, `Mittel`, `Niedrig`).
- **Sitzungsbasierte Einstellungen**: Besucher können Fahrzeugparameter temporär für ihre eigene Browser-Sitzung anpassen, ohne die geteilte Konfiguration (`vehicles.json`) für andere zu überschreiben.

## Dokumentierte Annahmen

- **Vorläufiges Erstzulassungsdatum**: Da zunächst nur die Baujahre bekannt sind, wird der **01.07.** des jeweiligen Jahres als vorläufiges Datum verwendet und in der Oberfläche entsprechend gekennzeichnet.
- **Kilometerstand & Fahrleistung**: Standardmäßig **7.000 km/Jahr** ab dem hinterlegten Stichtag (`mileage_reference_date`), pro Fahrzeug editierbar.
- **Renault Scénic 1.6 dCi (2015)**: Der historische österreichische Brutto-Listenpreis (inkl. NoVA & 20 % MwSt.) lag für den Scénic III 1.6 dCi je nach Ausstattung zwischen ca. 27.000 € und 31.500 € (hinterlegter Referenzwert: **28.900 €**). Die **12.000 €** dienen als aktueller Marktwert-Kalibrierungsanker (`calibrated_current_value_eur`).
- **Marktdaten-Adapter**: Schnittstellen für **AutoScout24 AT**, **willhaben.at** und **mobile.de** sind modular in `src/market_data.py` angelegt. Es findet **kein unautorisiertes Scraping** statt. Ohne hinterlegte Partner-API-Zugangsdaten (über Streamlit Secrets) arbeitet die Anwendung vollständig und unterbrechungsfrei mit gespeicherten Snapshots (`data/market_snapshots/`) bzw. dem mathematischen Basismodell.

## Projektstruktur

```text
car_valuation/
├── app.py                     # Streamlit-Hauptanwendung
├── vehicles.json              # Zentrale Fahrzeugkonfiguration
├── requirements.txt           # Python-Abhängigkeiten
├── pyproject.toml             # Pytest-Konfiguration
├── .streamlit/config.toml     # Dunkles Theme & Streamlit-Einstellungen
├── src/
│   ├── depreciation.py        # Bi-exponentielles Modell & SciPy-Kalibrierung
│   ├── valuation.py           # Gesamtbewertung & Zeitstempel-Berechnung
│   ├── market_data.py         # Provider-Schnittstelle, Ausreißerfilter & Snapshots
│   ├── mileage.py             # Kilometerstands-Interpolation & -Projektion
│   ├── charts.py              # Interaktive Plotly-Diagramme
│   └── formatting.py          # Österreichische EUR-, km- und Datumsformatierung
├── data/market_snapshots/     # Optionale versionierte Marktdaten-Snapshots
└── tests/                     # Automatisierte Pytest-Suite
```

## Lokale Installation & Tests

Voraussetzung: **Python 3.11+**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Automatisierte Tests ausführen:

```bash
pytest -v
```

Anwendung lokal starten:

```bash
streamlit run app.py
```

## Deployment über GitHub & Streamlit Community Cloud

1. **GitHub-Repository erstellen**:
   Erstellen Sie auf GitHub ein neues Repository (z. B. `car-depreciation-tracker`).
2. **Projekt hochladen / pushen**:
   ```bash
   git add .
   git commit -m "Initial car depreciation tracker"
   git branch -M main
   git remote add origin https://github.com/<IHR-BENUTZERNAME>/<IHR-REPO>.git
   git push -u origin main
   ```
3. **Repository mit Streamlit Community Cloud verbinden**:
   Öffnen Sie [share.streamlit.io](https://share.streamlit.io), melden Sie sich mit GitHub an und klicken Sie auf **New app**.
4. **Anwendung konfigurieren & veröffentlichen**:
   - **Repository**: `<IHR-BENUTZERNAME>/<IHR-REPO>`
   - **Branch**: `main`
   - **Main file path**: `app.py`
   - Optional unter **Advanced settings → Secrets**: API-Keys hinterlegen (`AUTOSCOUT24_API_KEY`, `MOBILE_DE_USERNAME`, `MOBILE_DE_PASSWORD`), falls vorhanden. Niemals Secrets ins Repository committen!
   - Klicken Sie auf **Deploy!**.
5. **Zukünftige Aktualisierungen**:
   Änderungen an `vehicles.json` oder am Code werden einfach per `git commit` und `git push` auf `main` übertragen; Streamlit Community Cloud aktualisiert die Live-App automatisch.
