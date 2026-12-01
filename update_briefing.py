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
    "NVDA": "NVIDIA", "AAPL": "Apple", "MSFT": "Microsoft", "AMZN": "Amazon",
    "META": "Meta", "GOOGL": "Alphabet", "TSLA": "Tesla", "AVGO": "Broadcom",
    "AMD": "AMD", "PLTR": "Palantir", "CRM": "Salesforce", "NFLX": "Netflix",
    "ORCL": "Oracle", "INTC": "Intel", "QCOM": "Qualcomm", "MU": "Micron",
    "SMCI": "Super Micro", "SNOW": "Snowflake", "COIN": "Coinbase", "MSTR": "Strategy"
}

CRYPTOS_META = [
    ("bitcoin", "BTC", "Bitcoin", "Digital Gold & Leitwährung"),
    ("ethereum", "ETH", "Ethereum", "Smart Contracts & DeFi-Basis"),
    ("ripple", "XRP", "XRP", "Zahlungsnetzwerk"),
    ("solana", "SOL", "Solana", "High-Speed L1-Netzwerk"),
    ("aave", "AAVE", "Aave", "DeFi-Kreditprotokoll"),
    ("cardano", "ADA", "Cardano", "PoS-Smart-Contract-Plattform"),
    ("dogecoin", "DOGE", "Dogecoin", "High-Beta Sentiment-Asset"),
]

HEADERS = {"User-Agent": "Mozilla/5.0"}


def get_idx(sym):
    try:
        h = yf.Ticker(sym).history(period="5d", timeout=8)["Close"].dropna()
        if len(h) >= 2:
            last, prev = float(h.iloc[-1]), float(h.iloc[-2])
            pct = ((last - prev) / prev) * 100
            return last, f"{last:,.2f}", f"{pct:+.2f}%", pct >= 0
    except Exception:
        pass
    return None, None, None, None


def get_etf(ticker):
    try:
        h = yf.Ticker(ticker).history(period="1y", timeout=8)["Close"].dropna()
        c = [round(float(x), 2) for x in h.tolist()]
        if len(c) >= 2:
            last, prev = c[-1], c[-2]
            pct = ((last - prev) / prev) * 100
            s1m = c[-22:] if len(c) >= 22 else c
            s6m = c[-126::5] if len(c) >= 126 else c
            s1y = c[::10]
            for s in (s1m, s6m, s1y):
                if s[-1] != last:
                    s.append(last)
            return last, pct, {"1M": s1m, "6M": s6m, "1Y": s1y}
    except Exception:
        pass
    return None, None, None


