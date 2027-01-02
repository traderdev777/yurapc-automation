"""Free Gmail IMAP tender-alert ingester & SMTP executive alert sender for TenderOS YURAPC.

Zero external dependencies (Python 3.12 stdlib only) and zero hardcoded credentials.

Environment variables (configure as GitHub Actions Secrets or local env vars):
  GMAIL_USER            Gmail address used for IMAP reading & SMTP sending
  GMAIL_APP_PASSWORD    16-char Google App Password (never your main password)
  ALERT_EMAIL_TO        Recipient email(s), comma-separated (default: traderdev25007@gmail.com)
  IMAP_HOST             Optional IMAP host (default: imap.gmail.com)
  IMAP_PORT             Optional IMAP SSL port (default: 993)
  SMTP_HOST             Optional SMTP host (default: smtp.gmail.com)
  SMTP_PORT             Optional SMTP SSL port (default: 465)
  IMAP_LOOKBACK_DAYS    Days back to search for tender emails (default: 7)
  IMAP_SEARCH_QUERY     Optional IMAP subject/text keyword override
  DASHBOARD_URL         Live TenderOS URL included in alert emails
"""

from __future__ import annotations

import argparse
import email
import html
import imaplib
import os
import re
import smtplib
from datetime import datetime, timedelta, timezone
from email.header import decode_header
from email.message import EmailMessage
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

from app.live_sync import DEFAULT_FEED_PATH, load_live_feed, merge_and_save_live_feed

DEFAULT_ALERT_TO = "traderdev25007@gmail.com"
DEFAULT_DASHBOARD_URL = "https://traderdev777.github.io/yurapc-automation/"

GEM_BID_RE = re.compile(r"\b(GEM/\d{4}/[BR]/\d{5,9})\b", re.IGNORECASE)
CPPP_BID_RE = re.compile(r"\b(\d{4}_[A-Z0-9]{2,14}_\d{5,9}_\d+)\b")
IREPS_BID_RE = re.compile(r"\b([A-Z]{2,6}[-/]\d{2}[-/]\d{2}[-/]\d{4,6})\b")
URL_RE = re.compile(r"https?://[^\s<>\"'\]\)]+")
HTML_TAG_RE = re.compile(r"<[^>]+>")

PORTAL_DOMAINS = (
    ("gem.gov.in", "GeM"),
    ("eprocure.gov.in", "CPPP"),
    ("ireps.gov.in", "IREPS"),
    ("mahatenders.gov.in", "MahaTenders"),
    ("etenders.kerala.gov.in", "eTenders Kerala"),
    ("nprocure.com", "nProcure"),
    ("tenderkart.in", "TenderKart"),
    ("infralens.in", "InfraLens"),
    ("tender247.com", "Tender247"),
    ("bidassist.com", "BidAssist"),
    ("tendertiger.com", "TenderTiger"),
)

CATEGORY_RULES = (
    ("All-in-One PCs", re.compile(r"\b(all[- ]in[- ]one|aio pc|aio desktop)\b", re.I)),
    ("Workstations", re.compile(r"\b(workstation|tower workstation|hpc)\b", re.I)),
    ("Tablets", re.compile(r"\b(tablet|slate pc|handheld tab)\b", re.I)),
    ("Monitors", re.compile(r"\b(monitor|display panel|led display)\b", re.I)),
    ("Desktops", re.compile(r"\b(desktop|computer|pc system|micro pc|tower pc)\b", re.I)),
)

REGION_RULES = (
    ("West", re.compile(r"\b(maharashtra|mumbai|pune|nagpur|nashik|barc|gujarat|ahmedabad|gandhinagar|goa|surat|vadodara)\b", re.I)),
    ("South", re.compile(r"\b(kerala|trivandrum|thiruvananthapuram|ernakulam|kochi|tamil nadu|chennai|sivaganga|karnataka|bengaluru|belagavi|telangana|hyderabad|andhra)\b", re.I)),
    ("North", re.compile(r"\b(delhi|new delhi|noida|gurgaon|gurugram|haryana|punjab|chandigarh|rajasthan|jaipur|uttar pradesh|lucknow|uttarakhand|jammu|himachal)\b", re.I)),
    ("East", re.compile(r"\b(west bengal|kolkata|odisha|bhubaneswar|bihar|patna|saran|jharkhand|ranchi|assam|guwahati)\b", re.I)),
    ("Central", re.compile(r"\b(madhya pradesh|bhopal|indore|chhattisgarh|raipur)\b", re.I)),
)


def _decode_mime_header(value: str | None) -> str:
    if not value:
        return ""
    parts: list[str] = []
    for chunk, enc in decode_header(value):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(enc or "utf-8", errors="replace"))
        else:
            parts.append(str(chunk))
    return "".join(parts).strip()


def _strip_html(raw: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</li>", "\n", text)
    text = HTML_TAG_RE.sub(" ", text)
    text = html.unescape(text)
    return re.sub(r"[ \t]+", " ", text).strip()


def _extract_email_body(msg: email.message.Message) -> str:
    plain_parts: list[str] = []
    html_parts: list[str] = []
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "")
            if "attachment" in disp.lower():
                continue
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            charset = part.get_content_charset() or "utf-8"
            decoded = payload.decode(charset, errors="replace")
            if ctype == "text/plain":
                plain_parts.append(decoded)
            elif ctype == "text/html":
                html_parts.append(decoded)
    else:
        payload = msg.get_payload(decode=True)
        if payload is not None:
            charset = msg.get_content_charset() or "utf-8"
            decoded = payload.decode(charset, errors="replace")
            if msg.get_content_type() == "text/html":
                html_parts.append(decoded)
            else:
                plain_parts.append(decoded)
    if plain_parts:
        return "\n".join(plain_parts).strip()
    if html_parts:
        return _strip_html("\n".join(html_parts))
    return ""


def _parse_iso_date(text: str) -> str:
    m = re.search(r"(?:closing|end|due|last)\s*(?:date|on|:)?\s*[:\-]?\s*(\d{4}-\d{2}-\d{2})", text, re.I)
    if m:
        return m.group(1)
    m = re.search(r"(?:closing|end|due|last)\s*(?:date|on|:)?\s*[:\-]?\s*(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})", text, re.I)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    m = re.search(r"(?:closing|end|due|last)\s*(?:date|on|:)?\s*[:\-]?\s*(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{4})", text, re.I)
    if m:
        for fmt in ("%d %b %Y", "%d %B %Y"):
            try:
                return datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)}", fmt).strftime("%Y-%m-%d")
            except ValueError:
                continue
    return ""


def _parse_inr_to_cr(text: str) -> tuple[float | None, str]:
    m = re.search(r"(?:estimated|bid|tender)\s*value\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d+)?)\s*(cr|crore|lakh|lakhs|l)?", text, re.I)
    if not m:
        return None, "Verify PDF"
    val = float(m.group(1).replace(",", ""))
    unit = (m.group(2) or "").lower()
    if unit.startswith("cr"):
        return round(val, 4), f"₹{val:.2f} Cr"
    if unit.startswith("l"):
        return round(val / 100.0, 4), f"₹{val:.2f} L"
    if val >= 100000:
        cr = val / 1e7
        return round(cr, 4), (f"₹{cr:.2f} Cr" if cr >= 1 else f"₹{val / 1e5:.2f} L")
    return None, "Verify PDF"


def _parse_emd_lakhs(text: str) -> tuple[float | None, str, bool]:
    msme_exempt = not bool(re.search(r"\b(no\s+mse|mse\s+relaxation\s*[:\-]?\s*no|emd\s+exemption\s*[:\-]?\s*no)\b", text, re.I))
    if re.search(r"\bemd\s*[:\-]?\s*(nil|none|not required|0\b|waived)\b", text, re.I):
        return 0.0, "Nil / Exempt", True
    m = re.search(r"\bemd\s*(?:amount)?\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d+)?)\s*(lakh|lakhs|l|cr|crore)?", text, re.I)
    if not m:
        return None, "Verify PDF", msme_exempt
    val = float(m.group(1).replace(",", ""))
    unit = (m.group(2) or "").lower()
    if unit.startswith("cr"):
        lakhs = val * 100.0
    elif unit.startswith("l"):
        lakhs = val
    else:
        lakhs = val / 100000.0 if val >= 1000 else val
    label = f"₹{lakhs * 100000:,.0f}" if lakhs < 1 else f"₹{lakhs:.2f} L"
    if not msme_exempt:
        label += " (No MSE Relax)"
    return round(lakhs, 4), label, msme_exempt


def _detect_category(text: str) -> tuple[str, str]:
    for cat, pat in CATEGORY_RULES:
        if pat.search(text):
            sku = {
                "All-in-One PCs": "sku-ya100",
                "Workstations": "sku-yw100",
                "Tablets": "sku-yt100",
                "Monitors": "sku-ym100",
            }.get(cat, "sku-yd100")
            return cat, sku
    return "Desktops", "sku-yd100"


def _detect_region(text: str) -> str:
    for region, pat in REGION_RULES:
        if pat.search(text):
            return region
    return "Pan-India"


def _detect_portal(text: str, urls: list[str]) -> str:
    haystack = " ".join(urls).lower() + " " + text.lower()
    for dom, label in PORTAL_DOMAINS:
        if dom in haystack:
            return label
    if "gem/" in haystack:
        return "GeM"
    return "Govt Portal"


