"""Visual building blocks for the ThreeWay dashboard.

Everything here returns HTML strings, so app.py stays focused on behaviour
and this file stays focused on looks. No Streamlit import on purpose: these
functions can be previewed in any browser.
"""

import html
import math
import numbers

from pandas.api.types import is_numeric_dtype as pd_is_numeric

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700;800&family=Geist+Mono:wght@400;500&display=swap');

:root {
  --bg: #08090c;
  --panel: #0e1015;
  --inner: #14171e;
  --line: #1f232c;
  --line-strong: #2c313c;
  --text: #eef0f5;
  --soft: #b4b9c6;
  --dim: #7e8494;
  --accent: #9db4ff;
  --accent-soft: rgba(157, 180, 255, 0.12);
  --ok: #6ee7b7;
  --ok-soft: #0d2a21;
  --warn: #f5c65a;
  --warn-soft: #30240b;
  --bad: #ff8a9b;
  --bad-soft: #35121b;
  --sans: 'Geist', ui-sans-serif, system-ui, sans-serif;
  --mono: 'Geist Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
}

/* ---------- page ---------- */
.stApp { background: var(--bg); color: var(--text); }
.stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea,
.stApp button, .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp td, .stApp th {
  font-family: var(--sans) !important;
}
header[data-testid="stHeader"] { background: transparent; }
#MainMenu, footer, [data-testid="stDecoration"] { display: none; }
.block-container, [data-testid="stMainBlockContainer"] {
  max-width: 1180px; padding-top: 1.6rem; padding-bottom: 4rem;
}

/* ---------- native widgets ---------- */
.stButton > button, [data-testid^="stBaseButton"] {
  border-radius: 999px !important;
  background: var(--inner) !important;
  border: 1px solid var(--line-strong) !important;
  color: var(--text) !important;
  font-weight: 600 !important;
  padding: 0.55rem 1.25rem !important;
  transition: background 0.15s ease, border-color 0.15s ease;
}
.stButton > button:hover, [data-testid^="stBaseButton"]:hover {
  border-color: var(--accent) !important;
}
.stButton > button[kind="primary"], [data-testid="stBaseButton-primary"] {
  background: var(--text) !important; color: var(--bg) !important; border-color: var(--text) !important;
}
.stButton > button[kind="primary"] p, [data-testid="stBaseButton-primary"] p { color: var(--bg) !important; }
.stButton > button:disabled { opacity: 0.4; }

[data-testid="stFileUploaderDropzone"] {
  background: var(--inner); border: 1px dashed var(--line-strong); border-radius: 14px;
}
[data-testid="stFileUploaderDropzone"]:hover { border-color: var(--accent); }

/* Tabs as a pill switch. Matched by ARIA role so it survives Streamlit
   versions that rename their internal tab classes. */
.stTabs [role="tablist"] {
  gap: 0.3rem !important; background: var(--panel) !important; border: 1px solid var(--line) !important;
  border-radius: 999px !important; padding: 0.3rem !important; width: fit-content !important;
  box-shadow: none !important; margin-bottom: 1rem;
}
.stTabs [role="tab"] {
  border-radius: 999px !important; padding: 0.45rem 1.15rem !important; height: auto !important;
  min-height: 0 !important; margin: 0 !important; background: transparent !important;
  border: none !important; box-shadow: none !important;
}
.stTabs [role="tab"] p { font-weight: 600 !important; color: var(--soft) !important; margin: 0 !important; }
.stTabs [role="tab"]:hover p { color: var(--text) !important; }
.stTabs [role="tab"][aria-selected="true"] { background: var(--text) !important; }
.stTabs [role="tab"][aria-selected="true"] p { color: var(--bg) !important; }
/* the sliding underline and the full-width rule under the tabs */
.stTabs [role="tablist"] > div:empty,
.stTabs [role="tablist"] ~ div:empty,
.stTabs [data-baseweb="tab-highlight"],
.stTabs [data-baseweb="tab-border"] { display: none !important; }

.stTextInput input, .stTextArea textarea {
  background: var(--inner) !important; border-radius: 10px !important; color: var(--text) !important;
}
[data-testid="stProgress"] > div > div { background: var(--line); }

