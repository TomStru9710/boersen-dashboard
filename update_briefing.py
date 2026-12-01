BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_FILE = BASE_DIR / "template.html"
OUTPUT_FILE = BASE_DIR / "index.html"

import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
import yfinance as yf

BASE_DIR = Path(r"C:\BoersenDashboard")
TEMPLATE_FILE = BASE_DIR / "template.html"
OUTPUT_FILE = BASE_DIR / "daily_briefing-v15-light.html"

# Xetra-/Europa-Ticker für deine 10 UCITS-ETFs
ETF_TICKERS = {
    "IE00B3YLTY66": "SPYI.DE",
    "IE00B6R52259": "IUSQ.DE",
    "IE000VAHT5T0": "V3AA.DE",
    "IE00B4L5Y983": "EUNL.DE",
    "IE000L6ZMMC4": "FWRA.DE",
    "IE00B5BMR087": "SXR8.DE",
    "IE00B53SZB19": "SXRV.DE",
    "IE00BWBXM617": "ZPDH.DE",
    "LU1900066033": "CHIP.PA",
    "IE000A9G9R73": "JEDI.DE",
}


def fetch_index(symbol: str):
    try:
        hist = yf.Ticker(symbol).history(period="5d")
        if len(hist) >= 2:
            last = float(hist["Close"].iloc[-1])
            prev = float(hist["Close"].iloc[-2])
            pct = ((last - prev) / prev) * 100
            return f"{last:,.2f}", f"{pct:+.2f}%", pct >= 0
    except Exception:
        pass
    return None, None, None


def fetch_etf_series(ticker: str):
    try:
        hist = yf.Ticker(ticker).history(period="1y")
        closes = [round(float(x), 2) for x in hist["Close"].dropna().tolist()]
        if len(closes) >= 2:
            last = closes[-1]
            prev = closes[-2]
            pct = ((last - prev) / prev) * 100
            s_1m = closes[-22:] if len(closes) >= 22 else closes
            s_6m = closes[-126::5] if len(closes) >= 126 else closes
            s_1y = closes[::10]
            if s_1m[-1] != last:
                s_1m.append(last)
            if s_6m[-1] != last:
                s_6m.append(last)
            if s_1y[-1] != last:
                s_1y.append(last)
            return last, pct, {"1M": s_1m, "6M": s_6m, "1Y": s_1y}
    except Exception:
        pass
    return None, None, None


def fetch_crypto_fg():
    try:
        r = requests.get("https://alternative.me", timeout=8)
        if r.ok:
            item = r.json()["data"][0]
            return int(item["value"]), item["value_classification"]
    except Exception:
        pass
    return None, None


def main():
    if not TEMPLATE_FILE.exists():
        raise FileNotFoundError(f"Vorlage fehlt: {TEMPLATE_FILE}")

    html = TEMPLATE_FILE.read_text(encoding="utf-8")
    now_cet = datetime.now(ZoneInfo("Europe/Vienna")).strftime("%d.%m.%Y %H:%M CET")

    # 1. US-Indizes aktualisieren
    for name, sym in [("S&P 500", "^GSPC"), ("Nasdaq Composite", "^IXIC"), ("Dow Jones Industrial", "^DJI")]:
        val, pct_str, is_up = fetch_index(sym)
        if val:
            cls = "up" if is_up else "down"
            pattern = rf'(<div class="kpi-label">{re.escape(name)}[^<]*</div>\s*<div class="kpi-val">)[^<]+(</div>\s*<div class=")(?:up|down)(">)[^<]+(</div>)'
            html = re.sub(pattern, rf"\g<1>{val}\g<2>{cls}\g<3>{pct_str} • Live via Yahoo\g<4>", html, count=1)

    # 2. Crypto Fear & Greed aktualisieren
    fg_val, fg_lbl = fetch_crypto_fg()
    if fg_val is not None:
        html = re.sub(
            r'(Crypto Fear &amp; Greed \(0–100\)</div>\s*<div class="baro-top">\s*<div class="baro-score">)\d+(</div>\s*<span class="baro-status [^"]+">)[^<]+(</span>.*?left:)\d+(%)',
            rf"\g<1>{fg_val}\g<2>{fg_lbl}\g<3>{fg_val}\g<4>",
            html,
            count=1,
            flags=re.S,
        )

    # 3. Echte historische ETF-Kurse & Charts eintragen
    for isin, ticker in ETF_TICKERS.items():
        last, pct, series = fetch_etf_series(ticker)
        if last is not None:
            price_fmt = f"€{last:,.2f}"
            chg_fmt = f"{pct:+.2f}%"
            up_js = "true" if pct >= 0 else "false"
            series_json = json.dumps(series)

            etf_pattern = rf'(isin:\s*"{isin}".*?price:\s*")[^"]+(".*?chg:\s*")[^"]+(".*?up:\s*)(?:true|false)(.*?series:\s*)\{{.*?\}}\s*\}}'
            html = re.sub(
                etf_pattern,
                rf'\g<1>{price_fmt}\g<2>{chg_fmt}\g<3>{up_js}\g<4>{series_json}}}',
                html,
                count=1,
                flags=re.S,
            )

    html = html.replace("Stand Ende Nov 2026", f"Aktualisiert: {now_cet}")
    OUTPUT_FILE.write_text(html, encoding="utf-8")
    print(f"[{now_cet}] Erfolgreich aktualisiert: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