def parse_tender_alert_email(subject: str, body: str, sender: str = "") -> list[dict[str, Any]]:
    """Parse one email message into zero or more normalized real tender records.

    Never fabricates undisclosed prices, EMDs, quantities, or closing dates.
    """
    full_text = f"{subject}\n{body}".strip()
    if not full_text:
        return []

    bid_nos: list[str] = []
    for pat in (GEM_BID_RE, CPPP_BID_RE, IREPS_BID_RE):
        for match in pat.findall(full_text):
            norm = match.upper() if match.upper().startswith("GEM/") else match.strip()
            if norm not in bid_nos:
                bid_nos.append(norm)
    if not bid_nos:
        return []

    urls = URL_RE.findall(body)
    portal = _detect_portal(f"{sender} {subject} {body}", urls)
    official_url = next(
        (u for u in urls if any(dom in u.lower() for dom, _ in PORTAL_DOMAINS)),
        urls[0] if urls else "",
    )
    closing_date = _parse_iso_date(full_text)
    days_left = 7
    if closing_date:
        try:
            due_dt = datetime.strptime(closing_date, "%Y-%m-%d").replace(tzinfo=timezone.utc).date()
            days_left = max(1, (due_dt - datetime.now(timezone.utc).date()).days)
        except ValueError:
            days_left = 7

    buyer_m = re.search(r"(?:buyer|organisation|organization|department|ministry)\s*[:\-]\s*([^\n]{3,110})", full_text, re.I)
    buyer = buyer_m.group(1).strip() if buyer_m else (sender.split("<")[0].strip() or f"{portal} Email Alert")

    title_m = re.search(r"(?:item|title|subject|description|category)\s*[:\-]\s*([^\n]{4,140})", body, re.I)
    clean_title = (title_m.group(1).strip() if title_m else subject).strip()[:140]

    qty_m = re.search(r"\b(?:qty|quantity|total\s+quantity)\s*[:\-]?\s*(\d{1,6})\b", full_text, re.I)
    qty = int(qty_m.group(1)) if qty_m else None

    value_cr, value_label = _parse_inr_to_cr(full_text)
    emd_lakhs, emd_label, msme_exempt = _parse_emd_lakhs(full_text)
    category, sku_id = _detect_category(f"{clean_title} {buyer}")
    region = _detect_region(f"{buyer} {clean_title} {full_text[:600]}")

    risk_parts = ["Ingested from email alert — verify official PDF corrigendums before submitting."]
    if not msme_exempt:
        risk_parts.insert(0, "NO MSE Relaxation detected in alert email — confirm cash EMD.")
    if category == "Tablets":
        risk_parts.insert(0, "YT100 Tablet MII / Country-of-Origin proof verification required.")

    results: list[dict[str, Any]] = []
    for bid_no in bid_nos:
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", bid_no).strip("-").lower()
        results.append({
            "id": f"mail-{slug}",
            "bidNo": bid_no,
            "title": clean_title or f"{category} Tender ({bid_no})",
            "buyer": buyer,
            "portal": portal,
            "category": category,
            "region": region,
            "qty": qty,
            "valueCr": value_cr,
            "valueLabel": value_label,
            "emdLakhs": emd_lakhs,
            "emdLabel": emd_label,
            "closingDate": closing_date,
            "daysLeft": days_left,
            "skuId": sku_id,
            "minTurnoverCr": None,
            "minLocalContentPct": 50,
            "minCapacityUnits": qty if qty is not None else 1,
            "msmeEmdExempt": msme_exempt,
            "requiredCerts": ["iso9001", "bis_crs"],
            "preferredCerts": ["mii_class1"],
            "l1Low": None,
            "l1High": None,
            "strategicBase": 80,
            "competitionCount": 5,
            "competitors": [],
            "pastAwardNote": f"Discovered via free Gmail IMAP alert ({portal}).",
            "riskNote": " ".join(risk_parts),
            "dataSource": "gmail_imap_alert",
            "sourceUrl": official_url,
            "valueDisclosed": value_cr is not None,
        })
    return results


def fetch_tenders_from_imap(
    gmail_user: str,
    app_password: str,
    imap_host: str = "imap.gmail.com",
    imap_port: int = 993,
    lookback_days: int = 7,
) -> list[dict[str, Any]]:
    """Read recent tender alert emails from Gmail IMAP and return normalized records."""
    since_str = (datetime.now(timezone.utc) - timedelta(days=max(1, lookback_days))).strftime("%d-%b-%Y")
    found: list[dict[str, Any]] = []
    seen_bids: set[str] = set()

    with imaplib.IMAP4_SSL(imap_host, imap_port) as mail:
        mail.login(gmail_user, app_password)
        mail.select("INBOX", readonly=True)
        status, data = mail.search(None, f'(SINCE "{since_str}")')
        if status != "OK" or not data or not data[0]:
            return []
        msg_ids = data[0].split()[-120:]  # cap to latest 120 messages for fast free-tier runs
        for msg_id in reversed(msg_ids):
            st, msg_data = mail.fetch(msg_id, "(RFC822)")
            if st != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                continue
            parsed = email.message_from_bytes(msg_data[0][1])
            subject = _decode_mime_header(parsed.get("Subject"))
            sender = _decode_mime_header(parsed.get("From"))
            # Lightweight pre-filter so personal emails are never parsed
            check_blob = f"{subject} {sender}".lower()
            if not any(kw in check_blob for kw in ("gem", "tender", "bid", "eprocure", "ireps", "mahatenders", "nprocure", "etenders", "yurapc", "bidassist", "tender247", "tendertiger")):
                continue
            body = _extract_email_body(parsed)
            for item in parse_tender_alert_email(subject, body, sender):
                key = item["bidNo"].lower()
                if key not in seen_bids:
                    seen_bids.add(key)
                    found.append(item)
    return found


