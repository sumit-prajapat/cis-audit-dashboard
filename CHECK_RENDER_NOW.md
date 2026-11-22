# 🔍 Check Your Render Setup RIGHT NOW

## Quick Diagnosis

### Step 1: Check Backend Logs

1. Open: https://dashboard.render.com
2. Click on: **cis-audit-api**
3. Click: **"Logs"** (left sidebar)
4. Look at the latest logs

**What to look for:**

#### If you see this (GOOD):
```
✅ INFO:database:💾 Database type: SQLite (development)
✅ INFO:database:✅ Database engine created and connection tested successfully
✅ INFO:root:✅ Database connection successful
```
→ **Database is working! Problem is elsewhere (check below)**

#### If you see this (BAD - needs fix):
```
❌ ERROR:database:❌ Database engine creation/test failed
❌ failed to resolve host 'dpg-da3uli2jobas739qsmjg-a'
```
→ **DATABASE_URL is broken! Follow URGENT_DATABASE_FIX.md**

---

### Step 2: Check DATABASE_URL Value

1. In Render dashboard, still on `cis-audit-api`
2. Click: **"Environment"** (left sidebar)
3. Find: **DATABASE_URL** in the list
4. Look at the value (hover to see full value)

**What value do you see?**

#### Option A: Starts with `sqlite://`
```
sqlite:////tmp/cis_audit.db
```
→ ✅ **Correct for development/demo**
→ Login should work
→ If login fails, problem is different (see Step 3)

#### Option B: Starts with `postgresql://` and has FULL domain
```
postgresql://...@dpg-XXXXX-a.oregon-postgres.render.com:5432/cisaudit
                            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
                            Has .render.com suffix
```
→ ✅ **Correct format**
→ But database must be "Available" (check Step 2a)

#### Option C: Starts with `postgresql://` but MISSING domain
```
postgresql://...@dpg-da3uli2jobas739qsmjg-a:5432/cisaudit
                 ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
                 Missing .render.com
```
→ ❌ **BROKEN - This is your problem!**
→ Fix: Follow URGENT_DATABASE_FIX.md Option 1 or 2

---

### Step 2a: If Using PostgreSQL, Check Database Status

1. Go to Render dashboard home
2. Look for a database service (🗄️ icon)
3. Do you see a PostgreSQL database?

**If YES:**
- Click on it
- Check Status at top
- **"Available"** (green) → Good, database is working
- **"Suspended"** (red) → Database is down, create new one
- **"Deleted"** (gray) → Database gone, create new one

**If NO:**
- You don't have a database
- Either use SQLite or create PostgreSQL (see URGENT_DATABASE_FIX.md)

---

### Step 3: Test Backend Directly

Open this URL in browser:
```
https://cis-audit-api.onrender.com/health
```

**What do you see?**

#### Option A: JSON response
```json
{
  "status": "ok",
  "message": "CIS Audit SaaS API v3.0.0 - Production Ready"
}
```
→ ✅ **Backend is running!**
→ If database was connected, try API test (Step 4)

#### Option B: 502 Bad Gateway / Service Unavailable
```
Application failed to respond
```
→ ❌ **Backend is crashed**
→ Check logs (Step 1)
→ Fix DATABASE_URL

#### Option C: Takes forever / times out
→ ⚠️ **Backend is starting or stuck**
→ Wait 1 minute, refresh
→ If still loading, check logs

---

### Step 4: Test Registration API

If backend health check works, test registration:

**Option A: Use curl (command line)**
```bash
curl -X POST https://cis-audit-api.onrender.com/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "password": "TestPassword123!",
    "organization_name": "Test Org"
  }'
```

**Option B: Use browser console**
1. Go to: https://cis-audit-dashboard.vercel.app/register
2. Open browser console (F12)
3. Try to register
4. Look at Network tab for actual error

**Expected response:**
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "user": { "email": "test@example.com", ... }
}
```

**If you get error:**
```json
{
  "detail": "Database operation failed"
}
```
→ DATABASE_URL is still broken

---

## Quick Decision Tree

```
Can't login?
│
├─ Check backend logs
│  │
│  ├─ See "Database connection successful" → Go to Step 5
│  │
│  └─ See "Database engine creation failed" → Fix DATABASE_URL
│
├─ Backend health check works?
│  │
│  ├─ YES → Database might be connected, try registering new user
│  │
│  └─ NO → Backend crashed, check logs, fix DATABASE_URL
│
└─ Fix DATABASE_URL:
   │
   ├─ Quick fix (5 min): Use SQLite
   │  Set DATABASE_URL to: sqlite:////tmp/cis_audit.db
   │
   └─ Production fix (10 min): Create PostgreSQL
      1. Create database on Render
      2. Copy Internal Database URL
      3. Update DATABASE_URL
```

---

## Step 5: Other Possible Issues

If DATABASE_URL is correct but login still fails:

### Issue 1: Tables Not Created

**Check logs for:**
```
INFO:root:✅ Database tables created/verified successfully
```

**If missing:**
- Tables weren't created
- Restart service: Render → cis-audit-api → Settings → "Restart Service"

### Issue 2: User Doesn't Exist

**Solution:**
- Register first at: https://cis-audit-dashboard.vercel.app/register
- Then try to login

### Issue 3: Wrong Password

**Solution:**
- Make sure password is 12+ characters
- Try "Forgot password" link
- Or register new account

### Issue 4: Frontend Can't Reach Backend

**Check browser console (F12):**
```
Network error
CORS error
```

**Solution:**
- Check CORS settings in Render:
  - FRONTEND_URL = https://cis-audit-dashboard.vercel.app
  - ALLOWED_ORIGINS = https://cis-audit-dashboard.vercel.app

---

## Most Likely Cause

Based on previous issues, **DATABASE_URL is broken**.

**Quick fix:**
1. Render → cis-audit-api → Environment
2. DATABASE_URL → Edit
3. Change to: `sqlite:////tmp/cis_audit.db`
4. Save
5. Wait 3 minutes
6. Try login again

---

## Need Help?

1. **Check logs first** - tells you exactly what's wrong
2. **Share the error** - copy exact error from logs
3. **Check DATABASE_URL** - most common issue

**Guides:**
- `URGENT_DATABASE_FIX.md` - Database setup
- `MASTER_DEPLOYMENT_GUIDE.md` - Complete guide
- `ALL_ISSUES_FIXED.md` - Previous fixes

---

**Start with Step 1 (check logs) - that will tell you exactly what's wrong!** 🔍
