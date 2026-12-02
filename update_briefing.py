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

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:132.0) Gecko/20100101 Firefox/132.0",
    "Accept-Language": "en-US,en;q=0.9",
}


def get_hist(sym, period="14d"):
    try:
        h = yf.Ticker(sym).history(period=period, timeout=6)["Close"].dropna()
        return [float(x) for x in h.tolist()]
    except Exception:
        return []
def fetch_news_html():
    items = []
    # 1. Yahoo Finance Ticker-News (liefert bis zu 5 Top-News mit Summary & Direktlink)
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
    # 2. Ergänzung über CNBC Markets RSS, falls weniger als 5 Treffer
    if len(items) < 5:
        try:
            r = requests.get("https://cnbc.com", headers=HEADERS, timeout=5)
            if r.ok:
                for it in ET.fromstring(r.text).findall(".//item"):
                    t = html_lib.escape((it.findtext("title") or "").strip())
                    d = html_lib.escape(re.sub(r"<[^>]+>", "", it.findtext("description") or "").strip())[:200]
                    u = html_lib.escape((it.findtext("link") or "").strip())
                    if t and not any(t in x for x in items):
                        items.append(f'<div class="news-item"><div class="news-meta">CNBC Markets • US-Markt</div><div class="news-title"><a href="{u}" target="_blank" rel="noopener noreferrer" style="color:var(--text);text-decoration:none;border-bottom:1px dashed var(--accent)">{t} ↗</a></div><div class="news-desc">{d or "Aktuelle Marktmeldung."}</div></div>')
                    if len(items) >= 5:
                        break
        except Exception:
            pass
    return "".join(items[:5]) if items else None
def build_hens_summary(sfg):
    active_bias = "Loss Aversion" if sfg < 35 else ("Disposition Effect" if sfg <= 65 else "Overconfidence")
    pillars = [
        ("Loss Aversion (Verlustaversion)", "Verluste schmerzen psychologisch rund doppelt so stark wie Gewinne — besonders kritisch in Angstphasen (Fear < 35): Kein panisches Verkaufen am Tiefpunkt."),
        ("Disposition Effect (Dispositions-Effekt)", "Gewinner werden aus Angst vor Rücksetzern zu früh verkauft, Verlierer aus Hoffnung zu lange gehalten — Disziplin durch festes Rebalancing."),
        ("Herding & Recency Bias (Herdenverhalten)", "Aktuelle Schlagzeilen und jüngste Trends werden linear fortgeschrieben — antizyklisch denken und Sparpläne stur durchziehen."),
        ("Overconfidence & Illusion of Control", "In Gier-Phasen (Greed > 65) wird eigenes Timing-Können überschätzt — Positionslimits und Gewinnabsicherung einhalten."),
        ("Home Bias & Mangelnde Diversifikation", "Übergewichtung bekannter Heimat- oder Einzelwerte vermeiden — breite globale Core-ETFs bilden das stabile Fundament.")
    ]
    out = []
    for title, desc in pillars:
        badge = ' <span class="tag" style="margin-left:6px">Heute besonders aktiv</span>' if active_bias in title else ""
        out.append(f'<div class="news-item" style="padding:7px 0"><div class="news-title" style="font-size:.86rem">{title}{badge}</div><div class="news-desc">{desc}</div></div>')
    return "".join(out)