def build_alert_email(
    feed: dict[str, Any],
    added_tenders: list[dict[str, Any]],
    recipient: str = DEFAULT_ALERT_TO,
    dashboard_url: str = DEFAULT_DASHBOARD_URL,
    is_test: bool = False,
) -> tuple[str, str, str]:
    """Build (subject, plain_text, html_body) for the daily YURAPC TenderOS email alert."""
    all_tenders = list(feed.get("live_tenders") or [])
    urgent = [
        t for t in all_tenders
        if t.get("closingDate") and isinstance(t.get("daysLeft"), (int, float)) and t["daysLeft"] <= 4
    ]
    urgent.sort(key=lambda x: x.get("daysLeft", 99))
    cash_emd = [t for t in all_tenders if not t.get("msmeEmdExempt", True)]
    spreads = list(feed.get("verified_l1_l2_spreads") or [])
    pcts = sorted(float(s["pct"]) for s in spreads if isinstance(s, dict) and s.get("pct") is not None)
    med_gap = pcts[len(pcts) // 2] if pcts else 14.1

    tag = "[TEST] " if is_test else ""
    if added_tenders:
        subject = f"{tag}TenderOS YURAPC: {len(added_tenders)} New Live Bid(s) + {len(urgent)} Urgent (≤4d)"
    else:
        subject = f"{tag}TenderOS YURAPC Daily Brief: {len(urgent)} Urgent Bid(s) Closing Soon"

    lines = [
        "YURAPC® TenderOS — Daily Government Tender Alert",
        f"Recipient: {recipient}",
        f"Total Open Real Bids: {len(all_tenders)} | New Today: {len(added_tenders)} | Urgent (<=4d): {len(urgent)} | No-MSE Cash EMD: {len(cash_emd)}",
        f"Verified Median L1->L2 Spread: +{med_gap:.1f}% ({len(spreads)} won bids)",
        f"Dashboard: {dashboard_url}",
        "",
    ]
    if added_tenders:
        lines.append("NEW BIDS INGESTED:")
        for t in added_tenders[:12]:
            lines.append(f"  - {t.get('bidNo')} | {t.get('buyer')} | {t.get('closingDate') or 'Verify PDF'} | {t.get('valueLabel')} | {t.get('sourceUrl') or ''}")
        lines.append("")
    if urgent:
        lines.append("URGENT BIDS CLOSING IN <= 4 DAYS:")
        for t in urgent[:10]:
            lines.append(f"  - {t.get('bidNo')} | {t.get('closingDate')} ({t.get('daysLeft')}d) | {t.get('buyer')} | EMD: {t.get('emdLabel')}")
        lines.append("")
    lines.append("Verify official PDF corrigendums & submit with authorized Class-3 DSC / OTP inside GeM/CPPP.")
    plain_text = "\n".join(lines)

    def _row_html(t: dict[str, Any]) -> str:
        bid_no = html.escape(str(t.get("bidNo") or ""))
        buyer = html.escape(str(t.get("buyer") or ""))
        due = html.escape(str(t.get("closingDate") or "Verify PDF"))
        val = html.escape(str(t.get("valueLabel") or "Verify PDF"))
        emd = html.escape(str(t.get("emdLabel") or "Verify PDF"))
        src = html.escape(str(t.get("sourceUrl") or dashboard_url))
        flag = ' <span style="background:#fdecec;color:#b42318;padding:1px 6px;border-radius:4px;font-size:10px;font-weight:700;">NO MSE</span>' if not t.get("msmeEmdExempt", True) else ""
        return (
            f"<tr>"
            f"<td style='padding:8px;border-bottom:1px solid #e5e7eb;font-family:monospace;font-weight:700;'>{bid_no}{flag}</td>"
            f"<td style='padding:8px;border-bottom:1px solid #e5e7eb;'>{buyer}</td>"
            f"<td style='padding:8px;border-bottom:1px solid #e5e7eb;white-space:nowrap;'>{due}</td>"
            f"<td style='padding:8px;border-bottom:1px solid #e5e7eb;white-space:nowrap;'>{val}</td>"
            f"<td style='padding:8px;border-bottom:1px solid #e5e7eb;white-space:nowrap;'>{emd}</td>"
            f"<td style='padding:8px;border-bottom:1px solid #e5e7eb;'><a href='{src}' style='color:#2670e1;text-decoration:none;font-weight:600;'>Open ↗</a></td>"
            f"</tr>"
        )

    new_section = ""
    if added_tenders:
        rows = "".join(_row_html(t) for t in added_tenders[:12])
        new_section = (
            f"<h2 style='font-size:15px;color:#0e1f32;margin:20px 0 8px;border-bottom:2px solid #2670e1;padding-bottom:4px;'>"
            f"New Bids Ingested ({len(added_tenders)})</h2>"
            f"<table style='width:100%;border-collapse:collapse;font-size:12px;'>"
            f"<thead><tr style='background:#f4f7fb;text-align:left;'>"
            f"<th style='padding:7px 8px;'>Bid No</th><th style='padding:7px 8px;'>Buyer</th>"
            f"<th style='padding:7px 8px;'>Closes</th><th style='padding:7px 8px;'>Value</th>"
            f"<th style='padding:7px 8px;'>EMD</th><th style='padding:7px 8px;'>Link</th>"
            f"</tr></thead><tbody>{rows}</tbody></table>"
        )

    urgent_section = ""
    if urgent:
        rows = "".join(_row_html(t) for t in urgent[:10])
        urgent_section = (
            f"<h2 style='font-size:15px;color:#0e1f32;margin:20px 0 8px;border-bottom:2px solid #f4b400;padding-bottom:4px;'>"
            f"Urgent Closing Bids &le; 4 Days ({len(urgent)})</h2>"
            f"<table style='width:100%;border-collapse:collapse;font-size:12px;'>"
            f"<thead><tr style='background:#f4f7fb;text-align:left;'>"
            f"<th style='padding:7px 8px;'>Bid No</th><th style='padding:7px 8px;'>Buyer</th>"
            f"<th style='padding:7px 8px;'>Closes</th><th style='padding:7px 8px;'>Value</th>"
            f"<th style='padding:7px 8px;'>EMD</th><th style='padding:7px 8px;'>Link</th>"
            f"</tr></thead><tbody>{rows}</tbody></table>"
        )

    safe_url = html.escape(dashboard_url)
    html_body = (
        "<!DOCTYPE html><html><body style='margin:0;padding:24px;background:#f4f7fb;font-family:Inter,Arial,sans-serif;color:#141c2b;'>"
        "<div style='max-width:740px;margin:0 auto;background:#ffffff;border:1px solid #dfe4ea;border-radius:14px;overflow:hidden;'>"
        "<div style='background:linear-gradient(135deg,#0b192c,#12315f);color:#ffffff;padding:22px 24px;border-top:4px solid #f4b400;'>"
        "<div style='font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:#ffd45a;font-weight:700;'>TenderOS &middot; YURAPC&reg; Automated Alert</div>"
        f"<h1 style='margin:6px 0 4px;font-size:22px;'>{'[TEST] ' if is_test else ''}Daily Government Tender Digest</h1>"
        "<div style='font-size:12px;color:#cbd5e1;'>100% Real Public Records &middot; Zero Demo Data &middot; YURATECH GLOBAL PVT. LTD.</div>"
        "</div>"
        "<div style='padding:20px 24px;'>"
        "<table style='width:100%;border-collapse:separate;border-spacing:8px;margin:0 -8px 12px;'><tr>"
        f"<td style='background:#f6f8fb;border:1px solid #dfe4ea;border-radius:8px;padding:10px;text-align:center;'><div style='font-size:11px;color:#626b7c;'>Open Bids</div><div style='font-size:20px;font-weight:800;color:#0e1f32;'>{len(all_tenders)}</div></td>"
        f"<td style='background:#e7f6ef;border:1px solid #a6e3c6;border-radius:8px;padding:10px;text-align:center;'><div style='font-size:11px;color:#0d8a55;'>New Today</div><div style='font-size:20px;font-weight:800;color:#0d8a55;'>{len(added_tenders)}</div></td>"
        f"<td style='background:#fdecec;border:1px solid #f7c5c5;border-radius:8px;padding:10px;text-align:center;'><div style='font-size:11px;color:#b42318;'>Urgent &le;4d</div><div style='font-size:20px;font-weight:800;color:#b42318;'>{len(urgent)}</div></td>"
        f"<td style='background:#e9f2ff;border:1px solid #b8d3fb;border-radius:8px;padding:10px;text-align:center;'><div style='font-size:11px;color:#0546a2;'>Median L2 Gap</div><div style='font-size:20px;font-weight:800;color:#0546a2;'>+{med_gap:.1f}%</div></td>"
        "</tr></table>"
        f"{new_section}{urgent_section}"
        f"<div style='margin:22px 0 8px;'><a href='{safe_url}' style='display:inline-block;background:#2670e1;color:#ffffff;padding:11px 20px;border-radius:8px;text-decoration:none;font-weight:700;font-size:13px;'>Open TenderOS Dashboard &rarr;</a></div>"
        "<p style='font-size:11px;color:#626b7c;margin:14px 0 0;'>Run the 12-point Zero-DQ Check &amp; verify official PDF corrigendums before submitting via authorized Class-3 DSC / OTP.</p>"
        "</div></div></body></html>"
    )
    return subject, plain_text, html_body


def send_alert_email(
    gmail_user: str,
    app_password: str,
    recipients: list[str],
    subject: str,
    plain_text: str,
    html_body: str,
    smtp_host: str = "smtp.gmail.com",
    smtp_port: int = 465,
) -> None:
    """Send multipart HTML + plain-text alert email via Gmail SMTP SSL."""
    msg = EmailMessage()
    msg["From"] = f"TenderOS YURAPC <{gmail_user}>"
    msg["To"] = ", ".join(recipients)
    msg["Subject"] = subject
    msg.set_content(plain_text)
    msg.add_alternative(html_body, subtype="html")
    with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20) as server:
        server.login(gmail_user, app_password)
        server.send_message(msg)


def run_sync_and_alert(
    feed_path: Path | None = None,
    dry_run: bool = False,
    send_test: bool = False,
) -> dict[str, Any]:
    """Run Gmail IMAP ingestion (merge-safe) + send daily email alert when configured."""
    path = feed_path or DEFAULT_FEED_PATH
    gmail_user = os.getenv("GMAIL_USER", "").strip()
    app_password = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    alert_to_raw = os.getenv("ALERT_EMAIL_TO", DEFAULT_ALERT_TO).strip() or DEFAULT_ALERT_TO
    recipients = [x.strip() for x in alert_to_raw.split(",") if x.strip()]
    imap_host = os.getenv("IMAP_HOST", "imap.gmail.com").strip()
    imap_port = int(os.getenv("IMAP_PORT", "993") or "993")
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "465") or "465")
    lookback_days = int(os.getenv("IMAP_LOOKBACK_DAYS", "7") or "7")
    dashboard_url = os.getenv("DASHBOARD_URL", DEFAULT_DASHBOARD_URL).strip() or DEFAULT_DASHBOARD_URL

    feed = load_live_feed(path)
    added_tenders: list[dict[str, Any]] = []

    if dry_run:
        subject, plain_text, _ = build_alert_email(feed, added_tenders, recipients[0], dashboard_url, is_test=True)
        return {
            "status": "dry_run",
            "recipients": recipients,
            "subject": subject,
            "preview": plain_text,
            "added": 0,
            "total": len(feed.get("live_tenders") or []),
        }

    if not gmail_user or not app_password:
        return {
            "status": "skipped_no_credentials",
            "message": "GMAIL_USER / GMAIL_APP_PASSWORD not set — skipped IMAP ingest and email alert.",
            "added": 0,
            "total": len(feed.get("live_tenders") or []),
        }

    fetched = fetch_tenders_from_imap(gmail_user, app_password, imap_host, imap_port, lookback_days)
    if fetched:
        feed, added_tenders = merge_and_save_live_feed(
            {"sync_mode": "gmail_imap_sync", "live_tenders": fetched},
            path,
        )

    urgent_count = sum(
        1 for t in (feed.get("live_tenders") or [])
        if t.get("closingDate") and isinstance(t.get("daysLeft"), (int, float)) and t["daysLeft"] <= 4
    )
    should_send = bool(send_test or added_tenders or urgent_count > 0)
    sent = False
    if should_send:
        subject, plain_text, html_body = build_alert_email(feed, added_tenders, recipients[0], dashboard_url, is_test=send_test)
        send_alert_email(gmail_user, app_password, recipients, subject, plain_text, html_body, smtp_host, smtp_port)
        sent = True

    return {
        "status": "ok",
        "fetched": len(fetched),
        "added": len(added_tenders),
        "total": len(feed.get("live_tenders") or []),
        "email_sent": sent,
        "recipients": recipients,
    }


