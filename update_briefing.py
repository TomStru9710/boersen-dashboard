import html as html_lib
import json
import re
import socket
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
import yfinance as yf

socket.setdefaulttimeout(6)

BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_FILE = BASE_DIR / "template.html"
OUTPUT_FILE = BASE_DIR / "index.html"
HISTORY_FILE = BASE_DIR / "history.json"

KNOWN_EUR_TICKERS = {
    "IE00B3YLTY66": "SPYI.DE",
    "IE00B6R52259": "IUSQ.DE",
    "IE000VAHT5T0": "VGLA.DE",
    "IE00B4L5Y983": "EUNL.DE",
    "IE000L6ZMMC4": "ALLW.DE",
    "IE00B5BMR087": "SXR8.DE",
    "IE00B53SZB19": "SXRV.DE",
    "IE00BWBXM617": "ZPDH.DE",
    "LU1900066033": "CHIP.PA",
    "IE000A9G9R73": "ST4R.DE",
}

WATCH_STOCKS = {
    "NVDA": "NVIDIA", "AAPL": "Apple", "MSFT": "Microsoft", "AMZN": "Amazon",
    "META": "Meta", "GOOGL": "Alphabet", "TSLA": "Tesla", "AVGO": "Broadcom",
    "AMD": "AMD", "PLTR": "Palantir", "CRM": "Salesforce", "NFLX": "Netflix",
    "ORCL": "Oracle", "INTC": "Intel", "QCOM": "Qualcomm", "MU": "Micron",
    "SMCI": "Super Micro", "SNOW": "Snowflake", "COIN": "Coinbase", "MSTR": "Strategy"
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://nasdaq.com",
    "Referer": "https://nasdaq.com/",
}
def get_hist(sym, period="14d"):
    try:
        h = yf.Ticker(sym).history(period=period, timeout=6)["Close"].dropna()
        return [float(x) for x in h.tolist()]
    except Exception:
        return []

def fetch_truflation(hist_log):
    for url in ("https://truflation.com", "https://truflation.com"):
        try:
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
            if r.ok:
                m = re.search(r'(?:Truflation\s+(?:US\s+)?CPI|TruCPI-US)[^0-9]{0,100}(\d+\.\d{2})%', r.text, re.I | re.S)
                if m:
                    val = float(m.group(1))
                    if 0.1 <= val <= 15.0:
                        return val
        except Exception:
            pass
    prev_vals = [float(v["tru"]) for k, v in sorted(hist_log.items()) if isinstance(v, dict) and v.get("tru") is not None and float(v["tru"]) != 1.88]
    return prev_vals[-1] if prev_vals else 2.89

def fetch_stock_fng(vx_h):
    # 1. Primär: Echter CNN Fear & Greed Index
    try:
        r = requests.get(
            "https://cnn.io",
            headers={"User-Agent": "Mozilla/5.0", "Referer": "https://cnn.com"},
            timeout=6,
        )
        if r.ok:
            fg_obj = r.json().get("fear_and_greed") or {}
            score = int(round(float(fg_obj.get("score", 0))))
            prev = int(round(float(fg_obj.get("previous_close", score))))
            if 1 <= score <= 100:
                return [prev, score]
    except Exception:
        pass
    # 2. Sekundär: Kalibrierte VIX-Formel (VIX 21.67 -> Score 40 Fear)
    if vx_h:
        return [max(5, min(95, int(round(105 - v * 3.0)))) for v in vx_h]
    return [42, 40]
        
YOUNG_ISINS = {"IE000VAHT5T0", "IE000L6ZMMC4", "IE000A9G9R73"}

def fetch_etf_by_isin(isin, fallback_ticker):
    c = [round(x, 3) for x in get_hist(fallback_ticker, "1mo")]
    if len(c) >= 2:
        last, prev = c[-1], c[-2]
        pct_1d = ((last - prev) / prev) * 100
        if isin in YOUNG_ISINS:
            return last, pct_1d, None, None
        pct_1w = ((last - c[-6]) / c[-6]) * 100 if len(c) >= 6 else pct_1d
        pct_1m = ((last - c.__getitem__(0)) / c.__getitem__(0)) * 100
        return last, pct_1d, pct_1w, pct_1m
    return None
        
