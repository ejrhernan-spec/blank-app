import io
import json
import logging
import os
import re
import time
from difflib import SequenceMatcher
from typing import Dict, List, Optional
import uuid
from fastapi import BackgroundTasks, FastAPI, HTTPException, UploadFile
from google import genai
from google.genai import types
import pandas as pd
from pydantic import BaseModel, Field
import pypdf
import toml

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
    handlers=[logging.FileHandler("audit_engine.log"), logging.StreamHandler()],
)
logger = logging.getLogger("AP_Reconciliation_Engine")

secrets_path = os.path.join(".streamlit", "secrets.toml")
api_key = None
if os.path.exists(secrets_path):
  try:
    secrets = toml.load(secrets_path)
    api_key = secrets.get("GEMINI_API_KEY")
  except Exception as e:
    logger.warning(f"Could not parse secrets.toml: {e}")

if not api_key:
  api_key = os.environ.get("GEMINI_API_KEY")

app = FastAPI(
    title="Autonomous AP Reconciliation API",
    version="1.4.0",
    description="Multi-Modal 3-Way Matching Engine with Vendor Dispute Agent",
)


class LineItem(BaseModel):
  item_sku: Optional[str] = Field(default="N/A")
  description: str
  quantity: float = Field(default=1.0)
  unit_price: float
  total_line_amount: float


class InvoiceRecord(BaseModel):
  invoice_number: str = Field(default="UNKNOWN")
  vendor_name: str
  invoice_date: str
  po_number: Optional[str] = Field(default="None")
  line_items: List[LineItem] = Field(default_factory=list)
  subtotal: float
  tax_amount: float = Field(default=0.0)
  total_amount: float


class ProvisionRequest(BaseModel):
  vendor_name: str
  billed_amount: float
  po_number: Optional[str] = None
  item_description: Optional[str] = "Approved Corporate Services"
  quantity: Optional[float] = 1.0


class OverrideRequest(BaseModel):
  invoice_number: str
  vendor_name: str
  approved_amount: float
  override_reason: str = "Auditor Executive Discretion"


class DisputeRequest(BaseModel):
  vendor_name: str
  invoice_number: str
  po_number: str
  billed_amount: float
  authorized_amount: float
  discrepancy_details: str


job_store: Dict[str, Dict] = {}

VERIFIED_VENDOR_DIRECTORY = [
    "vertex consulting group",
    "staples",
    "dell technologies",
    "amazon business",
    "fedex",
    "microsoft",
    "apple",
    "hilton",
    "marriott",
    "mckinsey & company",
    "deloitte",
]


def check_pdf_text_layer(file_bytes: bytes) -> str:
  try:
    reader = pypdf.PdfReader(io.BytesIO(file_bytes))
    return "".join(page.extract_text() or "" for page in reader.pages).strip()
  except Exception as e:
    logger.error(f"Error inspecting PDF text layer: {e}")
    return ""


def local_heuristic_extraction(raw_text: str, filename: str) -> dict:
  # Vendor: look for the label "Vendor:" and take whatever follows it.
  vendor_match = re.search(r"Vendor:\s*(.+)", raw_text)
  vendor = vendor_match.group(1).strip() if vendor_match else None

  # Total: find every dollar amount like $1,250.00 and take the largest.
  amounts = re.findall(r"\$\s?([0-9,]+\.\d{2})", raw_text)
  total_val = None
  if amounts:
    total_val = max(float(a.replace(",", "")) for a in amounts)

  # PO number: look for something like PO-1002.
  po_match = re.search(r"PO[-\s]?\d+", raw_text, re.IGNORECASE)
  po_num = po_match.group(0).replace(" ", "-").upper() if po_match else None

  # Invoice number: only take what comes AFTER a label like "Invoice Number:".
  inv_match = re.search(
      r"Invoice\s*(?:Number|No\.?|#)\s*:?\s*([A-Za-z0-9\-]+)",
      raw_text,
      re.IGNORECASE,
  )
  inv_num = inv_match.group(1) if inv_match else None

  # Date: look for a date written like 2026-10-22.
  date_match = re.search(r"\d{4}-\d{2}-\d{2}", raw_text)
  inv_date = date_match.group(0) if date_match else None

  return {
      "invoice_number": inv_num,
      "vendor_name": vendor,
      "invoice_date": inv_date,
      "po_number": po_num,
      "line_items": [],
      "subtotal": total_val,
      "tax_amount": 0.0,
      "total_amount": total_val,
  }


