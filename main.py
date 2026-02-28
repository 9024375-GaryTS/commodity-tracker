#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Commodity Price Tracker
=======================
每日自動抓取 tradingeconomics.com/commodities 中
Metals 與 Industrial 分類的原物料價格，
寫入 Google Sheets，並以 Email 通知完成結果。

Author  : Commodity Tracker Script
Version : 1.0
"""

import os
import sys
import re
import time
import json
import logging
import smtplib
from datetime import datetime
from pathlib import Path
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# ── Third-party (pip install -r requirements.txt) ────────────────────────────
import gspread
from google.oauth2.service_account import Credentials
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from bs4 import BeautifulSoup
from webdriver_manager.chrome import ChromeDriverManager

# ─────────────────────────────────────────────────────────────────────────────
#  Paths & Config
# ─────────────────────────────────────────────────────────────────────────────
BASE_DIR   = Path(__file__).resolve().parent
LOG_FILE   = BASE_DIR / "commodity_tracker.log"
CONFIG_FILE = BASE_DIR / "config.json"

def load_config() -> dict:
    with open(CONFIG_FILE, encoding="utf-8") as f:
        return json.load(f)

CFG: dict = {}   # will be populated in main()

# ─────────────────────────────────────────────────────────────────────────────
#  Logging
# ─────────────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
#  Unit mapping (fallback when not found on page)
# ─────────────────────────────────────────────────────────────────────────────
UNIT_MAP: dict[str, str] = {
    # Metals
    "Gold":         "USD/t. oz",
    "Silver":       "USD/t. oz",
    "Platinum":     "USD/t. oz",
    "Palladium":    "USD/t. oz",
    "Rhodium":      "USD/t. oz",
    "Copper":       "USD/Lbs",
    "Aluminum":     "USD/MT",
    "Zinc":         "USD/MT",
    "Nickel":       "USD/MT",
    "Lead":         "USD/MT",
    "Iron Ore":     "USD/MT",
    "Steel":        "CNY/MT",
    "Cobalt":       "USD/MT",
    "Lithium":      "CNY/MT",
    "Molybdenum":   "USD/MT",
    "Uranium":      "USD/LBS",
    "Tin":          "USD/MT",
    # Industrial
    "Rubber":       "JPY/Kg",
    "Lumber":       "USD/1000bd ft",
    "Ethylene":     "USD/MT",
    "Methanol":     "CNY/MT",
    "Naphtha":      "USD/MT",
    "Propylene":    "USD/MT",
}

TARGET_SECTIONS: set[str] = {"Metals", "Industrial"}

OTHER_SECTIONS: set[str] = {
    "Energy", "Agricultural", "Livestock",
    "Currencies", "Food", "Housing", "Bonds",
}


# ─────────────────────────────────────────────────────────────────────────────
#  Web Scraping
# ─────────────────────────────────────────────────────────────────────────────
def build_driver() -> webdriver.Chrome:
    """Build a headless Chrome driver."""
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--window-size=1920,1080")
    opts.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
    svc = ChromeService(ChromeDriverManager().install())
    return webdriver.Chrome(service=svc, options=opts)


def _parse_te_row(row, quotation_date: str) -> dict | None:
    """
    Parse a tradingeconomics.com commodity table row.

    Page structure (confirmed from debug_page.html):
      <td class="datatable-item-first">
          <a href="/commodity/gold"><b>Gold</b></a>
          <div style="font-size: 10px;">USD/t.oz</div>
      </td>
      <td>5278.01</td>   ← price
      <td>93.19</td>     ← day change
      ...
    """
    cells = row.find_all("td")
    if len(cells) < 2:
        return None

    first_td = cells[0]

    # ── Name: inside <b> tag ──────────────────────────────────────────────────
    b_tag = first_td.find("b")
    if not b_tag:
        return None
    name = b_tag.get_text(strip=True)
    if not name or len(name) < 2:
        return None

    # ── Unit: inside <div> below the link ────────────────────────────────────
    div_tag = first_td.find("div")
    if div_tag:
        unit = div_tag.get_text(strip=True)
    else:
        unit = UNIT_MAP.get(name, "USD")

    # ── Price: second cell ────────────────────────────────────────────────────
    price_raw = cells[1].get_text(strip=True)
    price = re.sub(r"[^\d.,\-]", "", price_raw)
    if not price:
        return None

    return {
        "material_name": name,
        "quotation_date": quotation_date,
        "price":          price,
        "unit":           unit,
    }


def _parse_sections(soup: BeautifulSoup, quotation_date: str) -> list[dict]:
    """
    tradingeconomics.com structure (confirmed):
      - Each commodity category lives in its own <table>
      - The category name appears as <th class="te-sort"> in that table's <thead>
      - Data rows are in <tbody>

    Navigate: th.te-sort → tr → thead → table → tbody → tr[]
    """
    records: list[dict] = []

    # Find ALL th.te-sort whose text matches a target section
    for th in soup.find_all("th", class_="te-sort"):
        section_name = th.get_text(strip=True)
        if section_name not in TARGET_SECTIONS:
            continue

        # Climb up to the parent <table>
        # th → tr → thead → table
        table = th.parent  # <tr>
        for _ in range(3):
            if table is None:
                break
            if table.name == "table":
                break
            table = table.parent

        if table is None or table.name != "table":
            log.warning(f"  Could not locate parent <table> for section '{section_name}'")
            continue

        tbody = table.find("tbody")
        if not tbody:
            log.warning(f"  No <tbody> found in table for section '{section_name}'")
            continue

        before = len(records)
        for row in tbody.find_all("tr"):
            rec = _parse_te_row(row, quotation_date)
            if rec:
                records.append(rec)

        added = len(records) - before
        log.info(f"  [{section_name}] → {added} records parsed")

    return records


def scrape_commodities() -> list[dict]:
    """
    Load tradingeconomics.com/commodities with Selenium (headless Chrome),
    parse Metals and Industrial sections, return list of record dicts.
    """
    log.info("=" * 60)
    log.info("Starting commodity scrape …")
    driver = build_driver()
    quotation_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        driver.get("https://tradingeconomics.com/commodities")

        # Wait for commodity tables to appear
        try:
            WebDriverWait(driver, 30).until(
                EC.presence_of_element_located(
                    (By.CSS_SELECTOR, "th.te-sort")
                )
            )
        except Exception:
            log.warning("Timed out waiting for th.te-sort; will attempt parse anyway.")

        time.sleep(3)   # let remaining JS settle
        soup = BeautifulSoup(driver.page_source, "html.parser")

        records = _parse_sections(soup, quotation_date)

        # ── Debug dump when nothing found ──
        if not records:
            debug_path = BASE_DIR / "debug_page.html"
            debug_path.write_text(driver.page_source, encoding="utf-8")
            log.warning(
                f"No records found. Saved page HTML to {debug_path} for inspection."
            )
        else:
            log.info(f"Scrape complete: {len(records)} records collected.")

        return records

    except Exception as exc:
        try:
            (BASE_DIR / "error_page.html").write_text(driver.page_source, encoding="utf-8")
        except Exception:
            pass
        log.error(f"Scraping failed: {exc}", exc_info=True)
        raise
    finally:
        driver.quit()


# ─────────────────────────────────────────────────────────────────────────────
#  Google Sheets
# ─────────────────────────────────────────────────────────────────────────────
GSHEET_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def _get_worksheet() -> tuple[gspread.Worksheet, str]:
    """Return (worksheet, spreadsheet_url).  Creates sheet if needed."""
    cred_path = BASE_DIR / CFG["service_account_file"]
    creds     = Credentials.from_service_account_file(str(cred_path), scopes=GSHEET_SCOPES)
    gc        = gspread.authorize(creds)

    spreadsheet_name = CFG["spreadsheet_name"]
    sheet_name       = CFG["sheet_name"]

    # Open or create spreadsheet
    try:
        sh = gc.open(spreadsheet_name)
        log.info(f"Opened spreadsheet: {spreadsheet_name}")
    except gspread.exceptions.SpreadsheetNotFound:
        sh = gc.create(spreadsheet_name)
        log.info(f"Created new spreadsheet: {spreadsheet_name}")

    # Open or create worksheet
    try:
        ws = sh.worksheet(sheet_name)
    except gspread.exceptions.WorksheetNotFound:
        ws = sh.add_worksheet(title=sheet_name, rows=5000, cols=10)
        ws.append_row(
            ["material_name", "quotation_date", "price", "unit"],
            value_input_option="USER_ENTERED",
        )
        log.info(f"Created worksheet '{sheet_name}' with headers.")

    return ws, sh.url


def update_google_sheet(records: list[dict]) -> str:
    """Append records to Google Sheet. Returns spreadsheet URL."""
    ws, url = _get_worksheet()

    rows = [
        [r["material_name"], r["quotation_date"], r["price"], r["unit"]]
        for r in records
    ]
    ws.append_rows(rows, value_input_option="USER_ENTERED")
    log.info(f"Appended {len(rows)} rows to Google Sheet.")
    return url


# ─────────────────────────────────────────────────────────────────────────────
#  Email Notification (Gmail SMTP + App Password)
# ─────────────────────────────────────────────────────────────────────────────
def send_notification(subject: str, body_html: str) -> None:
    """Send HTML email via Gmail SMTP SSL."""
    smtp_email = CFG.get("smtp_email", "")
    smtp_pass  = CFG.get("smtp_password", "")

    if not smtp_email or not smtp_pass:
        log.warning("SMTP credentials not configured — skipping email.")
        return

    to_addr = CFG.get("notification_email", "fulwin@gmail.com")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = smtp_email
    msg["To"]      = to_addr
    msg.attach(MIMEText(body_html, "html", "utf-8"))

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as srv:
            srv.login(smtp_email, smtp_pass)
            srv.sendmail(smtp_email, to_addr, msg.as_string())
        log.info(f"Notification email sent → {to_addr}")
    except Exception as exc:
        log.error(f"Email send failed: {exc}")


def _build_email_html(
    record_count: int,
    sheet_url: str,
    success: bool,
    error_msg: str = "",
) -> tuple[str, str]:
    """Return (subject, html_body) for success or failure emails."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if success:
        subject = f"✅ [Commodity Tracker] {now[:10]} — {record_count} records updated"
        body = f"""
<html><body style="font-family:Arial,sans-serif;color:#333;">
<h2 style="color:#2e7d32;">✅ Commodity Tracker — Daily Update Success</h2>
<table style="border-collapse:collapse;width:400px;">
  <tr><td style="padding:4px 8px;"><b>Date</b></td><td>{now}</td></tr>
  <tr><td style="padding:4px 8px;"><b>Records Appended</b></td><td>{record_count}</td></tr>
  <tr><td style="padding:4px 8px;"><b>Categories</b></td><td>Metals, Industrial</td></tr>
  <tr><td style="padding:4px 8px;"><b>Source</b></td><td>tradingeconomics.com</td></tr>
</table>
<p style="margin-top:16px;">
  <a href="{sheet_url}"
     style="background:#1a73e8;color:#fff;padding:8px 16px;border-radius:4px;text-decoration:none;">
    View Google Sheet
  </a>
</p>
<hr style="margin-top:32px;border:none;border-top:1px solid #ddd;">
<p style="font-size:11px;color:#888;">Automated by Commodity Tracker — Windows Task Scheduler</p>
</body></html>"""
    else:
        subject = f"❌ [Commodity Tracker] {now[:10]} — ERROR"
        body = f"""
<html><body style="font-family:Arial,sans-serif;color:#333;">
<h2 style="color:#c62828;">❌ Commodity Tracker — Error Report</h2>
<p><b>Date:</b> {now}</p>
<p><b>Error:</b></p>
<pre style="background:#fff3e0;padding:12px;border-radius:4px;">{error_msg}</pre>
<p>Please check the log file on the server for details.</p>
</body></html>"""

    return subject, body


# ─────────────────────────────────────────────────────────────────────────────
#  Main Entry Point
# ─────────────────────────────────────────────────────────────────────────────
def main() -> int:
    global CFG
    CFG = load_config()
    log.info("Commodity Tracker starting …")

    sheet_url    = ""
    record_count = 0
    error_msg    = ""

    try:
        # 1️⃣  Scrape
        records = scrape_commodities()
        if not records:
            raise RuntimeError(
                "Scraping returned 0 records. "
                "Check debug_page.html for page structure changes."
            )
        record_count = len(records)

        # 2️⃣  Write to Google Sheets
        sheet_url = update_google_sheet(records)

        # 3️⃣  Success email
        subject, body = _build_email_html(record_count, sheet_url, success=True)
        send_notification(subject, body)

        log.info(f"✅ All done — {record_count} records written to Google Sheet.")
        return 0

    except Exception as exc:
        error_msg = str(exc)
        log.error(f"Fatal error: {error_msg}", exc_info=True)

        # Error email
        subject, body = _build_email_html(0, sheet_url, success=False, error_msg=error_msg)
        send_notification(subject, body)
        return 1


if __name__ == "__main__":
    sys.exit(main())
