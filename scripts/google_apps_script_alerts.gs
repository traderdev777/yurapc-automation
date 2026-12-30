/**
 * FREE ZERO-APP-PASSWORD ALTERNATIVE — Google Apps Script (script.google.com)
 *
 * Reads GeM / CPPP / IREPS / State portal alert emails directly inside Gmail
 * (no IMAP password needed) and sends a daily YURAPC TenderOS alert email to
 * traderdev25007@gmail.com.
 *
 * Setup (takes ~2 minutes, 100% free):
 * 1. Open https://script.google.com -> New project -> paste this file.
 * 2. Click Run -> sendDailyTenderAlert() once and approve Gmail permissions.
 * 3. Click Triggers (clock icon) -> Add Trigger -> sendDailyTenderAlert
 *    -> Time-driven -> Day timer -> 7am to 8am IST.
 */

const ALERT_RECIPIENT = 'traderdev25007@gmail.com';
const DASHBOARD_URL = 'https://traderdev777.github.io/yurapc-automation/';
const SEARCH_QUERY = 'newer_than:2d (from:gem.gov.in OR from:eprocure.gov.in OR from:ireps.gov.in OR subject:(GEM/20 OR "GeM Bid" OR "Tender" OR "eProcure" OR "IREPS"))';

function extractBidRecordsFromGmail_() {
  const threads = GmailApp.search(SEARCH_QUERY, 0, 50);
  const seen = {};
  const records = [];
  const bidRegex = /\b(GEM\/\d{4}\/[BR]\/\d{5,9}|\d{4}_[A-Z0-9]{2,14}_\d{5,9}_\d+)\b/gi;
  const urlRegex = /https?:\/\/[^\s<>"'\]]+/g;

  threads.forEach(thread => {
    thread.getMessages().forEach(msg => {
      const subject = msg.getSubject() || '';
      const body = msg.getPlainBody() || '';
      const full = subject + '\n' + body;
      const matches = full.match(bidRegex) || [];
      const urls = body.match(urlRegex) || [];
      const officialUrl = urls.find(u => /gem\.gov\.in|eprocure\.gov\.in|ireps\.gov\.in|mahatenders|etenders|nprocure/i.test(u)) || urls[0] || '';

      matches.forEach(raw => {
        const bidNo = raw.toUpperCase().startsWith('GEM/') ? raw.toUpperCase() : raw.trim();
        if (seen[bidNo]) return;
        seen[bidNo] = true;
        const closeMatch = full.match(/(?:closing|end|due|last)\s*(?:date|on|:)?\s*[:\-]?\s*(\d{4}-\d{2}-\d{2}|\d{1,2}[\/\-]\d{1,2}[\/\-]\d{4})/i);
        const buyerMatch = full.match(/(?:buyer|organisation|organization|department|ministry)\s*[:\-]\s*([^\n]{3,100})/i);
        records.push({
          bidNo: bidNo,
          title: subject.slice(0, 130),
          buyer: buyerMatch ? buyerMatch[1].trim() : (msg.getFrom() || 'Govt Portal Alert'),
          closingDate: closeMatch ? closeMatch[1] : 'Verify PDF',
          sourceUrl: officialUrl
        });
      });
    });
  });
  return records;
}

function escapeHtml_(val) {
  return String(val == null ? '' : val)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function safeUrl_(url) {
  const s = String(url || '').trim();
  return /^https?:\/\//i.test(s) ? escapeHtml_(s) : '';
}

function sendDailyTenderAlert() {
  const rows = extractBidRecordsFromGmail_();
  const today = Utilities.formatDate(new Date(), 'Asia/Kolkata', 'dd MMM yyyy');
  const subject = rows.length
    ? `TenderOS YURAPC (${today}): ${rows.length} Govt Bid Alert(s) Found`
    : `TenderOS YURAPC (${today}): No New Bid Emails — Review Urgent Queue`;

  const tableRows = rows.map(r => {
    const safeLink = safeUrl_(r.sourceUrl);
    return `
    <tr>
      <td style="padding:7px;border-bottom:1px solid #e5e7eb;font-family:monospace;font-weight:700;">${escapeHtml_(r.bidNo)}</td>
      <td style="padding:7px;border-bottom:1px solid #e5e7eb;">${escapeHtml_(r.buyer)}</td>
      <td style="padding:7px;border-bottom:1px solid #e5e7eb;">${escapeHtml_(r.closingDate)}</td>
      <td style="padding:7px;border-bottom:1px solid #e5e7eb;">${safeLink ? `<a href="${safeLink}">Open ↗</a>` : '—'}</td>
    </tr>
  `;
  }).join('');

  const htmlBody = `
    <div style="font-family:Arial,sans-serif;max-width:700px;margin:0 auto;color:#141c2b;">
      <div style="background:#0e1f32;color:#fff;padding:18px 22px;border-top:4px solid #f4b400;border-radius:10px 10px 0 0;">
        <h2 style="margin:0;">YURAPC® TenderOS — Daily Alert (${today})</h2>
        <p style="margin:4px 0 0;font-size:12px;color:#cbd5e1;">Parsed directly from your Gmail portal alerts (100% free, zero App Password).</p>
      </div>
      <div style="padding:18px 22px;border:1px solid #dfe4ea;border-top:none;border-radius:0 0 10px 10px;">
        <p style="font-size:13px;">Found <strong>${rows.length}</strong> unique bid ID(s) in the last 48 hours.</p>
        ${rows.length ? `<table style="width:100%;border-collapse:collapse;font-size:12px;">
          <thead><tr style="background:#f4f7fb;text-align:left;">
            <th style="padding:7px;">Bid No</th><th style="padding:7px;">Buyer</th><th style="padding:7px;">Closes</th><th style="padding:7px;">Link</th>
          </tr></thead><tbody>${tableRows}</tbody></table>` : ''}
        <p style="margin-top:16px;"><a href="${DASHBOARD_URL}" style="background:#2670e1;color:#fff;padding:10px 16px;border-radius:6px;text-decoration:none;font-weight:700;font-size:13px;">Open TenderOS Dashboard →</a></p>
      </div>
    </div>
  `;

  MailApp.sendEmail({
    to: ALERT_RECIPIENT,
    subject: subject,
    htmlBody: htmlBody,
    body: `TenderOS YURAPC (${today}): Found ${rows.length} bid(s). Dashboard: ${DASHBOARD_URL}`
  });
}