def provision_po_and_grn_to_ledger(
    vendor: str,
    amount: float,
    po_num: Optional[str] = None,
    description: str = "Authorized Expense",
    qty: float = 1.0,
) -> str:
  clean_vendor = vendor.strip()

  with pd.ExcelFile("company_ledger.xlsx") as xls:
    pos_df = pd.read_excel(xls, "Purchase_Orders")
    grns_df = pd.read_excel(xls, "Goods_Received")
    history_df = pd.read_excel(xls, "Invoice_History")

  if not po_num or po_num in ["None", "UNKNOWN", ""]:
    existing_pos = pos_df["PO_Number"].dropna().tolist()
    next_id = len(existing_pos) + 1001
    po_num = f"PO-{next_id}"

  unit_price = round(amount / qty, 2) if qty > 0 else amount

  if po_num in pos_df["PO_Number"].values:
    pos_df.loc[pos_df["PO_Number"] == po_num, "Authorized_Total"] = amount
    pos_df.loc[pos_df["PO_Number"] == po_num, "Authorized_UnitPrice"] = unit_price
  else:
    new_po = pd.DataFrame([{
        "PO_Number": po_num,
        "Vendor": clean_vendor,
        "Item_SKU": "GEN-01",
        "Description": description,
        "Authorized_Qty": qty,
        "Authorized_UnitPrice": unit_price,
        "Authorized_Total": amount,
    }])
    pos_df = pd.concat([pos_df, new_po], ignore_index=True)

    grn_id = f"GRN-{po_num.replace('PO-', '')}"
    new_grn = pd.DataFrame([{
        "GRN_Number": grn_id,
        "PO_Number": po_num,
        "Item_SKU": "GEN-01",
        "Received_Qty": qty,
        "Receipt_Date": "2026-10-22",
    }])
    grns_df = pd.concat([grns_df, new_grn], ignore_index=True)

  with pd.ExcelWriter("company_ledger.xlsx") as writer:
    pos_df.to_excel(writer, sheet_name="Purchase_Orders", index=False)
    grns_df.to_excel(writer, sheet_name="Goods_Received", index=False)
    history_df.to_excel(writer, sheet_name="Invoice_History", index=False)

  logger.info(f"Updated/Provisioned {po_num} for {clean_vendor} (${amount:,.2f})")
  return po_num

def normalize_invoice_number(value) -> str:
  """Clean an invoice number so INV-0042, inv 42 and INV0042 all compare equal."""
  text = str(value or "").upper()
  text = re.sub(r"(?<!\d)0+(?=\d)", "", text)    # drop leading zeros: 0042 -> 42
  text = re.sub(r"[^A-Z0-9]", "", text)          # drop dashes, spaces, slashes
  return text


def find_duplicates(extracted: dict, history_df: pd.DataFrame):
  """Return a FLAGGED or NEEDS_REVIEW result if this invoice looks like a repeat, else None."""
  if history_df.empty:
    return None

  inv_key = normalize_invoice_number(extracted.get("invoice_number"))
  vendor = (extracted.get("vendor_name") or "").strip().lower()
  total = extracted.get("total_amount") or 0.0

  same_vendor = history_df["Vendor"].astype(str).str.strip().str.lower() == vendor
  same_number = history_df["Invoice_Number"].apply(normalize_invoice_number) == inv_key

  # Definite duplicate: same vendor AND same invoice number.
  exact = history_df[same_vendor & same_number]
  if not exact.empty:
    previous = exact.iloc[0]
    return {
        "status": "FLAGGED",
        "verdict": "DUPLICATE_INVOICE",
        "details": f"Invoice {extracted.get('invoice_number')} from {extracted.get('vendor_name')} was already processed as {previous['Invoice_Number']} ({previous['Payment_Status']}).",
        "linked_po": "None",
        "authorized_amount": 0.0,
    }

  # Possible duplicate: same vendor AND same amount, different number.
  same_amount = (history_df["Billed_Total"] - total).abs() <= 0.01
  near = history_df[same_vendor & same_amount]
  if not near.empty:
    previous = near.iloc[0]
    return {
        "status": "NEEDS_REVIEW",
        "verdict": "POSSIBLE_DUPLICATE",
        "details": f"Same vendor and same amount (${total:,.2f}) as previously processed invoice {previous['Invoice_Number']}. Confirm this is a new bill before paying.",
        "linked_po": "None",
        "authorized_amount": 0.0,
    }

  return None

