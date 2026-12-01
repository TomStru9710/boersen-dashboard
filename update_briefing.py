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
HISTORY_FILE = BASE_DIR / "history.json"

KNOWN_EUR_TICKERS = {
    "IE00B3YLTY66": "SPYI.DE", "IE00B6R52259": "IUSQ.DE", "IE00B4L5Y983": "EUNL.DE",
    "IE000L6ZMMC4": "FWRA.DE", "IE00B5BMR087": "SXR8.DE", "IE00B53SZB19": "SXRV.DE",
    "IE00BWBXM617": "ZPDH.DE", "LU1900066033": "CHIP.PA",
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


def get_hist(sym, period="10d"):
    try:
        h = yf.Ticker(sym).history(period=period, timeout=8)["Close"].dropna()
        return [float(x) for x in h.tolist()]
    except Exception:
        return []


def fetch_news():
    feeds = [
        ("CNBC Markets", "https://cnbc.com"),
        ("MarketWatch", "https://dowjones.io"),
        ("Yahoo Finance", "https://yahoo.com^GSPC,^IXIC&region=US&lang=en-US"),
    ]
    for src, url in feeds:
        try:
            r = requests.get(url, headers=HEADERS, timeout=6)
            if r.ok:
                out = []
                for it in ET.fromstring(r.text).findall(".//item")[:3]:
                    t = html_lib.escape(re.sub(r"<[^>]+>", "", it.findtext("title") or "").strip())
                    d = html_lib.escape(re.sub(r"<[^>]+>", "", it.findtext("description") or "").strip())[:185]
                    p = (it.findtext("pubDate") or "Heute")[:22]
                    if t:
                        out.append(f'<div class="news-item"><div class="news-meta">{src} • {p}</div><div class="news-title">{t}</div><div class="news-desc">{d or "Aktuelle Marktmeldung."}</div></div>')
                if len(out) >= 2:
                    return "".join(out)
        except Exception:
            continue
    return None


def build_hens_box(sfg):
    if sfg < 35:
        items = [
            ("Loss Aversion (Verlustaversion)", "Verluste schmerzen psychologisch rund doppelt so stark wie Gewinne",
             "Bei gedrückter Marktstimmung neigen Anleger zu emotionalen Verkäufen nahe den Tiefs – disziplinierte Sparpläne nutzen diese Schwäche antizyklisch."),
            ("Myopic Loss Aversion (Kurzsichtigkeit)", "Tägliches Kurs-Checking verstärkt das gefühlte Risiko",
             "Wer sein Depot im Stundentakt prüft, erlebt deutlich mehr rote Phasen als bei wöchentlicher Betrachtung. Feste Regeln schützen vor Aktionismus.")
        ]
    elif sfg <= 65:
        items = [
            ("Disposition Effect (Dispositions-Effekt)", "Gewinner zu früh verkaufen und Verlierer zu lange halten",
             "Im neutralen Marktumfeld lohnt sich objektives Rebalancing auf die Zielgewichtung statt Bauchgefühl bei einzelnen Depotpositionen."),
            ("Home Bias & Diversifikation", "Übergewicht bekannter Heimat- oder Lieblingswerte prüfen",
             "Globale Core-ETFs (ACWI / FTSE All-World) reduzieren Klumpenrisiken gegenüber reinen Themen- oder Einzelwetten.")
        ]
    else:
        items = [
            ("Overconfidence & Recency Bias", "Jüngste Kursgewinne werden linear in die Zukunft fortgeschrieben",
             "In Phasen hoher Gier sinkt die Risikowahrnehmung. Positionslimits einhalten und Teilgewinne konsequent absichern."),
            ("Herding (Herdenverhalten)", "Hohe Mittelzuflüsse in Trendthemen erhöhen das Rückschlagsrisiko",
             "Nicht jedem Hype hinterherlaufen – Einstiege bei überhitzten Sektoren nur gestaffelt umsetzen.")
        ]
    return "".join(f'<div class="news-item"><div class="news-meta">{m}</div><div class="news-title">{t}</div><div class="news-desc">{d}</div></div>' for m, t, d in items)


def trend_badge(vals, unit=""):
    if len(vals) < 2:
        return "—"
    now_v, prev_v = vals[-1], vals[-2]
    diff = now_v - prev_v
    arrow = "▲" if diff > 0 else ("▼" if diff < 0 else "▶")
    cls = "up" if diff > 0 else ("down" if diff < 0 else "neutral")
    first_7 = vals[0]
    t7 = "↗ Aufwärts" if now_v > first_7 * 1.003 else ("↘ Abwärts" if now_v < first_7 * 0.997 else "→ Seitwärts")
    fmt_d = f"{diff:+.2f}" if isinstance(now_v, float) and now_v < 100 else f"{diff:+.0f}"
    return f'<span class="pill {cls}">{arrow} {fmt_d}{unit}</span> <span style="font-size:.76rem;color:var(--muted)">• 7T: <strong>{t7}</strong></span>'


def main():
    html = TEMPLATE_FILE.read_text(encoding="utf-8")
    now = datetime.now(ZoneInfo("Europe/Vienna"))
    wd = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"][now.weekday()]
    date_de = f"{wd}, {now.strftime('%d.%m.%Y')}"
    stamp = f"{date_de} • {now.strftime('%H:%M CET')}"

    html = re.sub(r'(<div class="sub">).*?(</div>)', rf'\g<1><strong>{date_de}</strong> • S&amp;P 500, Nasdaq, UCITS ETFs &amp; Digital Assets • Hell-Modus\g<2>', html, count=1)

    # Historische Reihen für Trendfolge (7 Handelstage)
    sp_h = get_hist("^GSPC", "14d")[-7:]
    nq_h = get_hist("^IXIC", "14d")[-7:]
    dj_h = get_hist("^DJI", "14d")[-7:]
    vx_h = get_hist("^VIX", "14d")[-7:]
    btc_h = get_hist("BTC-USD", "14d")[-7:]

    for lbl, arr in [(r"S&amp;P 500[^<]*", sp_h), (r"Nasdaq Composite[^<]*", nq_h), (r"Dow Jones Industrial[^<]*", dj_h)]:
        if len(arr) >= 2:
            pct = ((arr[-1] - arr[-2]) / arr[-2]) * 100
            cls = "up" if pct >= 0 else "down"
            html = re.sub(rf'(<div class="kpi-label">{lbl}</div>\s*<div class="kpi-val">)[^<]+(</div>\s*<div class=")(?:up|down)(">)[^<]+(</div>)', rf"\g<1>{arr[-1]:,.2f}\g<2>{cls}\g<3>{pct:+.2f}% • Live via Yahoo\g<4>", html, count=1)

    sfg_h = [max(5, min(95, int(round(100 - (v - 12) * 3.2)))) for v in vx_h] if vx_h else [45]
    sfg = sfg_h[-1]
    sfg_lbl = "Extreme Fear" if sfg < 25 else ("Fear" if sfg < 45 else ("Neutral" if sfg <= 55 else ("Greed" if sfg <= 75 else "Extreme Greed")))
    st_cls = "st-fear" if sfg < 35 else ("st-warn" if sfg <= 65 else "st-good")
    html = re.sub(r'(Stock Fear &amp; Greed \(0–100\)</div>\s*<div class="baro-top">\s*<div class="baro-score">)\d+(</div>\s*<span class="baro-status )[^"]+(">)[^<]+(</span>.*?left:)\d+(%)', rf"\g<1>{sfg}\g<2>{st_cls}\g<3>{sfg_lbl}\g<4>{sfg}\g<5>", html, count=1, flags=re.S)

    hens_h = [max(10, min(95, 100 - x)) for x in sfg_h]
    hens = hens_h[-1]
    hens_lbl = "Verlustaversion" if hens >= 60 else ("Ausgeglichen" if hens >= 35 else "Overconfidence")
    html = re.sub(r'(Behavioral Bias • Prof\. T\. Hens \(0–100\)</div>\s*<div class="baro-top">\s*<div class="baro-score">)\d+(</div>\s*<span class="baro-status [^"]+">)[^<]+(</span>.*?left:)\d+(%)', rf"\g<1>{hens}\g<2>{hens_lbl}\g<3>{hens}\g<4>", html, count=1, flags=re.S)

    # Aktive Zone in Correlation Matrix dynamisch setzen
    active_idx = 0 if sfg < 35 else (1 if sfg <= 65 else 2)
    zones = re.findall(r'<div class="zone-box[^"]*">.*?</div>\s*</div>', html, flags=re.S)
    for i, z in enumerate(zones[:3]):
        zc = z.replace(" active-zone", "").replace('<span class="zone-pill pill-buy">Aktive Zone</span>', '<span class="zone-pill pill-buy">Fear (&lt; 35)</span>')
        if i == active_idx:
            zc = zc.replace('<div class="zone-box">', '<div class="zone-box active-zone">', 1)
            zc = re.sub(r'<span class="zone-pill [^"]+">[^<]+</span>', '<span class="zone-pill pill-buy">Aktive Zone</span>', zc, count=1)
        html = html.replace(z, zc, 1)

    # Crypto Fear & Greed (7 Tage)
    cfg_h = [15]
    try:
        r = requests.get("https://alternative.me", timeout=6)
        if r.ok:
            data_fg = r.json()["data"]
            cfg_h = [int(x["value"]) for x in reversed(data_fg)]
            fg, lbl = cfg_h[-1], data_fg["value_classification"]
            html = re.sub(r'(Crypto Fear &amp; Greed \(0–100\)</div>\s*<div class="baro-top">\s*<div class="baro-score">)\d+(</div>\s*<span class="baro-status [^"]+">)[^<]+(</span>.*?left:)\d+(%)', rf"\g<1>{fg}\g<2>{lbl}\g<3>{fg}\g<4>", html, count=1, flags=re.S)
    except Exception:
        pass

    # Trendfolge & Vortags-Vergleich Box direkt unter den Barometern einfügen
    rows_trend = []
    for name, arr, fmt, u in [
        ("S&amp;P 500", sp_h, "{:,.2f}", ""),
        ("Nasdaq Composite", nq_h, "{:,.2f}", ""),
        ("Stock Fear &amp; Greed", sfg_h, "{:d} / 100", " Pkt"),
        ("Behavioral Bias (Hens)", hens_h, "{:d} / 100", " Pkt"),
        ("Crypto Fear &amp; Greed", cfg_h, "{:d} / 100", " Pkt"),
        ("Bitcoin (BTC-USD)", btc_h, "${:,.0f}", "$"),
    ]:
        if len(arr) >= 2:
            v0 = fmt.format(arr[-1])
            v1 = fmt.format(arr[-2])
            v2 = fmt.format(arr[-3]) if len(arr) >= 3 else "—"
            rows_trend.append(f"<tr><td><strong>{name}</strong></td><td><strong>{v0}</strong></td><td>{v1}</td><td>{v2}</td><td>{trend_badge(arr, u)}</td></tr>")
    if rows_trend:
