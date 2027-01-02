# TenderOS for YURAPC (`YURATECH GLOBAL PVT. LTD.`)

AI-powered government tender discovery, priority scoring, bid automation studio, RFP parser, certification ROI advisor, and **Rival Watch** competitor radar built for **YURAPC** (Desktop `YD100`, AIO `YA100`, Workstation `YW100`, Monitor `YM100`, Tablet `YT100`).

- **Live Web App (GitHub Pages):** https://traderdev777.github.io/yurapc-automation/
- **Repository:** https://github.com/traderdev777/yurapc-automation

## Architecture

```mermaid
flowchart LR
  A["Portals: GeM / CPPP / IREPS / State / Defence"] --> B["app/connectors.py (Dedupe + Normalize)"]
  W["Website URL / Copy"] --> P["app/company_profiler.py (SSRF-safe DNA)"]
  R["Raw RFP Notice"] --> RP["app/rfp_parser.py (NLP/Regex Extractor)"]
  B --> E["app/engine.py (Fit + Priority + Cert ROI)"]
  P --> E
  RP --> E
  E --> D["app/dossier.py (MAF, MII, Cover, SLA, BOQ)"]
  E --> AN["app/analytics.py (Optimal L1 + Rival Radar)"]
  D --> S["app/storage.py (SQLite Vault + rival_moves)"]
  AN --> S
  S --> API["app/api.py / app/server.py (REST JSON)"]
  API --> UI["web/index.html (Responsive YURAPC UI)"]
```

## Key Modules (`v9.0`)
- `web/index.html` — Single-file, responsive (`360px`–`1440px+`), **installable PWA (`v9.0`)** YURAPC®-branded bidding OS featuring **13 modules** (`1–9, 0, O, P, S` shortcuts, `A` Alerts Bell, `?` Help, collapsible desktop sidebar + safe-area scrollable mobile nav):
  - **Command Center** — Live Critical Alert Banner, **Weekly Bid Report**, **AI Orchestrator Daily Standup & Next-Best Actions** (`Copy Morning Standup` + `Copy Buyer Pitch Brief`), **Live Readiness Funnel**, **Active Disclosed Units by Category**, and **Win / Loss Intelligence Breakdown** (by product line, DQ root cause & Team Outcome Log + CSV export).
  - **War Room** — 5-stage Kanban execution board (**Active-only by default**), drag-and-drop, mobile arrows & CSV export.
  - **Open GeM Bids** — **`54` verified GeM bids (`48` Active / `6` Closed · `622` active disclosed units)**, **Active-only by default**, **GeM Bid PDF / Text Auto-Fill Parser** (`📄 Auto-Fill PDF` w/ DQ flag detection), GO/Watch/No-Go triage, WhatsApp/Email share, Cards/Table & Compare Dock.
  - **Priority Ranking** — **Active-only by default**, `Qty` column, inline **`GO` / `FIX` / `CHECK`** badges, **`Prep` (`X/7`)** checklist progress column, outcome tags, `Qualification Fit →` shortcut, Score/Closing/Qty/Value sorting & formula-safe CSV export.
  - **Pricing & Margin** — 3-scenario unit economics + GeM RA Walk-Away Floor vs `9` real L1→L2 spreads.
  - **Deadlines & EMD** — **Active-only by default**, **CFO Capital Engine** (multi-bid Working-Capital, EMD & `3%/5%/10%` ePBG simulator + Cash Plan CSV), EMD cash-flow refund tracker & `.ics` calendar export.
  - **Zero-DQ Studio** — **13-point gate** w/ live SKU spec-gap check, **`Top DQ Blockers Across 48 Active Bids`** executive card, **Plain-English Disqualified Bids Post-Mortem (`9` verified DQs)** w/ **10-Point `Copy Checklist`** & CSV export, Corrigendum Diff Checker, Dual Sign-Off & Cover-1 draft.
  - **Compliances (`6` sub-tabs)** — **`Certificates & Vault`** (pre-seeded w/ verified official scan numbers: `ISO 9001 UK-02-VS-04054`, `ISO 14001 UK-02-VS-04084`, `ISO 20000-1 UK-02-VS-04086`, `ISO 45001 UK-02-VS-04085`, **`ISO/IEC 27001:2022 IM-56250/0925`**, `CE IPAFG0093` [1st Surv. due `2027-01-20`], `FCC 0136 / UL 0137`, `ZED_18092023_84440`, **`UDYAM-MH-18-0272018`**), **`Doc Vault (18)`**, **`Qualification Fit (48)`**, **`Corporate & Statutory`**, **`Tender Matrix`**, and **`Declarations & Exports (5)`**.
  - **Rivals & OEMs** — `21` global brands & Indian local OEMs, `48` participating bidders, `24` GeM results, `21` tracked moves, `9` real L1→L2 spreads & printable Rival Playbook HTML.
  - **SI & OEM Partners Ecosystem** — SI directory, MAF Conflict Ledger, OEM partners, BIS/MII risk matrices & RFQ/MAF drafts.
  - **Orders & Cash** — Post-bid GEMC → Dispatch → CRAC → Payment → ePBG tracker with **`Service Desk (S) →`** handoff.
  - **Products (`P`)** — 5 official `yurapc.com` series (`YD100`, `YA100`, `YW100`, `YM100`, `YT100`) linked directly to saved local **`Doc Vault` PDFs**, 21-row spec matrix, live spec-gap audit & custom variant CRUD.
  - **After-Sales & Service Desk (`S`)** — Full-stack **SQLite-synced** **Tickets & SLA** (`/api/tickets`), **Warranty & Assets** (`/api/warranty-assets`, serial lookup, **AMC renewal ≤90d**, Non-Return HDD flag, **printable Warranty & Service Tag `🏷 Tag`**, CSV), and **Service Toolkit** — wired to **Alerts Bell**!
  - **Bid Details Drawer & One-Click Cover-1 Pack (`v8.4`)** — 10-section drawer, printable **Bid Approval Dossier**, and **`📦 Cover-1 Pack`** (PPP-MII, GFR 144(xi), Non-Blacklisting & Doc Vault checklist).
