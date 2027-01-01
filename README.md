# CIS Audit Dashboard

Check Windows and Linux devices against CIS Benchmark settings, see what to fix first, and keep evidence for audits.

A small scanner reads the security settings of a device and uploads the results. The dashboard shows every device of your organization, ranks the findings by severity, tracks the score over time, and maps the results to NIST CSF, ISO 27001, PCI DSS and SOC 2 controls.

- Website: https://cis-audit-dashboard.vercel.app
- API: https://cis-audit-api.onrender.com

## What it does

- **Scanner**: 25 checks on Windows and 19 on Linux. It only reads settings. A setting that it cannot read is reported as a warning, never as passed.
- **Overview and findings**: what fails, how severe it is, on which devices, and how to fix it.
- **Devices**: score, risk and scan history for each device.
- **Compliance**: which framework controls the scan results support. This helps with an audit but does not replace one.
- **Reports**: PDF reports, CSV and Excel exports.
- **Teams**: separate organizations, with owner, admin, auditor and viewer roles.
- **Optional**: email through Resend, Slack notifications, paid plans through Stripe.

## Project layout

```
frontend/             React website (Vite, Tailwind CSS)
backend/              FastAPI server
  routes/             API endpoints
  services/           Business logic
  agent/              The scanner
  config/             docker-compose.yml for running everything locally
  tests/
render.yaml           Backend deployment
.github/workflows/    Tests, and a ping that keeps the free server awake
```

## Run it locally

With Docker:

```bash
cd backend/config
docker compose up --build
```

Open http://localhost:3000.

Without Docker you need Python 3.11 and Node.js 20.19 or later.

```bash
# Backend, on http://localhost:8000 (API docs at /api/docs)
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # then set the values below
uvicorn main:app --reload

# Website, on http://localhost:5173
cd frontend
npm install
npm run dev
```

For local development, set these in `backend/.env`:

```
APP_ENV=development
DATABASE_URL=sqlite:///./cis_audit.db
FRONTEND_URL=http://localhost:5173
COOKIE_SECURE=false
```

In development, password reset and invitation links are shown on the page, so you do not need email.

## Scan a device

Open **Scan a device** in the dashboard and follow the steps. You download the scanner, create a token, and run the scanner as administrator. The token can only upload scans and expires after 24 hours.

To run the scanner from source or on a schedule:

```bash
cd backend/agent
pip install -r requirements.txt
CIS_TOKEN=<token> python scanner.py --api-url https://cis-audit-api.onrender.com
```

After changing anything in `backend/agent`, build the Windows program again on a Windows computer with `python build_launcher.py`, and copy it to `backend/downloads/`.

## Deploy

### Backend on Render

Create a service from `render.yaml` and set these variables:

| Variable | Required | Notes |
|---|---|---|
| `DATABASE_URL` | Yes | A persistent PostgreSQL database. SQLite in `/tmp` loses every account and scan whenever Render restarts the service. |
| `SECRET_KEY` | Yes | Create one with `python backend/generate_secret.py`. The server does not start without it. |
| `FRONTEND_URL` | Yes | Address of the website. Used in emails. |
| `ALLOWED_ORIGINS` | Yes | The same address, for CORS. |
| `RESEND_API_KEY`, `FROM_EMAIL` | For email | Without them, password reset emails are not sent. |
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_PRICE_*` | For paid plans | Setting the Stripe key also switches device limits on. |

All settings are described in `backend/.env.example`.

`https://<your-api>/health/ready` answers with `"storage": "persistent"` when the database keeps its data.

### Website on Vercel

Set the root directory to `frontend`. The API address comes from `frontend/.env.production`. `frontend/vercel.json` must stay: without its rewrite rule, every address except the home page returns 404.

## Tests

```bash
cd backend && pytest            # add TEST_DATABASE_URL=postgresql://... to use PostgreSQL
cd frontend && npm run build
```

## Author

[Sumit Prajapat](https://github.com/sumit-prajapat)