def validate_extraction(extracted: dict) -> list:
  """Return a list of problems. Empty list = safe to reconcile."""
  issues = []

  if not extracted.get("vendor_name"):
    issues.append("Vendor name could not be read.")

  if not extracted.get("invoice_number"):
    issues.append("Invoice number could not be read.")

  total = extracted.get("total_amount")
  if total is None or total <= 0:
    issues.append("Invoice total could not be read.")
    return issues  # can't check the math without a total

  subtotal = extracted.get("subtotal") or 0.0
  tax = extracted.get("tax_amount") or 0.0
  if abs((subtotal + tax) - total) > 0.01:
    issues.append(
        f"Subtotal ${subtotal:,.2f} + tax ${tax:,.2f} does not equal total ${total:,.2f}."
    )

  line_items = extracted.get("line_items") or []
  if line_items:
    line_sum = sum((item.get("total_line_amount") or 0.0) for item in line_items)
    if abs(line_sum - subtotal) > 0.01:
      issues.append(
          f"Line items add up to ${line_sum:,.2f} but subtotal says ${subtotal:,.2f}."
      )

  return issues

def match_po_line(inv_line: dict, po_lines: pd.DataFrame, used: set):
  """Find the PO line an invoice line belongs to: same SKU, or a similar description."""
  inv_sku = str(inv_line.get("item_sku") or "").strip().upper()
  inv_desc = str(inv_line.get("description") or "").strip().lower()
  best_idx, best_score = None, 0.0
  for idx, row in po_lines.iterrows():
    if idx in used:
      continue
    po_sku = str(row["Item_SKU"]).strip().upper()
    po_desc = str(row["Description"]).strip().lower()
    if inv_sku and inv_sku not in ("N/A", "NONE") and inv_sku == po_sku:
      return idx
    if po_desc and (po_desc in inv_desc or inv_desc in po_desc):
      score = 1.0
    else:
      score = SequenceMatcher(None, inv_desc, po_desc).ratio()
    if score > best_score:
      best_idx, best_score = idx, score
  return best_idx if best_score >= 0.6 else None