/* cards built with st.container(key="card_...") */
[class*="st-key-card"] {
  background: var(--panel); border: 1px solid var(--line); border-radius: 18px;
  padding: 1.4rem 1.5rem 1.2rem;
}
[class*="st-key-panel"] {
  background: var(--panel); border: 1px solid var(--line); border-radius: 18px;
  padding: 1.4rem 1.5rem;
}

/* ---------- custom pieces ---------- */
.tw-top { display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap; margin-bottom: 1.2rem; }
.tw-brand { display: flex; align-items: center; font-weight: 800; font-size: 1.45rem; letter-spacing: -0.03em; color: var(--text); }
.tw-brand span { color: var(--accent); }
.tw-brand .mark {
  display: inline-grid; place-items: center; width: 1.9rem; height: 1.9rem; margin-right: 0.55rem;
  border-radius: 9px; background: var(--accent); color: var(--bg); font-size: 0.95rem;
}

.tw-pill {
  display: inline-flex; align-items: center; gap: 0.45rem; border-radius: 999px;
  padding: 0.32rem 0.8rem; font: 500 0.72rem/1 var(--mono); letter-spacing: 0.04em; text-transform: uppercase;
  border: 1px solid var(--line-strong); color: var(--soft); background: var(--panel); white-space: nowrap;
}
.tw-pill i { width: 7px; height: 7px; border-radius: 50%; background: currentColor; display: inline-block; }
.tw-ok   { color: var(--ok);   background: var(--ok-soft);   border-color: transparent; }
.tw-warn { color: var(--warn); background: var(--warn-soft); border-color: transparent; }
.tw-bad  { color: var(--bad);  background: var(--bad-soft);  border-color: transparent; }

.tw-hero {
  display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); gap: 2rem; align-items: center;
  background: var(--panel); border: 1px solid var(--line); border-radius: 22px; padding: 2.4rem 2.4rem;
  margin-bottom: 1.4rem;
}
.tw-kicker { font: 500 0.74rem/1 var(--mono); letter-spacing: 0.14em; text-transform: uppercase; color: var(--accent); margin-bottom: 1rem; }
.tw-hero h1 {
  font-weight: 800 !important; font-size: clamp(2rem, 4.2vw, 3.1rem) !important; line-height: 1.04 !important;
  letter-spacing: -0.035em; margin: 0 0 1rem 0 !important; padding: 0 !important; color: var(--text);
}
.tw-hero p { color: var(--soft); font-size: 1.02rem; line-height: 1.6; margin: 0; max-width: 36rem; }

.tw-flow { background: var(--bg); border: 1px solid var(--line); border-radius: 16px; padding: 1.2rem; }
.tw-flow-head { font: 400 0.72rem/1 var(--mono); color: var(--dim); margin-bottom: 1rem; }
.tw-flow-row { display: flex; align-items: center; gap: 0.5rem; }
.tw-doc {
  flex: 1; text-align: center; border-radius: 12px; padding: 0.85rem 0.4rem; background: var(--inner);
  border: 1px solid var(--line-strong);
}
.tw-doc b { display: block; font-size: 0.92rem; color: var(--text); }
.tw-doc small { font: 400 0.68rem/1.3 var(--mono); color: var(--dim); }
.tw-doc.on { border-color: var(--accent); background: var(--accent-soft); }
.tw-link { width: 1.3rem; height: 2px; background: var(--accent); flex: none; }
.tw-flow-foot { display: flex; gap: 0.4rem; flex-wrap: wrap; margin-top: 1rem; }

.tw-section-label { font: 500 0.72rem/1 var(--mono); letter-spacing: 0.14em; text-transform: uppercase; color: var(--accent); margin: 0 0 0.5rem 0; }
.tw-section-title { font-weight: 700; font-size: 1.35rem; letter-spacing: -0.02em; color: var(--text); margin: 0 0 0.3rem 0; }
.tw-section-sub { color: var(--dim); font-size: 0.92rem; margin: 0 0 1rem 0; }

.tw-files { display: flex; flex-wrap: wrap; gap: 0.4rem; margin-top: 0.6rem; }
.tw-file { font: 400 0.74rem/1 var(--mono); color: var(--soft); background: var(--inner); border: 1px solid var(--line); border-radius: 8px; padding: 0.4rem 0.6rem; }

