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
| `RESEND_API_KEY`, `FROM_EMAIL` | For email | Without them, nobody can reset a password and no alerts are sent. The sender's domain must be verified in Resend. |
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_PRICE_*` | For paid plans | Setting the Stripe key also switches device limits on. |

Every setting is described in `backend/.env.example`.

The server updates the database schema when it starts. If a migration fails, the new version does not start and Render keeps the previous one running.

After each deployment, open `/health/ready`. It must show `"storage": "persistent"`.

## Deploy the website on Vercel

Set the root directory to `frontend`. The API address comes from `frontend/.env.production`. Keep `frontend/vercel.json`: without its last rewrite rule, every address except the home page returns 404.

Sign-in requests (`/auth` and `/orgs`) go to the website's own address, and two rewrite rules in `vercel.json` pass them on to the API. The browser then treats the session cookie as the website's own. Scripts cannot read that cookie. **If the API moves, change its address in `.env.production` and in both rules.**

After a deployment, sign in and open **Settings**. Your own public address must be listed under "Where you are signed in". If another address is there, Vercel's header is not arriving and all visitors share one sign-in limit.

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

- **`SECRET_KEY`**: set a new one from `generate_secret.py`. Everyone has to sign in again, and scanner tokens stop working. The key also encrypts the two-factor secrets. If anyone uses two-factor sign-in, set `PREVIOUS_SECRET_KEY` to the old key at the same time. Each account moves to the new key at its next sign-in with a code from the app. Accounts that have not done so when you remove `PREVIOUS_SECRET_KEY` need a recovery code or a reset.
- **Database password**: change it at the database provider, then update `DATABASE_URL`.

## When someone is locked out

- **Lost phone**: a recovery code replaces the code from the app. Without one, an owner or admin can choose **Reset two-factor** next to the member in Settings. Only the owner can do this for admins.
- **The owner lost the phone and the recovery codes**: nobody in the organization can help. First make sure that it is really them, by something other than email. Then run this on the database:

```sql
UPDATE users SET totp_secret = NULL, totp_enabled_at = NULL, totp_last_step = NULL WHERE email = 'owner@example.com';
DELETE FROM recovery_codes WHERE user_id = (SELECT id FROM users WHERE email = 'owner@example.com');
```

- **Wrong passwords or codes**: after 5 the account is locked for 15 minutes.

## Activity log

Owners and admins see it in the account menu. It is the table `audit_logs`. Nothing deletes old entries, and they contain names and IP addresses, so decide how long you may keep them. This removes entries older than a year:

```sql
DELETE FROM audit_logs WHERE created_at < now() - interval '1 year';
```

## Troubleshooting

| Problem | Likely cause |
|---|---|
| Login fails and `/health/ready` returns 503 | The database is unreachable. Check whether it expired, and use the complete address, including `.render.com`. |
| Accounts or devices disappeared | `/health/ready` shows `"storage": "ephemeral"`. Point `DATABASE_URL` at PostgreSQL. |
| A scan succeeded but the dashboard is empty | The scanner token belongs to another organization. Sign in with the account that created it. |
| Nobody can sign in, and `/auth/login` on the website returns 404 or 405 | The rewrite rules for `/auth` and `/orgs` are missing from `vercel.json`, or point to an old API address. |
| The first request takes about a minute | The free server was asleep. |
| The server sleeps although the keep-awake workflow exists | GitHub switches scheduled workflows off after 60 days without commits. Switch it on again under Actions. |
| Windows warns about the scanner | The program is not signed. Choose "More info", then "Run anyway". A code-signing certificate removes the warning. |
| Direct links return 404 | `frontend/vercel.json` is missing. |