def reconcile_3_way(
    extracted: dict,
    variance_tolerance: float = 0.05,
    auto_provision_legit_vendors: bool = False,
) -> dict:
  issues = validate_extraction(extracted)
  if issues:
    return {
        "status": "NEEDS_REVIEW",
        "verdict": "EXTRACTION_INCOMPLETE",
        "details": " | ".join(issues),
        "linked_po": "None",
        "authorized_amount": 0.0,
    }

  with pd.ExcelFile("company_ledger.xlsx") as xls:
    pos_df = pd.read_excel(xls, "Purchase_Orders")
    grns_df = pd.read_excel(xls, "Goods_Received")
    history_df = pd.read_excel(xls, "Invoice_History")

  duplicate_result = find_duplicates(extracted, history_df)
  if duplicate_result:
    return duplicate_result

  raw_vendor = (extracted.get("vendor_name") or "").strip()
  vendor_lower = raw_vendor.lower()
  billed_total = extracted.get("total_amount") or 0.0
  notes = []

  # ---- 1. Find the purchase order ----------------------------------------
  po = str(extracted.get("po_number") or "").strip().upper()
  if po in ("", "NONE", "N/A", "UNKNOWN"):
    vendor_pos = pos_df[pos_df["Vendor"].astype(str).str.strip().str.lower() == vendor_lower]
    open_po_numbers = vendor_pos["PO_Number"].unique().tolist()
    if not open_po_numbers:
      return {
          "status": "FLAGGED",
          "verdict": "UNAPPROVED_PO",
          "details": f"Vendor '{raw_vendor}' has no authorized PO in the system. No PO, no pay.",
          "linked_po": "None",
          "authorized_amount": 0.0,
      }
    if len(open_po_numbers) > 1:
      return {
          "status": "NEEDS_REVIEW",
          "verdict": "PO_REFERENCE_MISSING",
          "details": f"Invoice has no PO number and '{raw_vendor}' has several POs ({', '.join(open_po_numbers)}). A person must pick the right one.",
          "linked_po": "None",
          "authorized_amount": 0.0,
      }
    po = open_po_numbers[0]
    notes.append(f"Invoice shows no PO number; matched to {po}, the vendor's only PO.")

  po_lines = pos_df[pos_df["PO_Number"].astype(str).str.upper() == po]
  if po_lines.empty:
    return {
        "status": "FLAGGED",
        "verdict": "UNAPPROVED_PO",
        "details": f"Invoice references {po}, which does not exist in the system.",
        "linked_po": "None",
        "authorized_amount": 0.0,
    }
  po_vendor = str(po_lines.iloc[0]["Vendor"]).strip()
  if po_vendor.lower() != vendor_lower:
    return {
        "status": "FLAGGED",
        "verdict": "VENDOR_MISMATCH",
        "details": f"{po} was issued to '{po_vendor}', but this invoice is from '{raw_vendor}'.",
        "linked_po": po,
        "authorized_amount": 0.0,
    }

  # ---- 2. Match every invoice line to a PO line and a receipt ------------
  inv_lines = extracted.get("line_items") or []
  if not inv_lines:
    return {
        "status": "NEEDS_REVIEW",
        "verdict": "NO_LINE_ITEMS",
        "details": "No line items were read from the invoice, so quantities and prices cannot be checked.",
        "linked_po": po,
        "authorized_amount": 0.0,
    }

  line_results = []
  findings = []
  used = set()
  payable_subtotal = 0.0

  for inv_line in inv_lines:
    desc = inv_line.get("description") or "Unnamed item"
    inv_qty = float(inv_line.get("quantity") or 0)
    inv_price = float(inv_line.get("unit_price") or 0)
    inv_amount = float(inv_line.get("total_line_amount") or round(inv_qty * inv_price, 2))

    idx = match_po_line(inv_line, po_lines, used)
    if idx is None:
      findings.append(f"'{desc}' (${inv_amount:,.2f}) is not on {po}.")
      line_results.append({
          "Item": desc, "Billed Qty": inv_qty, "Received Qty": 0, "Billed Price": inv_price,
          "PO Price": None, "Billed": inv_amount, "Payable": 0.0, "Held": inv_amount,
          "Note": "Not on PO",
      })
      continue
    used.add(idx)

    po_row = po_lines.loc[idx]
    po_qty = float(po_row["Authorized_Qty"])
    po_price = float(po_row["Authorized_UnitPrice"])
    received_qty = float(grns_df[
        (grns_df["PO_Number"].astype(str).str.upper() == po)
        & (grns_df["Item_SKU"].astype(str) == str(po_row["Item_SKU"]))
    ]["Received_Qty"].sum())

    pay_qty = min(inv_qty, received_qty, po_qty)
    pay_price = min(inv_price, po_price)
    payable = round(pay_qty * pay_price, 2)
    held = round(inv_amount - payable, 2)

    line_notes = []
    if inv_price - po_price > 0.005:
      line_notes.append(f"price ${inv_price:,.2f} vs PO ${po_price:,.2f}")
    if inv_qty > received_qty:
      line_notes.append(f"billed {inv_qty:g}, received {received_qty:g}")
    if inv_qty > po_qty:
      line_notes.append(f"billed {inv_qty:g}, ordered {po_qty:g}")
    if line_notes:
      findings.append(f"'{desc}': " + "; ".join(line_notes) + f" (hold ${held:,.2f}).")

    payable_subtotal += payable
    line_results.append({
        "Item": desc, "Billed Qty": inv_qty, "Received Qty": received_qty, "Billed Price": inv_price,
        "PO Price": po_price, "Billed": inv_amount, "Payable": payable, "Held": held,
        "Note": "; ".join(line_notes) if line_notes else "OK",
    })

  # ---- 3. Work out what to pay now and what to hold ----------------------
  subtotal = extracted.get("subtotal") or 0.0
  tax = extracted.get("tax_amount") or 0.0
  tax_rate = (tax / subtotal) if subtotal else 0.0
  payable_total = round(payable_subtotal * (1 + tax_rate), 2)
  held_total = round(billed_total - payable_total, 2)

  summary = {
      "linked_po": po,
      "authorized_amount": payable_total,
      "held_amount": max(held_total, 0.0),
      "line_results": line_results,
  }

  if held_total <= variance_tolerance and not findings:
    return {
        "status": "APPROVED",
        "verdict": "MATCH_SUCCESSFUL",
        "details": " ".join(notes + [f"All {len(inv_lines)} lines match {po} and the receipts. Pay ${payable_total:,.2f}."]),
        **summary,
    }

  if payable_total > 0:
    return {
        "status": "FLAGGED",
        "verdict": "PARTIAL_MATCH",
        "details": " ".join(notes + [f"Pay ${payable_total:,.2f} now, hold ${held_total:,.2f}."] + findings),
        **summary,
    }

  return {
      "status": "FLAGGED",
      "verdict": "3_WAY_DISCREPANCY",
      "details": " ".join(notes + ["Nothing on this invoice can be paid yet."] + findings),
      **summary,
  }