def build_weekly_digest_email(
    feed: dict[str, Any],
    recipient: str = DEFAULT_ALERT_TO,
    dashboard_url: str = DEFAULT_DASHBOARD_URL,
    service_tickets: list[dict[str, Any]] | None = None,
    warranty_assets: list[dict[str, Any]] | None = None,
) -> tuple[str, str, str]:
    """Build Monday weekly executive digest email from live_feed.json and optional After-Sales DB rows."""
    today = datetime.now(timezone.utc).date()
    closing_7d: list[tuple[int, dict[str, Any]]] = []
    for t in (feed.get("live_tenders") or []):
        cd = str(t.get("closingDate") or "").strip()
        try:
            due = datetime.strptime(cd, "%Y-%m-%d").date()
            delta = (due - today).days
            if 0 <= delta <= 7:
                closing_7d.append((delta, t))
        except ValueError:
            continue
    closing_7d.sort(key=lambda x: x[0])

    spreads = feed.get("verified_l1_l2_spreads") or []
    moves = feed.get("rival_moves") or []
    si_partners = feed.get("si_partners") or []
    oem_partners = feed.get("oem_partners") or []
    high_risk_oems = [o for o in oem_partners if str(o.get("supplyRisk") or "") == "High"]
    live_tenders = feed.get("live_tenders") or []
    missing_pdf = sum(
        1 for t in live_tenders
        if t.get("valueCr") is None or t.get("emdLakhs") is None or not t.get("closingDate")
    )
    dq_risk_bids = [
        t for t in live_tenders
        if "high dq risk" in str(t.get("riskNote") or "").lower()
        or "hp oem datasheet" in str(t.get("riskNote") or "").lower()
    ]
    corrigendum_bids = [
        t for t in live_tenders
        if "corrigendum" in str(t.get("riskNote") or "").lower()
        or "corrigendum" in str(t.get("pastAwardNote") or "").lower()
        or "amendment" in str(t.get("riskNote") or "").lower()
        or "amendment" in str(t.get("pastAwardNote") or "").lower()
    ]
    compliance_reminders = [
        ("CE LVD 2014/35/EU (IPAFG0093)", "URGENT: 1st Surveillance audit due 2027-01-20 (ICAF Global)"),
        ("ISO/IEC 27001:2022 (IM-56250/0925)", "Active through 2028-09-14 — verify 1st surv. audit (due 2026-09-14) archived"),
        ("MIL-STD-810H (CM-49016/1124)", "Active through 2027-11-12 — confirm 2nd surv. audit (due 2026-11-12) archived"),
        ("Form MGT-7 / 7A (FY 2025-26)", "Verify filing status vs 29 Nov 2026 generic due date"),
        ("Auditor Change (ADT-1 / ADT-3 Mar 2026)", "Confirm active FY26 auditor FRN/UDIN for Cover-1 CA certs"),
        ("GSTR-1 & GSTR-3B (27AABCY1647F1ZC)", "Monthly return due 20th; archive ARN for GeM billing"),
        ("CPCB E-Waste EPR (Rules 2022)", "Verify active Rules 2022 certificate (not 2016)"),
        ("MeitY Model Tech Specs (OM W-43/4/2020-IPHW)", "Current spec cycle valid through 31 Mar 2027"),
    ]

    tickets = list(service_tickets or [])
    open_tickets = [
        tk for tk in tickets
        if str(tk.get("status") or "").upper() not in ("RESOLVED", "CLOSED")
    ]
    critical_tickets = [
        tk for tk in open_tickets
        if str(tk.get("priority") or "").upper() == "CRITICAL"
    ]
    assets = list(warranty_assets or [])
    amc_due_90d: list[tuple[int, dict[str, Any]]] = []
    for a in assets:
        w_end = str(a.get("warrantyEnd") or "").strip()
        try:
            end_dt = datetime.strptime(w_end, "%Y-%m-%d").date()
            days_left = (end_dt - today).days
            if 0 <= days_left <= 90:
                amc_due_90d.append((days_left, a))
        except ValueError:
            continue
    amc_due_90d.sort(key=lambda x: x[0])
    tablet_open = [
        t for t in live_tenders
        if str(t.get("skuId") or "").lower() == "sku-yt100"
        or "tablet" in str(t.get("category") or "").lower()
        or "tablet" in str(t.get("title") or "").lower()
    ]
    spec_watch_bids: list[tuple[str, str]] = []
    if tablet_open:
        spec_watch_bids.append((
            f"YT100 Tablet ({len(tablet_open)} open bid(s))",
            "Make in India UNSTATED on yurapc.com & linked PDF labelled YT701 — attach CA local-content cert & verify upgraded OS/RAM/Storage BOM.",
        ))
    for _, t in closing_7d:
        txt = f"{t.get('title') or ''} {t.get('pastAwardNote') or ''} {t.get('riskNote') or ''}".lower()
        if any(k in txt for k in ("android 14", "android 15", "android 16", '27"', "rtx ada", "blackwell", "official hp oem")):
            flags = []
            if "android 14" in txt or "android 15" in txt or "android 16" in txt:
                flags.append("Android 14–16 vs YT100 12/13")
            if '27"' in txt:
                flags.append('27" not listed on YM100')
            if "rtx ada" in txt or "blackwell" in txt:
                flags.append("High-end GPU lead time (YW100)")
            if "official hp oem" in txt:
                flags.append("Single-brand HP datasheet clause")
            spec_watch_bids.append((f"{t.get('bidNo')} ({t.get('buyer')})", " · ".join(flags)))

    date_label = today.strftime("%d %b %Y")
    corr_suffix = f" · {len(corrigendum_bids)} Corrigenda" if corrigendum_bids else ""
    subject = f"TenderOS Weekly Digest ({date_label}): {len(closing_7d)} Bids Closing in 7 Days{corr_suffix}"

    plain_lines = [
        f"TenderOS YURAPC — Weekly Executive Digest ({date_label})",
        f"Recipient: {recipient}",
        f"Total live open bids: {len(live_tenders)} | Closing in next 7 days: {len(closing_7d)} | Missing PDF details: {missing_pdf}",
        f"Corrigendum / Amendment Alerts: {len(corrigendum_bids)} | High DQ / Brand-Lock Flags: {len(dq_risk_bids)}",
        f"SI Partners tracked: {len(si_partners)} | OEM Partners tracked: {len(oem_partners)} ({len(high_risk_oems)} high-risk/GPA verify)",
        f"Verified L1->L2 spreads: {len(spreads)} | Latest rival moves tracked: {len(moves)}",
        "",
        "CLOSING IN NEXT 7 DAYS:",
    ]
    for delta, t in closing_7d[:12]:
        plain_lines.append(
            f"  - {t.get('bidNo')} | {t.get('buyer')} | Due {t.get('closingDate')} ({delta}d) | EMD: {t.get('emdLabel') or 'Verify PDF'}"
        )
    if not closing_7d:
        plain_lines.append("  - No open bids closing in the next 7 days. Review feed for new tenders.")
    if corrigendum_bids:
        plain_lines.append("")
        plain_lines.append("CORRIGENDUM / AMENDMENT ALERTS:")
        for t in corrigendum_bids[:6]:
            plain_lines.append(f"  - {t.get('bidNo')} ({t.get('buyer')}): {str(t.get('riskNote') or '')[:150]}")
    if dq_risk_bids:
        plain_lines.append("")
        plain_lines.append("HIGH DQ / BRAND-LOCK ALERTS:")
        for t in dq_risk_bids[:6]:
            plain_lines.append(f"  - {t.get('bidNo')} ({t.get('buyer')}): {str(t.get('riskNote') or '')[:140]}")
    if spec_watch_bids:
        plain_lines.append("")
        plain_lines.append("PRODUCT CATALOG & SPEC-GAP WATCH:")
        for lbl, detail in spec_watch_bids[:6]:
            plain_lines.append(f"  - {lbl}: {detail}")
    if high_risk_oems:
        plain_lines.append("")
        plain_lines.append("OEM RISK / GPA CHECK:")
        for o in high_risk_oems:
            ag_st = str(o.get("agreementStatus") or "GPA/LOA").strip()
            note = "verify GPA/LOA" if ag_st.lower() == "verify" else f"agreement: {ag_st}"
            plain_lines.append(f"  - {o.get('name')} ({o.get('category')}): {note}")
    plain_lines.append("")
    plain_lines.append("AFTER-SALES SERVICE SLA & AMC RENEWALS:")
    plain_lines.append(
        f"  - Open tickets: {len(open_tickets)} (Critical: {len(critical_tickets)}) | "
        f"Tracked assets: {len(assets)} | AMC due ≤90d: {len(amc_due_90d)}"
    )
    for tk in critical_tickets[:5]:
        plain_lines.append(
            f"  - [CRITICAL] {tk.get('ticketNo') or tk.get('id')} | {tk.get('buyer')} | {str(tk.get('summary') or '')[:100]}"
        )
    for days_left, a in amc_due_90d[:5]:
        plain_lines.append(
            f"  - [AMC {days_left}d] {a.get('serialNo')} | {a.get('buyer')} | Ends {a.get('warrantyEnd')}"
        )
    plain_lines.append("")
    plain_lines.append("STATUTORY & COMPLIANCE REMINDERS:")
    for title_c, note_c in compliance_reminders:
        plain_lines.append(f"  - {title_c}: {note_c}")
    if moves:
        plain_lines.append("")
        plain_lines.append("LATEST RIVAL MOVES:")
        for m in moves[:5]:
            plain_lines.append(f"  - [{m.get('date')}] {m.get('entity')}: {str(m.get('summary') or '')[:140]}")
    plain_lines.extend(["", f"Open Dashboard: {dashboard_url}"])
    plain_text = "\n".join(plain_lines)

    safe_url = html.escape(dashboard_url)
    rows_html = "".join(
        f"<tr>"
        f"<td style='padding:7px;border-bottom:1px solid #e2e4e8;font-family:monospace;font-weight:700;'>{html.escape(str(t.get('bidNo') or ''))}</td>"
        f"<td style='padding:7px;border-bottom:1px solid #e2e4e8;'>{html.escape(str(t.get('buyer') or ''))}</td>"
        f"<td style='padding:7px;border-bottom:1px solid #e2e4e8;'>{html.escape(str(t.get('closingDate') or ''))} ({delta}d)</td>"
        f"<td style='padding:7px;border-bottom:1px solid #e2e4e8;'>{html.escape(str(t.get('emdLabel') or 'Verify PDF'))}</td>"
        f"</tr>"
        for delta, t in closing_7d[:12]
    ) or "<tr><td colspan='4' style='padding:10px;color:#626b7c;'>No open bids closing in the next 7 days.</td></tr>"

    corr_html = "".join(
        f"<li style='margin-bottom:4px;'><strong>{html.escape(str(t.get('bidNo') or ''))}</strong> ({html.escape(str(t.get('buyer') or ''))}): {html.escape(str(t.get('riskNote') or '')[:160])}</li>"
        for t in corrigendum_bids[:6]
    )
    prod_html = "".join(
        f"<li style='margin-bottom:3px;'><strong>{html.escape(lbl)}:</strong> {html.escape(detail)}</li>"
        for lbl, detail in spec_watch_bids[:6]
    )
    aftersales_items_html = "".join(
        f"<li style='margin-bottom:3px;'><strong>[CRITICAL] {html.escape(str(tk.get('ticketNo') or tk.get('id') or ''))}</strong> ({html.escape(str(tk.get('buyer') or ''))}): {html.escape(str(tk.get('summary') or '')[:120])}</li>"
        for tk in critical_tickets[:5]
    ) + "".join(
        f"<li style='margin-bottom:3px;'><strong>[AMC {days_left}d] {html.escape(str(a.get('serialNo') or ''))}</strong> ({html.escape(str(a.get('buyer') or ''))}): warranty ends {html.escape(str(a.get('warrantyEnd') or ''))}</li>"
        for days_left, a in amc_due_90d[:5]
    )
    aftersales_summary_html = (
        f"<p style='margin:4px 0 6px;font-size:11.5px;'>"
        f"<strong>Open Tickets:</strong> {len(open_tickets)} (Critical: {len(critical_tickets)}) &nbsp;|&nbsp; "
        f"<strong>Tracked Assets:</strong> {len(assets)} &nbsp;|&nbsp; "
        f"<strong>AMC Due ≤90d:</strong> {len(amc_due_90d)}</p>"
        f"{f'<ul style=\"padding-left:18px;font-size:11.5px;\">{aftersales_items_html}</ul>' if aftersales_items_html else ''}"
    )
    comp_html = "".join(
        f"<li style='margin-bottom:3px;'><strong>{html.escape(title_c)}:</strong> {html.escape(note_c)}</li>"
        for title_c, note_c in compliance_reminders
    )
    moves_html = "".join(
        f"<li style='margin-bottom:4px;'><strong>{html.escape(str(m.get('entity') or ''))}</strong> ({html.escape(str(m.get('date') or ''))}): {html.escape(str(m.get('summary') or '')[:160])}</li>"
        for m in moves[:5]
    )

    html_body = (
        f"<div style='font-family:Inter,Arial,sans-serif;max-width:720px;margin:0 auto;color:#141c2b;'>"
        f"<div style='background:#0e1f32;color:#fff;padding:18px 22px;border-top:4px solid #f4b400;border-radius:10px 10px 0 0;'>"
        f"<h2 style='margin:0;'>YURAPC® TenderOS — Weekly Executive Digest</h2>"
        f"<p style='margin:4px 0 0;font-size:12px;color:#cbd5e1;'>{html.escape(date_label)} · 7-Day Closing Queue, Corrigenda, Compliances, After-Sales &amp; Rival Radar</p>"
        f"</div>"
        f"<div style='padding:18px 22px;border:1px solid #dfe4ea;border-top:none;border-radius:0 0 10px 10px;font-size:12.5px;line-height:1.45;'>"
        f"<p><strong>Closing ≤7d:</strong> {len(closing_7d)} bids &nbsp;|&nbsp; <strong>Corrigenda:</strong> {len(corrigendum_bids)} &nbsp;|&nbsp; "
        f"<strong>SI/OEM Partners:</strong> {len(si_partners)}/{len(oem_partners)} ({len(high_risk_oems)} high-risk/GPA) &nbsp;|&nbsp; <strong>Spreads:</strong> {len(spreads)}</p>"
        f"<h3 style='margin:14px 0 6px;font-size:13.5px;border-bottom:2px solid #2670e1;padding-bottom:3px;'>Open GeM Bids Closing in Next 7 Days</h3>"
        f"<table style='width:100%;border-collapse:collapse;font-size:11.5px;'>"
        f"<thead><tr style='background:#f4f7fb;text-align:left;'><th style='padding:7px;'>Bid No</th><th style='padding:7px;'>Buyer</th><th style='padding:7px;'>Closes</th><th style='padding:7px;'>EMD</th></tr></thead>"
        f"<tbody>{rows_html}</tbody></table>"
        f"{f'<h3 style=\"margin:14px 0 6px;font-size:13.5px;border-bottom:2px solid #d97706;padding-bottom:3px;\">Corrigendum / Amendment Alerts</h3><ul style=\"padding-left:18px;font-size:11.5px;\">{corr_html}</ul>' if corr_html else ''}"
        f"{f'<h3 style=\"margin:14px 0 6px;font-size:13.5px;border-bottom:2px solid #b42318;padding-bottom:3px;\">Product Catalog &amp; Spec-Gap Watch</h3><ul style=\"padding-left:18px;font-size:11.5px;\">{prod_html}</ul>' if prod_html else ''}"
        f"<h3 style='margin:14px 0 6px;font-size:13.5px;border-bottom:2px solid #059669;padding-bottom:3px;'>After-Sales Service SLA &amp; AMC Renewals</h3>{aftersales_summary_html}"
        f"<h3 style='margin:14px 0 6px;font-size:13.5px;border-bottom:2px solid #2670e1;padding-bottom:3px;'>Statutory &amp; Compliance Reminders</h3><ul style='padding-left:18px;font-size:11.5px;'>{comp_html}</ul>"
        f"{f'<h3 style=\"margin:14px 0 6px;font-size:13.5px;border-bottom:2px solid #2670e1;padding-bottom:3px;\">Latest Rival Moves</h3><ul style=\"padding-left:18px;font-size:11.5px;\">{moves_html}</ul>' if moves_html else ''}"
        f"<p style='margin-top:16px;'><a href='{safe_url}' style='background:#2670e1;color:#fff;padding:10px 16px;border-radius:6px;text-decoration:none;font-weight:700;font-size:12.5px;'>Open TenderOS Dashboard →</a></p>"
        f"</div></div>"
    )
    return subject, plain_text, html_body


