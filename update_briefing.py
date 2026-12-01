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

# Geprüfte EUR-Ticker auf Xetra/Euronext als primäre Zuordnung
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

WATCH_STOCKS = [
    ("NVDA", "NVIDIA Corp."), ("AAPL", "Apple Inc."), ("MSFT", "Microsoft Corp."),
    ("AMZN", "Amazon.com"), ("META", "Meta Platforms"), ("GOOGL", "Alphabet Inc."),
    ("TSLA", "Tesla Inc."), ("AVGO", "Broadcom Inc."), ("AMD", "AMD Inc."),
    ("PLTR", "Palantir Tech."), ("CRM", "Salesforce Inc."), ("NFLX", "Netflix Inc."),
    ("ORCL", "Oracle Corp."), ("INTC", "Intel Corp."), ("QCOM", "Qualcomm Inc."),
    ("MU", "Micron Tech."), ("SMCI", "Super Micro"), ("SNOW", "Snowflake Inc."),
    ("COIN", "Coinbase Global"), ("MSTR", "Strategy Inc.")
]

CRYPTO_LIST = [
    ("bitcoin", "BTC", "Bitcoin", "Digital Gold & Leitwährung"),
    ("ethereum", "ETH", "Ethereum", "Smart Contracts & DeFi-Basis"),
    ("ripple", "XRP", "XRP", "Zahlungsnetzwerk"),
    ("solana", "SOL", "Solana", "High-Speed L1-Netzwerk"),
    ("aave", "AAVE", "Aave", "DeFi-Kreditprotokoll"),
    ("cardano", "ADA", "Cardano", "PoS-Smart-Contract-Plattform"),
    ("dogecoin", "DOGE", "Dogecoin", "High-Beta Sentiment-Asset"),
]

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


def resolve_eur_ticker(isin: str):
    if isin in KNOWN_EUR_TICKERS:
        return KNOWN_EUR_TICKERS[isin]
    try:
        r = requests.get(
            f"https://yahoo.com{isin}",
            headers=HEADERS, timeout=8
        )
        if r.ok:
            quotes = r.json().get("quotes", [])
            for suffix in (".DE", ".F", ".AS", ".PA", ".MI"):
                for q in quotes:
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
        t = yf.Ticker(ticker)
        info = getattr(t, "fast_info", None)
        currency = getattr(info, "currency", "EUR") if info else "EUR"
        hist = t.history(period="1y")
        closes = [round(float(x), 2) for x in hist["Close"].dropna().tolist()]
        if len(closes) < 2:
            return None, None, None

        # Falls Yahoo ausnahmsweise USD statt EUR liefert, automatisch in EUR umrechnen
        if currency == "USD":
            fx = yf.Ticker("EURUSD=X").history(period="5d")["Close"].dropna().iloc[-1]
            closes = [round(c / float(fx), 2) for c in closes]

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
        hist = yf.Ticker(symbol).history(period="5d")
        if len(hist) >= 2:
            last = float(hist["Close"].iloc[-1])
            prev = float(hist["Close"].iloc[-2])
            pct = ((last - prev) / prev) * 100
            return last, f"{last:,.2f}", f"{pct:+.2f}%", pct >= 0
    except Exception:
        pass
    return None, None, None, None


def fetch_stock_fg():
    try:
        r = requests.get("https://cnn.io", headers=HEADERS, timeout=8)
        if r.ok:
            fg = r.json().get("fear_and_greed", {})
            score = int(round(float(fg["score"])))
            rating = str(fg.get("rating", "Neutral")).title()
            return score, rating
    except Exception:
        pass
    # Fallback aus VIX ableiten
    vix, _, _, _ = fetch_index("^VIX")
    if vix is not None:
        score = max(5, min(95, int(round(100 - (vix - 12) * 3.2))))
        lbl = "Extreme Fear" if score < 25 else ("Fear" if score < 45 else ("Neutral" if score <= 55 else ("Greed" if score <= 75 else "Extreme Greed")))
        return score, lbl
    return None, None


def fetch_truflation():
    for url in ("https://truflation.com", "https://truflation.com"):
        try:
            r = requests.get(url, headers=HEADERS, timeout=6)
            if r.ok:
                data = r.json()
                val = float(data.get("rate") or data.get("value"))
                if 0 < val < 15:
                    return round(val, 2)
        except Exception:
            continue
    return None


def fetch_movers():
    results = []
    for sym, name in WATCH_STOCKS:
        try:
            hist = yf.Ticker(sym).history(period="5d")
            if len(hist) >= 2:
                last = float(hist["Close"].iloc[-1])
                prev = float(hist["Close"].iloc[-2])
                pct = ((last - prev) / prev) * 100
                results.append((sym, name, last, pct))
        except Exception:
            continue
    results.sort(key=lambda x: x, reverse=True)
    return results[:8], list(reversed(results[-8:]))


def fetch_news():
    items = []
    try:
        r = requests.get("https://yahoo.com^GSPC,^IXIC&region=US&lang=en-US", headers=HEADERS, timeout=10)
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
        r = requests.get("https://faireconomy.media", headers=HEADERS, timeout=8)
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
                    fc = ev.get("forecast") or "—"
                    pr = ev.get("previous") or "—"
                    events.append({
                        "day": tag_key,
                        "tagLabel": tag_lbl,
                        "time": dt.strftime("%H:%M CET"),
                        "event": ev.get("title", "US-Termin"),
                        "rel": rel,
                        "detail": f"Prognose: {fc} | Vorher: {pr}"
                    })
    except Exception:
        pass
    return events


def fetch_cryptos():
    out = []
    try:
        ids = ",".join(c for c in CRYPTO_LIST)
        r = requests.get(f"https://coingecko.com{ids}&vs_currencies=usd&include_24hr_change=true", timeout=10)
        data = r.json() if r.ok else {}
        for cid, sym, name, role in CRYPTO_LIST:
            d = data.get(cid, {})
            if "usd" in d:
                p = float(d["usd"])
                p_str = f"${p:,.4f}" if p < 1 else f"${p:,.2f}"
                chg = float(d.get("usd_24h_change", 0.0))
                out.append((cid, sym, name, p_str, f"{chg:+.2f}%", role))
    except Exception:
        pass
    return out


def main():
    html = TEMPLATE_FILE.read_text(encoding="utf-8")
    now_dt = datetime.now(ZoneInfo("Europe/Vienna"))
    weekdays = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
    date_de = f"{weekdays[now_dt.weekday()]}, {now_dt.strftime('%d.%m.%Y')}"
    now_cet = f"{date_de} • {now_dt.strftime('%H:%M CET')}"

    # 1. Tagesdatum im Header & Uhrzeit-Skript verankern
    html = re.sub(
        r'(<div class="sub">).*?(</div>)',
        rf'\g<1><strong>{date_de}</strong> • S&amp;P 500, Nasdaq, UCITS ETFs &amp; Digital Assets • Hell-Modus\g<2>',
        html, count=1
    )
    html = html.replace(
        'now.toLocaleTimeString("de-AT", {',
        'now.toLocaleDateString("de-AT", { timeZone: "Europe/Vienna", weekday: "short", day: "2-digit", month: "2-digit", year: "numeric" }) + " • " + now.toLocaleTimeString("de-AT", {'
    )

    # 2. US-Indizes
    for label_regex, sym in [
        (r"S&amp;P 500[^<]*", "^GSPC"),
        (r"Nasdaq Composite[^<]*", "^IXIC"),
        (r"Dow Jones Industrial[^<]*", "^DJI"),
    ]:
        _, val, pct_str, is_up = fetch_index(sym)