def fetch_news_html():
    items = []
    for sym in ("^GSPC", "SPY", "QQQ", "^DJI"):
        try:
            for n in (yf.Ticker(sym).news or [])[:6]:
                c = n.get("content") or n
                t = html_lib.escape(str(c.get("title", "")).strip())
                summary = html_lib.escape(re.sub(r"<[^>]+>", "", str(c.get("summary") or c.get("description") or "")).strip())[:210]
                src = html_lib.escape(str((c.get("provider") or {}).get("displayName", "Yahoo Finance")))
                link_obj = c.get("canonicalUrl") or c.get("clickThroughUrl") or {}
                url = link_obj.get("url") if isinstance(link_obj, dict) else (c.get("link") or f"https://yahoo.com{sym}/news")
                if t and not any(t in x for x in items):
                    desc_txt = summary + ("…" if len(summary) >= 205 else "") if summary else "Aktueller Marktbericht und Hintergrundanalyse zur Wall Street."
                    items.append(
                        f'<div class="news-item">'
                        f'<div class="news-meta">{src} • US-Markt</div>'
                        f'<div class="news-title"><a href="{html_lib.escape(str(url))}" target="_blank" rel="noopener noreferrer" style="color:var(--text);text-decoration:none;border-bottom:1px dashed var(--accent)">{t} ↗</a></div>'
                        f'<div class="news-desc">{desc_txt}</div>'
                        f'</div>'
                    )
                if len(items) >= 5:
                    return "".join(items)
        except Exception:
            continue
    return "".join(items[:5]) if items else None

def fetch_topic_news(symbols_labels, limit=5):
    items = []
    for sym, label in symbols_labels:
        try:
            for n in (yf.Ticker(sym).news or [])[:4]:
                c = n.get("content") or n
                t = html_lib.escape(str(c.get("title", "")).strip())
                summary = html_lib.escape(re.sub(r"<[^>]+>", "", str(c.get("summary") or c.get("description") or "")).strip())[:210]
                src = html_lib.escape(str((c.get("provider") or {}).get("displayName", "Yahoo Finance")))
                link_obj = c.get("canonicalUrl") or c.get("clickThroughUrl") or {}
                url = link_obj.get("url") if isinstance(link_obj, dict) else (c.get("link") or f"https://yahoo.com{sym}/news")
                if t and not any(t in x for x in items):
                    desc_txt = summary + ("…" if len(summary) >= 205 else "") if summary else "Aktueller Marktbericht und Hintergrundanalyse."
                    items.append(
                        f'<div class="news-item">'
                        f'<div class="news-meta">{src} • {label}</div>'
                        f'<div class="news-title"><a href="{html_lib.escape(str(url))}" target="_blank" rel="noopener noreferrer" style="color:var(--text);text-decoration:none;border-bottom:1px dashed var(--accent)">{t} ↗</a></div>'
                        f'<div class="news-desc">{desc_txt}</div>'
                        f'</div>'
                    )
                if len(items) >= limit:
                    return "".join(items)
        except Exception:
            continue
    return "".join(items[:limit]) if items else ""

def build_hens_summary(active_zone):
    active_bias = "Loss Aversion" if active_zone == 0 else ("Disposition Effect" if active_zone == 1 else "Overconfidence")
    pillars = [
        ("Loss Aversion (Verlustaversion)", "Verluste schmerzen psychologisch rund doppelt so stark wie Gewinne — besonders kritisch in Angstphasen: Kein panisches Verkaufen am Tiefpunkt."),
        ("Disposition Effect (Dispositions-Effekt)", "Gewinner werden aus Angst vor Rücksetzern zu früh verkauft, Verlierer aus Hoffnung zu lange gehalten — Disziplin durch festes Rebalancing."),
        ("Herding & Recency Bias (Herdenverhalten)", "Aktuelle Schlagzeilen und jüngste Trends werden linear fortgeschrieben — antizyklisch denken und Sparpläne stur durchziehen."),
        ("Overconfidence & Illusion of Control", "In Gier-Phasen mit steigender Inflation wird eigenes Timing-Können überschätzt — Positionslimits und Gewinnabsicherung einhalten."),
        ("Home Bias & Mangelnde Diversifikation", "Übergewichtung bekannter Heimat- oder Einzelwerte vermeiden — breite globale Core-ETFs bilden das stabile Fundament.")
    ]
    out = []
    for title, desc in pillars:
        badge = ' <span class="tag" style="margin-left:6px">Heute besonders aktiv</span>' if active_bias in title else ""
        out.append(f'<div class="news-item" style="padding:7px 0"><div class="news-title" style="font-size:.86rem">{title}{badge}</div><div class="news-desc">{desc}</div></div>')
    return "".join(out)

