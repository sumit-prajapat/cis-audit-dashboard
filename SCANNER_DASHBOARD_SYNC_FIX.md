# 🔧 Fix: Scanner Uploads But Dashboard Shows "0 Devices"

## Problem Identified

Your scanner successfully uploads scan results:
```
✅ Success! Scan ID: 5ef571fd-c03d-4dd0-bad8-47dcf321f580
📤 Uploading results to dashboard...
🌐 View results: https://cis-audit-dashboard.vercel.app/scans
✅ Dashboard opened in browser!
```

But when the browser opens, the dashboard shows:
- **0.0% Security Score**
- **0 Devices**
- **0 Critical Findings**

---

## Root Cause

The issue is **authentication mismatch**. The scanner uploaded data under one user/organization, but you're viewing the dashboard as a different user or not logged in at all.

### How It Works:
1. Scanner uses a **token** to authenticate uploads
2. Token belongs to a specific **user** and **organization**
3. Dashboard shows data **only for the logged-in user's organization**
4. If you're not logged in OR logged in as different user → No data visible

---

## ✅ Solution 1: Use Quick Scan Feature (RECOMMENDED)

This ensures the scanner token and dashboard user are always in sync.

### Steps:

1. **Login to Dashboard First**:
   - Go to: https://cis-audit-dashboard.vercel.app/login
   - Login with: `mk1311asus@gmail.com` (your email)
   - Enter your password

2. **Go to Quick Scan Page**:
   - Click "Quick Scan" button on dashboard
   - OR navigate to: https://cis-audit-dashboard.vercel.app/quick-scan

3. **Copy Your Personal Token**:
   - You'll see a token displayed (starts with `eyJ...`)
   - Click "Copy Token" button

4. **Download Scanner With Token**:
   - Click "Download Windows Scanner" button
   - The downloaded EXE will have your token embedded

5. **Run Scanner**:
   - Run the downloaded `cis-scanner-windows.exe`
   - It will automatically use your token
   - Results will appear in YOUR dashboard ✅

---

## ✅ Solution 2: Login to Dashboard After Scan

If you've already run the scanner:

### Steps:

1. **Login to Dashboard**:
   - Go to: https://cis-audit-dashboard.vercel.app/login
   - Use the **SAME email/password** that you used when getting the scanner token

2. **Navigate to Scans Page**:
   - Click "Scans" in the left sidebar
   - OR go to: https://cis-audit-dashboard.vercel.app/scans

3. **View Your Scan Results**:
   - You should see your uploaded scan with ID: `5ef571fd-c03d-4dd0-bad8-47dcf321f580`
   - Click on it to see full details

4. **Navigate to Dashboard**:
   - Click "Executive" in sidebar
   - OR go to: https://cis-audit-dashboard.vercel.app/dashboard
   - Should now show your device count and compliance score ✅

---

## ✅ Solution 3: Re-Run Scanner With Correct Token

If the scanner used the wrong token:

### Steps:

1. **Login to Dashboard**:
   - https://cis-audit-dashboard.vercel.app/login
   - Login with your account

2. **Get Your Token**:
   - Go to Quick Scan page
   - Copy your personal access token

3. **Run Scanner With Token**:
   ```bash
   cis-scanner-windows.exe --token YOUR_TOKEN_HERE
   ```
   
4. **Scanner Will Upload to Your Account**:
   - Results will appear in your dashboard
   - Device count will update ✅

---

## How to Verify the Fix Worked

### Check 1: Scans Page
1. Login to dashboard
2. Go to: https://cis-audit-dashboard.vercel.app/scans
3. Should see your scan listed:
   - Scan ID: `#XXX`
   - Device: Your computer hostname
   - Score: `60.0%` (or whatever your scan showed)
   - Date: Today's date

### Check 2: Executive Dashboard
1. Go to: https://cis-audit-dashboard.vercel.app/dashboard
2. Should show:
   - **Security Score**: 60.0% (your score)
   - **Devices**: 1 (your computer)
   - **Critical Findings**: 10 (your failed checks)
   - **Status**: At Risk

### Check 3: Devices Page
1. Click "Assets" in sidebar
2. Should see your device listed with:
   - Hostname: Your computer name
   - OS: Windows 11 (or your OS)
   - Last Scan: Today
   - Compliance Score: 60.0%

---

## Common Issues & Fixes

### Issue 1: "Not logged in" Error

**Symptom**: Dashboard redirects to `/login` page

**Fix**:
1. Login with your email/password
2. Make sure to use the account that matches the scanner token

### Issue 2: Dashboard Shows 0 Devices But I'm Logged In

**Cause**: Scanner uploaded to a different user's organization