def execute_extraction(file_bytes: bytes, mime_type: str, filename: str) -> dict:
  if api_key:
    client = genai.Client(api_key=api_key)
    document_part = types.Part.from_bytes(data=file_bytes, mime_type=mime_type)
    prompt = (
        "Extract structured invoice metadata, line items, and totals matching"
        " schema."
    )

    for model_name in [
        "gemini-2.0-flash",
        "gemini-flash-latest",
        "gemini-3.8-flash",
    ]:
      try:
        response = client.models.generate_content(
            model=model_name,
            contents=[document_part, prompt],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=InvoiceRecord,
            ),
        )
        if response and response.text:
          return json.loads(response.text)
      except Exception as e:
        logger.warning(f"Gemini model {model_name} failed: {e}")
        continue

  text_layer = check_pdf_text_layer(file_bytes)
  return local_heuristic_extraction(text_layer, filename)


# -----------------------------------------------------------------------------
# API Endpoints
# -----------------------------------------------------------------------------
@app.get("/health")
def health_check():
  return {
      "status": "online",
      "engine": "gemini-3.8-flash (with local fallback)",
      "agent": "active",
  }


@app.post("/api/v1/ledger/override")
def override_invoice(req: OverrideRequest):
  with pd.ExcelFile("company_ledger.xlsx") as xls:
    pos_df = pd.read_excel(xls, "Purchase_Orders")
    grns_df = pd.read_excel(xls, "Goods_Received")
    history_df = pd.read_excel(xls, "Invoice_History")
    
  already_approved = find_duplicates(
      {"invoice_number": req.invoice_number, "vendor_name": req.vendor_name, "total_amount": req.approved_amount},
      history_df,
  )
  if already_approved and already_approved["verdict"] == "DUPLICATE_INVOICE":
    raise HTTPException(
        status_code=409,
        detail=f"Invoice {req.invoice_number} is already in Invoice History. Override refused.",
    )
  
  new_record = pd.DataFrame([{
      "Invoice_Number": req.invoice_number,
      "Vendor": req.vendor_name,
      "Billed_Total": req.approved_amount,
      "Payment_Status": f"Approved (Override: {req.override_reason})",
  }])
  history_df = pd.concat([history_df, new_record], ignore_index=True)

  with pd.ExcelWriter("company_ledger.xlsx") as writer:
    pos_df.to_excel(writer, sheet_name="Purchase_Orders", index=False)
    grns_df.to_excel(writer, sheet_name="Goods_Received", index=False)
    history_df.to_excel(writer, sheet_name="Invoice_History", index=False)

  logger.info(
      f"Auditor Override: Approved {req.invoice_number} for {req.vendor_name}"
  )
  return {"status": "SUCCESS", "message": f"Invoice {req.invoice_number} recorded as Approved."}


