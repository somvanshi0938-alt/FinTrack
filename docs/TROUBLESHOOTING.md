# FinTrackK — Troubleshooting & Local Development Guide

## 1. Standalone Windows PowerShell Run (No Docker Required)
1. **Backend**:
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m alembic upgrade head
   cd ..
   .\backend\.venv\Scripts\python.exe scripts\seed_demo_data.py
   cd backend
   .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
   ```
2. **Frontend**:
   ```powershell
   cd frontend
   npm run dev
   ```
3. Open `http://localhost:5173` and sign in with any seeded demo account:
   - Standard user: `ritesh@fintrackk.dev` / `FinTrackK@2026`
   - Read-only demo: `demo@fintrackk.dev` / `DemoView@2026`
   - Admin: `admin@fintrackk.dev` / `AdminSec@2026`

## 2. Docker Compose Run (Full Stack with PostgreSQL, Redis, Prometheus, Grafana)
```powershell
cp .env.example .env
docker compose up --build -d
```
- Frontend: `http://localhost:5173`
- Backend OpenAPI Docs: `http://localhost:8000/docs`
- Prometheus: `http://localhost:9090`
- Grafana: `http://localhost:3001`

## 3. Common Issues
- **Port Conflicts with Local PostgreSQL/Redis**: FinTrackK defaults to `5433` (PostgreSQL) and `6380` (Redis) in `docker-compose.yml` and `.env.example` so existing `5432`/`6379` services remain undisturbed.
- **Redis Unavailable Locally**: FinTrackK automatically falls back to a thread-safe in-memory cache and rate-limiter (`cache_backend: "memory-fallback"` on `/ready`).
- **Insufficient Forecasting Data**: Expense forecasting requires at least 4 distinct months of expense history for the selected currency/category before backtesting MAE/RMSE.
