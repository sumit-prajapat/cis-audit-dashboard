# Operations

## Deploy the API on Render

Create a Blueprint and set **Blueprint Path** to `backend/config/render.yaml`. For a service that was created by hand, use root directory `backend`, build command `pip install -r requirements.txt` and start command `bash start_server.sh`.

| Variable | Required | Notes |
|---|---|---|
| `DATABASE_URL` | Yes | A persistent PostgreSQL database. Never SQLite in `/tmp`: Render deletes it at every restart. |
| `SECRET_KEY` | Yes | Create one with `python generate_secret.py`. The server does not start without it. |
| `FRONTEND_URL` | Yes | Address of the website. Used in emails. |
| `ALLOWED_ORIGINS` | Yes | The same address, for CORS. |
| `CLIENT_IP_HEADER` | Yes | `CF-Connecting-IP`. Without it, all visitors share one rate limit. |
| `RESEND_API_KEY`, `FROM_EMAIL` | For email | Without them, nobody can reset a password. The sender's domain must be verified in Resend. |
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_PRICE_*` | For paid plans | Setting the Stripe key also switches device limits on. |

Every setting is described in `backend/.env.example`.

The server updates the database schema when it starts. If a migration fails, the new version does not start and Render keeps the previous one running.

After each deployment, open `/health/ready`. It must show `"storage": "persistent"`.

## Deploy the website on Vercel

Set the root directory to `frontend`. The API address comes from `frontend/.env.production`. Keep `frontend/vercel.json`: without its rewrite rule, every address except the home page returns 404.

## The database

A free Render PostgreSQL database **expires 30 days after it was created, and Render deletes it 14 days later** ([Render documentation](https://render.com/docs/free)). Logins then stop working. For real use, choose a paid database, or a provider whose free database does not expire.

Back up, and restore into a new database:

```bash
pg_dump --no-owner --format=custom --file=cis-audit.dump "$DATABASE_URL"
pg_restore --no-owner --dbname="$NEW_DATABASE_URL" cis-audit.dump
```

Store backups outside the repository. They contain customer data.

## Secrets

Secrets belong in the Render dashboard, never in this repository, which is public. Once a secret has been committed, deleting it is not enough. Replace it:

- **`SECRET_KEY`**: set a new one from `generate_secret.py`. Everyone has to sign in again, and scanner tokens stop working.
- **Database password**: change it at the database provider, then update `DATABASE_URL`.

## Troubleshooting

| Problem | Likely cause |
|---|---|
| Login fails and `/health/ready` returns 503 | The database is unreachable. Check whether it expired, and use the complete address, including `.render.com`. |
| Accounts or devices disappeared | `/health/ready` shows `"storage": "ephemeral"`. Point `DATABASE_URL` at PostgreSQL. |
| A scan succeeded but the dashboard is empty | The scanner token belongs to another organization. Sign in with the account that created it. |
| The first request takes about a minute | The free server was asleep. |
| The server sleeps although the keep-awake workflow exists | GitHub switches scheduled workflows off after 60 days without commits. Switch it on again under Actions. |
| Windows warns about the scanner | The program is not signed. Choose "More info", then "Run anyway". A code-signing certificate removes the warning. |
| Direct links return 404 | `frontend/vercel.json` is missing. |