.tw-stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 0.75rem; margin: 0.4rem 0 1.2rem; }
.tw-stat { background: var(--panel); border: 1px solid var(--line); border-radius: 16px; padding: 1rem 1.1rem; }
.tw-stat .k { font: 500 0.68rem/1 var(--mono); letter-spacing: 0.12em; text-transform: uppercase; color: var(--dim); }
.tw-stat .v { font-weight: 700; font-size: 1.6rem; letter-spacing: -0.02em; margin-top: 0.55rem; color: var(--text); }
.tw-stat.ok .v { color: var(--ok); } .tw-stat.warn .v { color: var(--warn); } .tw-stat.bad .v { color: var(--bad); }

.tw-card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 1rem; flex-wrap: wrap; }
.tw-card-file { font: 400 0.72rem/1 var(--mono); color: var(--dim); margin-bottom: 0.45rem; }
.tw-card-vendor { font-weight: 700; font-size: 1.4rem; letter-spacing: -0.02em; color: var(--text); line-height: 1.2; }

.tw-meta { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 0.6rem; margin: 1.1rem 0; }
.tw-meta > div { background: var(--inner); border: 1px solid var(--line); border-radius: 12px; padding: 0.7rem 0.85rem; min-width: 0; }
.tw-meta .k { font: 500 0.64rem/1 var(--mono); letter-spacing: 0.12em; text-transform: uppercase; color: var(--dim); }
.tw-meta .v { font-weight: 600; font-size: 1.02rem; margin-top: 0.45rem; color: var(--text); overflow-wrap: anywhere; }
.tw-meta .v.ok { color: var(--ok); } .tw-meta .v.warn { color: var(--warn); }

