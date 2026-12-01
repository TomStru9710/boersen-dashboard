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
        pass
    return None, None, None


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
    results.sort(key=lambda x: x[3], reverse=True)
    return results[:8], list(reversed(results[-8:]))


def fetch_news():
    items = []
    try:
        r = requests.get("https://yahoo.com^GSPC,^IXIC&region=US&lang=en-US", timeout=10)
        if r.ok:
            root = ET.fromstring(r.text)
            for item in root.findall(".//item")[:4]:
                title = html_lib.escape((item.findtext("title") or "").strip())
                desc = html_lib.escape((item.findtext("description") or "").strip())[:180]
                pub = (item.findtext("pubDate") or "Aktuell")[:22]
                if title:
                    items.append((pub, title, desc or "Aktuelle Marktmeldung von Yahoo Finance."))
    except Exception:
        pass
    return items


def fetch_cryptos():
    out = []
    try:
        ids = ",".join(c[0] for c in CRYPTO_LIST)
        r = requests.get(f"https://coingecko.com{ids}&vs_currencies=usd&include_24hr_change=true", timeout=10)
        data = r.json() if r.ok else {}
        for cid, sym, name, role in CRYPTO_LIST:
            d = data.get(cid, {})
            if "usd" in d:
                p = d["usd"]
                p_str = f"${p:,.4f}" if p < 1 else f"${p:,.2f}"
                chg = float(d.get("usd_24h_change", 0.0))
                out.append((cid, sym, name, p_str, f"{chg:+.2f}%", role))
    except Exception:
        pass
    return out


def main():
    html = TEMPLATE_FILE.read_text(encoding="utf-8")
    now_dt = datetime.now(ZoneInfo("Europe/Vienna"))
    now_cet = now_dt.strftime("%d.%m.%Y %H:%M CET")

    # 1. Alle 3 Indizes inkl. S&P 500 (&amp;)
    for label_regex, sym in [
        (r"S&amp;P 500[^<]*", "^GSPC"),
        (r"Nasdaq Composite[^<]*", "^IXIC"),
        (r"Dow Jones Industrial[^<]*", "^DJI"),
    ]:
        val, pct_str, is_up = fetch_index(sym)
        if val:
            cls = "up" if is_up else "down"
            pattern = rf'(<div class="kpi-label">{label_regex}</div>\s*<div class="kpi-val">)[^<]+(</div>\s*<div class=")(?:up|down)(">)[^<]+(</div>)'
            html = re.sub(pattern, rf"\g<1>{val}\g<2>{cls}\g<3>{pct_str} • Live via Yahoo\g<4>", html, count=1)

    # 2. Crypto Fear & Greed
    try:
        r = requests.get("https://alternative.me", timeout=8)
        if r.ok:
            item = r.json()["data"][0]
            fg_val, fg_lbl = int(item["value"]), item["value_classification"]
            html = re.sub(
                r'(Crypto Fear &amp; Greed \(0–100\)</div>\s*<div class="baro-top">\s*<div class="baro-score">)\d+(</div>\s*<span class="baro-status [^"]+">)[^<]+(</span>.*?left:)\d+(%)',
                rf"\g<1>{fg_val}\g<2>{fg_lbl}\g<3>{fg_val}\g<4>",
                html, count=1, flags=re.S
            )
    except Exception:
        pass

    # 3. Live News
    news = fetch_news()
    if news:
        news_html = "".join(
            f'<div class="news-item"><div class="news-meta">Yahoo Finance • {pub}</div><div class="news-title">{title}</div><div class="news-desc">{desc}</div></div>'
            for pub, title, desc in news
        )
        html = re.sub(
            r'(<h2>Executive Market News Summary.*?</h2>\s*)(?:<div class="news-item">.*?</div>\s*)+',
            rf"\g<1>{news_html}",
            html, count=1, flags=re.S
        )

    # 4. Top 8 Gainers & Losers
    gainers, losers = fetch_movers()
    if len(gainers) >= 5:
        g_rows = "".join(
            f'<tr><td>{i+1}</td><td><strong>{s}</strong></td><td><span class="pill up">{p:+.2f}%</span></td><td>{n} (${last:,.2f})</td></tr>'
            for i, (s, n, last, p) in enumerate(gainers)
        )
        l_rows = "".join(
            f'<tr><td>{i+1}</td><td><strong>{s}</strong></td><td><span class="pill down">{p:+.2f}%</span></td><td>{n} (${last:,.2f})</td></tr>'
            for i, (s, n, last, p) in enumerate(losers)
        )
        html = re.sub(r'(<h2>Top 8 Gainers.*?<tbody>).*?(</tbody>)', rf"\g<1>{g_rows}\g<2>", html, count=1, flags=re.S)
        html = re.sub(r'(<h2>Top 8 Losers.*?<tbody>).*?(</tbody>)', rf"\g<1>{l_rows}\g<2>", html, count=1, flags=re.S)

    # 5. Kalender-Tage auf aktuelle 3 Tage ab heute setzen
    d1 = now_dt.strftime("%a, %d. %b")
    d2 = (now_dt + timedelta(days=1)).strftime("%a, %d. %b")
    d3 = (now_dt + timedelta(days=2)).strftime("%a, %d. %b")
    html = html.replace("Tag 1: Fr, 27. Nov", f"Tag 1: {d1}").replace("Tag 1 • Fr, 27.11.", f"Tag 1 • {d1}")
    html = html.replace("Tag 2: Mo, 30. Nov", f"Tag 2: {d2}").replace("Tag 2 • Mo, 30.11.", f"Tag 2 • {d2}")
    html = html.replace("Tag 3: Di, 01. Dez", f"Tag 3: {d3}").replace("Tag 3 • Di, 01.12.", f"Tag 3 • {d3}")

    # 6. ETFs aktualisieren
    for isin, ticker in ETF_TICKERS.items():
        last, pct, series = fetch_etf_series(ticker)
        if last is not None:
            price_fmt = f"€{last:,.2f}"
            chg_fmt = f"{pct:+.2f}%"
            up_js = "true" if pct >= 0 else "false"
            series_json = json.dumps(series)
            etf_pattern = rf'(isin:\s*"{isin}".*?price:\s*")[^"]+(".*?chg:\s*")[^"]+(".*?up:\s*)(?:true|false)(.*?series:\s*)\{{.*?\}}\s*\}}'
            html = re.sub(etf_pattern, rf'\g<1>{price_fmt}\g<2>{chg_fmt}\g<3>{up_js}\g<4>{series_json}}}', html, count=1, flags=re.S)

    # 7. Krypto-Fallbacks mit frischen CoinGecko-Kursen überschreiben
    cryptos = fetch_cryptos()
    if cryptos:
        c_js = ",\n".join(
            f'  {{id:"{cid}",sym:"{sym}",name:"{name}",fallback:"{p}",chgFallback:"{chg}",role:"{role}"}}'
            for cid, sym, name, p, chg, role in cryptos
        )
        html = re.sub(r"const CRYPTOS\s*=\s*\[.*?\];", f"const CRYPTOS = [\n{c_js}\n];", html, count=1, flags=re.S)

    html = html.replace("Stand Ende Nov 2026", f"Aktualisiert: {now_cet}")
    OUTPUT_FILE.write_text(html, encoding="utf-8")
    print(f"[{now_cet}] Vollständiges Update abgeschlossen.")


if __name__ == "__main__":
    main()