**Fix**:
1. Get a new token from Quick Scan page (while logged in)
2. Re-run scanner with the new token:
   ```bash
   cis-scanner-windows.exe --token NEW_TOKEN
   ```

### Issue 3: "Unauthorized" Error When Running Scanner

**Symptom**: Scanner shows `❌ API returned 401: Unauthorized`

**Cause**: Token is invalid or expired

**Fix**:
1. Login to dashboard
2. Go to Quick Scan page
3. Get a fresh token
4. Run scanner with new token

### Issue 4: Scanner Opens Dashboard But No Data

**Cause**: Token and login user don't match

**Fix**:
1. **Option A**: Logout and login with the account that matches the scanner token
2. **Option B**: Get a new token (while logged in) and re-run scanner

---

## Understanding the Flow

### Correct Flow (Data Shows Up):
```
1. Login to Dashboard → Get Token
2. Run Scanner with Token
3. Scanner Uploads to YOUR Organization
4. Refresh Dashboard → See Data ✅
```

### Broken Flow (Data Missing):
```
1. Run Scanner with Token A (User A's token)
2. Login to Dashboard as User B
3. Dashboard shows User B's data (empty)
4. Scanner uploaded to User A's organization ❌
```

---

## Prevention: Always Use Quick Scan Feature

To avoid this issue in the future:

1. **Always download scanner from Quick Scan page** (while logged in)
2. **Don't share scanner tokens** between users
3. **Each user should get their own token** from their own dashboard
4. **If scanner shows auth errors**, get a fresh token from Quick Scan

---

## Testing the Fix

### Test Scenario:
1. Login to dashboard with: `mk1311asus@gmail.com`
2. Go to Quick Scan page
3. Copy token shown
4. Run scanner:
   ```bash
   cd D:\Downloads
   cis-scanner-windows.exe --token eyJ...YOUR_TOKEN...
   ```
5. Wait for scan to complete
6. Browser opens to `/scans` page
7. **Should see your scan in the table** ✅
8. Click scan to see details
9. Go to `/dashboard` page
10. **Should see device count = 1, score = your scan score** ✅

---

## Technical Explanation

### Why This Happens:

1. **Scanner Authentication**:
   - Scanner uses JWT token: `Authorization: Bearer eyJ...`
   - Token contains: `user_id`, `org_id`, `email`
   - Backend creates device/scan under `org_id` from token

2. **Dashboard Authentication**:
   - Frontend stores JWT in localStorage
   - API calls include: `Authorization: Bearer eyJ...`
   - Backend returns data for `org_id` from **frontend token**

3. **Mismatch**:
   - Scanner token: `org_id = 1` (User A's org)
   - Dashboard token: `org_id = 2` (User B's org)
   - Result: Scanner uploads to Org 1, Dashboard shows Org 2 data

### The Fix:
**Use the SAME token** for both scanner and dashboard, OR **login to dashboard with the same account** that the scanner token belongs to.

---

## Quick Reference

### Get Token:
1. Login → Quick Scan page → Copy token

### Run Scanner With Token:
```bash
cis-scanner-windows.exe --token YOUR_TOKEN
```

### Check Results:
1. Login to dashboard (same account)
2. Go to `/scans` page
3. See your scan listed
4. Go to `/dashboard` page
5. See device count updated

---

## Summary

**Problem**: Scanner uploads successfully but dashboard shows 0 devices  
**Cause**: Token mismatch - scanner and dashboard use different users/organizations  
**Solution**: Login to dashboard first, get token from Quick Scan, run scanner with that token  
**Result**: Scanner uploads to your organization, dashboard shows your data ✅

**Do this now**:
1. Login to dashboard: https://cis-audit-dashboard.vercel.app/login
2. Go to Quick Scan page
3. Copy your personal token
4. Run scanner: `cis-scanner-windows.exe --token YOUR_TOKEN`
5. Refresh dashboard → See your data! ✅

---

## Additional Notes

### Multi-User Organizations:
- If multiple users scan devices in same organization, all scans appear in shared dashboard
- Each user needs their own token (from their own Quick Scan page)
- All scans from same organization show up together

### Token Expiration:
- Access tokens expire after 15 minutes
- Refresh tokens last 7 days (or 30 days with "Remember Me")
- If scanner shows auth error, get a fresh token from Quick Scan page

### Database Issues:
- If dashboard still shows 0 devices after following above steps, **your database might be the issue**
- See `URGENT_FIX_LOGIN.md` for database fix (suspended PostgreSQL → SQLite)
- Fix database first, then re-run scanner

---

🎯 **Next Step**: Login to dashboard, get token from Quick Scan, re-run scanner with that token!
