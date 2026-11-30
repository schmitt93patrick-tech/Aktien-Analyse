# Aktien-Radar

Analysiert jeden Werktag rund 1.600 Aktien aus den USA und Europa (S&P 500, Nasdaq 100,
DAX, MDAX, MSCI Europe IMI), bewertet sie und vergleicht jede Aktie mit ihren
Branchen-Konkurrenten und dem Gesamtmarkt. Das Ergebnis ist eine Web-App, die am PC und
auf dem Smartphone läuft (auf dem Handy über „Zum Startbildschirm hinzufügen“ wie eine App).

## So funktioniert es

```
GitHub Actions (Mo–Fr 23:30 Uhr)
  └─ pipeline/universe.py   Indexlisten laden (Wikipedia, iShares-ETF-Bestände)
  └─ pipeline/fetch.py      Kurse (täglich) + Fundamentaldaten (wöchentlich) von Yahoo Finance
  └─ pipeline/analysis.py   Kennzahlen, Peer-/Marktvergleich, Note 0–100, Urteil, Begründungen
  └─ site/data/*.json       → veröffentlicht auf GitHub Pages
site/ (index.html, app.js)  Web-App: Übersicht, Screener, Detailseite, Merkliste
```

### Bewertung

| Kategorie | Gewicht | Kennzahlen | Vergleich mit |
|---|---|---|---|
| Bewertung | 30 % | KGV erw./12M, EV/EBITDA, KBV, FCF-Rendite, PEG | Branche |
| Qualität | 20 % | EK-Rendite, Margen, Verschuldung, Liquidität | Branche |
| Wachstum | 20 % | Umsatz-, Gewinn-, erw. EPS-Wachstum | Branche |
| Trend & rel. Stärke | 15 % | 12-1-Monats-Momentum und 6 Monate vs. Index, 200-Tage-Linie, 50/200-Struktur | Gesamtmarkt |
| Einstiegs-Timing | 10 % | RSI, Abstand 52-W-Hoch, Abstand 50-Tage-Linie | feste Regeln |
| Analysten | 5 % | Kursziel-Potenzial, Konsens | Gesamtmarkt |

Branchenvergleich: Perzentil-Rang innerhalb der Branche (≥ 6 Werte, sonst Sektor).
Urteil: ≥ 68 Kaufgelegenheit · ≥ 56 Beobachten · ≥ 44 Neutral · darunter Meiden.
Aktien im intakten Abwärtstrend werden nie als Kaufgelegenheit eingestuft.

Alles Einstellbare (Gewichte, Schwellen, Kennzahlen) steht in `pipeline/config.py`.
Eigene Zusatzwerte: `config/extra_tickers.csv` (Yahoo-Kürzel, z. B. `BYDDY,BYD,USA`).

## Einrichtung (einmalig)

1. Kostenloses Konto auf github.com anlegen.
2. Neues **öffentliches** Repository `aktien-analyse` anlegen und diesen Ordner hochladen
   (oder Claude pushen lassen).
3. Im Repository: **Settings → Pages → Build and deployment → Source: „GitHub Actions“**.
4. **Actions → „Tägliche Aktualisierung“ → Run workflow**. Der erste Lauf dauert
   30–60 Minuten (alle Fundamentaldaten), danach etwa 10 Minuten.
5. Die App liegt dann unter `https://<dein-name>.github.io/aktien-analyse/`.

## Lokal testen

```bash
pip install -r requirements.txt
python -m pipeline.run --demo      # synthetische Testdaten, ohne Internet
python -m pipeline.run             # echte Daten
cd site && python -m http.server   # http://localhost:8000
```

## Hinweise

- Datenquelle Yahoo Finance (inoffiziell über yfinance): kostenlos, aber ohne Garantie.
  Einzelne Werte können fehlen oder falsch sein; die App zeigt die Datenabdeckung je Aktie.
- Keine Anlageberatung. Die Note ist ein Filter für die eigene Recherche.
