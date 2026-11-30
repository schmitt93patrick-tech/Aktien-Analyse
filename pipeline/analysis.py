"""Technische Kennzahlen, Peer-/Marktvergleich, Scoring und Begründungen."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .config import (CATEGORY_LABELS, METRICS, MIN_COVERAGE, MIN_PEERS, VERDICTS,
                     WEIGHTS)

METRIC_BY_KEY = {m["key"]: m for m in METRICS}
FINANCIAL_SECTORS = {"Financial Services", "Financials", "Real Estate"}


# ------------------------------------------------------------------- Technik
def _ret(s: pd.Series, k: int):
    return float(s.iloc[-1] / s.iloc[-1 - k] - 1) if len(s) > k else None


def _bench_ret(b: pd.Series, start_date, end_date):
    try:
        a, z = b.asof(start_date), b.asof(end_date)
        return float(z / a - 1) if a and z and not math.isnan(a) else None
    except Exception:  # noqa: BLE001
        return None


def _rsi(s: pd.Series, n: int = 14):
    d = s.diff().dropna()
    if len(d) < n + 5:
        return None
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up.iloc[-1] / dn.iloc[-1] if dn.iloc[-1] > 0 else np.inf
    return float(100 - 100 / (1 + rs))


def technicals(s: pd.Series, bench: pd.Series | None) -> dict:
    last = float(s.iloc[-1])
    out = {
        "price": last,
        "chg1d": _ret(s, 1), "ret1m": _ret(s, 21), "ret3m": _ret(s, 63),
        "ret6m": _ret(s, 126), "ret1y": _ret(s, 252),
        "rsi14": _rsi(s),
        "last_date": s.index[-1].strftime("%Y-%m-%d"),
    }
    sma50 = float(s.iloc[-50:].mean()) if len(s) >= 50 else None
    sma200 = float(s.iloc[-200:].mean()) if len(s) >= 200 else None
    out["dist_sma50"] = last / sma50 - 1 if sma50 else None
    out["dist_sma200"] = last / sma200 - 1 if sma200 else None
    if sma50 and sma200:
        if last > sma50 > sma200:
            out["trend_flag"] = 2
        elif last > sma200:
            out["trend_flag"] = 1
        elif sma50 > sma200:
            out["trend_flag"] = 0
        else:
            out["trend_flag"] = -1
    else:
        out["trend_flag"] = None
    win = s.iloc[-252:]
    out["drawdown"] = last / float(win.max()) - 1
    lr = np.log(win).diff().dropna()
    out["vol1y"] = float(lr.std() * math.sqrt(252)) if len(lr) > 20 else None

    # Relative Stärke gegenüber dem Vergleichsindex (gleiche Zeitfenster per Datum)
    out["rs_12_1"] = out["rs_6m"] = None
    for k in ("ret1m", "ret3m", "ret6m", "ret1y"):
        out["b_" + k] = None
    if bench is not None and len(bench) > 30:
        end = s.index[-1]
        for k, lag in (("ret1m", 21), ("ret3m", 63), ("ret6m", 126), ("ret1y", 252)):
            if len(s) > lag:
                out["b_" + k] = _bench_ret(bench, s.index[-1 - lag], end)
        if len(s) > 253:
            mom = float(s.iloc[-22] / s.iloc[-253] - 1)
            bm = _bench_ret(bench, s.index[-253], s.index[-22])
            if bm is not None:
                out["rs_12_1"] = (1 + mom) / (1 + bm) - 1
        if out["ret6m"] is not None and out["b_ret6m"] is not None:
            out["rs_6m"] = (1 + out["ret6m"]) / (1 + out["b_ret6m"]) - 1
    return out


# ------------------------------------------------------- Kurs-Aktualisierung
def reprice(f: dict, price: float) -> dict:
    """Kursabhängige Kennzahlen aus (bis zu 6 Tage alten) Fundamentaldaten auf
    den heutigen Kurs hochrechnen."""
    f = dict(f)
    ref = f.get("price_ref")
    if ref and price and 0.2 < price / ref < 5:
        k = price / ref
        for key in ("pe_ttm", "pe_fwd", "pb", "peg"):
            if f.get(key) is not None:
                f[key] *= k
        if f.get("fcf_yield") is not None:
            f["fcf_yield"] /= k
        if f.get("ev_ebitda") is not None:
            ev, mc = f.get("enterprise_value"), f.get("market_cap")
            share = (mc / ev) if (ev and mc and ev > 0) else 1.0
            f["ev_ebitda"] *= 1 + (k - 1) * min(max(share, 0), 3)
        if f.get("market_cap"):
            f["market_cap"] *= k
    tm = f.get("target_mean")
    f["upside"] = (tm / price - 1) if (tm and price) else None
    if f.get("upside") is not None and abs(f["upside"]) > 3:
        f["upside"] = None
    return f


# ------------------------------------------------------- Punktefunktionen
def _interp(x, pts):
    xs, ys = zip(*pts)
    return float(np.interp(x, xs, ys))


ABS_SCORES = {
    "rsi14": lambda v: _interp(v, [(0, 40), (25, 55), (35, 80), (45, 100), (55, 100), (65, 70), (75, 30), (85, 10), (100, 0)]),
    "drawdown": lambda v: _interp(-v, [(0, 55), (0.03, 70), (0.08, 100), (0.2, 100), (0.3, 65), (0.45, 30), (0.7, 10), (1, 0)]),
    "dist_sma50": lambda v: _interp(v, [(-0.3, 10), (-0.12, 40), (-0.05, 85), (0, 100), (0.05, 100), (0.1, 70), (0.2, 30), (0.4, 5)]),
    "trend_flag": lambda v: {2: 100, 1: 70, 0: 35, -1: 5}.get(int(v), 50),
}


def _pct_rank(series: pd.Series, groups: pd.Series, ascending: bool) -> tuple[pd.Series, pd.Series]:
    """Perzentil (0..1) je Gruppe und Gruppengröße."""
    r = series.groupby(groups).rank(ascending=ascending, method="average")
    n = series.groupby(groups).transform("count")
    return (r - 0.5) / n, n


def score(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["sector"] = df["sector"].fillna("Unbekannt")
    df["industry"] = df["industry"].fillna(df["sector"])
    allg = pd.Series("Alle", index=df.index)

    # Vergleichsgruppe je Aktie: Branche, falls genug Werte, sonst Sektor
    ind_n = df.groupby("industry")["ticker"].transform("count")
    df["peer_level"] = np.where(ind_n >= MIN_PEERS, "Branche", "Sektor")
    df["peer_group"] = np.where(ind_n >= MIN_PEERS, df["industry"], df["sector"])

    for m in METRICS:
        key = m["key"]
        v = pd.to_numeric(df.get(key), errors="coerce") if key in df else pd.Series(np.nan, index=df.index)
        if key == "debt_equity":
            v = v.where(~df["sector"].isin(FINANCIAL_SECTORS))  # bei Banken nicht aussagekräftig
        if key == "current_ratio":
            v = v.where(~df["sector"].isin(FINANCIAL_SECTORS))
        df[key] = v
        sc = pd.Series(np.nan, index=df.index)
        if m["scope"] == "abs":
            sc = v.map(lambda x: ABS_SCORES[key](x) if pd.notna(x) else np.nan)
        else:
            vv = v.where(v > 0) if m.get("positive_only") else v
            asc = m["dir"] > 0
            if m["scope"] == "peer":
                p_ind, n_ind = _pct_rank(vv, df["industry"], asc)
                p_sec, n_sec = _pct_rank(vv, df["sector"], asc)
                p_all, _ = _pct_rank(vv, allg, asc)
                p = np.where(n_ind >= MIN_PEERS, p_ind, np.where(n_sec >= MIN_PEERS, p_sec, p_all))
                p = pd.Series(p, index=df.index)
            else:
                p, _ = _pct_rank(vv, df["region"], asc)
            sc = p * 100
            if m.get("positive_only"):
                sc = sc.where(~(v <= 0), 5.0)   # Verlust/negative Kennzahl = schwach
        df["s_" + key] = sc.round(1)

    # Kategorien
    need = {"bewertung": 2, "qualitaet": 2, "wachstum": 1, "trend": 2, "timing": 2, "analysten": 1}
    for cat in WEIGHTS:
        cols = ["s_" + m["key"] for m in METRICS if m["cat"] == cat]
        cnt = df[cols].notna().sum(axis=1)
        df["c_" + cat] = df[cols].mean(axis=1).where(cnt >= need[cat]).round(1)

    w = pd.Series(WEIGHTS)
    cat_cols = ["c_" + c for c in WEIGHTS]
    mat = df[cat_cols].to_numpy()
    wts = w.to_numpy()
    mask = ~np.isnan(mat)
    cov = (mask * wts).sum(axis=1)
    total = np.where(cov > 0, np.nansum(np.nan_to_num(mat) * wts, axis=1) / np.where(cov > 0, cov, 1), np.nan)
    df["coverage"] = cov.round(2)
    df["score"] = np.round(total, 1)

    def verdict(row):
        if row["coverage"] < MIN_COVERAGE or pd.isna(row["score"]):
            return "Zu wenig Daten"
        v = next(lbl for th, lbl in VERDICTS if row["score"] >= th)
        if v == "Kaufgelegenheit" and row.get("trend_flag") == -1:
            v = "Beobachten"
        return v

    df["verdict"] = df.apply(verdict, axis=1)

    # Ränge
    df["peer_rank"] = df.groupby("peer_group")["score"].rank(ascending=False, method="min")
    df["peer_n"] = df.groupby("peer_group")["score"].transform("count")
    df["market_pct"] = (df.groupby("region")["score"].rank(pct=True) * 100).round(0)
    return df


# ------------------------------------------------------------- Begründungen
def fmt(key: str, v) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "–"
    f = METRIC_BY_KEY.get(key, {}).get("fmt", "num")
    if f == "pct":
        return f"{v * 100:+.1f} %".replace(".", ",") if key not in ("roe", "op_margin", "gross_margin", "net_margin", "fcf_yield") else f"{v * 100:.1f} %".replace(".", ",")
    if f == "x":
        return f"{v:.1f}".replace(".", ",")
    if f == "trend":
        return {2: "Aufwärtstrend", 1: "über 200-Tage-Linie", 0: "unter 200-Tage-Linie", -1: "Abwärtstrend"}.get(int(v), "–")
    return f"{v:.1f}".replace(".", ",")


def reasons(row: pd.Series) -> tuple[list[str], list[str], list[str]]:
    items = []
    for m in METRICS:
        s = row.get("s_" + m["key"])
        if s is None or pd.isna(s):
            continue
        items.append((s, m))
    pros, cons = [], []
    for s, m in sorted(items, key=lambda x: -x[0]):
        if s >= 80 and len(pros) < 4:
            ctx = {"peer": "besser als %d %% der Vergleichsgruppe", "market": "besser als %d %% des Marktes"}.get(m["scope"])
            txt = f"{m['label']}: {fmt(m['key'], row[m['key']])}"
            pros.append(txt + (f" ({ctx % s})" if ctx else ""))
    for s, m in sorted(items, key=lambda x: x[0]):
        if s <= 20 and len(cons) < 4:
            ctx = {"peer": "schwächer als %d %% der Vergleichsgruppe", "market": "schwächer als %d %% des Marktes"}.get(m["scope"])
            txt = f"{m['label']}: {fmt(m['key'], row[m['key']])}"
            cons.append(txt + (f" ({ctx % (100 - s)})" if ctx else ""))
    warn = []
    if row.get("trend_flag") == -1:
        warn.append("Intakter Abwärtstrend (Kurs und 50-Tage-Linie unter 200-Tage-Linie) – nicht ins fallende Messer greifen.")
    if pd.notna(row.get("rsi14")) and row["rsi14"] > 75:
        warn.append("Kurzfristig überkauft (RSI über 75) – Rücksetzer abwarten.")
    if pd.notna(row.get("net_margin")) and row["net_margin"] < 0:
        warn.append("Unternehmen schreibt Verluste.")
    if pd.notna(row.get("debt_equity")) and row["debt_equity"] > 2.5:
        warn.append("Hohe Verschuldung (Fremdkapital > 2,5 × Eigenkapital).")
    if pd.notna(row.get("n_analysts")) and row["n_analysts"] < 3:
        warn.append("Kaum Analystenabdeckung – Schätzwerte unsicher.")
    if row.get("coverage", 1) < 0.85:
        warn.append("Lückenhafte Datenlage – Bewertung nur eingeschränkt aussagekräftig.")
    return pros, cons, warn


def medians(df: pd.DataFrame, by: str | None) -> dict:
    keys = [m["key"] for m in METRICS if m["scope"] != "abs"] + ["ret1m", "ret3m", "ret1y", "score", "vol1y", "div_yield"]
    keys = [k for k in keys if k in df]
    out = {}
    groups = df.groupby(by) if by else [("Alle", df)]
    for g, sub in groups:
        med = {}
        for k in keys:
            vals = pd.to_numeric(sub[k], errors="coerce")
            if METRIC_BY_KEY.get(k, {}).get("positive_only"):
                vals = vals.where(vals > 0)
            vals = vals.dropna()
            if len(vals) >= 3:
                med[k] = round(float(vals.median()), 4)
        out[str(g)] = {"n": int(len(sub)), "med": med}
    return out


__all__ = ["technicals", "reprice", "score", "reasons", "medians", "CATEGORY_LABELS"]