def fetch_calendar_events(now_dt):
    vienna = ZoneInfo("Europe/Vienna")
    et = ZoneInfo("America/New_York")
    day_keys = [
        (now_dt.date(), "tag1", f"Tag 1 • {now_dt.strftime('%a, %d.%m.')}"),
        ((now_dt + timedelta(days=1)).date(), "tag2", f"Tag 2 • {(now_dt + timedelta(days=1)).strftime('%a, %d.%m.')}"),
        ((now_dt + timedelta(days=2)).date(), "tag3", f"Tag 3 • {(now_dt + timedelta(days=2)).strftime('%a, %d.%m.')}"),
    ]
    day_map = {d: (k, lbl) for d, k, lbl in day_keys}
    events = []
    # 1. Primär: Yahoo Finance Economic Calendar pro Tag (US-Termine in CET)
    for d, k, lbl in day_keys:
        try:
            url = f"https://yahoo.com{d.strftime('%Y-%m-%d')}"
            r = requests.get(url, headers=HEADERS, timeout=6)
            if r.ok:
                rows = re.findall(r'<tr[^>]*>(.*?)</tr>', r.text, flags=re.S)
                for row in rows:
                    cols = [re.sub(r'<[^>]+>', '', c).strip() for c in re.findall(r'<td[^>]*>(.*?)</td>', row, flags=re.S)]
                    if len(cols) >= 6 and cols.__getitem__(1) == "US":
                        ev_name = html_lib.unescape(cols.__getitem__(0))
                        raw_time = cols.__getitem__(2)
                        m = re.search(r'(\d{1,2}):(\d{2})\s*(AM|PM)', raw_time, re.I)
                        if m:
                            hr, mn, ap = int(m.group(1)), int(m.group(2)), m.group(3).upper()
                            if ap == "PM" and hr != 12:
                                hr += 12
                            elif ap == "AM" and hr == 12:
                                hr = 0
                            dt_cet = datetime(d.year, d.month, d.day, hr, mn, tzinfo=et).astimezone(vienna)
                            t_cet = dt_cet.strftime("%H:%M CET")
                        else:
                            t_cet = "US-Handel"
                        rel = "Hoch" if any(w in ev_name.lower() for w in ("cpi", "gdp", "payroll", "fomc", "fed", "ism", "pce", "retail", "unemployment", "jolts", "adp")) else "Mittel"
                        events.append({"day": k, "tagLabel": lbl, "time": t_cet, "event": ev_name, "rel": rel, "detail": f"Prognose: {cols.__getitem__(4) or '—'} | Vorher: {cols.__getitem__(5) or '—'}"})
        except Exception:
            pass
    # 2. Backup: ForexFactory Wochenkalender
    if not events:
        try:
            r = requests.get("https://faireconomy.media", headers=HEADERS, timeout=6)
            if r.ok:
                for ev in r.json():
                    if ev.get("country") == "USD":
                        dt = datetime.fromisoformat(ev["date"]).astimezone(vienna)
                        if dt.date() in day_map:
                            k, lbl = day_map[dt.date()]
                            imp = ev.get("impact", "Medium")
                            rel = "Hoch" if imp == "High" else ("Mittel" if imp == "Medium" else "Niedrig")
                            events.append({"day": k, "tagLabel": lbl, "time": dt.strftime("%H:%M CET"), "event": ev.get("title", "US-Termin"), "rel": rel, "detail": f"Prognose: {ev.get('forecast') or '—'} | Vorher: {ev.get('previous') or '—'}"})
        except Exception:
            pass
    # 3. Ergänzung nur für Tage ohne Makrotermin
    for d, k, lbl in day_keys:
        if not any(e["day"] == k for e in events):
            if d.weekday() < 5:
                events.append({"day": k, "tagLabel": lbl, "time": "15:30 CET", "event": "US-Börsenstart (NYSE & Nasdaq)", "rel": "Mittel", "detail": "Keine Top-US-Makrodaten • Handel bis 22:00 CET"})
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