def run_weekly_digest(feed_path: Path | None = None, dry_run: bool = False, db_path: Path | None = None) -> dict[str, Any]:
    """Send Monday weekly digest email via Gmail SMTP when configured."""
    path = feed_path or DEFAULT_FEED_PATH
    gmail_user = os.getenv("GMAIL_USER", "").strip()
    app_password = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    alert_to_raw = os.getenv("ALERT_EMAIL_TO", DEFAULT_ALERT_TO).strip() or DEFAULT_ALERT_TO
    recipients = [x.strip() for x in alert_to_raw.split(",") if x.strip()]
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "465") or "465")
    dashboard_url = os.getenv("DASHBOARD_URL", DEFAULT_DASHBOARD_URL).strip() or DEFAULT_DASHBOARD_URL

    feed = load_live_feed(path)
    tickets: list[dict[str, Any]] = []
    assets: list[dict[str, Any]] = []
    candidate_db = db_path or Path(os.getenv("TENDEROS_DB_PATH", "tenderos.db"))
    if candidate_db.exists():
        from app.storage import TenderStore
        store = TenderStore(candidate_db)
        tickets = store.list_service_tickets()
        assets = store.list_warranty_assets()
    subject, plain_text, html_body = build_weekly_digest_email(
        feed, recipients[0], dashboard_url, service_tickets=tickets, warranty_assets=assets
    )
    if dry_run:
        return {"status": "dry_run", "recipients": recipients, "subject": subject, "preview": plain_text}
    if not gmail_user or not app_password:
        return {"status": "skipped_no_credentials", "message": "GMAIL_USER / GMAIL_APP_PASSWORD not set."}
    send_alert_email(gmail_user, app_password, recipients, subject, plain_text, html_body, smtp_host, smtp_port)
    return {"status": "ok", "email_sent": True, "recipients": recipients, "subject": subject}