- `web/vault/` — Real fetched official assets: `certificates/` (`11` official scans), `datasheets/` (`7` PDFs), and structured `manifest.json`.
- `web/data/live_feed.json` — Verified live public data feed (`mode: "real_data_only"`, refreshed `2 Jan 2027`): `live_tenders` (`54`), `oem_profiles` (`21`), `rival_moves` (`21`), `verified_l1_l2_spreads` (`9`), `si_partners` (`2`), `oem_partners` (`7`), and `channel_record`.
- `.github/workflows/pages.yml` — Hardened two-job (`build` → `deploy`) GitHub Pages deployment.
- `.github/workflows/sync-live-tenders.yml` — Scheduled daily sync (`07:00 IST` / `01:30 UTC`) running merge-safe `app/live_sync.py` & `app/email_connector.py`.
- `.github/workflows/daily-rivals-report.yml` — Scheduled **daily continuous Rival Intelligence Report** (`08:30 IST` / `03:00 UTC`).
- `.github/workflows/daily-dq-report.yml` — Scheduled **daily plain-English Disqualified Bids Report** (`09:00 IST` / `03:30 UTC`).
- `.github/workflows/weekly-digest.yml` — Scheduled Monday executive digest (`08:00 IST` / `02:30 UTC`) with **After-Sales SLA & AMC rollup** & verified cert reminders.
- `app/live_sync.py` — Validates, normalizes (preserving `null` for undisclosed fields), deduplicates, and writes imported live tender feeds.
- `app/company_profiler.py` — Extracts OEM products, certifications, turnover, capacity & keywords from website HTML/text with SSRF validation.
- `app/rfp_parser.py` — Extracts bid ID, portal, buyer, category, qty, value, EMD, turnover, MII %, closing days & certifications from raw RFP text.
- `app/engine.py` — Semantic cosine-similarity fit, weighted Go/No-Go priority scoring, MSME EMD exemptions, and certificate ROI recommender.
- `app/analytics.py` — Historical win-loss stats, EV-optimal bid pricing solver, and Rival Watch overlap radar.
- `app/dossier.py` — Automated 5-document statutory bid packet generator.
- `app/storage.py` — SQLite persistence for OEM profile, bid submissions, cert vault, and logged rival moves.
- `app/api.py` — Framework-agnostic `TenderOSService` + FastAPI factory (`v2.0.0`, honors `TENDEROS_DB_PATH`).
- `app/server.py` — Zero-dependency Python stdlib HTTP server serving `/` (`web/index.html`), `/data/live_feed.json`, and `/api/*`.

