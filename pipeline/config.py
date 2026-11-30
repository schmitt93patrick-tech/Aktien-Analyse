"""Zentrale Einstellungen: Gewichte, Kennzahlen, Schwellen, Quellen.

Alles, was man an der Bewertungslogik drehen möchte, steht hier.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DATA_OUT = SITE / "data"          # wird veröffentlicht (Web-App)
CACHE = ROOT / "cache"            # bleibt zwischen Läufen erhalten (GitHub-Cache)

# --- Gewichtung der Kategorien (Summe = 1) ---------------------------------
# Mittel- bis langfristiger Ansatz: Fundamentaldaten dominieren,
# Trend/Timing entscheiden über den Einstiegszeitpunkt.
WEIGHTS = {
    "bewertung": 0.30,
    "qualitaet": 0.20,
    "wachstum": 0.20,
    "trend": 0.15,
    "timing": 0.10,
    "analysten": 0.05,
}

CATEGORY_LABELS = {
    "bewertung": "Bewertung",
    "qualitaet": "Qualität",
    "wachstum": "Wachstum",
    "trend": "Trend & rel. Stärke",
    "timing": "Einstiegs-Timing",
    "analysten": "Analysten",
}

# --- Kennzahlen -------------------------------------------------------------
# dir: +1 = höher ist besser, -1 = niedriger ist besser
# scope: "peer" = Rang innerhalb der Branche, "market" = Rang im Gesamtmarkt
#        "abs" = absolute Punktefunktion (siehe scoring.py)
# fmt: Darstellung in der App (x = Faktor, pct = Prozent, num = Zahl)
METRICS = [
    # Bewertung
    dict(key="pe_fwd", label="KGV (erwartet)", cat="bewertung", dir=-1, scope="peer", fmt="x", positive_only=True),
    dict(key="pe_ttm", label="KGV (12 Monate)", cat="bewertung", dir=-1, scope="peer", fmt="x", positive_only=True),
    dict(key="ev_ebitda", label="EV/EBITDA", cat="bewertung", dir=-1, scope="peer", fmt="x", positive_only=True),
    dict(key="pb", label="Kurs-Buchwert", cat="bewertung", dir=-1, scope="peer", fmt="x", positive_only=True),
    dict(key="fcf_yield", label="Free-Cashflow-Rendite", cat="bewertung", dir=+1, scope="peer", fmt="pct"),
    dict(key="peg", label="PEG-Ratio", cat="bewertung", dir=-1, scope="peer", fmt="x", positive_only=True),
    # Qualität
    dict(key="roe", label="Eigenkapitalrendite", cat="qualitaet", dir=+1, scope="peer", fmt="pct"),
    dict(key="op_margin", label="Operative Marge", cat="qualitaet", dir=+1, scope="peer", fmt="pct"),
    dict(key="gross_margin", label="Bruttomarge", cat="qualitaet", dir=+1, scope="peer", fmt="pct"),
    dict(key="net_margin", label="Nettomarge", cat="qualitaet", dir=+1, scope="peer", fmt="pct"),
    dict(key="debt_equity", label="Verschuldung (D/E)", cat="qualitaet", dir=-1, scope="peer", fmt="x"),
    dict(key="current_ratio", label="Liquidität (Current Ratio)", cat="qualitaet", dir=+1, scope="peer", fmt="x"),
    # Wachstum
    dict(key="rev_growth", label="Umsatzwachstum", cat="wachstum", dir=+1, scope="peer", fmt="pct"),
    dict(key="earn_growth", label="Gewinnwachstum", cat="wachstum", dir=+1, scope="peer", fmt="pct"),
    dict(key="eps_growth_fwd", label="Erw. EPS-Wachstum", cat="wachstum", dir=+1, scope="peer", fmt="pct"),
    # Trend & relative Stärke (gegen Gesamtmarkt)
    dict(key="rs_12_1", label="Rel. Stärke 12-1 Mon. vs. Index", cat="trend", dir=+1, scope="market", fmt="pct"),
    dict(key="rs_6m", label="Rel. Stärke 6 Mon. vs. Index", cat="trend", dir=+1, scope="market", fmt="pct"),
    dict(key="dist_sma200", label="Abstand zur 200-Tage-Linie", cat="trend", dir=+1, scope="market", fmt="pct"),
    dict(key="trend_flag", label="Trendstruktur (50/200)", cat="trend", dir=+1, scope="abs", fmt="trend"),
    # Timing (absolute Punktefunktionen)
    dict(key="rsi14", label="RSI (14)", cat="timing", dir=0, scope="abs", fmt="num"),
    dict(key="drawdown", label="Abstand zum 52-W-Hoch", cat="timing", dir=0, scope="abs", fmt="pct"),
    dict(key="dist_sma50", label="Abstand zur 50-Tage-Linie", cat="timing", dir=0, scope="abs", fmt="pct"),
    # Analysten
    dict(key="upside", label="Kursziel-Potenzial", cat="analysten", dir=+1, scope="market", fmt="pct"),
    dict(key="rec_mean", label="Analysten-Konsens (1=Kauf)", cat="analysten", dir=-1, scope="market", fmt="num"),
]

# Mindestanzahl Werte, damit eine Branche als Vergleichsgruppe taugt;
# sonst wird auf den Sektor ausgewichen.
MIN_PEERS = 6

# Urteil aus Gesamtscore (0–100)
VERDICTS = [
    (68, "Kaufgelegenheit"),
    (56, "Beobachten"),
    (44, "Neutral"),
    (0, "Meiden"),
]
MIN_COVERAGE = 0.6   # Anteil der Gewichte, für die Daten vorliegen müssen

# --- Vergleichsindizes -----------------------------------------------------
BENCHMARKS = {
    "^GSPC": "S&P 500",
    "^STOXX": "STOXX Europe 600",
    "^GDAXI": "DAX",
    "^NDX": "Nasdaq 100",
}

def benchmark_for(country: str | None, region: str) -> str:
    if country == "Germany":
        return "^GDAXI"
    return "^GSPC" if region == "USA" else "^STOXX"

# --- Datenabruf --------------------------------------------------------------
PRICE_PERIOD = "2y"
PRICE_CHUNK = 150
FUNDAMENTAL_MAX_AGE_DAYS = 6     # Fundamentaldaten max. so alt, dann neu laden
FUNDAMENTAL_MAX_PER_RUN = 1200   # Obergrenze pro Lauf (Schutz vor Rate-Limits)
FUNDAMENTAL_WORKERS = 4
HISTORY_DAYS = 260               # Kursverlauf in der App (≈ 1 Jahr)