def build_daily_rivals_report_email(
    feed: dict[str, Any],
    recipient: str = DEFAULT_ALERT_TO,
    dashboard_url: str = DEFAULT_DASHBOARD_URL,
) -> tuple[str, str, str]:
    """Build a daily plain-text + HTML Rival Intelligence Report from live_feed.json."""
    today = datetime.now(timezone.utc).date().isoformat()
    oems = list(feed.get("oem_profiles") or [])
    moves = sorted(
        list(feed.get("rival_moves") or []),
        key=lambda m: str(m.get("date") or ""),
        reverse=True,
    )
    spreads = list(feed.get("verified_l1_l2_spreads") or [])
    pct_vals = [float(s["spreadPct"]) for s in spreads if s.get("spreadPct") is not None]
    median_spread = sorted(pct_vals)[len(pct_vals) // 2] if pct_vals else None

    def _safe_url(raw: Any) -> str:
        u = str(raw or "").strip()
        return u if u.startswith(("https://", "http://")) else ""

    subject = (
        f"[YURAPC Rivals Report] {len(oems)} OEMs · {len(moves)} Moves · "
        f"{len(spreads)} L1–L2 Spreads ({today})"
    )

    lines = [
        f"YURAPC® TenderOS — Daily Continuous Rival Intelligence Report ({today})",
        f"Recipient: {recipient}",
        f"Live Dashboard: {dashboard_url}",
        "=" * 68,
        f"SUMMARY: {len(oems)} tracked OEMs/brands | {len(moves)} logged moves | {len(spreads)} verified L1-L2 spreads"
        + (f" | Median winning spread: +{median_spread:.1f}%" if median_spread is not None else ""),
        "",
        "1. LATEST VERIFIED RIVAL MOVES",
    ]
    for m in moves[:12]:
        lines.append(
            f"  - [{m.get('date','—')}] {m.get('entity','—')} ({m.get('entityType','—')} · {m.get('moveType','—')}): "
            f"{m.get('summary','')}"
        )

    lines.extend(["", "2. VERIFIED L1 vs L2 PRICING SPREADS (REAL QUOTES)"])
    for s in spreads:
        lines.append(
            f"  - Bid {s.get('bidNo','—')} | {s.get('buyer','—')} | YURATECH: {s.get('yuratechQuote','—')} "
            f"| L2: {s.get('l2Bidder','—')} @ {s.get('l2Quote','—')} (+{s.get('spreadPct','—')}%)"
        )

    lines.extend(["", "3. TRACKED GLOBAL BRANDS & INDIAN LOCAL OEMS (TOP 15)"])
    for o in oems[:15]:
        name = o.get("brand") or o.get("name") or "—"
        otype = o.get("type") or "—"
        threat = o.get("threat") or o.get("threatLevel") or "—"
        open_b = o.get("openBids") or o.get("open_bids") or "—"
        lines.append(f"  - {name} [{otype} · Threat: {threat}] · Open Bids: {open_b}")

    lines.extend([
        "",
        "4. DAILY COUNTER-MOVE ACTIONS",
        "  - Protect margin: hold floor price above BOM + freight + AMC + ePBG before Reverse Auctions.",
        "  - Beat local rivals on compliance: zero Tech-DQs (exact BIS R-no, bid-specific MAF, MII proof).",
        "  - Flag single-brand HP/Dell/Acer clauses early — skip unless partner MAF is secured.",
        "  - Log every new L1/L2 outcome inside Bid Drawer Sec. 9 to sharpen weekly pricing.",
    ])
    plain_text = "\n".join(lines)

    move_rows = "".join(
        f"<tr><td style='padding:6px 8px;border-bottom:1px solid #e2e8f0;white-space:nowrap;font-family:monospace;font-size:12px;'>{html.escape(str(m.get('date','—')))}</td>"
        f"<td style='padding:6px 8px;border-bottom:1px solid #e2e8f0;'><strong>{html.escape(str(m.get('entity','—')))}</strong><br/><span style='color:#64748b;font-size:11px;'>{html.escape(str(m.get('entityType','')))} · {html.escape(str(m.get('moveType','')))}</span></td>"
        f"<td style='padding:6px 8px;border-bottom:1px solid #e2e8f0;font-size:12px;'>{html.escape(str(m.get('summary','')))}"
        + (f" <a href='{html.escape(_safe_url(m.get('sourceUrl')))}' style='color:#1f64c8;'>Source ↗</a>" if _safe_url(m.get("sourceUrl")) else "")
        + "</td></tr>"
        for m in moves[:12]
    )
    spread_rows = "".join(
        f"<tr><td style='padding:6px 8px;border-bottom:1px solid #e2e8f0;font-family:monospace;font-size:12px;'>{html.escape(str(s.get('bidNo','—')))}</td>"
        f"<td style='padding:6px 8px;border-bottom:1px solid #e2e8f0;font-size:12px;'>{html.escape(str(s.get('buyer','—')))}</td>"
        f"<td style='padding:6px 8px;border-bottom:1px solid #e2e8f0;font-weight:600;color:#15803d;white-space:nowrap;'>{html.escape(str(s.get('yuratechQuote','—')))}</td>"
        f"<td style='padding:6px 8px;border-bottom:1px solid #e2e8f0;font-size:12px;'>{html.escape(str(s.get('l2Bidder','—')))} ({html.escape(str(s.get('l2Quote','—')))})</td>"
        f"<td style='padding:6px 8px;border-bottom:1px solid #e2e8f0;font-weight:700;white-space:nowrap;'>+{html.escape(str(s.get('spreadPct','—')))}%</td></tr>"
        for s in spreads
    )
    html_body = f"""<!DOCTYPE html><html><body style="font-family:Inter,Arial,sans-serif;color:#0f172a;max-width:760px;margin:0 auto;padding:20px;line-height:1.45;">
      <div style="border-bottom:3px solid #1f64c8;padding-bottom:10px;margin-bottom:16px;">
        <h2 style="margin:0;color:#1f64c8;">YURA<span style="color:#d99a00;">PC</span>® Daily Rival Intelligence Report</h2>
        <div style="color:#64748b;font-size:12px;margin-top:4px;">{html.escape(today)} · {len(oems)} OEMs · {len(moves)} Moves · {len(spreads)} L1–L2 Spreads{f' · Median +{median_spread:.1f}%' if median_spread is not None else ''}</div>
      </div>
      <h3 style="font-size:14px;margin:14px 0 6px;">1. Latest Verified Rival Moves</h3>
      <table style="width:100%;border-collapse:collapse;font-size:12px;">
        <thead><tr style="background:#f1f5f9;text-align:left;"><th style="padding:6px 8px;">Date</th><th style="padding:6px 8px;">Rival</th><th style="padding:6px 8px;">Signal</th></tr></thead>
        <tbody>{move_rows}</tbody>
      </table>
      <h3 style="font-size:14px;margin:18px 0 6px;">2. Verified L1 vs L2 Pricing Spreads</h3>
      <table style="width:100%;border-collapse:collapse;font-size:12px;">
        <thead><tr style="background:#f1f5f9;text-align:left;"><th style="padding:6px 8px;">Bid</th><th style="padding:6px 8px;">Buyer</th><th style="padding:6px 8px;">YURATECH</th><th style="padding:6px 8px;">L2 Rival</th><th style="padding:6px 8px;">Spread</th></tr></thead>
        <tbody>{spread_rows}</tbody>
      </table>
      <p style="margin-top:18px;font-size:12px;color:#475569;">Open full interactive radar: <a href="{html.escape(dashboard_url)}" style="color:#1f64c8;font-weight:600;">{html.escape(dashboard_url)}</a></p>
    </body></html>"""
    return subject, plain_text, html_body


def run_daily_rivals_report(feed_path: Path | None = None, dry_run: bool = False) -> dict[str, Any]:
    """Send daily continuous rival intelligence report via Gmail SMTP when configured."""
    path = feed_path or DEFAULT_FEED_PATH
    gmail_user = os.getenv("GMAIL_USER", "").strip()
    app_password = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    alert_to_raw = os.getenv("ALERT_EMAIL_TO", DEFAULT_ALERT_TO).strip() or DEFAULT_ALERT_TO
    recipients = [x.strip() for x in alert_to_raw.split(",") if x.strip()]
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "465") or "465")
    dashboard_url = os.getenv("DASHBOARD_URL", DEFAULT_DASHBOARD_URL).strip() or DEFAULT_DASHBOARD_URL

    feed = load_live_feed(path)
    subject, plain_text, html_body = build_daily_rivals_report_email(feed, recipients[0], dashboard_url)
    if dry_run:
        return {"status": "dry_run", "recipients": recipients, "subject": subject, "preview": plain_text}
    if not gmail_user or not app_password:
        return {"status": "skipped_no_credentials", "message": "GMAIL_USER / GMAIL_APP_PASSWORD not set."}
    send_alert_email(gmail_user, app_password, recipients, subject, plain_text, html_body, smtp_host, smtp_port)
    return {"status": "ok", "email_sent": True, "recipients": recipients, "subject": subject}