.tw-verdict { border-radius: 12px; padding: 0.9rem 1rem; margin-bottom: 1rem; line-height: 1.55; font-size: 0.95rem; border-left: 3px solid; }
.tw-verdict b { font: 500 0.72rem/1 var(--mono); letter-spacing: 0.1em; text-transform: uppercase; display: block; margin-bottom: 0.4rem; }
.tw-verdict.ok { background: var(--ok-soft); border-color: var(--ok); color: #cdf5e6; }
.tw-verdict.warn { background: var(--warn-soft); border-color: var(--warn); color: #f8e6bd; }
.tw-verdict.bad { background: var(--bad-soft); border-color: var(--bad); color: #ffd3da; }
.tw-verdict.ok b { color: var(--ok); } .tw-verdict.warn b { color: var(--warn); } .tw-verdict.bad b { color: var(--bad); }

.tw-table-wrap { border: 1px solid var(--line); border-radius: 14px; overflow-x: auto; }
table.tw-table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
.tw-table th {
  font: 500 0.66rem/1 var(--mono) !important; letter-spacing: 0.12em; text-transform: uppercase; color: var(--dim);
  text-align: left; padding: 0.8rem 0.9rem; background: var(--inner); border-bottom: 1px solid var(--line); white-space: nowrap;
}
.tw-table td { padding: 0.75rem 0.9rem; border-bottom: 1px solid var(--line); color: var(--soft); vertical-align: top; }
.tw-table tr:last-child td { border-bottom: none; }
.tw-table tbody tr:hover td { background: var(--inner); }
.tw-table td.item { color: var(--text); font-weight: 600; min-width: 12rem; }
.tw-table td.num { font-family: var(--mono) !important; text-align: right; white-space: nowrap; }
.tw-table th.num { text-align: right; }
.tw-table td.held { color: var(--warn); }
.tw-table td.note { min-width: 11rem; }

.tw-empty { border: 1px dashed var(--line-strong); border-radius: 18px; padding: 2.2rem; text-align: center; color: var(--dim); }
.tw-empty b { display: block; color: var(--soft); font-size: 1.05rem; margin-bottom: 0.3rem; }

@media (max-width: 820px) {
  .tw-hero { grid-template-columns: 1fr; padding: 1.6rem; }
  .tw-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
"""

STATUS_STYLE = {
    "APPROVED": ("ok", "Approved"),
    "NEEDS_REVIEW": ("warn", "Needs review"),
    "FLAGGED": ("bad", "Flagged"),
}


def esc(value) -> str:
  return html.escape("" if value is None else str(value))


def flat(markup: str) -> str:
  """Streamlit treats indented lines as code blocks, so strip indentation."""
  return " ".join(line.strip() for line in markup.splitlines() if line.strip())


def money(value) -> str:
  if value is None or (isinstance(value, float) and math.isnan(value)):
    return "—"
  try:
    return f"${float(value):,.2f}"
  except (TypeError, ValueError):
    return esc(value)


def qty(value) -> str:
  try:
    return f"{float(value):g}"
  except (TypeError, ValueError):
    return "—"


def topbar(engine_online: bool) -> str:
  status = (
      '<span class="tw-pill tw-ok"><i></i>Engine online</span>'
      if engine_online
      else '<span class="tw-pill tw-bad"><i></i>Engine offline</span>'
  )
  return flat(f"""
  <div class="tw-top">
    <div class="tw-brand"><span class="mark">3</span>Three<span>Way</span></div>
    {status}
  </div>""")


def hero() -> str:
  return flat("""
  <div class="tw-hero">
    <div>
      <div class="tw-kicker">Accounts payable · 3-way match</div>
      <h1>Every invoice checked before a dollar leaves.</h1>
      <p>Drop in vendor invoices. Each line is matched against its purchase order and what was
      actually received, then approved, partly held, or sent to a person.</p>
    </div>
    <div class="tw-flow">
      <div class="tw-flow-head">match · line by line · pay the lower of each</div>
      <div class="tw-flow-row">
        <div class="tw-doc on"><b>Invoice</b><small>what they bill</small></div>
        <div class="tw-link"></div>
        <div class="tw-doc"><b>PO</b><small>what we agreed</small></div>
        <div class="tw-link"></div>
        <div class="tw-doc"><b>Receipt</b><small>what arrived</small></div>
      </div>
      <div class="tw-flow-foot">
        <span class="tw-pill tw-ok"><i></i>Approve</span>
        <span class="tw-pill tw-warn"><i></i>Review</span>
        <span class="tw-pill tw-bad"><i></i>Hold</span>
      </div>
    </div>
  </div>""")


def section(label: str, title: str, sub: str = "") -> str:
  sub_html = f'<p class="tw-section-sub">{esc(sub)}</p>' if sub else ""
  return flat(f"""
  <div class="tw-section-label">{esc(label)}</div>
  <div class="tw-section-title">{esc(title)}</div>
  {sub_html}""")


def file_chips(names) -> str:
  chips = "".join(f'<span class="tw-file">{esc(n)}</span>' for n in names)
  return f'<div class="tw-files">{chips}</div>'


def empty_state(title: str, body: str) -> str:
  return f'<div class="tw-empty"><b>{esc(title)}</b>{esc(body)}</div>'


def summary_stats(results) -> str:
  audited = [r for r in results if r.get("status") != "FAILED"]
  review = sum(1 for r in audited if r["audit"].get("status") == "NEEDS_REVIEW")
  flagged = sum(1 for r in audited if r["audit"].get("status") == "FLAGGED")
  to_pay = sum(float(r["audit"].get("authorized_amount") or 0) for r in audited
               if r["audit"].get("status") in ("APPROVED", "FLAGGED"))
  held = sum(float(r["audit"].get("held_amount") or 0) for r in audited)
  tiles = [
      ("Invoices", str(len(results)), ""),
      ("Cleared to pay", money(to_pay), "ok"),
      ("On hold", money(held), "warn" if held else ""),
      ("Need attention", str(review + flagged), "bad" if (review + flagged) else ""),
  ]
  body = "".join(
      f'<div class="tw-stat {cls}"><div class="k">{k}</div><div class="v">{v}</div></div>'
      for k, v, cls in tiles
  )
  return f'<div class="tw-stats">{body}</div>'


def status_style(audit: dict):
  """Colour and label for an audit result. A partial match is mostly good news, so amber, not red."""
  if audit.get("verdict") == "PARTIAL_MATCH":
    return "warn", "Partly held"
  status = audit.get("status", "")
  return STATUS_STYLE.get(status, ("bad", status or "Unknown"))


def status_pill(audit: dict) -> str:
  cls, label = status_style(audit)
  return f'<span class="tw-pill tw-{cls}"><i></i>{esc(label)}</span>'


def invoice_card(filename: str, extracted: dict, audit: dict) -> str:
  cls = status_style(audit)[0]
  po = audit.get("linked_po")
  po = "—" if str(po).strip().lower() in ("", "none", "nan") else po
  held = float(audit.get("held_amount") or 0)
  meta = [
      ("Invoice #", esc(extracted.get("invoice_number") or "—"), ""),
      ("Date", esc(extracted.get("invoice_date") or "—"), ""),
      ("Purchase order", esc(po), ""),
      ("Billed", money(extracted.get("total_amount")), ""),
      ("Read by", esc(extracted.get("extraction_source") or "—"), ""),
  ]
  if "line_results" in audit:
    meta.append(("Approved to pay", money(audit.get("authorized_amount")), "ok"))
    meta.append(("On hold", money(held), "warn" if held else ""))
  meta_html = "".join(
      f'<div><div class="k">{k}</div><div class="v {c}">{v}</div></div>' for k, v, c in meta
  )
  verdict = esc(str(audit.get("verdict", "")).replace("_", " "))
  return flat(f"""
  <div class="tw-card-head">
    <div>
      <div class="tw-card-file">{esc(filename)}</div>
      <div class="tw-card-vendor">{esc(extracted.get("vendor_name") or "Unknown vendor")}</div>
    </div>
    {status_pill(audit)}
  </div>
  <div class="tw-meta">{meta_html}</div>
  <div class="tw-verdict {cls}"><b>{verdict}</b>{esc(audit.get("details", ""))}</div>
  """) + line_table(audit.get("line_results"))


def line_table(rows) -> str:
  if not rows:
    return ""
  body = ""
  for r in rows:
    note = str(r.get("Note") or "")
    pill = (
        '<span class="tw-pill tw-ok"><i></i>OK</span>'
        if note == "OK"
        else f'<span class="tw-pill tw-warn"><i></i>Held</span><div style="margin-top:.4rem">{esc(note)}</div>'
    )
    held = float(r.get("Held") or 0)
    body += (
        "<tr>"
        f'<td class="item">{esc(r.get("Item"))}</td>'
        f'<td class="num">{qty(r.get("Billed Qty"))} / {qty(r.get("Received Qty"))}</td>'
        f'<td class="num">{money(r.get("Billed Price"))} / {money(r.get("PO Price"))}</td>'
        f'<td class="num">{money(r.get("Billed"))}</td>'
        f'<td class="num">{money(r.get("Payable"))}</td>'
        f'<td class="num{" held" if held else ""}">{money(held)}</td>'
        f'<td class="note">{pill}</td>'
        "</tr>"
    )
  head = (
      "<tr><th>Line item</th><th class='num'>Qty billed / recv'd</th>"
      "<th class='num'>Price billed / PO</th><th class='num'>Billed</th>"
      "<th class='num'>Payable</th><th class='num'>Held</th><th>Check</th></tr>"
  )
  return f'<div class="tw-table-wrap"><table class="tw-table"><thead>{head}</thead><tbody>{body}</tbody></table></div>'


def data_table(df) -> str:
  """Render a small ledger sheet as a styled table, without truncating cells."""
  if df is None or df.empty:
    return empty_state("Nothing here yet", "")
  numeric = {c for c in df.columns if pd_is_numeric(df[c])}
  head = "".join(
      f"<th class='num'>{esc(c).replace('_', ' ')}</th>" if c in numeric
      else f"<th>{esc(c).replace('_', ' ')}</th>"
      for c in df.columns
  )
  rows = ""
  for _, row in df.iterrows():
    cells = ""
    for col in df.columns:
      val = row[col]
      is_number = isinstance(val, numbers.Number) and not isinstance(val, bool)
      if is_number and ("Price" in col or "Total" in col):
        cells += f'<td class="num">{money(val)}</td>'
      elif is_number and float(val).is_integer():
        cells += f'<td class="num">{int(val)}</td>'
      else:
        cells += f"<td>{esc(val)}</td>"
    rows += f"<tr>{cells}</tr>"
  return f'<div class="tw-table-wrap"><table class="tw-table"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