## REST API Endpoints
| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Service health check |
| `GET` | `/api/live-feed` | Verified `v3.0` live open GeM bids (`Jan 2027`) & public GeM result feed |
| `POST` | `/api/tenders/import-live` | Validate, deduplicate & save imported live tender JSON feed |
| `GET` / `PUT` | `/api/profile` | Read or update OEM Business DNA profile |
| `POST` | `/api/profile/analyze-website` | SSRF-safe website/HTML Business DNA extraction |
| `POST` | `/api/tenders/scan` | Run portal ingestion, scoring & ranking |
| `POST` | `/api/rfp/parse` | Parse raw RFP notice text & compute EV-optimal price |
| `GET` / `POST` | `/api/tenders/{id}/optimal-price` | Compute EV-maximizing unit quote |
| `POST` | `/api/tenders/{id}/pre-submit-check` | 12-point Zero-DQ audit gate (certs, expiry, MII, SKU, MAF, price, EMD) |
| `GET` | `/api/portfolio/dq-health` | Full portfolio Zero-DQ risk & root-cause scan (`?simulated_certs=epr_ewaste`) |
| `GET` / `PUT` | `/api/vault` & `/api/vault/{cert_id}` | Persistent Certificate & Expiry Vault (expired certs block submit!) |
| `POST` | `/api/tenders/{id}/dossier` | Generate 5-document statutory bid packet |
| `POST` | `/api/tenders/{id}/submit` | Submit bid (HTTP `422` if Zero-DQ audit fails) |
| `GET` | `/api/submissions` | List all submitted bids & acknowledgement refs |
| `GET` | `/api/certificates/recommendations` | Rank certification gaps by unlocked value & ROI |
| `GET` | `/api/analytics/market` | Historical win rate, margin & competitor profiles |
| `GET` | `/api/rivals` | Rival Watch OEM overlap matrix & move timeline |
| `GET` | `/api/rivals/bidders` | Verified actual participating GeM bidders (`?brand=hp&status=L1`) |
| `GET` | `/api/rivals/daily-report` | Day-to-day rival report (`?days=7&rival=Acer`) |
| `POST` | `/api/rivals/moves` | Log new competitor pricing/award/cert move |

## Quickstart
```bash
# Run all unit & HTTP integration tests (stdlib only)
python3 -m unittest discover -s tests -v

# Start zero-dependency local server (UI + API on http://localhost:8080)
python3 -m app.server

# Optional: Run via FastAPI or Docker Compose
pip install -r requirements.txt
uvicorn --factory app.api:create_fastapi_app --reload
# or
docker compose up --build
```

## Data Authenticity (`v3.0`)
- **`web/index.html` & `web/data/live_feed.json` show 100% real verified public data only:** zero demo tenders, zero fake OEM discount percentages, zero fabricated L1 price bands, zero invented win probabilities, and zero placeholder values.
- Unpublished GeM fields (e.g., undisclosed tender estimate, quantity, or turnover gate) are explicitly marked `null` / `Verify PDF` with clickable `Source ↗` links to public tender/result listings.
- Corporate & historical record verified from `yurapc.com`, `yuratechglobal.com`, MCA/GST (`CIN U72100MH2019PTC331014`, `FY25 revenue ₹55.52 Cr`, DPIIT-recognised Startup), and public GeM tracking records (`13,102` bids, `1,550` wins / `₹95 Cr`, `2,539` buyers).
- **Automated daily refresh (100% Free):**
  - **Option A — GitHub Actions + Gmail IMAP/SMTP (`app/email_connector.py`):** Runs daily at `07:00 IST` via `.github/workflows/sync-live-tenders.yml`. Add GitHub Repository Secrets `GMAIL_USER` and `GMAIL_APP_PASSWORD` (16-char Google App Password) — alerts automatically email `traderdev25007@gmail.com` (override with `ALERT_EMAIL_TO`). Optional `TENDER_FEED_API_URL` + `TENDER_FEED_API_TOKEN` also run merge-safe via `app/live_sync.py`. Run a manual dry-run preview anytime: `python3 -m app.email_connector --dry-run`.
  - **Option B — Zero-App-Password Google Apps Script:** Paste `scripts/google_apps_script_alerts.gs` into `https://script.google.com`, authorize Gmail, and set a daily `7–8am IST` trigger to email `traderdev25007@gmail.com`.
  - *(Direct datacenter scraping of GeM / CPPP / 403-gated aggregators is intentionally never performed or bypassed.)*
- Note: Backend Python unit tests retain `app/data.py` solely as deterministic test fixtures for `test_engine.py`, `test_http_server.py`, `test_rivals.py`, and `test_vault.py`; none of those fixtures appear in `web/index.html` or `web/data/live_feed.json`.