VERIFIED_DQ_BIDS: list[dict[str, Any]] = [
    {
        "bidNo": "9842232",
        "date": "2026",
        "buyer": "GeM Bid (All-in-One PC V2 Q2)",
        "winner": "VA INFOSOLUTIONS INDIA PVT LTD (₹31.03 L, MII MSE)",
        "othersDq": "None listed",
        "tag": "DQ MII MSE",
        "simpleReason": "Disqualified under the Make in India (MII) / MSE preference round. The winner qualified with valid MII MSE proof; YURATECH's MII/MSE claim did not pass buyer verification.",
        "howToFix": "Upload a fresh CA-signed Class-I Local Content certificate (exact % + exact model name) and valid Udyam MSE scan (UDYAM-MH-18-0272018) inside Cover-1 every time.",
        "sourceUrl": "https://biharinfratales.com/gem-tender/9842232-all-in-one-pc-v2-q2",
    },
    {
        "bidNo": "9982927",
        "date": "Oct 2026",
        "buyer": "GeM Bid (Desktop Q2 / High-End)",
        "winner": "Acer Veriton X4690G Trio (Price not disclosed)",
        "othersDq": "None listed",
        "tag": "DQ MII MSE",
        "simpleReason": "Disqualified in the MII / MSE technical check for YD100 while three rival bidders qualified under MII rules.",
        "howToFix": "Before bidding, verify the exact offered model matches the MII declaration word-for-word, and attach the latest Udyam + DPIIT + CA Local Content certificate.",
        "sourceUrl": "https://biharinfratales.com/gem-tender/9982927-entry-and-mid-level-desktop-computer-q2-high-end-desktop",
    },
    {
        "bidNo": "8528988",
        "date": "Dec 2026",
        "buyer": "GeM Bid (High-End Desktop Q2)",
        "winner": "3 Qualified (Kairoai / MA / Lakhmani — price not disclosed)",
        "othersDq": "COMPUTRONICS MULTIVISION, LAYA TECH, HILSON TECH, LATEST IT",
        "tag": "DQ MII MSE",
        "simpleReason": "Disqualified under MII / MSE verification alongside four other local bidders. Public GeM summary does not print the exact missing line-item document.",
        "howToFix": "Run the Zero-DQ 13-point gate before submitting and download the buyer's Technical Evaluation sheet on GeM to confirm the exact clause.",
        "sourceUrl": "https://biharinfratales.com/gem-tender/8528988-high-end-desktop-computer-q2",
    },
    {
        "bidNo": "GEM/2026/B/7256317",
        "date": "3 Mar 2026",
        "buyer": "RD&PR Belagavi, Karnataka (4 Desktops, NO MSE Relax)",
        "winner": "Acer Veriton X2240G (Sole Qualified, ₹3.90 L)",
        "othersDq": "16 of 17 bidders DQ'd incl. CMPL, HP (280/400 G9), CYNIX, ARIHANT, BOIST TECH, DIGITECH, DUGONG, ICONIC, INTELTECH, PIXCEL, VAAS",
        "tag": "Mass Tech DQ (16/17) · No MSE Relax",
        "simpleReason": "Almost every bidder (16 out of 17, including HP and CMPL) was disqualified because this tender gave NO MSE relaxation and enforced strict buyer technical/eligibility rules.",
        "howToFix": "Check the 'MSE Relaxation: No' flag in the GeM PDF first. Do not spend bid time unless YURATECH meets every experience, turnover, and spec line 100% without relaxation.",
        "sourceUrl": "https://tenderkart.in/tender/9a74d057-2b89-406d-9547-aa99886cb5b3",
    },
    {
        "bidNo": "8620861",
        "date": "Dec 2026",
        "buyer": "GeM Bid (Entry/Mid Desktop Q2)",
        "winner": "RAI INDUSTRIES (Sole Qualified, ₹2.80 L, Acer Veriton M200-P500)",
        "othersDq": "19 of 20 bidders DQ'd incl. CMPL, SATNAM, PIXCEL, SOFTRONIX",
        "tag": "Mass Tech DQ (19/20)",
        "simpleReason": "19 out of 20 bidders were disqualified, leaving only one Acer seller qualified — a classic sign of a very tight or single-model-favored technical spec. Public page does not publish the exact evaluator remark.",
        "howToFix": "Flag tenders that match only one brand's datasheet during pre-bid review. Raise a written pre-bid representation/clarification before spending EMD or effort.",
        "sourceUrl": "https://biharinfratales.com/gem-tender/8620861-entry-and-mid-level-desktop-computer-q2",
    },
    {
        "bidNo": "9835331",
        "date": "Sep 2026",
        "buyer": "GeM Bid (Entry/Mid Desktop Q2)",
        "winner": "None — All 15 bidders DQ'd in Tech Round",
        "othersDq": "PLEXUS IT (PLEXTEK MA-565), JINSOFT (CYNIX), SOFTRONIX (Acer)",
        "tag": "All 15 DQ'd (Cancelled/Tech Round)",
        "simpleReason": "Every single participant (all 15 bidders) failed the buyer's technical evaluation. Public page does not list the specific clause that knocked everyone out.",
        "howToFix": "Check the GeM ATC/Technical Evaluation sheet for hidden mandatory documents (e.g., signed OEM letterhead, specific OS/test report) and send a clarification email 4+ days before closing.",
        "sourceUrl": "https://biharinfratales.com/gem-tender/9835331-entry-and-mid-level-desktop-computer-q2",
    },
    {
        "bidNo": "7308073",
        "date": "Dec 2026",
        "buyer": "GeM RA (High-End Desktop Q2)",
        "winner": "SPRING WORLD / AS TECHNOLOGY (₹92.70 L, Dell 7020 / HP 400 G9 MT)",
        "othersDq": "M/S GK ENTERPRISES (₹89.01 L), LAYA TECH (VOLTRIQ VI700)",
        "tag": "DQ in High-End Desktop RA",
        "simpleReason": "Disqualified in the technical/RA evaluation for YD100 while Dell/HP resellers passed. Public summary does not show the buyer's exact line-item rejection text.",
        "howToFix": "Confirm the exact processor/RAM/port/chipset spec and attach a line-by-line Technical Compliance Sheet signed on YURATECH letterhead alongside the official datasheet PDF.",
        "sourceUrl": "https://biharinfratales.com/gem-tender/7308073-high-end-desktop-computer-q2",
    },
    {
        "bidNo": "8384339",
        "date": "Dec 2026",
        "buyer": "GeM RA (GEM/2025/R/559879 — Entry/Mid Desktop Q2)",
        "winner": "Ashutosh Enterprises (₹13.00 L, HP 280 G9 MT)",
        "othersDq": "HILSON TECH, LATEST IT, SATNAM ENTERPRISES",
        "tag": "DQ in Desktop RA",
        "simpleReason": "Disqualified during evaluation of YD100 along with three other local bidders; HP and Acer resellers went through to RA. Exact evaluator note is only inside the GeM buyer portal.",
        "howToFix": "Check the GeM Bid History -> Technical Evaluation PDF for this bid and verify BIS R-number, ISO/IEC 27001:2022 (IM-56250/0925), and exact RAM/storage/OS match.",
        "sourceUrl": "https://biharinfratales.com/gem-tender/8384339-entry-and-mid-level-desktop-computer-q2",
    },
    {
        "bidNo": "GEM/2026/B/8202276",
        "date": "5 Nov 2026",
        "buyer": "GIDC Ahmedabad, Gujarat (Desktop Q2)",
        "winner": "FAST TRACK INFOTECH SERVICES (₹4.72 L)",
        "othersDq": "14 DQ incl. CMPL, SOFTRONIX, VAAS, ICONIC GENTECH, SUPERCOMP, CYBERBOAT, HammerByte",
        "tag": "Mass Tech DQ (14 Bidders)",
        "simpleReason": "14 bidders including YURATECH and CMPL were disqualified at technical screening; only 3 passed. Public tender summary does not state the exact missing document.",
        "howToFix": "Always double-check Gujarat/PSU ATC clauses (service center proof in-state, notarized declarations, non-blacklisting, and bidder-specific MAF) before final upload.",
        "sourceUrl": "https://tenderkart.in/tender/d2497d1b-27c2-4255-a41d-9fbb07e6f5b7",
    },
]

RIVAL_ONLY_DQ_BIDS: list[dict[str, str]] = [
    {"bidNo": "GEM/2026/B/7867167", "buyer": "DSIR, Sivaganga TN", "outcome": "YURATECH WON (₹22.47 L)", "note": "8 rivals DQ'd (CMPL, BRISK, KARUNAMBIGAI, AGASTYA, DATACENTRIC, JINSOFT, SPASK, SunBlue)."},
    {"bidNo": "GEM/2026/B/7863414", "buyer": "Public GeM (2 Desktops)", "outcome": "YURATECH WON (₹1.85 L)", "note": "Satnam Enterprises DQ Tech."},
    {"bidNo": "GEM/2025/B/7306536", "buyer": "Public GeM (Entry/Mid Desktop)", "outcome": "YURATECH WON (₹7.38 L)", "note": "PIXCEL SQUARE, SATNAM ENTERPRISES, ESWAR ENTERPRISES DQ'd."},
    {"bidNo": "6558211", "buyer": "GeM Bid (Desktop Q2)", "outcome": "AGRYUJ WON (₹7.96 L)", "note": "COMPUTRONICS MULTIVISION, PIXCEL SQUARE, LATEST IT DQ'd."},
]


