import html as html_lib
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
import yfinance as yf

BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_FILE = BASE_DIR / "template.html"
OUTPUT_FILE = BASE_DIR / "index.html"

ISIN_LIST = [
    "IE00B3YLTY66", "IE00B6R52259", "IE000VAHT5T0", "IE00B4L5Y983", "IE000L6ZMMC4",
    "IE00B5BMR087", "IE00B53SZB19", "IE00BWBXM617", "LU1900066033", "IE000A9G9R73",
]

KNOWN_EUR_TICKERS = {
    "IE00B3YLTY66": "SPYI.DE",
    "IE00B6R52259": "IUSQ.DE",
    "IE00B4L5Y983": "EUNL.DE",
    "IE000L6ZMMC4": "FWRA.DE",
    "IE00B5BMR087": "SXR8.DE",
    "IE00B53SZB19": "SXRV.DE",
    "IE00BWBXM617": "ZPDH.DE",
    "LU1900066033": "CHIP.PA",
}

WATCH_STOCKS = {
    "NVDA": "NVIDIA Corp.", "AAPL": "Apple Inc.", "MSFT": "Microsoft Corp.",
    "AMZN": "Amazon.com", "META": "Meta Platforms", "GOOGL": "Alphabet Inc.",
    "TSLA": "Tesla Inc.", "AVGO": "Broadcom Inc.", "AMD": "AMD Inc.",
    "PLTR": "Palantir Tech.", "CRM": "Salesforce Inc.", "NFLX": "Netflix Inc.",
    "ORCL": "Oracle Corp.", "INTC": "Intel Corp.", "QCOM": "Qualcomm Inc.",
    "MU": "Micron Tech.", "SMCI": "Super Micro", "SNOW": "Snowflake Inc.",
    "COIN": "Coinbase Global", "MSTR": "Strategy Inc."
}

CRYPTO_LIST = [
    ("bitcoin", "BTC", "Bitcoin", "Digital Gold & Leitwährung"),
    ("ethereum", "ETH", "Ethereum", "Smart Contracts & DeFi-Basis"),
    ("ripple", "XRP", "XRP", "Zahlungsnetzwerk"),
    ("solana", "SOL", "Solana", "High-Speed L1-Netzwerk"),
    ("aave", "AAVE", "Aave", "DeFi-Kreditprotokoll"),
    ("cardano", "ADA", "Cardano", "PoS-Smart-Contract-Plattform"),
    ("dogecoin", "DOGE", "Dogecoin", "High-Beta Sentiment-Asset"),
]

HEADERS = {"User-Agent": "Mozilla/5.0"}


def resolve_eur_ticker(isin: str):
    if isin in KNOWN_EUR_TICKERS:
        return KNOWN_EUR_TICKERS[isin]
    try:
        r = requests.get(f"https://yahoo.com{isin}", headers=HEADERS, timeout=5)
        if r.ok:
            for suffix in (".DE", ".F", ".AS", ".PA"):
                for q in r.json().get("quotes", []):
                    sym = q.get("symbol", "")
                    if sym.endswith(suffix):
                        return sym
    except Exception:
        pass
    return None


def fetch_etf_eur(isin: str):
    ticker = resolve_eur_ticker(isin)
    if not ticker:
        return None, None, None
    try:
        hist = yf.Ticker(ticker).history(period="1y", timeout=8)
        closes = [round(float(x), 2) for x in hist["Close"].dropna().tolist()]
        if len(closes) < 2:
            return None, None, None
        last, prev = closes[-1], closes[-2]
        pct = ((last - prev) / prev) * 100
        s_1m = closes[-22:] if len(closes) >= 22 else closes
        s_6m = closes[-126::5] if len(closes) >= 126 else closes
        s_1y = closes[::10]
        for s in (s_1m, s_6m, s_1y):
            if s[-1] != last:
                s.append(last)
        return last, pct, {"1M": s_1m, "6M": s_6m, "1Y": s_1y}
    except Exception:
        return None, None, None


