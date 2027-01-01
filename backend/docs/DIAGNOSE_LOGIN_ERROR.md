# 🔍 Diagnose Login Error - Step by Step

Use this guide to diagnose why login is failing.

---

## Step 1: Check Backend Health

### Open this URL in your browser:
```
https://YOUR-BACKEND-URL.onrender.com/health/ready
```

Replace `YOUR-BACKEND-URL` with your actual Render backend URL.

### What you should see:

**✅ Good - Database Working:**
```json
{
  "status": "ready",
  "database": "connected"
}
```
→ Database is fine, issue is elsewhere (check Step 4)

**❌ Bad - Database Failed:**
```json
{
  "status": "error",
  "database": "disconnected",
  "error": "failed to resolve host..."
}
```
→ Database connection failed (continue to Step 2)

---

## Step 2: Check Render Backend Logs

### Steps:
1. Go to: https://dashboard.render.com
2. Click on your backend service (e.g., `cis-audit-api`)
3. Click "Logs" tab in left sidebar
4. Scroll to find database messages

### What to look for:

**✅ Good - SQLite Connected:**
```
🔌 Connecting to database: sqlite:///.../...
💾 Database type: SQLite (development)
✅ Database engine created and connection tested successfully
```

**✅ Good - PostgreSQL Connected:**
```
🔌 Connecting to database: ...@dpg-xyz.oregon-postgres.render.com...
💾 Database type: PostgreSQL (production)
✅ Database engine created and connection tested successfully
```

**❌ Bad - Connection Failed:**
```
❌ Database engine creation/test failed: failed to resolve host: dpg-xyz
```
→ Your DATABASE_URL is wrong (continue to Step 3)

**❌ Bad - PostgreSQL Authentication Failed:**
```
❌ Database engine creation/test failed: password authentication failed
```
→ Wrong password in DATABASE_URL (use Step 3 fix)

---

## Step 3: Check DATABASE_URL Environment Variable

### Steps:
1. Go to: https://dashboard.render.com
2. Click on your backend service (`cis-audit-api`)
3. Click "Environment" tab
4. Find `DATABASE_URL` variable

### What you might see:

**❌ Problem: Incomplete PostgreSQL URL**
```
postgresql://cisadmin:XXX@dpg-da3uli2jobas739qsmjg-a:5432/cisaudit
```
Missing `.render.com` or `.oregon-postgres.render.com` suffix!

**❌ Problem: Database is Suspended**
Check the database dashboard - if it shows "Suspended by Render" in red, that's your problem!

**✅ Solution: Switch to SQLite**
1. Click "Edit" on DATABASE_URL
2. Replace with:
   ```
   sqlite:////tmp/cis_audit.db
   ```
3. Save Changes
4. Wait 3 minutes for redeploy
5. Test login again

---

## Step 4: Check Frontend Console

### Steps:
1. Go to: https://cis-audit-dashboard.vercel.app/login
2. Press **F12** to open DevTools
3. Click "Console" tab
4. Try logging in
5. Look for error messages

### What you might see:

**❌ Network Error:**
```
POST https://YOUR-BACKEND/auth/login net::ERR_FAILED
```
→ Backend is down or CORS issue (check Step 5)

**❌ 401 Unauthorized:**
```
POST https://YOUR-BACKEND/auth/login 401 (Unauthorized)
```
→ Wrong email/password

**❌ 500 Internal Server Error:**
```
POST https://YOUR-BACKEND/auth/login 500 (Internal Server Error)
```
→ Database connection failed (back to Step 2)

---

## Step 5: Check CORS Configuration

### Steps:
1. Backend logs should show CORS origins
2. Look for:
   ```
   INFO: CORS origins: ['https://cis-audit-dashboard.vercel.app', ...]
   ```

### Common CORS Issues:

**❌ Frontend URL not in ALLOWED_ORIGINS**
Fix:
1. Go to backend Environment tab
2. Check `ALLOWED_ORIGINS` variable
3. Should include: `https://cis-audit-dashboard.vercel.app`
4. Or set `FRONTEND_URL=https://cis-audit-dashboard.vercel.app`

**❌ COOKIE_SAMESITE setting wrong**
Fix:
1. Check `COOKIE_SAMESITE` environment variable
2. For cross-origin (Vercel frontend + Render backend), use:
   ```
   COOKIE_SAMESITE=none
   COOKIE_SECURE=true
   ```

---

## Step 6: Test Backend API Directly

### Use curl to test login endpoint:

```bash
curl -X POST https://YOUR-BACKEND-URL.onrender.com/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "mk1311asus@gmail.com",
    "password": "your-password"
  }'
```

### What you should see:

**✅ Good - Login Works:**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "user": {
    "id": 1,
    "email": "mk1311asus@gmail.com",
    ...
  }
}
```
→ Backend works! Issue is in frontend (CORS or cookies)

**❌ Bad - Database Error:**
```json
{
  "detail": "Database operation failed"
}
```
→ Database connection issue (back to Step 2 & 3)

**❌ Bad - User Not Found:**
```json
{
  "detail": "Invalid credentials"
}
```
→ User doesn't exist in database (needs to register first)

---

## Quick Reference: Common Issues & Fixes

| Symptom | Root Cause | Fix |
|---------|-----------|-----|
| "Database operation failed" | Database suspended | Switch to SQLite (Step 3) |
| 500 error on login | DATABASE_URL wrong | Fix DATABASE_URL (Step 3) |
| Network error | Backend down | Check backend is running |
| CORS error | ALLOWED_ORIGINS wrong | Add frontend URL to env |
| "Invalid credentials" | User doesn't exist | Register new user first |
| Connection timeout | Database deleted | Switch to SQLite (Step 3) |

---

## Recommended Fix for Your Issue

Based on your screenshots showing **"Suspended by Render"** database:

### Do This Now:

1. **Open**: https://dashboard.render.com
2. **Click**: `cis-audit-api` (backend service)
3. **Go to**: Environment tab
4. **Edit**: DATABASE_URL variable
5. **Set to**: `sqlite:////tmp/cis_audit.db`
6. **Save** and wait 3 minutes
7. **Test**: Login at https://cis-audit-dashboard.vercel.app/login

**This fixes the issue immediately** because:
- ✅ SQLite is always available (no suspension)
- ✅ No external database needed
- ✅ Free forever
- ✅ Perfect for your scale

---

## Verify Fix Worked

After changing DATABASE_URL:

### 1. Check backend logs:
```
✅ Database engine created and connection tested successfully
💾 Database type: SQLite (development)
```

### 2. Check health endpoint:
```json
{
  "status": "ready",
  "database": "connected"
}
```

### 3. Test login:
- Should work without "Database operation failed" error ✅

---

## Need More Help?

If login still fails after switching to SQLite:

1. **Share backend logs**:
   - Go to: Render → `cis-audit-api` → Logs
   - Copy last 50 lines
   - Look for database-related errors

2. **Share frontend console errors**:
   - Open: https://cis-audit-dashboard.vercel.app/login
   - Press F12 → Console tab
   - Try logging in
   - Copy any red error messages

3. **Verify DATABASE_URL**:
   - Go to: Render → `cis-audit-api` → Environment
   - Screenshot DATABASE_URL value (hide password if PostgreSQL)
   - Ensure it's exactly: `sqlite:////tmp/cis_audit.db`

---

**TL;DR**: Your PostgreSQL is suspended. Switch to SQLite in 3 minutes and login will work! ✅