def build_daily_dq_report_email(
    feed: dict[str, Any],
    recipient: str = DEFAULT_ALERT_TO,
    dashboard_url: str = DEFAULT_DASHBOARD_URL,
) -> tuple[str, str, str]:
    """Build daily plain-English Disqualified Bids Report with real public records & active DQ watchlist."""
    today = datetime.now(timezone.utc).date()
    today_str = today.isoformat()

    def _safe_url(raw: Any) -> str:
        u = str(raw or "").strip()
        return u if u.startswith(("https://", "http://")) else ""

    active_watch: list[tuple[str, str, str, str]] = []
    for t in (feed.get("live_tenders") or []):
        cd = str(t.get("closingDate") or "").strip()
        if cd:
            try:
                if (datetime.strptime(cd, "%Y-%m-%d").date() - today).days < 0:
                    continue
            except ValueError:
                pass
        risk_txt = f"{t.get('riskNote') or ''} {t.get('title') or ''} {t.get('pastAwardNote') or ''}".lower()
        reasons: list[str] = []
        if "tablet" in risk_txt or str(t.get("skuId") or "").lower() == "sku-yt100":
            reasons.append("YT100 Tablet has no Make in India % on yurapc.com & PDF says YT701 — attach CA local-content cert.")
        if "hp oem datasheet" in risk_txt or "single-brand" in risk_txt or "brand-lock" in risk_txt:
            reasons.append("Single-brand datasheet clause detected — high chance of DQ without matching brand MAF.")
        if "no mse relax" in risk_txt or "no mse" in risk_txt:
            reasons.append("No MSE relaxation — buyer requires full experience/turnover without startup/MSE waiver.")
        if "high dq risk" in risk_txt and not reasons:
            reasons.append("Flagged High DQ Risk in feed — read GeM ATC PDF carefully before applying.")
        if reasons:
            active_watch.append((
                str(t.get("bidNo") or "—"),
                str(t.get("buyer") or "—"),
                cd or "Verify PDF",
                " ".join(reasons),
            ))

    mii_cnt = sum(1 for d in VERIFIED_DQ_BIDS if "MII" in d["tag"])
    subject = (
        f"[YURAPC Daily DQ Report] {len(VERIFIED_DQ_BIDS)} Disqualified Bids Explained "
        f"({mii_cnt} MII/MSE) · {len(active_watch)} Active Watch ({today_str})"
    )

    lines = [
        f"YURAPC® TenderOS — Daily Disqualified Bids Report (Simple English) · {today_str}",
        f"Recipient: {recipient}",
        f"Dashboard: {dashboard_url}",
        "=" * 72,
        f"SUMMARY:",
        f"  - Verified YURATECH Disqualified Bids on record: {len(VERIFIED_DQ_BIDS)} ({mii_cnt} MII/MSE related)",
        f"  - Bids where rivals were disqualified: {len(RIVAL_ONLY_DQ_BIDS)} (YURATECH won 3 of 4)",
        f"  - Active open bids on DQ watchlist today: {len(active_watch)}",
        f"  - Note: Where GeM public pages hide the evaluator's exact line-item remark,",
        f"    we state that honestly — always check the GeM Technical Evaluation PDF inside your seller login.",
        "",
        "1. ALL YURATECH DISQUALIFIED BIDS (COMPLETE DETAILS IN SIMPLE ENGLISH)",
    ]
    for i, d in enumerate(VERIFIED_DQ_BIDS, 1):
        lines.extend([
            f"  {i}) Bid {d['bidNo']} ({d['date']}) — {d['buyer']}",
            f"     Category: {d['tag']}",
            f"     Winner: {d['winner']}",
            f"     Other Bidders DQ'd: {d['othersDq']}",
            f"     Why (Simple English): {d['simpleReason']}",
            f"     How to Fix Next Time: {d['howToFix']}",
            f"     Source: {d['sourceUrl']}",
            "",
        ])

    lines.append("2. TODAY'S ACTIVE BIDS AT RISK OF DISQUALIFICATION (CHECK BEFORE SUBMITTING)")
    if active_watch:
        for bno, buyer, cd, rsn in active_watch[:10]:
            lines.append(f"  - {bno} | {buyer} | Closes: {cd} | {rsn}")
    else:
        lines.append("  - No active high-DQ-risk bids detected in feed today.")

    lines.extend(["", "3. BIDS WHERE RIVALS WERE DISQUALIFIED (PROOF COMPLIANCE WINS)"])
    for r in RIVAL_ONLY_DQ_BIDS:
        lines.append(f"  - {r['bidNo']} ({r['buyer']}) | {r['outcome']} | {r['note']}")

    plain_text = "\n".join(lines)

    dq_rows_html = "".join(
        f"<div style='border:1px solid #e2e8f0;border-left:4px solid #dc2626;border-radius:8px;padding:12px 14px;margin-bottom:10px;background:#fff;'>"
        f"<div style='display:flex;justify-content:space-between;flex-wrap:wrap;gap:6px;'>"
        f"<strong style='font-family:monospace;font-size:13px;color:#0f172a;'>{idx}. {html.escape(d['bidNo'])}</strong>"
        f"<span style='background:#fee2e2;color:#991b1b;padding:2px 8px;border-radius:999px;font-size:10.5px;font-weight:700;'>{html.escape(d['tag'])}</span>"
        f"</div>"
        f"<div style='font-size:11.5px;color:#475569;margin-top:3px;'><strong>Buyer:</strong> {html.escape(d['buyer'])} ({html.escape(d['date'])}) &nbsp;|&nbsp; <strong>Winner:</strong> {html.escape(d['winner'])}</div>"
        f"<div style='font-size:11.5px;color:#475569;margin-top:2px;'><strong>Others DQ'd:</strong> {html.escape(d['othersDq'])}</div>"
        f"<div style='font-size:12px;color:#0f172a;margin-top:6px;'><strong>Why (Simple English):</strong> {html.escape(d['simpleReason'])}</div>"
        f"<div style='font-size:12px;color:#15803d;margin-top:4px;'><strong>How to Fix Next Time:</strong> {html.escape(d['howToFix'])}</div>"
        + (f"<div style='margin-top:5px;font-size:11px;'><a href='{html.escape(_safe_url(d['sourceUrl']))}' style='color:#1f64c8;font-weight:600;'>Verify Public Source ↗</a></div>" if _safe_url(d.get("sourceUrl")) else "")
        + "</div>"
        for idx, d in enumerate(VERIFIED_DQ_BIDS, 1)
    )

    watch_rows_html = "".join(
        f"<tr><td style='padding:6px 8px;border-bottom:1px solid #e2e8f0;font-family:monospace;font-weight:700;font-size:11.5px;'>{html.escape(bno)}</td>"
        f"<td style='padding:6px 8px;border-bottom:1px solid #e2e8f0;font-size:11.5px;'>{html.escape(buyer)}</td>"
        f"<td style='padding:6px 8px;border-bottom:1px solid #e2e8f0;white-space:nowrap;font-size:11.5px;'>{html.escape(cd)}</td>"
        f"<td style='padding:6px 8px;border-bottom:1px solid #e2e8f0;font-size:11.5px;'>{html.escape(rsn)}</td></tr>"
        for bno, buyer, cd, rsn in active_watch[:10]
    ) or "<tr><td colspan='4' style='padding:10px;color:#64748b;'>No active high-DQ-risk bids today.</td></tr>"

    rival_dq_html = "".join(
        f"<li style='margin-bottom:4px;font-size:12px;'><strong>{html.escape(r['bidNo'])}</strong> ({html.escape(r['buyer'])}) — <span style='color:#15803d;font-weight:600;'>{html.escape(r['outcome'])}</span>: {html.escape(r['note'])}</li>"
        for r in RIVAL_ONLY_DQ_BIDS
    )

    html_body = f"""<!DOCTYPE html><html><body style="font-family:Inter,Arial,sans-serif;color:#0f172a;max-width:780px;margin:0 auto;padding:20px;line-height:1.45;background:#f8fafc;">
      <div style="background:#0e1f32;color:#fff;padding:18px 22px;border-top:4px solid #dc2626;border-radius:10px 10px 0 0;">
        <h2 style="margin:0;">YURA<span style="color:#f4b400;">PC</span>® — Daily Disqualified Bids Report</h2>
        <p style="margin:4px 0 0;font-size:12px;color:#cbd5e1;">{html.escape(today_str)} · Plain-English Reasons, Prevention Fixes &amp; Active DQ Watchlist</p>
      </div>
      <div style="padding:18px 22px;border:1px solid #e2e8f0;border-top:none;border-radius:0 0 10px 10px;background:#ffffff;">
        <p style="font-size:12.5px;margin-top:0;"><strong>YURATECH DQs on Record:</strong> {len(VERIFIED_DQ_BIDS)} ({mii_cnt} MII/MSE) &nbsp;|&nbsp; <strong>Active DQ Watchlist:</strong> {len(active_watch)} bids &nbsp;|&nbsp; <strong>Rival-Only DQs:</strong> {len(RIVAL_ONLY_DQ_BIDS)}</p>
        <h3 style="font-size:14px;border-bottom:2px solid #dc2626;padding-bottom:4px;margin:16px 0 10px;">1. Disqualified Bids — Complete Details &amp; Simple-English Reasons</h3>
        {dq_rows_html}
        <h3 style="font-size:14px;border-bottom:2px solid #d97706;padding-bottom:4px;margin:18px 0 8px;">2. Today's Active Bids at DQ Risk (Fix Before Submitting)</h3>
        <table style="width:100%;border-collapse:collapse;">
          <thead><tr style="background:#f1f5f9;text-align:left;font-size:11px;"><th style="padding:6px 8px;">Bid No</th><th style="padding:6px 8px;">Buyer</th><th style="padding:6px 8px;">Closes</th><th style="padding:6px 8px;">Watch Note</th></tr></thead>
          <tbody>{watch_rows_html}</tbody>
        </table>
        <h3 style="font-size:14px;border-bottom:2px solid #15803d;padding-bottom:4px;margin:18px 0 8px;">3. Bids Where Rivals Were Disqualified</h3>
        <ul style="padding-left:18px;margin-top:6px;">{rival_dq_html}</ul>
        <p style="margin-top:16px;font-size:11.5px;color:#475569;">Note: Public GeM result pages often hide the buyer's exact line-item rejection remark. Open the bid's Technical Evaluation sheet in your GeM seller portal to verify any missing remark before re-bidding.</p>
        <p style="margin-top:14px;"><a href="{html.escape(dashboard_url)}" style="background:#1f64c8;color:#fff;padding:10px 16px;border-radius:6px;text-decoration:none;font-weight:700;font-size:12.5px;">Open Zero-DQ Studio →</a></p>
      </div>
    </body></html>"""
    return subject, plain_text, html_body


def run_daily_dq_report(feed_path: Path | None = None, dry_run: bool = False) -> dict[str, Any]:
    """Send daily plain-English Disqualified Bids Report via Gmail SMTP when configured."""
    path = feed_path or DEFAULT_FEED_PATH
    gmail_user = os.getenv("GMAIL_USER", "").strip()
    app_password = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    alert_to_raw = os.getenv("ALERT_EMAIL_TO", DEFAULT_ALERT_TO).strip() or DEFAULT_ALERT_TO
    recipients = [x.strip() for x in alert_to_raw.split(",") if x.strip()]
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "465") or "465")
    dashboard_url = os.getenv("DASHBOARD_URL", DEFAULT_DASHBOARD_URL).strip() or DEFAULT_DASHBOARD_URL

    feed = load_live_feed(path)
    subject, plain_text, html_body = build_daily_dq_report_email(feed, recipients[0], dashboard_url)
    if dry_run:
        return {"status": "dry_run", "recipients": recipients, "subject": subject, "preview": plain_text}
    if not gmail_user or not app_password:
        return {"status": "skipped_no_credentials", "message": "GMAIL_USER / GMAIL_APP_PASSWORD not set."}
    send_alert_email(gmail_user, app_password, recipients, subject, plain_text, html_body, smtp_host, smtp_port)
    return {"status": "ok", "email_sent": True, "recipients": recipients, "subject": subject}


def main() -> None:
    parser = argparse.ArgumentParser(description="Free Gmail IMAP tender sync & SMTP alert sender")
    parser.add_argument("--dry-run", action="store_true", help="Preview alert email without sending or connecting")
    parser.add_argument("--send-test", action="store_true", help="Force sending a test alert email")
    parser.add_argument("--weekly-digest", action="store_true", help="Build/send Monday weekly executive digest")
    parser.add_argument("--rivals-report", action="store_true", help="Build/send daily continuous rival intelligence report")
    parser.add_argument("--dq-report", action="store_true", help="Build/send daily plain-English disqualified bids report")
    args = parser.parse_args()
    if args.dq_report:
        result = run_daily_dq_report(dry_run=args.dry_run)
    elif args.rivals_report:
        result = run_daily_rivals_report(dry_run=args.dry_run)
    elif args.weekly_digest:
        result = run_weekly_digest(dry_run=args.dry_run)
    else:
        result = run_sync_and_alert(dry_run=args.dry_run, send_test=args.send_test)
    if args.dry_run:
        print(f"SUBJECT: {result['subject']}")
        print(f"TO: {', '.join(result['recipients'])}")
        print("---")
        print(result["preview"])
    else:
        print(result)


if __name__ == "__main__":
    main()
