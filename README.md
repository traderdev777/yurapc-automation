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
- `web/index.html` — Single-file, responsive (`360px`–`1440px+`) **v2.5.0 Real Public Data Only** YURAPC®-branded web platform featuring **Dark/Light Mode** (`T` key, saved in `localStorage`), **Slide-Over Detail Drawers** (OEM profiles & GeM bid Quick View), **live searchable `⌘K` Command Palette** (tabs, 22 bids, 21 OEMs, 48 bidders & quick actions), **collapsible desktop sidebar**, keyboard shortcuts (`1–7`, `T`, `Esc`), staggered motion (`prefers-reduced-motion` aware), and glassmorphic overlays across 7 modules: **Command Center** (incl. **Watched Rivals Radar `★`**), **Open GeM Bids** (`22` real open Jan 2027 GeM bids), **Priority Ranking**, **Deadlines & EMD** (`₹1,35,500` non-exempt cash EMD, `₹2,53,905` MSE-exemptable, `.ics` calendar export), **Zero-DQ Studio** (12-point gate, 22-bid Risk Matrix & Cover-1/Pre-Bid draft), **Certs & Vault**, and **Rivals & OEMs** (4 sub-tabs: **`5` Global Brands + `16` Indian Local OEMs**, **Live Move Tracker** w/ `21` real dated moves + `+ Log Move`, watchlist `★` & **Daily Rival Watch Digest HTML**, **`48` Actual Bidders**, and **`24` Head-to-Head Results** + `9` L1→L2 spreads).
- `web/data/live_feed.json` — Verified `v2.4` live public data feed (`mode: "real_data_only"`) including `live_tenders` (`22`), `oem_profiles` (`21`), `rival_moves` (`21`), and `verified_l1_l2_spreads` (`9`) with clickable source URLs.
- `.github/workflows/sync-live-tenders.yml` — Scheduled daily sync (`07:00 IST` / `01:30 UTC`) running `python3 -m app.live_sync` when `TENDER_FEED_API_URL` (and optional `TENDER_FEED_API_TOKEN`) GitHub Secrets are configured.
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
- **Automated daily refresh:** Set GitHub Secrets `TENDER_FEED_API_URL` (and optional `TENDER_FEED_API_TOKEN`) to enable automated daily `07:00 IST` pulls via `.github/workflows/sync-live-tenders.yml`. (Direct datacenter scraping of GeM / CPPP / 403-gated aggregators is intentionally never performed or bypassed.)
- Note: Backend Python unit tests retain `app/data.py` solely as deterministic test fixtures for `test_engine.py`, `test_http_server.py`, `test_rivals.py`, and `test_vault.py`; none of those fixtures appear in `web/index.html` or `web/data/live_feed.json`.