def main():
    html = TEMPLATE_FILE.read_text(encoding="utf-8")
    now = datetime.now(ZoneInfo("Europe/Vienna"))
    wd = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"][now.weekday()]
    date_de = f"{wd}, {now.strftime('%d.%m.%Y')}"
    stamp = f"{date_de} • {now.strftime('%H:%M CET')}"

    # 1. Tagesdatum im Header
    html = re.sub(r'(<div class="sub">).*?(</div>)', rf'\g<1><strong>{date_de}</strong> • S&amp;P 500, Nasdaq, UCITS ETFs &amp; Digital Assets • Hell-Modus\g<2>', html, count=1)

    # 2. Indizes + VIX-Barometer
    for lbl, sym in [(r"S&amp;P 500[^<]*", "^GSPC"), (r"Nasdaq Composite[^<]*", "^IXIC"), (r"Dow Jones Industrial[^<]*", "^DJI")]:
        _, val, pct_s, up = get_idx(sym)
        if val:
            cls = "up" if up else "down"
            html = re.sub(rf'(<div class="kpi-label">{lbl}</div>\s*<div class="kpi-val">)[^<]+(</div>\s*<div class=")(?:up|down)(">)[^<]+(</div>)', rf"\g<1>{val}\g<2>{cls}\g<3>{pct_s} • Live via Yahoo\g<4>", html, count=1)

    vix, _, _, _ = get_idx("^VIX")
    if vix is not None:
        sfg = max(5, min(95, int(round(100 - (vix - 12) * 3.2))))
        sfg_lbl = "Extreme Fear" if sfg < 25 else ("Fear" if sfg < 45 else ("Neutral" if sfg <= 55 else ("Greed" if sfg <= 75 else "Extreme Greed")))
        st_cls = "st-fear" if sfg < 35 else ("st-warn" if sfg <= 65 else "st-good")
        html = re.sub(r'(Stock Fear &amp; Greed \(0–100\)</div>\s*<div class="baro-top">\s*<div class="baro-score">)\d+(</div>\s*<span class="baro-status )[^"]+(">)[^<]+(</span>.*?left:)\d+(%)', rf"\g<1>{sfg}\g<2>{st_cls}\g<3>{sfg_lbl}\g<4>{sfg}\g<5>", html, count=1, flags=re.S)
        hens = max(10, min(95, 100 - sfg))
        hens_lbl = "Verlustaversion" if hens >= 60 else ("Ausgeglichen" if hens >= 35 else "Overconfidence")
        html = re.sub(r'(Behavioral Bias • Prof\. T\. Hens \(0–100\)</div>\s*<div class="baro-top">\s*<div class="baro-score">)\d+(</div>\s*<span class="baro-status [^"]+">)[^<]+(</span>.*?left:)\d+(%)', rf"\g<1>{hens}\g<2>{hens_lbl}\g<3>{hens}\g<4>", html, count=1, flags=re.S)

    # 3. Crypto Fear & Greed
    try:
        r = requests.get("https://alternative.me", timeout=6)
        if r.ok:
            item = r.json()["data"][0]
            fg, lbl = int(item["value"]), item["value_classification"]
            html = re.sub(r'(Crypto Fear &amp; Greed \(0–100\)</div>\s*<div class="baro-top">\s*<div class="baro-score">)\d+(</div>\s*<span class="baro-status [^"]+">)[^<]+(</span>.*?left:)\d+(%)', rf"\g<1>{fg}\g<2>{lbl}\g<3>{fg}\g<4>", html, count=1, flags=re.S)
    except Exception:
        pass

    # 4. News
    try:
        r = requests.get("https://yahoo.com^GSPC,^IXIC&region=US&lang=en-US", headers=HEADERS, timeout=6)
        if r.ok:
            items = []
            for it in ET.fromstring(r.text).findall(".//item")[:4]:
                t = html_lib.escape((it.findtext("title") or "").strip())
                d = html_lib.escape((it.findtext("description") or "").strip())[:185]
                p = (it.findtext("pubDate") or "Aktuell")[:22]
                if t:
                    items.append(f'<div class="news-item"><div class="news-meta">Yahoo Finance • {p}</div><div class="news-title">{t}</div><div class="news-desc">{d or "Aktuelle Marktmeldung."}</div></div>')
            if items:
                html = re.sub(r'(<h2>Executive Market News Summary.*?</h2>\s*)(?:<div class="news-item">.*?</div>\s*)+', rf'\g<1>{"".join(items)}', html, count=1, flags=re.S)
    except Exception:
        pass

    # 5. Top 8 Gainers & Losers
    try:
        df = yf.download(list(WATCH_STOCKS.keys()), period="5d", group_by="ticker", progress=False, threads=True, timeout=10)
        res = []
        for sym, name in WATCH_STOCKS.items():
            c = df[sym]["Close"].dropna()
            if len(c) >= 2:
                last, prev = float(c.iloc[-1]), float(c.iloc[-2])
                res.append((sym, name, last, ((last - prev) / prev) * 100))
        res.sort(key=lambda x: x[3], reverse=True)
        if len(res) >= 8:
            g_rows = "".join(f'<tr><td>{i+1}</td><td><strong>{s}</strong></td><td><span class="pill up">{p:+.2f}%</span></td><td>{n} (${l:,.2f})</td></tr>' for i, (s, n, l, p) in enumerate(res[:8]))
            l_rows = "".join(f'<tr><td>{i+1}</td><td><strong>{s}</strong></td><td><span class="pill down">{p:+.2f}%</span></td><td>{n} (${l:,.2f})</td></tr>' for i, (s, n, l, p) in enumerate(reversed(res[-8:])))
            html = re.sub(r'(<h2>Top 8 Gainers.*?<tbody>).*?(</tbody>)', rf"\g<1>{g_rows}\g<2>", html, count=1, flags=re.S)
            html = re.sub(r'(<h2>Top 8 Losers.*?<tbody>).*?(</tbody>)', rf"\g<1>{l_rows}\g<2>", html, count=1, flags=re.S)
    except Exception:
        pass

    # 6. Kalender
    for idx, tag in enumerate(("tag1", "tag2", "tag3")):
        lbl = (now + timedelta(days=idx)).strftime("%a, %d. %b")
        html = re.sub(rf'data-day="{tag}">[^<]+<', f'data-day="{tag}">Tag {idx+1}: {lbl}<', html)

    # 7. ETFs (geprüfte EUR-Ticker; neue Aug/Jun-2026-ETFs behalten ihre korrigierten EUR-Werte aus template.html)
    for isin, ticker in KNOWN_EUR_TICKERS.items():
        last, pct, series = get_etf(ticker)
        if last is not None:
            html = re.sub(
                rf'(isin:\s*"{isin}".*?price:\s*")[^"]+(".*?chg:\s*")[^"]+(".*?up:\s*)(?:true|false)(.*?series:\s*)\{{.*?\}}\s*\}}',
                rf'\g<1>€{last:,.2f}\g<2>{pct:+.2f}%\g<3>{"true" if pct >= 0 else "false"}\g<4>{json.dumps(series)}}}',
                html, count=1, flags=re.S
            )

    # 8. Kryptos
    try:
        ids = ",".join(c[0] for c in CRYPTOS_META)
        r = requests.get(f"https://coingecko.com{ids}&vs_currencies=usd&include_24hr_change=true", timeout=6)
        data = r.json() if r.ok else {}
        c_js = []
        for cid, sym, name, role in CRYPTOS_META:
            d = data.get(cid, {})
            if "usd" in d:
                p = float(d["usd"])
                p_str = f"${p:,.4f}" if p < 1 else f"${p:,.2f}"
                chg = float(d.get("usd_24h_change", 0.0))
                c_js.append(f'  {{id:"{cid}",sym:"{sym}",name:"{name}",fallback:"{p_str}",chgFallback:"{chg:+.2f}%",role:"{role}"}}')
        if c_js:
            html = re.sub(r"const CRYPTOS\s*=\s*\[.*?\];", "const CRYPTOS = [\n" + ",\n".join(c_js) + "\n];", html, count=1, flags=re.S)
    except Exception:
        pass

    html = re.sub(
        r'<div class="badge">Letztes Update:.*?</div>',
        f'<div class="badge">Daten-Stand: <strong>{stamp}</strong><br>Auto-Update: <strong>Täglich 08:00 CET</strong></div>',
        html, count=1, flags=re.S
     )
    OUTPUT_FILE.write_text(html, encoding="utf-8")
    print(f"[{stamp}] Update abgeschlossen.")


if __name__ == "__main__":
    main()
