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

## Key Modules
- `web/index.html` — Single-file, responsive (`360px`–`1440px+`) **v3.6.0** YURAPC®-branded bidding OS featuring **10 modules** (`1–9, 0` shortcuts, collapsible desktop sidebar + safe-area scrollable mobile nav): **Command Center** (with **Weekly Bid Report** — submitted/won/lost breakdown, reasons, betterment actions & printable HTML), **Bid War-Room Pipeline** (5-stage Kanban + owners + CSV), **Open GeM Bids** (`22` live bids, dynamic `daysLeft` countdowns & `Closed`/`Today` badges, Cards/Table toggle, 4-mode Sort, **Compare Dock**), **Priority Ranking** (with quick `Copy` & `Price` links), **L1 Pricing & Margin Lab** (BOM/AMC/ePBG/GST math vs `9` real L1→L2 spreads + 1-click **Apply Quote → Zero-DQ Studio** + sticky-header Sensitivity Matrix), **Deadlines & EMD** (Closing Wave Strip & `.ics`), **Zero-DQ Studio** (SVG Readiness Ring, 12-point gate & Cover-1 draft), **Certs & Vault** (`14` certs, KPIs, filters & CSV), **Rivals & OEMs** (`Prices & Playbook` with **`31` real ₹ quoted rivals**, **`7` derived per-unit price benchmark bids**, **4 business-model playbooks + counter-moves**, `5` Global + `16` Indian Local OEMs, `21` moves, `48` bidders, `24` filtered results), and **SI & OEM Partners Ecosystem** (**SI Partners**: **Niyura Lifestyle Pvt. Ltd.**, **Greenzon Recycling Pvt. Ltd.**, GeM brand channel **`53` quoting / `28` supplying sellers · `₹34 Cr`**, MAF tracker, Deals/Credit/SLA; **OEM Partners**: **7 verified tech/OS/GPU/EPR partners** — Intel, AMD, NVIDIA, ASUS, Microsoft [GPA Zero-DQ flag], Android OS, Greenzon — with **BIS/MII & Single-Source Risk Matrix**, **RFQ Draft Generator**, **Full Add/Edit CRUD**, & **Bulk CSV Import/Export**) — plus **Dark/Light Mode** (`T`), **ARIA Slide-Over Drawers & Modals**, **6-section `live_feed.json` merge**, **CSV formula-injection guards + `revokeObjectURL` cleanup**, **Workspace JSON Backup/Restore**, **`@media print`**, and **searchable `⌘K` Command Palette**.
- `web/data/live_feed.json` — Verified `v2.6` live public data feed (`mode: "real_data_only"`) including `live_tenders` (`22`), `oem_profiles` (`21`), `rival_moves` (`21`), `verified_l1_l2_spreads` (`9`), `si_partners` (`2`), `oem_partners` (`7`), and `channel_record` (`53`/`28` sellers) with clickable source URLs.
- `.github/workflows/sync-live-tenders.yml` — Scheduled daily sync (`07:00 IST` / `01:30 UTC`) running merge-safe `app/live_sync.py` and free Gmail IMAP/SMTP connector `app/email_connector.py` (alerts to `traderdev25007@gmail.com`).
- `app/live_sync.py` — Validates, normalizes (preserving `null` for undisclosed fields), deduplicates, and writes imported live tender feeds.
- `app/company_profiler.py` — Extracts OEM products, certifications, turnover, capacity & keywords from website HTML/text with SSRF validation.
- `app/rfp_parser.py` — Extracts bid ID, portal, buyer, category, qty, value, EMD, turnover, MII %, closing days & certifications from raw RFP text.
- `app/engine.py` — Semantic cosine-similarity fit, weighted Go/No-Go priority scoring, MSME EMD exemptions, and certificate ROI recommender.
- `app/analytics.py` — Historical win-loss stats, EV-optimal bid pricing solver, and Rival Watch overlap radar.
- `app/dossier.py` — Automated 5-document statutory bid packet generator.
- `app/storage.py` — SQLite persistence for OEM profile, bid submissions, cert vault, and logged rival moves.
- `app/api.py` — Framework-agnostic `TenderOSService` + FastAPI factory (`v1.8.0`, honors `TENDEROS_DB_PATH`).
- `app/server.py` — Zero-dependency Python stdlib HTTP server serving `/` (`web/index.html`), `/data/live_feed.json`, and `/api/*`.

## REST API Endpoints
| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Service health check |
| `GET` | `/api/live-feed` | Verified `v2.0` live open GeM bids (`Jan 2027`) & public GeM result feed |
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

## Data Authenticity (`v2.0.0`)
- **`web/index.html` & `web/data/live_feed.json` show 100% real verified public data only:** zero demo tenders, zero fake OEM discount percentages, zero fabricated L1 price bands, zero invented win probabilities, and zero placeholder values.
- Unpublished GeM fields (e.g., undisclosed tender estimate, quantity, or turnover gate) are explicitly marked `null` / `Verify PDF` with clickable `Source ↗` links to public tender/result listings.
- Corporate & historical record verified from `yurapc.com`, `yuratechglobal.com`, MCA/GST (`CIN U72100MH2019PTC331014`, `FY25 revenue ₹55.52 Cr`, DPIIT-recognised Startup), and public GeM tracking records (`13,102` bids, `1,550` wins / `₹95 Cr`, `2,539` buyers).
- **Automated daily refresh (100% Free):**
  - **Option A — GitHub Actions + Gmail IMAP/SMTP (`app/email_connector.py`):** Runs daily at `07:00 IST` via `.github/workflows/sync-live-tenders.yml`. Add GitHub Repository Secrets `GMAIL_USER` and `GMAIL_APP_PASSWORD` (16-char Google App Password) — alerts automatically email `traderdev25007@gmail.com` (override with `ALERT_EMAIL_TO`). Optional `TENDER_FEED_API_URL` + `TENDER_FEED_API_TOKEN` also run merge-safe via `app/live_sync.py`. Run a manual dry-run preview anytime: `python3 -m app.email_connector --dry-run`.
  - **Option B — Zero-App-Password Google Apps Script:** Paste `scripts/google_apps_script_alerts.gs` into `https://script.google.com`, authorize Gmail, and set a daily `7–8am IST` trigger to email `traderdev25007@gmail.com`.
  - *(Direct datacenter scraping of GeM / CPPP / 403-gated aggregators is intentionally never performed or bypassed.)*
- Note: Backend Python unit tests retain `app/data.py` solely as deterministic test fixtures for `test_engine.py`, `test_http_server.py`, `test_rivals.py`, and `test_vault.py`; none of those fixtures appear in `web/index.html` or `web/data/live_feed.json`.