def fetch_index(symbol: str):
    try:
        hist = yf.Ticker(symbol).history(period="5d", timeout=8)
        if len(hist) >= 2:
            last = float(hist["Close"].iloc[-1])
            prev = float(hist["Close"].iloc[-2])
            pct = ((last - prev) / prev) * 100
            return last, f"{last:,.2f}", f"{pct:+.2f}%", pct >= 0
    except Exception:
        pass
    return None, None, None, None


def fetch_movers():
    results = []
    try:
        df = yf.download(list(WATCH_STOCKS.keys()), period="5d", group_by="ticker", progress=False, threads=True, timeout=10)
        for sym, name in WATCH_STOCKS.items():
            try:
                closes = df[sym]["Close"].dropna()
                if len(closes) >= 2:
                    last, prev = float(closes.iloc[-1]), float(closes.iloc[-2])
                    pct = ((last - prev) / prev) * 100
                    results.append((sym, name, last, pct))
            except Exception:
                continue
    except Exception:
        pass
    results.sort(key=lambda x: x[3], reverse=True)
    return results[:8], list(reversed(results[-8:]))


def fetch_news():
    items = []
    try:
        r = requests.get("https://yahoo.com^GSPC,^IXIC&region=US&lang=en-US", headers=HEADERS, timeout=6)
        if r.ok:
            root = ET.fromstring(r.text)
            for item in root.findall(".//item")[:4]:
                title = html_lib.escape((item.findtext("title") or "").strip())
                desc = html_lib.escape((item.findtext("description") or "").strip())[:190]
                pub = (item.findtext("pubDate") or "Aktuell")[:22]
                if title:
                    items.append((pub, title, desc or "Aktuelle Marktmeldung von Yahoo Finance."))
    except Exception:
        pass
    return items


def fetch_calendar(now_dt: datetime):
    events = []
    try:
        r = requests.get("https://faireconomy.media", headers=HEADERS, timeout=6)
        if r.ok:
            vienna = ZoneInfo("Europe/Vienna")
            day_map = {
                now_dt.date(): ("tag1", f"Tag 1 • {now_dt.strftime('%a, %d.%m.')}"),
                (now_dt + timedelta(days=1)).date(): ("tag2", f"Tag 2 • {(now_dt + timedelta(days=1)).strftime('%a, %d.%m.')}"),
                (now_dt + timedelta(days=2)).date(): ("tag3", f"Tag 3 • {(now_dt + timedelta(days=2)).strftime('%a, %d.%m.')}"),
            }
            for ev in r.json():
                if ev.get("country") != "USD":
                    continue
                dt = datetime.fromisoformat(ev["date"]).astimezone(vienna)
                if dt.date() in day_map:
                    tag_key, tag_lbl = day_map[dt.date()]
                    imp = ev.get("impact", "Medium")
                    rel = "Hoch" if imp == "High" else ("Mittel" if imp == "Medium" else "Niedrig")
                    events.append({
                        "day": tag_key,
                        "tagLabel": tag_lbl,
                        "time": dt.strftime("%H:%M CET"),
                        "event": ev.get("title", "US-Termin"),
                        "rel": rel,
                        "detail": f"Prognose: {ev.get('forecast') or '—'} | Vorher: {ev.get('previous') or '—'}"
                    })
    except Exception:
        pass
    return events


