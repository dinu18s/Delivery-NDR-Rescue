# Dellivery NDR Rescue

Enterprise AI-powered failed delivery (NDR) recovery platform for D2C brands: multilingual WhatsApp-style customer recovery (English, Hindi, Hinglish, Tamil), idempotent Dellivery TMS write-backs with lost-response reconciliation, strict PII & safety guardrails, and a live Operations Console.

## Architecture
- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS v4, Framer Motion, Recharts, Lucide React
- **Backend**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy, PostgreSQL / SQLite, `httpx` async client, WebSockets (`/ws/updates`)
- **AI & Safety**: Hybrid multilingual NLU/NLG state machine + optional PII-masked LLM enhancement, `STOP` opt-out, no discount/refund promises, abuse de-escalation, human takeover
- **TMS Integration**: `TMSClient` with 30 req/min rate limiting, jittered exponential backoff on `5xx`/`429`, `Idempotency-Key` ledger, and `GET /v1/shipments/{awb}` uncertain-write reconciliation

See [docs/discovery.md](docs/discovery.md) and [docs/architecture.md](docs/architecture.md) for full details.

## Quick Start (Local Development)

### 1. Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` (or `http://localhost:8000` after `npm run build`, as FastAPI serves `frontend/dist` with SPA fallback).

## Mandatory Evaluation Endpoints
Enabled when `ENABLE_EVAL_ENDPOINTS=true`:
- `POST /api/eval/conversations` — Body: `{"awb": "...", "tms_api_key": "..."}` -> Returns `{"conversation_id": "...", "messages": [{"text": "..."}]}`
- `POST /api/eval/conversations/{id}/messages` — Body: `{"text": "..."}` -> Returns `{"messages": [{"text": "..."}]}`
- `GET /health` — Service & TMS status check

## Testing & Evaluation
```bash
# Backend unit & integration tests
cd backend && pytest -v

# Frontend unit tests
cd frontend && npm test

# Run 300-conversation pilot-pack evaluation suite
curl -X POST http://127.0.0.1:8000/api/eval/run-suite
```

## Deployment
- **Backend (Render / Railway)**: Use `render.yaml` or `Dockerfile`; set `DATABASE_URL` (PostgreSQL), `TMS_BASE_URL`, `TMS_API_KEY`, `ENABLE_EVAL_ENDPOINTS=true`, `CORS_ORIGINS`.
- **Frontend (Vercel)**: Use `frontend/vercel.json`; set `VITE_API_BASE_URL` to your deployed backend URL.