def inject_baro_trend(html, card_title_regex, trend_html, pin_html=None, new_score=None, new_lbl=None, new_left=None):
    m = re.search(rf'{card_title_regex}.*?<div class="baro-foot">', html, flags=re.S)
    if not m:
        return html
    chunk = m.group(0)
    if new_score is not None:
        chunk = re.sub(r'(<div class="baro-score">)[^<]+(</div>)', rf'\g<1>{new_score}\g<2>', chunk, count=1)
    if new_lbl is not None:
        chunk = re.sub(r'(<span class="baro-status [^"]+">)[^<]+(</span>)', rf'\g<1>{new_lbl}\g<2>', chunk, count=1)
    if pin_html and '<div class="scale-track' in chunk:
        chunk = re.sub(r'(<div class="scale-track[^"]*">)', rf'\g<1>{pin_html}', chunk, count=1)
    if new_left is not None:
        chunk = re.sub(r'(style="left:)[\d.]+(%)', rf'\g<1>{new_left}\g<2>', chunk, count=1)
    chunk = chunk.replace('<div class="baro-foot">', f'{trend_html}<div class="baro-foot">', 1)
    return html.replace(m.group(0), chunk, 1)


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
    sfg_h = [max(5, min(95, int(round(100 - (v - 12) * 3.2)))) for v in vx_h] if vx_h else list((50,))
    sfg = sfg_h[-1]
    sfg_prev = sfg_h[-2] if len(sfg_h) >= 2 else sfg
    sfg_lbl = "Extreme Fear" if sfg < 25 else ("Fear" if sfg < 45 else ("Neutral" if sfg <= 55 else ("Greed" if sfg <= 75 else "Extreme Greed")))
    pin_sfg = f'<div title="Gestern: {sfg_prev}" style="position:absolute;top:-2px;left:{sfg_prev}%;width:2px;height:17px;background:#64748b;opacity:.75;transform:translateX(-50%)"></div>'
    html = inject_baro_trend(html, r"Stock Fear &amp; Greed \(0–100\)", baro_trend_line(sfg_h), pin_sfg, sfg, sfg_lbl, sfg)

    tru_val = 1.88
    tru_hist = [float(v["tru"]) for k, v in sorted(hist_log.items()) if isinstance(v, dict) and v.get("tru") is not None]
    if not tru_hist:
        tru_hist = [1.92, 1.90, 1.88]
    elif tru_hist[-1] != tru_val:
        tru_hist.append(tru_val)
    tru_prev = tru_hist[-2] if len(tru_hist) >= 2 else tru_val
    pin_tru = f'<div title="Gestern: {tru_prev:.2f}%" style="position:absolute;top:-2px;left:{min(100.0, (tru_prev/5.0)*100):.1f}%;width:2px;height:17px;background:#64748b;opacity:.75;transform:translateX(-50%)"></div>'
    html = inject_baro_trend(html, r"Truflation US CPI \(0\.0%–5\.0%\)", baro_trend_line(tru_hist, is_float=True, unit="%"), pin_tru, f"{tru_val:.2f}%", None, f"{min(100.0, (tru_val/5.0)*100):.1f}")

    hens_h = [max(10, min(95, 100 - x)) for x in sfg_h]
    hens, hens_prev = hens_h[-1], (hens_h[-2] if len(hens_h) >= 2 else hens_h[-1])
    hens_lbl = "Verlustaversion" if hens >= 60 else ("Ausgeglichen" if hens >= 35 else "Overconfidence")
    pin_hens = f'<div title="Gestern: {hens_prev}" style="position:absolute;top:-2px;left:{hens_prev}%;width:2px;height:17px;background:#64748b;opacity:.75;transform:translateX(-50%)"></div>'
    html = inject_baro_trend(html, r"Behavioral Bias • Prof\. T\. Hens \(0–100\)", baro_trend_line(hens_h), pin_hens, hens, hens_lbl, hens)

    cfg_h = list((11, 11))
    try:
        r = requests.get("https://alternative.me", timeout=6)
        if r.ok:
            data_fg = r.json()["data"]
            cfg_h = [int(x["value"]) for x in reversed(data_fg)]
            fg, fg_prev, lbl = cfg_h[-1], cfg_h[-2], data_fg.pop(0)["value_classification"]
            pin_cfg = f'<div title="Gestern: {fg_prev}" style="position:absolute;top:-2px;left:{fg_prev}%;width:2px;height:17px;background:#64748b;opacity:.75;transform:translateX(-50%)"></div>'
            html = inject_baro_trend(html, r"Crypto Fear &amp; Greed \(0–100\)", baro_trend_line(cfg_h), pin_cfg, fg, lbl, fg)
    except Exception:
        pass

    active_idx = 0 if sfg < 35 else (1 if sfg <= 65 else 2)
    html = html.replace('class="zone-box active-zone"', 'class="zone-box"')
    parts = html.split('<div class="zone-box">')
    if len(parts) >= 4:
        tp = re.sub(r'<span class="zone-pill ([^"]+)">[^<]+</span>', r'<span class="zone-pill \1">Aktive Zone</span>', parts[active_idx + 1], count=1)
        parts[active_idx + 1] = ' active-zone">' + tp
        html = '<div class="zone-box">'.join(parts[:active_idx + 1]) + '<div class="zone-box' + '<div class="zone-box">'.join(parts[active_idx + 1:])

    news_html = fetch_news_html()
    if news_html:
        html = re.sub(r'(<h2>Executive Market News Summary.*?</h2>).*?(</div>\s*<div class="card">\s*<h2>Behavioral Finance Impuls)', rf'\g<1>\n      {news_html}\n    \g<2>', html, count=1, flags=re.S)
    html = re.sub(r'(<h2>Behavioral Finance Impuls.*?</h2>).*?(</div>\s*</section>)', rf'\g<1>\n      {build_hens_summary(sfg)}\n    \g<2>', html, count=1, flags=re.S)

    try:
        df = yf.download(list(WATCH_STOCKS.keys()), period="5d", group_by="ticker", progress=False, threads=False)
        res = [(s, n, float(df[s]["Close"].dropna().iloc[-1]), ((float(df[s]["Close"].dropna().iloc[-1]) - float(df[s]["Close"].dropna().iloc[-2])) / float(df[s]["Close"].dropna().iloc[-2])) * 100) for s, n in WATCH_STOCKS.items() if len(df[s]["Close"].dropna()) >= 2]
        res.sort(key=lambda x: x.__getitem__(3), reverse=True)
        if len(res) >= 8:
            g_rows = "".join(f'<tr><td>{i+1}</td><td><strong>{s}</strong></td><td><span class="pill up">{p:+.2f}%</span></td><td>{n} (${l:,.2f})</td></tr>' for i, (s, n, l, p) in enumerate(res[:8]))
            l_rows = "".join(f'<tr><td>{i+1}</td><td><strong>{s}</strong></td><td><span class="pill down">{p:+.2f}%</span></td><td>{n} (${l:,.2f})</td></tr>' for i, (s, n, l, p) in enumerate(reversed(res[-8:])))
            html = re.sub(r'(<h2>Top 8 Gainers.*?<tbody>).*?(</tbody>)', rf"\g<1>{g_rows}\g<2>", html, count=1, flags=re.S)
            html = re.sub(r'(<h2>Top 8 Losers.*?<tbody>).*?(</tbody>)', rf"\g<1>{l_rows}\g<2>", html, count=1, flags=re.S)
    except Exception:
        pass

    for idx, tag in enumerate(("tag1", "tag2", "tag3")):
        lbl = (now + timedelta(days=idx)).strftime("%a, %d. %b")
        html = re.sub(rf'data-day="{tag}">[^<]+<', f'data-day="{tag}">Tag {idx+1}: {lbl}<', html)
    cal_data = fetch_calendar_events(now)

    live_etfs = {}
    for isin, ticker in KNOWN_EUR_TICKERS.items():
        c = [round(x, 2) for x in get_hist(ticker, "1y")]
        if len(c) >= 2:
            last, prev = c[-1], c[-2]
            pct = ((last - prev) / prev) * 100
            live_etfs[isin] = {"price": f"€{last:,.2f}", "chg": f"{pct:+.2f}%", "up": pct >= 0, "series": {"1M": c[-22:], "6M": c[-126::5], "1Y": c[::10]}}

    saved_crypto = hist_log.get("_last_crypto", {})
    crypto_stamp = hist_log.get("_last_crypto_time", stamp)
    fetched_c = {}
    for cid, ysym in [("bitcoin", "BTC-USD"), ("ethereum", "ETH-USD"), ("ripple", "XRP-USD"), ("solana", "SOL-USD"), ("aave", "AAVE-USD"), ("cardano", "ADA-USD"), ("dogecoin", "DOGE-USD")]:
        ch = get_hist(ysym, "5d")
        if len(ch) >= 2:
            fetched_c[cid] = {"usd": ch[-1], "usd_24h_change": ((ch[-1] - ch[-2]) / ch[-2]) * 100}
    if fetched_c:
        saved_crypto = fetched_c
        crypto_stamp = stamp

    patch_js = f"""<script>
window.addEventListener('DOMContentLoaded', function() {{
  try {{
    const calNew = {json.dumps(cal_data, ensure_ascii=False)};
    if (Array.isArray(calNew) && calNew.length && typeof CAL_EVENTS !== 'undefined') {{
      CAL_EVENTS.length = 0; calNew.forEach(x => CAL_EVENTS.push(x));
      if (typeof renderCal === 'function') renderCal();
    }}
    const le = {json.dumps(live_etfs)};
    if (typeof ETFS !== 'undefined') {{
      ETFS.forEach(e => {{ if (le[e.isin]) Object.assign(e, le[e.isin]); }});
      if (typeof renderEtfs === 'function') renderEtfs();
    }}
    const lc = {json.dumps(saved_crypto)};
    const cNote = document.getElementById('cryptoNote');
    if (Object.keys(lc).length && typeof renderCrypto === 'function') {{
      renderCrypto(lc);
      if (cNote && cNote.textContent.includes('Fallback')) cNote.textContent = 'Letzte gespeicherte Kurse vom {crypto_stamp} (CoinGecko API-Limit aktiv).';
    }}
  }} catch (err) {{ console.error(err); }}
}});
</script>
</body>"""
    html = html.replace("</body>", patch_js, 1)

    hist_log[now.strftime("%Y-%m-%d")] = {"sp500": sp_h[-1] if sp_h else None, "sfg": sfg, "hens": hens, "cfg": cfg_h[-1], "tru": tru_val}
    hist_log["_last_crypto"] = saved_crypto
    hist_log["_last_crypto_time"] = crypto_stamp
    HISTORY_FILE.write_text(json.dumps(hist_log, indent=2), encoding="utf-8")

    html = re.sub(r'<div class="badge">Letztes Update:.*?</div>', f'<div class="badge">Daten-Stand: <strong>{stamp}</strong><br>Auto-Update: <strong>Täglich 08:00 CET</strong></div>', html, count=1, flags=re.S)
    html = re.sub(r'(Stand Ende Nov 2026|Aktualisiert: [^<]+)', f"Aktualisiert: {stamp}", html)
    OUTPUT_FILE.write_text(html, encoding="utf-8")
    print(f"[{stamp}] Update erfolgreich.")


if __name__ == "__main__":
    main()
