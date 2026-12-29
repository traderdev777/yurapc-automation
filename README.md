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
- `web/index.html` — Single-file, responsive (`375px`–`1440px+`) YURAPC®-branded web platform with animations, `⌘K` Command Palette, **Rival Watch**, **6-Stage Bid Studio**, **Pre-Bid Query Generator**, **EMD Cash-Flow Planner**, **Board Brief HTML**, and **CSV** exports.
- `app/company_profiler.py` — Extracts OEM products, certifications, turnover, capacity & keywords from website HTML/text with SSRF validation.
- `app/rfp_parser.py` — Extracts bid ID, portal, buyer, category, qty, value, EMD, turnover, MII %, closing days & certifications from raw RFP text.
- `app/engine.py` — Semantic cosine-similarity fit, weighted Go/No-Go priority scoring, MSME EMD exemptions, and certificate ROI recommender.
- `app/analytics.py` — Historical win-loss stats, EV-optimal bid pricing solver, and Rival Watch overlap radar.
- `app/dossier.py` — Automated 5-document statutory bid packet generator.
- `app/storage.py` — SQLite persistence for OEM profile, bid submissions, and logged rival moves.
- `app/api.py` — Framework-agnostic `TenderOSService` + FastAPI factory (`v1.8.0`, honors `TENDEROS_DB_PATH`).
- `app/server.py` — Zero-dependency Python stdlib HTTP server serving both `/` (`web/index.html`) and `/api/*`.

## REST API Endpoints
| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Service health check |
| `GET` | `/api/live-feed` | Verified live open GeM bids (`Jan 2027`) & public GeM result feed |
| `POST` | `/api/tenders/import-live` | Validate, deduplicate & save imported live tender JSON feed |
| `GET` / `PUT` | `/api/profile` | Read or update OEM Business DNA profile |
| `POST` | `/api/profile/analyze-website` | SSRF-safe website/HTML Business DNA extraction |
| `POST` | `/api/tenders/scan` | Run portal ingestion, scoring & ranking |
| `POST` | `/api/rfp/parse` | Parse raw RFP notice text & compute EV-optimal price |
| `GET` / `POST` | `/api/tenders/{id}/optimal-price` | Compute EV-maximizing unit quote |
| `POST` | `/api/tenders/{id}/pre-submit-check` | 12-point Zero-DQ audit gate (certs, expiry, MII, SKU, MAF, price, EMD) |
| `GET` | `/api/portfolio/dq-health` | Full 12-tender Zero-DQ risk & root-cause scan (`?simulated_certs=epr_ewaste`) |
| `GET` / `PUT` | `/api/vault` & `/api/vault/{cert_id}` | Persistent Certificate & Expiry Vault (expired certs block submit!) |
| `POST` | `/api/tenders/{id}/dossier` | Generate 5-document statutory bid packet |
| `POST` | `/api/tenders/{id}/submit` | Submit bid (HTTP `422` if Zero-DQ audit fails) |
| `GET` | `/api/submissions` | List all submitted bids & acknowledgement refs |
| `GET` | `/api/certificates/recommendations` | Rank certification gaps by unlocked value & ROI |
| `GET` | `/api/analytics/market` | Historical win rate, margin & competitor profiles |
| `GET` | `/api/rivals` | Rival Watch OEM overlap matrix & move timeline |
| `GET` | `/api/rivals/bidders` | Verified actual participating GeM bidders (`?brand=hp&status=L1`) |
| `GET` | `/api/rivals/daily-report` | Complete 7-day day-to-day report (`?days=7&rival=Acer`) |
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

## Notes
- Corporate metadata integrated from public `yurapc.com`, `yuratechglobal.com`, and MCA/GST records (`CIN U72100MH2019PTC331014`, `FY25 revenue ₹55.52 Cr`, DPIIT-recognised Startup).
- Tender feeds, L1 price bands, rival moves, and portal submission receipts use realistic demo/planning data — swap `_SeedFilteredConnector` in `app/connectors.py` for live GeM/CPPP/Playwright workers when moving to production.