def fetch_calendar_events(now_dt):
    vienna = ZoneInfo("Europe/Vienna")
    day_keys = [
        (now_dt.date(), "tag1", f"Tag 1 • {now_dt.strftime('%a, %d.%m.')}"),
        ((now_dt + timedelta(days=1)).date(), "tag2", f"Tag 2 • {(now_dt + timedelta(days=1)).strftime('%a, %d.%m.')}"),
        ((now_dt + timedelta(days=2)).date(), "tag3", f"Tag 3 • {(now_dt + timedelta(days=2)).strftime('%a, %d.%m.')}"),
    ]
    day_map = {d: (k, lbl) for d, k, lbl in day_keys}
    events = []
    # 1. ForexFactory XML-Feed (funktioniert auf GitHub-Servern ohne API-Key)
    try:
        r = requests.get("https://faireconomy.media", headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
        if r.ok and "<event>" in r.text:
            root = ET.fromstring(r.text)
            for ev in root.findall(".//event"):
                if (ev.findtext("country") or "").strip() != "USD":
                    continue
                d_str = (ev.findtext("date") or "").strip()
                t_str = (ev.findtext("time") or "").strip()
                m_d = re.match(r'(\d{2})-(\d{2})-(\d{4})', d_str)
                if not m_d:
                    continue
                ev_date = datetime(int(m_d.group(3)), int(m_d.group(1)), int(m_d.group(2))).date()
                if ev_date in day_map:
                    k, lbl = day_map[ev_date]
                    m_t = re.match(r'(\d{1,2}):(\d{2})(am|pm)', t_str, re.I)
                    if m_t:
                        hr, mn, ap = int(m_t.group(1)), int(m_t.group(2)), m_t.group(3).lower()
                        if ap == "pm" and hr != 12:
                            hr += 12
                        elif ap == "am" and hr == 12:
                            hr = 0
                        t_cet = datetime(ev_date.year, ev_date.month, ev_date.day, hr, mn, tzinfo=ZoneInfo("UTC")).astimezone(vienna).strftime("%H:%M CET")
                    else:
                        t_cet = "US-Handel"
                    imp = (ev.findtext("impact") or "Medium").strip()
                    rel = "Hoch" if imp == "High" else ("Mittel" if imp == "Medium" else "Niedrig")
                    fc = (ev.findtext("forecast") or "—").strip() or "—"
                    pr = (ev.findtext("previous") or "—").strip() or "—"
                    events.append({"day": k, "tagLabel": lbl, "time": t_cet, "event": (ev.findtext("title") or "US-Termin").strip(), "rel": rel, "detail": f"Prognose: {fc} | Vorher: {pr}"})
    except Exception:
        pass
    # 2. Regelbasierte US-Makrotermine als verlässlicher Fallback für jeden Handelstag
    for d, k, lbl in day_keys:
        if not any(e["day"] == k for e in events):
            wd = d.weekday()
            if wd == 0:
                events.append({"day": k, "tagLabel": lbl, "time": "16:00 CET", "event": "US ISM Manufacturing / Bauausgaben", "rel": "Hoch", "detail": "Frühindikator US-Industrie • US-Börse 15:30–22:00 CET"})
            elif wd == 1:
                events.append({"day": k, "tagLabel": lbl, "time": "16:00 CET", "event": "US JOLTS Offene Stellen / Industrieaufträge", "rel": "Mittel", "detail": "Arbeitsmarkt-Nachfrage • US-Börse 15:30–22:00 CET"})
            elif wd == 2:
                events.append({"day": k, "tagLabel": lbl, "time": "14:15 CET", "event": "US ADP Beschäftigungsänderung & ISM Services", "rel": "Hoch", "detail": "Vorgeschmack auf US-Arbeitsmarkt (14:15 & 16:00 CET)"})
            elif wd == 3:
                events.append({"day": k, "tagLabel": lbl, "time": "14:30 CET", "event": "US Erstanträge Arbeitslosenhilfe (Initial Claims)", "rel": "Hoch", "detail": "Wöchentlicher Arbeitsmarkt-Puls • 16:00 CET Fed-Reden"})
            elif wd == 4:
                is_nfp = d.day <= 7
                events.append({"day": k, "tagLabel": lbl, "time": "14:30 CET", "event": "US Non-Farm Payrolls & Arbeitslosenquote" if is_nfp else "US Erzeugerpreise (PPI) / Uni Michigan Sentiment", "rel": "Hoch", "detail": "Wichtigster US-Makroimpuls der Woche • US-Börse bis 22:00 CET"})
            else:
                events.append({"day": k, "tagLabel": lbl, "time": "Wochenende", "event": "US-Aktienmärkte geschlossen", "rel": "Niedrig", "detail": "Krypto-Märkte 24/7 aktiv"})
    return events


def baro_trend_line(vals, is_float=False, unit=" Pkt"):
    if len(vals) < 2:
        return ""
    v0, v1, vf = vals[-1], vals[-2], vals.__getitem__(0)
    diff = v0 - v1
    arrow = "▲" if diff > 0 else ("▼" if diff < 0 else "▶")
    t7 = "↗ Aufwärts" if v0 > vf else ("↘ Abwärts" if v0 < vf else "→ Seitwärts")
    if is_float:
        return f'<div style="font-size:.74rem;font-weight:600;color:var(--text);margin-top:6px">{arrow} {diff:+.2f}{unit} vs. Gestern ({v1:.2f}{unit}) • 7T: {t7}</div>'
    return f'<div style="font-size:.74rem;font-weight:600;color:var(--text);margin-top:6px">{arrow} {int(diff):+d}{unit} vs. Gestern ({int(v1)}) • 7T: {t7}</div>'

def update_baro_cards(html, specs):
    parts = html.split('<div class="card baro-card">')
    for idx, spec in enumerate(specs):
        if idx + 1 >= len(parts):
            break
        c = parts[idx + 1]
        if spec.get("score") is not None:
            c = re.sub(r'(<div class="baro-score">)[^<]+(</div>)', rf'\g<1>{spec["score"]}\g<2>', c, count=1)
        if spec.get("label") is not None:
            c = re.sub(r'(<span class="baro-status [^"]+">)[^<]+(</span>)', rf'\g<1>{spec["label"]}\g<2>', c, count=1)
        if spec.get("pin") and '<div class="scale-track' in c:
            c = re.sub(r'(<div class="scale-track[^"]*">)', rf'\g<1>{spec["pin"]}', c, count=1)
        if spec.get("left") is not None:
            c = re.sub(r'(style="left:)[\d.]+(%)', rf'\g<1>{spec["left"]}\g<2>', c, count=1)
        if spec.get("trend"):
            c = re.sub(r'(<div class="scale-ticks">.*?</div>\s*</div>)', rf'\g<1>{spec["trend"]}', c, count=1, flags=re.S)
        parts[idx + 1] = c
    return '<div class="card baro-card">'.join(parts)

def main():
    html = TEMPLATE_FILE.read_text(encoding="utf-8")
    now = datetime.now(ZoneInfo("Europe/Vienna"))
    wd = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"][now.weekday()]
    date_de = f"{wd}, {now.strftime('%d.%m.%Y')}"
    stamp = f"{date_de} • {now.strftime('%H:%M CET')}"

    hist_log = json.loads(HISTORY_FILE.read_text(encoding="utf-8")) if HISTORY_FILE.exists() else {}

    html = re.sub(
        r'(<div class="sub">).*?(</div>)',
        rf'\g<1><strong>{date_de}</strong> • S&amp;P 500, Nasdaq, UCITS ETFs &amp; Digital Assets • Hell-Modus\g<2>',
        html, count=1
    )

    sp_h = get_hist("^GSPC", "14d")[-7:]
    nq_h = get_hist("^IXIC", "14d")[-7:]
    dj_h = get_hist("^DJI", "14d")[-7:]
    vx_h = get_hist("^VIX", "14d")[-7:]

    for lbl, arr in [(r"S&amp;P 500[^<]*", sp_h), (r"Nasdaq Composite[^<]*", nq_h), (r"Dow Jones Industrial[^<]*", dj_h)]:
        if len(arr) >= 2:
            pct = ((arr[-1] - arr[-2]) / arr[-2]) * 100
            t7 = "↗" if arr[-1] > arr.__getitem__(0) else "↘"
            cls = "up" if pct >= 0 else "down"
            info_txt = f"{pct:+.2f}% (Gestern: {arr[-2]:,.2f}) • 7T: {t7}"
            html = re.sub(
                rf'(<div class="kpi-label">{lbl}</div>\s*<div class="kpi-val">)[^<]+(</div>\s*<div class=")(?:up|down)(">)[^<]+(</div>)',
                rf"\g<1>{arr[-1]:,.2f}\g<2>{cls}\g<3>{info_txt}\g<4>",
                html, count=1
            )
   
    sfg_h = fetch_stock_fng(vx_h)
    sfg = sfg_h[-1]
    sfg_prev = sfg_h[-2] if len(sfg_h) >= 2 else sfg
    sfg_lbl = "Extreme Fear" if sfg < 25 else ("Fear" if sfg < 45 else ("Neutral" if sfg <= 55 else ("Greed" if sfg <= 75 else "Extreme Greed")))
    pin_sfg = f'<div title="Gestern: {sfg_prev}" style="position:absolute;top:-2px;left:{sfg_prev}%;width:2px;height:17px;background:#64748b;opacity:.75;transform:translateX(-50%)"></div>'

    tru_val = fetch_truflation(hist_log)
    tru_hist = [float(v["tru"]) for k, v in sorted(hist_log.items()) if isinstance(v, dict) and v.get("tru") is not None and float(v["tru"]) != 1.88]
    if tru_hist and tru_hist[-1] != tru_val:
        tru_hist.append(tru_val)
    if len(tru_hist) < 2:
        tru_hist = [tru_val, tru_val]
    tru_prev = tru_hist[-2]
    tru_left = f"{min(100.0, (tru_val / 5.0) * 100):.1f}"
    tru_lbl = "Niedrig (< 2%)" if tru_val < 2.0 else ("Moderat" if tru_val <= 3.0 else "Erhöht (> 3%)")
    pin_tru = f'<div title="Gestern: {tru_prev:.2f}%" style="position:absolute;top:-2px;left:{min(100.0, (tru_prev / 5.0) * 100):.1f}%;width:2px;height:17px;background:#64748b;opacity:.75;transform:translateX(-50%)"></div>'

    kpi_tru_cls = "up" if tru_val <= 2.0 else "down"
    kpi_tru_txt = "Unter 2.0%-Zielmarke" if tru_val <= 2.0 else f"Über 2.0%-Zielmarke (+{tru_val - 2.0:.2f}%)"
    html = re.sub(
        r'(<div class="kpi-label">Truflation US CPI \(Echtzeit\)</div>\s*<div class="kpi-val">)[^<]+(</div>\s*<div class=")(?:up|down)(">)[^<]+(</div>)',
        rf'\g<1>{tru_val:.2f}%\g<2>{kpi_tru_cls}\g<3>{kpi_tru_txt}\g<4>',
        html, count=1
    )

    hens_h = [max(10, min(95, 100 - x)) for x in sfg_h]
    hens, hens_prev = hens_h[-1], (hens_h[-2] if len(hens_h) >= 2 else hens_h[-1])
    hens_lbl = "Verlustaversion" if hens >= 60 else ("Ausgeglichen" if hens >= 35 else "Overconfidence")
    pin_hens = f'<div title="Gestern: {hens_prev}" style="position:absolute;top:-2px;left:{hens_prev}%;width:2px;height:17px;background:#64748b;opacity:.75;transform:translateX(-50%)"></div>'

    cfg_h = [10, 8]
    cfg_lbl = "Extreme Fear"
    try:
        r = requests.get("https://alternative.me", headers={"Cache-Control": "no-cache"}, timeout=6)
        if r.ok:
            data_fg = r.json()["data"]
            cfg_h = [int(x["value"]) for x in reversed(data_fg)]
            cfg_lbl = data_fg.pop(0)["value_classification"]
    except Exception:
        pass
    fg, fg_prev = cfg_h[-1], (cfg_h[-2] if len(cfg_h) >= 2 else cfg_h[-1])
    pin_cfg = f'<div title="Gestern: {fg_prev}" style="position:absolute;top:-2px;left:{fg_prev}%;width:2px;height:17px;background:#64748b;opacity:.75;transform:translateX(-50%)"></div>'

    html = update_baro_cards(html, [
        {"score": sfg, "label": sfg_lbl, "pin": pin_sfg, "left": sfg, "trend": baro_trend_line(sfg_h)},
        {"score": f"{tru_val:.2f}%", "label": tru_lbl, "pin": pin_tru, "left": tru_left, "trend": baro_trend_line(tru_hist, is_float=True, unit="%")},
        {"score": hens, "label": hens_lbl, "pin": pin_hens, "left": hens, "trend": baro_trend_line(hens_h)},
        {"score": fg, "label": cfg_lbl, "pin": pin_cfg, "left": fg, "trend": baro_trend_line(cfg_h)},
    ])

    # Multi-Faktor-Matrix: Kaufen (0), Halten & Rebalancing (1), Verkaufen (2)
    is_rebound = len(sp_h) >= 4 and sp_h[-1] > sp_h[-2] and sp_h[-1] < max(sp_h)
    if sfg < 30 and tru_val <= 2.5:
        active_idx = 0
    elif sfg > 75 and tru_val > 2.6:
        active_idx = 2
    else:
        active_idx = 1

    html = html.replace('class="zone-box active-zone"', 'class="zone-box"').replace('>Aktive Zone</span>', '>Fear (&lt; 35)</span>')
    parts = html.split('<div class="zone-box">')
    if len(parts) >= 4:
        tp = re.sub(r'<span class="zone-pill ([^"]+)">[^<]+</span>', r'<span class="zone-pill \1">Aktive Zone</span>', parts[active_idx + 1], count=1)
        parts[active_idx + 1] = ' active-zone">' + tp
        html = '<div class="zone-box">'.join(parts[:active_idx + 1]) + '<div class="zone-box' + '<div class="zone-box">'.join(parts[active_idx + 1:])

    html = html.replace(
        "Extreme Fear (&lt; 25) + hohe Verlustaversion + Truflation unter 2.5%.",
        "<strong>Extreme Fear (&lt; 25)</strong> + <strong>hohe Verlustaversion</strong> + <strong>Truflation unter 2.5%</strong>.",
        1,
    )
    html = html.replace(
        "Ausgeglichene Stimmung + stabile Inflation (~2.0%–2.6%).",
        "<strong>Neutrale bis leicht ängstliche Stimmung (25–75)</strong> + <strong>Inflation 2.5%–3.0%</strong>.",
        1,
    )
    html = html.replace(
        "Extreme Greed (&gt; 75) + Overconfidence + steigende Inflation.",
        "<strong>Extreme Greed (&gt; 75)</strong> + <strong>Overconfidence</strong> + <strong>steigende Inflation (&gt; 3.0%)</strong>.",
        1,
    )
    
    news_html = fetch_news_html()
    if news_html:
        html = re.sub(r'(<h2>Executive Market News Summary.*?</h2>).*?(</div>\s*<div class="card">\s*<h2>Behavioral Finance Impuls)', rf'\g<1>\n      {news_html}\n    \g<2>', html, count=1, flags=re.S)
    html = re.sub(r'(<h2>Behavioral Finance Impuls.*?</h2>).*?(</div>\s*</section>)', rf'\g<1>\n      {build_hens_summary(active_idx)}\n    \g<2>', html, count=1, flags=re.S)

    res = []
    for s, n in WATCH_STOCKS.items():
        ch_s = get_hist(s, "5d")
        if len(ch_s) >= 2:
            last_s, prev_s = ch_s[-1], ch_s[-2]
            pct_s = ((last_s - prev_s) / prev_s) * 100
            res.append((s, n, last_s, pct_s))

    movers_stamp = stamp
    if len(res) >= 8:
        res.sort(key=lambda x: x.__getitem__(3), reverse=True)
        g_rows = "".join(f'<tr><td>{i+1}</td><td><strong>{s}</strong></td><td><span class="pill up">{p:+.2f}%</span></td><td>{n} (${l:,.2f})</td></tr>' for i, (s, n, l, p) in enumerate(res[:8]))
        l_rows = "".join(f'<tr><td>{i+1}</td><td><strong>{s}</strong></td><td><span class="pill down">{p:+.2f}%</span></td><td>{n} (${l:,.2f})</td></tr>' for i, (s, n, l, p) in enumerate(reversed(res[-8:])))
        hist_log["_last_movers"] = {"g": g_rows, "l": l_rows, "time": stamp}
    elif isinstance(hist_log.get("_last_movers"), dict):
        g_rows = hist_log["_last_movers"].get("g", "")
        l_rows = hist_log["_last_movers"].get("l", "")
        movers_stamp = hist_log["_last_movers"].get("time", stamp)
    else:
        g_rows, l_rows = "", ""

    if g_rows and l_rows:
        html = re.sub(
            r'(<h2>Top 8 Gainers \(US-Markt\))(.*?<tbody>).*?(</tbody>)',
            rf'\g<1> <span style="font-size:.75rem;font-weight:500;color:var(--subtle)">• Stand: {movers_stamp}</span>\g<2>{g_rows}\g<3>',
            html, count=1, flags=re.S
        )
        html = re.sub(
            r'(<h2>Top 8 Losers \(US-Markt\))(.*?<tbody>).*?(</tbody>)',
            rf'\g<1> <span style="font-size:.75rem;font-weight:500;color:var(--subtle)">• Stand: {movers_stamp}</span>\g<2>{l_rows}\g<3>',
            html, count=1, flags=re.S
        )

    for idx, tag in enumerate(("tag1", "tag2", "tag3")):
        lbl = (now + timedelta(days=idx)).strftime("%a, %d. %b")
        html = re.sub(rf'data-day="{tag}">[^<]+<', f'data-day="{tag}">Tag {idx+1}: {lbl}<', html)
    cal_data = fetch_calendar_events(now)

    live_etfs = {}
    for isin, ticker in KNOWN_EUR_TICKERS.items():
        c_chart = [round(x, 3) for x in get_hist(ticker, "1y")]
        if len(c_chart) >= 2:
            last, prev = c_chart[-1], c_chart[-2]
            pct = ((last - prev) / prev) * 100
            trend_str = "Perioden-Chart: siehe Onvista / justETF"
            c_2 = [round(x, 2) for x in c_chart]
            live_etfs[isin] = {
                "price": f"€{last:,.2f}",
                "chg": f"{pct:+.2f}%",
                "trend": trend_str,
                "up": pct >= 0,
                "series": {
                    "1M": c_2[-22:] if len(c_2) >= 22 else c_2,
                    "6M": c_2[-126::5] if len(c_2) >= 10 else c_2,
                    "1Y": c_2[::10] if len(c_2) >= 20 else c_2,
                },
            }
            
    saved_crypto = hist_log.get("_last_crypto", {})
    crypto_stamp = hist_log.get("_last_crypto_time", stamp)
    fetched_c = {}
    
    for cid, ysym in [("bitcoin", "BTC-USD"), ("ethereum", "ETH-USD"), ("ripple", "XRP-USD"), ("solana", "SOL-USD"), ("aave", "AAVE-USD"), ("cardano", "ADA-USD"), ("dogecoin", "DOGE-USD")]:
        ch = get_hist(ysym, "10d")
        if len(ch) >= 2:
            p24 = ((ch[-1] - ch[-2]) / ch[-2]) * 100
            p7 = ((ch[-1] - ch[0]) / ch[0]) * 100
            a7 = "↗ Aufwärts" if p7 > 1.0 else ("↘ Abwärts" if p7 < -1.0 else "→ Seitwärts")
            fetched_c[cid] = {"usd": ch[-1], "usd_24h_change": p24, "trend_txt": f"7T: {p7:+.1f}% ({a7})"}
    if fetched_c:
        saved_crypto = fetched_c
        crypto_stamp = stamp

    payload = json.dumps({"cal": cal_data, "etfs": live_etfs, "crypto": saved_crypto, "cStamp": crypto_stamp}, ensure_ascii=False)
    patch_js = (
        "<script>window.addEventListener('DOMContentLoaded',function(){"
        "var D=" + payload + ";"
        "if(D.cal&&D.cal.length&&typeof CAL_EVENTS!=='undefined'){CAL_EVENTS.length=0;D.cal.forEach(function(x){CAL_EVENTS.push(x);});if(typeof renderCal==='function')renderCal();}"
        "if(typeof ETFS!=='undefined'){ETFS.forEach(function(e){var d=D.etfs[e.isin];if(d){e.price=d.price;e.chg=d.chg;e.up=d.up;e.trend=d.trend;e.series=d.series;if(Array.isArray(e.pts))e.pts=d.series['1M'];if(Array.isArray(e.hist))e.hist=d.series['1M'];if(Array.isArray(e.data))e.data=d.series['1M'];}});if(typeof renderEtfs==='function')renderEtfs();document.querySelectorAll('#etfBody tr').forEach(function(tr){var ie=tr.querySelector('.isin'),pl=tr.querySelector('.pill'),d=ie?D.etfs[ie.textContent.trim()]:null;if(d&&pl&&d.trend)pl.insertAdjacentHTML('afterend','<div style=\"font-size:.71rem;color:var(--muted);margin-top:3px;white-space:nowrap\">'+d.trend+'</div>');});}"
        "if(D.crypto&&Object.keys(D.crypto).length&&typeof renderCrypto==='function'){renderCrypto(D.crypto);var cn=document.getElementById('cryptoNote');if(cn&&cn.textContent.includes('Fallback'))cn.textContent='Letzte gespeicherte Kurse vom '+D.cStamp+' (CoinGecko API-Limit aktiv).';var ids=['bitcoin','ethereum','ripple','solana','aave','cardano','dogecoin'];document.querySelectorAll('#cryptoBody tr').forEach(function(tr,i){var pl=tr.querySelector('.pill'),it=D.crypto[ids[i]];if(pl&&it&&it.trend_txt)pl.insertAdjacentHTML('afterend','<div style=\"font-size:.71rem;color:var(--muted);margin-top:3px;white-space:nowrap\">'+it.trend_txt+'</div>');});}"
        "});</script></body>"
    )
    etf_news = fetch_topic_news([("IWDA.AS", "Global ETFs"), ("SPY", "S&P 500 ETF"), ("QQQ", "Nasdaq ETF"), ("VOO", "Index-Fonds")], 5)
    crypto_news = fetch_topic_news([("BTC-USD", "Bitcoin"), ("ETH-USD", "Ethereum"), ("SOL-USD", "Altcoins"), ("XRP-USD", "Digital Assets")], 5)
    if etf_news:
        etf_box = f'<div style="margin-top:18px;padding-top:14px;border-top:1px solid var(--border)"><div style="font-weight:700;font-size:.92rem;margin-bottom:8px">Top 5 ETF-News &amp; Fondstrends</div>{etf_news}</div>'
        html = re.sub(r'(<tbody id="etfBody">.*?</table>\s*</div>)', rf'\g<1>{etf_box}', html, count=1, flags=re.S)
    if crypto_news:
        crypto_box = f'<div style="margin-top:18px;padding-top:14px;border-top:1px solid var(--border)"><div style="font-weight:700;font-size:.92rem;margin-bottom:8px">Top 5 Krypto-News &amp; Kurstreiber</div>{crypto_news}</div>'
        html = re.sub(r'(<tbody id="cryptoBody">.*?</table>\s*</div>)', rf'\g<1>{crypto_box}', html, count=1, flags=re.S)
    html = html.replace("</body>", patch_js, 1)

    hist_log[now.strftime("%Y-%m-%d")] = {"sp500": sp_h[-1] if sp_h else None, "sfg": sfg, "hens": hens, "cfg": cfg_h[-1], "tru": tru_val}
    hist_log["_last_crypto"] = saved_crypto
    hist_log["_last_crypto_time"] = crypto_stamp
    HISTORY_FILE.write_text(json.dumps(hist_log, indent=2), encoding="utf-8")

    html = re.sub(r'<button[^>]*onclick="refreshAll\(\)"[^>]*>.*?</button>', '', html, count=1, flags=re.S)
    html = re.sub(r'<div class="badge">Letztes Update:.*?</div>', f'<div class="badge">Daten-Stand: <strong>{stamp}</strong><br>Auto-Update: <strong>Täglich 08:00 CET</strong></div>', html, count=1, flags=re.S)
    html = re.sub(r'(Stand Ende Nov 2026|Aktualisiert: [^<]+)', f"Aktualisiert: {stamp}", html)
    OUTPUT_FILE.write_text(html, encoding="utf-8")
    print(f"[{stamp}] Update erfolgreich.")


if __name__ == "__main__":
    main()
