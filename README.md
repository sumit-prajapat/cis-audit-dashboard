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
- **Sign-in security**: two-factor codes with recovery codes, which an owner can require from everyone, a list of signed-in devices, and account lockout.
- **Activity log**: who signed in, changed settings and uploaded scans, for owners and admins.
- **Alerts**: an email when a check that passed before fails, and every scan result in Slack.
- **Optional services**: Resend for email, Slack, and Stripe for paid plans.

## Project layout

```
frontend/             React website (Vite, Tailwind CSS)
backend/              FastAPI server
  routes/             API endpoints
  services/           Business logic
  middleware/         Rate limits, security headers, error responses
  alembic/            Database migrations, applied when the server starts
  agent/              The scanner
  downloads/          The built scanner that the website offers
  config/             render.yaml (deployment), docker-compose.yml (run everything locally)
  docs/OPERATIONS.md  Deployment, backups, secrets, troubleshooting
  tests/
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
pip install -r requirements-dev.txt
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
CIS_TOKEN=<token> python scanner.py
```

After changing anything in `backend/agent`, build the Windows program again on a Windows computer. This replaces the file in `backend/downloads/`:

```bash
cd backend/agent
pip install -r requirements.txt pyinstaller
python build_launcher.py
```

## Change the database

Edit `backend/models.py`, then create a migration and read it before you commit it:

```bash
cd backend
python -m alembic revision --autogenerate -m "add device owner"
```

The server applies new migrations when it starts. A test fails when the models and the migrations differ.

## Deploy

The API runs on Render and the website on Vercel. See [backend/docs/OPERATIONS.md](backend/docs/OPERATIONS.md).

## Tests

```bash
cd backend && pytest            # add TEST_DATABASE_URL=postgresql://... to use PostgreSQL
cd frontend && npm run build
```

## Author

[Sumit Prajapat](https://github.com/sumit-prajapat)
