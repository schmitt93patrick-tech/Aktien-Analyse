"""Synthetische Testdaten – nur zum Testen von Pipeline und App ohne Internet."""
from __future__ import annotations

import numpy as np
import pandas as pd

SECTORS = {
    "Technology": ["Semiconductors", "Software—Application", "Software—Infrastructure"],
    "Healthcare": ["Drug Manufacturers—General", "Medical Devices"],
    "Financial Services": ["Banks—Diversified", "Insurance—Diversified"],
    "Industrials": ["Specialty Industrial Machinery", "Aerospace & Defense"],
    "Consumer Cyclical": ["Auto Manufacturers", "Internet Retail"],
    "Energy": ["Oil & Gas Integrated"],
    "Utilities": ["Utilities—Regulated Electric"],
}


def _series(rng, n, drift, vol, start):
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=n)
    r = rng.normal(drift / 252, vol / np.sqrt(252), n)
    # Regimewechsel für realistischere Trends
    r[n // 2:] += rng.normal(0, 0.0015)
    return pd.Series(start * np.exp(np.cumsum(r)), index=idx)


def generate(n_per_industry: int = 9, seed: int = 7):
    rng = np.random.default_rng(seed)
    n = 504
    prices, funds, uni = {}, {}, []
    prices["^GSPC"] = _series(rng, n, 0.10, 0.15, 5000)
    prices["^STOXX"] = _series(rng, n, 0.06, 0.14, 500)
    prices["^GDAXI"] = _series(rng, n, 0.08, 0.17, 18000)
    prices["^NDX"] = _series(rng, n, 0.14, 0.20, 18000)
    for c, v in {"EURUSD=X": 1.08, "GBPUSD=X": 1.27, "CHFUSD=X": 1.12}.items():
        prices[c] = _series(rng, n, 0, 0.05, v)
    i = 0
    for sector, inds in SECTORS.items():
        for ind in inds:
            for k in range(n_per_industry):
                i += 1
                us = rng.random() < 0.55
                de = (not us) and rng.random() < 0.4
                t = f"DEMO{i:03d}" + ("" if us else (".DE" if de else ".PA"))
                name = f"Beispiel {ind.split('—')[0].split(' ')[0]} {i:03d}" + (" Inc." if us else (" AG" if de else " SA"))
                prices[t] = _series(rng, n, rng.normal(0.08, 0.2), rng.uniform(0.18, 0.5), rng.uniform(20, 400))
                q = rng.normal(0, 1)   # Qualitätsfaktor
                pe = max(4, rng.lognormal(np.log(18 + 6 * q), 0.35)) * (1 if rng.random() > 0.08 else -1)
                eg = rng.normal(0.08 + 0.05 * q, 0.15)
                funds[t] = {
                    "name": name, "sector": sector, "industry": ind,
                    "country": "United States" if us else ("Germany" if de else "France"),
                    "currency": "USD" if us else "EUR", "website": "https://example.com",
                    "summary": f"{name} ist ein fiktives Unternehmen aus dem Bereich {ind}. Diese Daten dienen nur zum Testen der App.",
                    "price_ref": float(prices[t].iloc[-3]),
                    "market_cap": float(rng.lognormal(23.5, 1.3)), "enterprise_value": None,
                    "pe_ttm": pe if pe > 0 else None, "pe_fwd": abs(pe) * rng.uniform(0.75, 1.0),
                    "ev_ebitda": max(2, rng.lognormal(np.log(12), 0.4)), "pb": max(0.3, rng.lognormal(np.log(3), 0.6)),
                    "fcf_yield": rng.normal(0.045, 0.03), "peg": max(0.2, rng.lognormal(np.log(1.8), 0.5)),
                    "roe": rng.normal(0.14 + 0.06 * q, 0.08), "op_margin": rng.normal(0.15 + 0.05 * q, 0.08),
                    "gross_margin": min(0.95, max(0.05, rng.normal(0.42 + 0.1 * q, 0.15))),
                    "net_margin": rng.normal(0.09 + 0.04 * q, 0.07), "debt_equity": max(0, rng.lognormal(np.log(0.8), 0.7)),
                    "current_ratio": max(0.3, rng.normal(1.5, 0.5)), "rev_growth": rng.normal(0.07, 0.1),
                    "earn_growth": eg, "eps_growth_fwd": rng.normal(0.1, 0.12),
                    "target_mean": float(prices[t].iloc[-1]) * rng.normal(1.1, 0.12),
                    "rec_mean": float(np.clip(rng.normal(2.3, 0.5), 1, 5)), "n_analysts": int(rng.integers(1, 40)),
                    "div_yield": max(0, rng.normal(0.02, 0.015)), "beta": rng.normal(1, 0.3),
                    "_ts": pd.Timestamp.utcnow().isoformat(),
                }
                uni.append({"ticker": t, "name": name, "region": "USA" if us else "Europa",
                            "indices": "S&P 500" if us else ("DAX" if de else "MSCI Europe IMI")})
    return pd.DataFrame(uni), prices, funds