def main():
    print("Starte Update...")
    html = TEMPLATE_FILE.read_text(encoding="utf-8")
    now_dt = datetime.now(ZoneInfo("Europe/Vienna"))
    weekdays = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
    date_de = f"{weekdays[now_dt.weekday()]}, {now_dt.strftime('%d.%m.%Y')}"
    now_cet = f"{date_de} • {now_dt.strftime('%H:%M CET')}"

    # 1. Tagesdatum im Header
    html = re.sub(
        r'(<div class="sub">).*?(</div>)',
        rf'\g<1><strong>{date_de}</strong> • S&amp;P 500, Nasdaq, UCITS ETFs &amp; Digital Assets • Hell-Modus\g<2>',
        html, count=1
    )

    # 2. US-Indizes + VIX-Sentiment
    print("Lade Indizes...")
    for label_regex, sym in [
        (r"S&amp;P 500[^<]*", "^GSPC"),
        (r"Nasdaq Composite[^<]*", "^IXIC"),
        (r"Dow Jones Industrial[^<]*", "^DJI"),
    ]:
        _, val, pct_str, is_up = fetch_index(sym)
        if val:
            cls = "up" if is_up else "down"
            pattern = rf'(<div class="kpi-label">{label_regex}</div>\s*<div class="kpi-val">)[^<]+(</div>\s*<div class=")(?:up|down)(">)[^<]+(</div>)'
            html = re.sub(pattern, rf"\g<1>{val}\g<2>{cls}\g<3>{pct_str} • Live via Yahoo\g<4>", html, count=1)

    vix, _, _, _ = fetch_index("^VIX")
    if vix is not None:
        sfg = max(5, min(95, int(round(100 - (vix - 12) * 3.2))))
        sfg_lbl = "Extreme Fear" if sfg < 25 else ("Fear" if sfg < 45 else ("Neutral" if sfg <= 55 else ("Greed" if sfg <= 75 else "Extreme Greed")))
        st_cls = "st-fear" if sfg < 35 else ("st-warn" if sfg <= 65 else "st-good")
        html = re.sub(
            r'(Stock Fear &amp; Greed \(0–100\)</div>\s*<div class="baro-top">\s*<div class="baro-score">)\d+(</div>\s*<span class="baro-status )[^"]+(">)[^<]+(</span>.*?left:)\d+(%)',
            rf"\g<1>{sfg}\g<2>{st_cls}\g<3>{sfg_lbl}\g<4>{sfg}\g<5>", html, count=1, flags=re.S
        )
        hens = max(10, min(95, 100 - sfg))
        hens_lbl = "Verlustaversion" if hens >= 60 else ("Ausgeglichen" if hens >= 35 else "Overconfidence")
        html = re.sub(
            r'(Behavioral Bias • Prof\. T\. Hens \(0–100\)</div>\s*<div class="baro-top">\s*<div class="baro-score">)\d+(</div>\s*<span class="baro-status [^"]+">)[^<]+(</span>.*?left:)\d+(%)',
            rf"\g<1>{hens}\g<2>{hens_lbl}\g<3>{hens}\g<4>", html, count=1, flags=re.S
        )

    # 3. Crypto Fear & Greed
    try:
        r = requests.get("https://alternative.me", timeout=6)
        if r.ok:
            item = r.json()["data"][0]
            fg_val, fg_lbl = int(item["value"]), item["value_classification"]
            html = re.sub(
                r'(Crypto Fear &amp; Greed \(0–100\)</div>\s*<div class="baro-top">\s*<div class="baro-score">)\d+(</div>\s*<span class="baro-status [^"]+">)[^<]+(</span>.*?left:)\d+(%)',
                rf"\g<1>{fg_val}\g<2>{fg_lbl}\g<3>{fg_val}\g<4>", html, count=1, flags=re.S
            )
    except Exception:
        pass

    # 4. News
    print("Lade News...")
    news = fetch_news()
    if news:
        news_html = "".join(
            f'<div class="news-item"><div class="news-meta">Yahoo Finance • {pub}</div><div class="news-title">{title}</div><div class="news-desc">{desc}</div></div>'
            for pub, title, desc in news
        )
        html = re.sub(r'(<h2>Executive Market News Summary.*?</h2>\s*)(?:<div class="news-item">.*?</div>\s*)+', rf"\g<1>{news_html}", html, count=1, flags=re.S)

