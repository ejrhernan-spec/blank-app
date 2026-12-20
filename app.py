import time

import pandas as pd
import requests
import streamlit as st

import ui

st.set_page_config(
    page_title="ThreeWay · AP Audit",
    page_icon="🧾",
    layout="wide",
    initial_sidebar_state="collapsed",
)
st.markdown(ui.CSS, unsafe_allow_html=True)

API_BASE_URL = "http://127.0.0.1:8000"


def engine_is_online() -> bool:
  try:
    return requests.get(f"{API_BASE_URL}/health", timeout=2).status_code == 200
  except Exception:
    return False


def load_ledger():
  with pd.ExcelFile("company_ledger.xlsx") as xls:
    return (
        pd.read_excel(xls, "Purchase_Orders"),
        pd.read_excel(xls, "Goods_Received"),
        pd.read_excel(xls, "Invoice_History"),
    )


backend_online = engine_is_online()
st.markdown(ui.topbar(backend_online), unsafe_allow_html=True)
st.markdown(ui.hero(), unsafe_allow_html=True)

audit_tab, ledger_tab = st.tabs(["Audit", "Ledger"])

# =============================================================================
# AUDIT TAB
# =============================================================================
with audit_tab:
  with st.container(key="panel_upload"):
    st.markdown(
        ui.section("Step 01 · Ingest", "Drop in vendor invoices", "PDFs or photos. Several at once is fine."),
        unsafe_allow_html=True,
    )
    uploaded_files = st.file_uploader(
        "Invoices",
        type=["pdf", "png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        label_visibility="collapsed",
    )
    if uploaded_files:
      st.markdown(ui.file_chips(f.name for f in uploaded_files), unsafe_allow_html=True)

    if not backend_online:
      st.markdown(
          ui.empty_state(
              "The audit engine isn't running.",
              " Start it in another terminal with:  uvicorn api:app --port 8000",
          ),
          unsafe_allow_html=True,
      )

    run = st.button(
        "Run audit",
        type="primary",
        disabled=not (uploaded_files and backend_online),
    )

  if run:
    files_payload = [
        ("files", (f.name, f.getvalue(), f.type or "application/pdf"))
        for f in uploaded_files
    ]
    res = requests.post(f"{API_BASE_URL}/api/v1/invoices/batch-audit", files=files_payload)
    if res.status_code == 200:
      job_id = res.json()["job_id"]
      progress = st.progress(0, text="Reading and matching invoices…")
      while True:
        time.sleep(1.5)
        poll = requests.get(f"{API_BASE_URL}/api/v1/invoices/jobs/{job_id}")
        if poll.status_code == 200 and poll.json().get("status") == "COMPLETED":
          st.session_state["last_audit_results"] = poll.json().get("results", [])
          progress.empty()
          break
    else:
      st.error(f"The engine refused the batch ({res.status_code}).")

  results = st.session_state.get("last_audit_results")
  st.write("")
  st.markdown(
      ui.section("Step 02 · Verdicts", "Audit results", "Every line checked against the PO and the receipts."),
      unsafe_allow_html=True,
  )

  if not results:
    st.markdown(
        ui.empty_state("No invoices audited yet.", " Upload some above and press Run audit."),
        unsafe_allow_html=True,
    )
  else:
    st.markdown(ui.summary_stats(results), unsafe_allow_html=True)

    for idx, item in enumerate(results):
      filename = item.get("filename", "Unknown file")
      with st.container(key=f"card_{idx}"):
        if item.get("status") == "FAILED":
          st.markdown(
              ui.empty_state(f"Could not process {filename}", f" {item.get('error', '')}"),
              unsafe_allow_html=True,
          )
          continue

        audit = item["audit"]
        extracted = item.get("extracted", {})
        st.markdown(ui.invoice_card(filename, extracted, audit), unsafe_allow_html=True)

        if audit.get("status") != "FLAGGED":
          continue

        st.write("")
        a1, a2, _ = st.columns([1, 1, 2])
        with a1:
          if st.button("Approve anyway", key=f"ovr_{idx}", use_container_width=True):
            resp = requests.post(
                f"{API_BASE_URL}/api/v1/ledger/override",
                json={
                    "invoice_number": extracted.get("invoice_number"),
                    "vendor_name": extracted.get("vendor_name"),
                    "approved_amount": extracted.get("total_amount") or 0.0,
                    "override_reason": "Auditor Exception Approval",
                },
            )
            if resp.status_code == 200:
              st.success("Override recorded in Invoice History.")
              time.sleep(1.0)
              st.rerun()
            else:
              st.error(resp.json().get("detail", "Override refused."))

        with a2:
          if st.button("Draft dispute email", key=f"dispute_{idx}", use_container_width=True):
            disp = requests.post(
                f"{API_BASE_URL}/api/v1/agent/dispute-email",
                json={
                    "vendor_name": extracted.get("vendor_name"),
                    "invoice_number": extracted.get("invoice_number"),
                    "po_number": str(audit.get("linked_po", "None")),
                    "billed_amount": extracted.get("total_amount") or 0.0,
                    "authorized_amount": float(audit.get("authorized_amount") or 0.0),
                    "discrepancy_details": audit.get("details", ""),
                },
            )
            if disp.status_code == 200:
              st.session_state[f"email_{idx}"] = disp.json()

        if f"email_{idx}" in st.session_state:
          email = st.session_state[f"email_{idx}"]
          st.text_input("Subject", value=email["subject"], key=f"subj_{idx}")
          st.text_area("Body", value=email["body"], height=220, key=f"body_{idx}")

      st.write("")

# =============================================================================
# LEDGER TAB
# =============================================================================
with ledger_tab:
  try:
    pos_df, grns_df, history_df = load_ledger()
  except Exception as e:
    st.error(f"Could not read company_ledger.xlsx: {e}")
  else:
    for key, (label, title, sub, df) in enumerate([
        ("Agreed", "Purchase orders", "What the company approved buying, line by line.", pos_df),
        ("Arrived", "Goods received", "What the warehouse (or the manager, for services) confirmed.", grns_df),
        ("Paid", "Invoice history", "Every invoice already approved. Used to catch duplicates.", history_df),
    ]):
      with st.container(key=f"panel_ledger_{key}"):
        st.markdown(ui.section(label, title, sub), unsafe_allow_html=True)
        st.markdown(ui.data_table(df), unsafe_allow_html=True)
      st.write("")
