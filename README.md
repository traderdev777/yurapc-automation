# TenderOS Backend — AI Government Tender Automation Engine

Modular Python backend powering TenderOS for computer manufacturing OEMs (Desktops, Laptops, AIO PCs, Servers, Workstations, Thin Clients, Rugged Devices, Tablets).

## Architecture

```mermaid
flowchart LR
  A["Portals: GeM / CPPP / IREPS / State / Defence"] --> B["app/connectors.py (Dedupe + Normalize)"]
  B --> C["app/engine.py (Semantic Fit + Priority + Cert ROI)"]
  P["OEM Business DNA Profile"] --> C
  C --> D["app/dossier.py (MAF, MII, Cover, SLA, BOQ)"]
  C --> E["app/storage.py (SQLite Vault)"]
  D --> E
  E --> F["app/api.py (FastAPI REST Endpoints)"]
```

## Modules
- `app/models.py` — Typed domain schemas (`CompanyProfile`, `Tender`, `Certificate`, `PriorityWeights`, `EvaluationResult`, `CertRecommendation`)
- `app/connectors.py` — Pluggable portal ingestion connectors with `bid_no` deduplication
- `app/rfp_parser.py` — NLP/regex tender notice parser (bid ID, qty, value, EMD, turnover, MII %, certifications)
- `app/engine.py` — Cosine-similarity keyword matching, turnover/capacity/MII/region fit, dynamic weighted priority ranking, L1 pricing band & margin estimator, and certificate ROI recommender
- `app/analytics.py` — Competitor pricing intelligence, historical win-loss stats, and EV-optimal bid pricing solver
- `app/dossier.py` — Automated statutory declaration & BOQ summary generator
- `app/storage.py` — Persistent SQLite repository for OEM profile and bid submission receipts
- `app/api.py` — Framework-agnostic `TenderOSService` + `create_fastapi_app()` REST factory
- `app/server.py` — Zero-dependency Python stdlib HTTP JSON server (`python3 -m app.server`)

## Run Tests
```bash
python3 -m unittest discover -s tests -v
```

## Run Local API Server (Zero Dependencies)
```bash
python3 -m app.server
```

## Run FastAPI Server (Optional)
```bash
pip install -r requirements.txt
uvicorn --factory app.api:create_fastapi_app --reload
```

## Production Integration Checklist
1. Replace `_SeedFilteredConnector.fetch()` with authenticated GeM BidPlus / CPPP RSS-XML / Playwright worker pipelines + Celery/Cloud Tasks scheduler.
2. Add PDF BOQ extraction (Docling / Document AI + LLM structured JSON schema) to populate `spec_tokens`, `required_certs`, and `l1_low/l1_high`.
3. Upgrade keyword cosine similarity to hybrid vector embeddings (BM25 + dense embeddings in pgvector / Vertex AI Vector Search).
4. Integrate HSM-backed Class-3 DSC signing and encrypted DMS storage (GCS / S3) for finalized bid packets.