@app.post("/api/v1/ledger/provision")
def manual_provision_po(req: ProvisionRequest):
  po_created = provision_po_and_grn_to_ledger(
      vendor=req.vendor_name,
      amount=req.billed_amount,
      po_num=req.po_number,
      description=req.item_description or "Manual Approved PO",
      qty=req.quantity or 1.0,
  )
  return {
      "status": "SUCCESS",
      "message": f"PO {po_created} successfully written to company_ledger.xlsx",
      "po_number": po_created,
  }


@app.post("/api/v1/agent/dispute-email")
def generate_dispute_email(req: DisputeRequest):
  """Generates a professional supplier dispute communication."""
  subject = f"Audit Notice: Discrepancy on Invoice {req.invoice_number} (Ref: {req.po_number})"
  body = (
      f"Dear Accounts Receivable Team at {req.vendor_name},\n\n"
      f"During our automated Accounts Payable 3-way reconciliation audit for Invoice {req.invoice_number} "
      f"(associated with Purchase Order {req.po_number}), our internal controls flagged the following discrepancies:\n\n"
      f"• Audit Finding: {req.discrepancy_details}\n"
      f"• Total Billed: ${req.billed_amount:,.2f}\n"
      f"• Authorized Baseline: ${req.authorized_amount:,.2f}\n\n"
      f"Pursuant to corporate financial compliance guidelines, payment for this invoice is temporarily on audit hold. "
      f"Please submit an adjusted invoice reflecting authorized PO pricing, or provide proof of warehouse delivery for the "
      f"short-shipped quantities.\n\n"
      f"Best regards,\n"
      f"Accounts Payable Audit Department\n"
      f"Internal Controls & Compliance Office"
  )
  return {"subject": subject, "body": body}


def record_approved_invoice(extracted: dict) -> None:
  """Add an auto-approved invoice to Invoice_History so it can't be paid twice."""
  with pd.ExcelFile("company_ledger.xlsx") as xls:
    pos_df = pd.read_excel(xls, "Purchase_Orders")
    grns_df = pd.read_excel(xls, "Goods_Received")
    history_df = pd.read_excel(xls, "Invoice_History")

  new_record = pd.DataFrame([{
      "Invoice_Number": extracted.get("invoice_number"),
      "Vendor": extracted.get("vendor_name"),
      "Billed_Total": extracted.get("total_amount"),
      "Payment_Status": "Approved (Auto-Match)",
  }])
  history_df = pd.concat([history_df, new_record], ignore_index=True)

  with pd.ExcelWriter("company_ledger.xlsx") as writer:
    pos_df.to_excel(writer, sheet_name="Purchase_Orders", index=False)
    grns_df.to_excel(writer, sheet_name="Goods_Received", index=False)
    history_df.to_excel(writer, sheet_name="Invoice_History", index=False)

def background_batch_worker(job_id: str, files_data: list):
  results = []
  for filename, file_bytes, mime_type in files_data:
    try:
      extracted = execute_extraction(file_bytes, mime_type, filename)
      audit_result = reconcile_3_way(extracted)
      if audit_result.get("status") == "APPROVED":
        record_approved_invoice(extracted)
      results.append({
          "filename": filename,
          "status": "SUCCESS",
          "extracted": extracted,
          "audit": audit_result,
      })
    except Exception as e:
      results.append({"filename": filename, "status": "FAILED", "error": str(e)})

  job_store[job_id]["status"] = "COMPLETED"
  job_store[job_id]["results"] = results


@app.post("/api/v1/invoices/batch-audit")
async def audit_batch_invoices(
    files: List[UploadFile], background_tasks: BackgroundTasks
):
  job_id = str(uuid.uuid4())
  files_data = []
  for f in files:
    content = await f.read()
    files_data.append((f.filename, content, f.content_type or "application/pdf"))

  job_store[job_id] = {
      "status": "PROCESSING",
      "total_files": len(files),
      "results": [],
  }
  background_tasks.add_task(background_batch_worker, job_id, files_data)
  return {"job_id": job_id, "status": "QUEUED"}


@app.get("/api/v1/invoices/jobs/{job_id}")
def get_job_status(job_id: str):
  job = job_store.get(job_id)
  if not job:
    raise HTTPException(status_code=404, detail="Job ID not found")
  return job 
