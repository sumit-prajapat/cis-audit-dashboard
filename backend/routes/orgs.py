"""
routes/orgs.py — Organization and team management
Endpoints:
  GET  /orgs/me               → current org details + member list
  PUT  /orgs/me               → update org name
  POST /orgs/invite           → invite user by email
  GET  /orgs/invite/:token    → get invite info (public, no auth)
  POST /orgs/invite/:token/accept → accept invite (creates user if needed)
  DELETE /orgs/members/:user_id → remove member from org
  PUT  /orgs/members/:user_id/role → change member role
  PUT  /orgs/me/two-factor    → require two-factor sign-in from every member
  PUT  /orgs/me/alerts        → email managers when a device gets worse
  GET  /orgs/activity         → who did what
"""
import secrets
import uuid
from datetime import datetime, timedelta
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Query, Request, Response
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session
from pydantic import BaseModel, EmailStr, Field

from config_env import FRONTEND_URL
from database import get_db
from middleware.rate_limiter import enforce_rate_limit
from models import AuditLog, Organization, User, OrgMember, OrgInvite, Device
from routes.auth import (
    _audit, _issue_session_tokens, _normalize_role, _refresh_token_for_body, _set_auth_cookies, check_password, check_two_factor,
    get_current_user, get_password_hash, requires_two_factor,
)
from services.auth_service import AuthService
from services import two_factor_service
from services.email_service import can_send_email, send_security_notice, send_team_invite_email
from services.notification_service import send_slack_notification

router = APIRouter()

INVITE_TTL_HOURS = 72  # invites expire after 72 hours


# ── Schemas ───────────────────────────────────────────────
class UpdateOrgRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)

class SlackWebhookRequest(BaseModel):
    webhook_url: Optional[str] = Field(default=None, max_length=500)

class SwitchRequest(BaseModel):
    enabled: bool

class InviteRequest(BaseModel):
    email: EmailStr
    role: str = "read_only"   # read_only | auditor | admin

class ChangeRoleRequest(BaseModel):
    role: str


def normalize_role(role: str) -> str:
    return _normalize_role(role)


# ── GET /orgs/me ──────────────────────────────────────────
@router.get("/me")
def get_my_org(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return org details, members, invite links, and device/plan info."""
    org = db.query(Organization).filter(Organization.id == current_user.org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    rows = (
        db.query(OrgMember, User)
        .join(User, User.id == OrgMember.user_id)
        .filter(OrgMember.org_id == org.id)
        .order_by(OrgMember.created_at)
        .all()
    )
    members = [
        {
            "user_id":    m.user_id,
            "email":      user.email,
            "full_name":  user.full_name,
            "role":       normalize_role(m.role),
            "joined_at":  m.created_at.isoformat(),
            "is_current": m.user_id == current_user.id,
            # Who lacks two-factor is worth knowing for managers, and for attackers.
            **({"two_factor": user.two_factor_enabled} if current_user.role in ("owner", "admin") else {}),
        }
        for m, user in rows
    ]

    # An invite link lets its holder join, so only the people who can send invites see it.
    can_manage = current_user.role in ("owner", "admin")
    pending_invites = []
    now = datetime.utcnow()
    for inv in org.invites if can_manage else []:
        if not inv.accepted and inv.expires_at > now:
            pending_invites.append({
                "id":         inv.id,
                "email":      inv.email,
                "role":       inv.role,
                "expires_at": inv.expires_at.isoformat(),
                "invite_url": f"{FRONTEND_URL}/invite/{inv.token}",
            })

    device_count = db.query(Device).filter(
        Device.org_id == org.id, Device.is_active == True
    ).count()

    return {
        "id":           org.id,
        "name":         org.name,
        "slug":         org.slug,
        "plan":         org.plan,
        "plan_label":   org.get_plan_label(),
        "device_limit": org.device_limit,
        "device_count": device_count,
        "created_at":   org.created_at.isoformat(),
        "members":      members,
        "pending_invites": pending_invites,
        "slack_connected": bool((org.settings or {}).get("slack_webhook")),
        "email_alerts": bool((org.settings or {}).get("email_alerts", True)),
        "require_two_factor": requires_two_factor(org),
        "can_send_email": can_send_email(),
    }


# ── PUT /orgs/me ──────────────────────────────────────────
@router.put("/me")
def update_org(
    body: UpdateOrgRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update org name. Only owners/admins can do this."""
    if current_user.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only owners and admins can update org settings")

    org = db.query(Organization).filter(Organization.id == current_user.org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Organization name cannot be empty")
    _audit(db, action="org.renamed", resource_type="org", org_id=org.id, user_id=current_user.id, request=request, details={"name": name})
    org.name = name
    db.commit()
    db.refresh(org)
    return {"message": "Organization updated", "name": org.name}


def _change_setting(db: Session, user: User, key: str, value) -> None:
    """Change one setting of the user's organization. None removes it. Two changes at once both count."""
    org = db.query(Organization).filter(Organization.id == user.org_id).populate_existing().with_for_update().first()
    settings = {**(org.settings or {}), key: value}  # a new dict, because in-place changes to a JSON column are not saved
    org.settings = {name: setting for name, setting in settings.items() if setting is not None}


# ── PUT /orgs/me/two-factor ───────────────────────────────
@router.put("/me/two-factor")
def set_two_factor_requirement(
    body: SwitchRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Members without two-factor can then do nothing but set it up."""
    if current_user.role != "owner":
        raise HTTPException(status_code=403, detail="Only the owner can change this")
    if body.enabled and not current_user.two_factor_enabled:
        raise HTTPException(status_code=400, detail="Turn on two-factor sign-in for your own account first")
    _change_setting(db, current_user, "require_two_factor", body.enabled)
    _audit(db, action="org.two_factor_required" if body.enabled else "org.two_factor_optional", resource_type="org", org_id=current_user.org_id, user_id=current_user.id, request=request)
    db.commit()
    return {"require_two_factor": body.enabled}


# ── PUT /orgs/me/alerts ───────────────────────────────────
@router.put("/me/alerts")
def set_email_alerts(
    body: SwitchRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only owners and admins can change notifications")
    _change_setting(db, current_user, "email_alerts", body.enabled)
    _audit(db, action="org.alerts_on" if body.enabled else "org.alerts_off", resource_type="org", org_id=current_user.org_id, user_id=current_user.id, request=request)
    db.commit()
    return {"email_alerts": body.enabled}


# ── GET /orgs/activity ────────────────────────────────────
ACTIVITY_KINDS = {"sign-in": ("auth.",), "organization": ("org.", "billing."), "scans": ("scan.", "device.", "report.")}


@router.get("/activity")
def list_activity(
    kind: Optional[str] = Query(None, pattern="^(sign-in|organization|scans)$"),
    before: Optional[uuid.UUID] = Query(None, description="ID of the last entry on the previous page"),
    limit: int = Query(50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Who did what in this organization, newest first."""
    if current_user.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only owners and admins can see the activity log")

    # Older versions logged every token refresh, which says nothing about what anyone did.
    query = db.query(AuditLog).filter(AuditLog.org_id == current_user.org_id, AuditLog.action != "auth.refresh")
    if kind:
        query = query.filter(or_(*(AuditLog.action.startswith(prefix) for prefix in ACTIVITY_KINDS[kind])))
    if before:
        last = query.filter(AuditLog.id == str(before)).first()
        if not last:
            raise HTTPException(status_code=404, detail="Entry not found")
        query = query.filter(or_(
            AuditLog.created_at < last.created_at,
            and_(AuditLog.created_at == last.created_at, AuditLog.id < last.id),
        ))
    entries = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit + 1).all()

    people = {entry.user_id for entry in entries} | {entry.resource_id for entry in entries if entry.resource_type == "user"}
    names = {
        user_id: full_name or email
        for user_id, full_name, email in db.query(User.id, User.full_name, User.email).filter(User.id.in_(people - {None}))
    }

    def target(entry):
        if entry.new_values and entry.new_values.get("name"):
            return entry.new_values["name"]
        return names.get(entry.resource_id) if entry.resource_id != entry.user_id else None

    return {
        "entries": [
            {
                "id": entry.id,
                "action": entry.action,
                "actor": names.get(entry.user_id),
                "target": target(entry),
                "role": (entry.new_values or {}).get("role"),
                "failed": entry.status == "failure",
                "reason": entry.error_message,
                "scan_id": entry.resource_id if entry.resource_type == "scan" else None,
                "ip_address": entry.ip_address,
                "created_at": entry.created_at.isoformat(),
            }
            for entry in entries[:limit]
        ],
        "has_more": len(entries) > limit,
    }


# ── PUT /orgs/me/slack ────────────────────────────────────
@router.put("/me/slack")
def update_slack_webhook(
    body: SlackWebhookRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Connect or disconnect scan alerts in Slack."""
    if current_user.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only owners and admins can change notifications")
    enforce_rate_limit(request, "slack-webhook", limit=10, subject=str(current_user.org_id))

    url = (body.webhook_url or "").strip()
    if url:
        # The server calls this URL, so accept nothing but Slack's own webhook host.
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.netloc != "hooks.slack.com" or not parsed.path.startswith("/services/"):
            raise HTTPException(status_code=400, detail="Enter a Slack webhook URL that starts with https://hooks.slack.com/services/")
        if not send_slack_notification(url, "CIS Audit is connected. Scan results will appear in this channel."):
            raise HTTPException(status_code=400, detail="Slack did not accept a test message. Check that the webhook is still active.")

    _change_setting(db, current_user, "slack_webhook", url or None)
    _audit(db, action="org.slack_connected" if url else "org.slack_disconnected", resource_type="org", org_id=current_user.org_id, user_id=current_user.id, request=request)
    db.commit()
    return {"message": "Slack connected" if url else "Slack disconnected", "slack_connected": bool(url)}


# ── POST /orgs/invite ─────────────────────────────────────
@router.post("/invite")
def invite_member(
    body: InviteRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Send an invite to a new team member.
    Creates a secure invite token, stores it, and sends email via background task.
    On free plan, no invites allowed (only 1 user).
    """
    if current_user.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only owners and admins can invite members")

    org = db.query(Organization).filter(Organization.id == current_user.org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Free plan: no team members
    if org.plan == "free":
        raise HTTPException(
            status_code=402,
            detail="Upgrade to a paid plan to invite team members"
        )

    # Validate role
    role = normalize_role(body.role)
    if role not in ("admin", "auditor", "read_only"):
        raise HTTPException(status_code=400, detail="Role must be 'admin', 'auditor', or 'read_only'")

    # Check if user already a member
    email = body.email.lower()
    existing_user = AuthService.find_user_by_email(db, email)
    if existing_user:
        existing_member = db.query(OrgMember).filter(
            OrgMember.org_id == org.id,
            OrgMember.user_id == existing_user.id
        ).first()
        if existing_member:
            raise HTTPException(status_code=400, detail="User is already a member of this organization")

    # Check for existing pending invite
    existing_invite = db.query(OrgInvite).filter(
        OrgInvite.org_id == org.id,
        OrgInvite.email == email,
        OrgInvite.accepted == False,
        OrgInvite.expires_at > datetime.utcnow()
    ).first()
    if existing_invite:
        raise HTTPException(status_code=400, detail="Invite already pending for this email")

    # Create invite
    token = secrets.token_urlsafe(32)
    invite = OrgInvite(
        org_id     = org.id,
        email      = email,
        role       = role,
        token      = token,
        invited_by = current_user.id,
        expires_at = datetime.utcnow() + timedelta(hours=INVITE_TTL_HOURS),
    )
    db.add(invite)
    _audit(db, action="org.member_invited", resource_type="invite", org_id=org.id, user_id=current_user.id, request=request, details={"name": email, "role": role})
    db.commit()

    invite_url = f"{FRONTEND_URL}/invite/{token}"

    background_tasks.add_task(
        send_team_invite_email,
        email=email, token=token, org_name=org.name, invited_by=current_user.email, role=role,
    )

    return {
        "message":    f"Invite sent to {email}",
        "invite_url": invite_url,
        "expires_at": invite.expires_at.isoformat(),
    }


# ── GET /orgs/invite/:token (public) ─────────────────────
@router.get("/invite/{token}")
def get_invite_info(token: str, db: Session = Depends(get_db)):
    """Get invite details from token. Public endpoint — no auth required."""
    invite = db.query(OrgInvite).filter(OrgInvite.token == token).first()

    if not invite:
        raise HTTPException(status_code=404, detail="Invite not found or expired")

    if invite.accepted:
        raise HTTPException(status_code=400, detail="This invite has already been used")

    if invite.expires_at < datetime.utcnow():
        raise HTTPException(status_code=410, detail="Invite has expired")

    org = db.query(Organization).filter(Organization.id == invite.org_id).first()

    return {
        "org_name":  org.name if org else "Unknown",
        "email":     invite.email,
        "role":      invite.role,
        "expires_at": invite.expires_at.isoformat(),
        "token":     token,
        # The page asks for an existing password or a new one depending on this.
        "has_account": AuthService.find_user_by_email(db, invite.email) is not None,
    }


# ── POST /orgs/invite/:token/accept ──────────────────────
class AcceptInviteRequest(BaseModel):
    full_name: str = Field(default="", max_length=120)
    password: str = Field(max_length=200)
    code: str = Field(default="", max_length=40)  # for existing accounts with two-factor


@router.post("/invite/{token}/accept")
def accept_invite(
    token: str,
    body: AcceptInviteRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Accept an invite and join the org.
    Someone who already has an account must prove it with their password: whoever sent the
    invite can also see its link, so the link alone must not open an existing account.
    With two-factor the answer is {"two_factor_required": true} until a code is sent as well.
    Otherwise a new user is created with the provided password.
    """
    enforce_rate_limit(request, "invite-accept", limit=10, subject=token)

    invite = db.query(OrgInvite).filter(OrgInvite.token == token).first()

    if not invite:
        raise HTTPException(status_code=404, detail="Invite not found")
    if invite.accepted:
        raise HTTPException(status_code=400, detail="Invite already used")
    if invite.expires_at < datetime.utcnow():
        raise HTTPException(status_code=410, detail="Invite expired")

    org = db.query(Organization).filter(Organization.id == invite.org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Get or create user
    role = normalize_role(invite.role)
    user = AuthService.find_user_by_email(db, invite.email)
    if not user:
        is_valid, message = AuthService.validate_password_strength(body.password)
        if not is_valid:
            raise HTTPException(status_code=400, detail=message)
        if not body.full_name.strip():
            raise HTTPException(status_code=400, detail="Enter your name")
        user = User(
            email           = invite.email,
            hashed_password = get_password_hash(body.password),
            full_name       = body.full_name.strip(),
            org_id          = org.id,
            role            = role,
            password_changed_at = datetime.utcnow(),
        )
        db.add(user)
        db.flush()
    else:
        user = AuthService.lock_user(db, user.id)
        check_password(db, user, body.password, request, error="Incorrect password for your existing account")
        if not user.is_active:
            raise HTTPException(status_code=403, detail="Account is disabled")
        if user.two_factor_enabled:
            if not body.code:
                db.commit()
                return {"two_factor_required": True}
            check_two_factor(db, user, body.code, request, background_tasks)
        user.failed_login_attempts = 0
        # Sessions opened in the previous organization must not carry over.
        AuthService.revoke_user_sessions(db, user.id, "organization_changed")
        user.org_id = org.id
        user.role   = role

    member = db.query(OrgMember).filter(OrgMember.org_id == org.id, OrgMember.user_id == user.id).first()
    if member:
        member.role = role
    else:
        db.add(OrgMember(org_id=org.id, user_id=user.id, role=role, invited_by=invite.invited_by))

    # Mark invite as accepted
    invite.accepted = True

    session, access_token, refresh_token, csrf_token = _issue_session_tokens(db, user, False, request)
    _audit(db, action="org.invite_accepted", resource_type="user", org_id=org.id, user_id=user.id, resource_id=user.id, request=request)
    db.commit()
    _set_auth_cookies(response, refresh_token, csrf_token)

    return {
        "access_token": access_token,
        "refresh_token": _refresh_token_for_body(request, refresh_token),
        "token_type":   "bearer",
        "org_name":     org.name,
        "role":         normalize_role(user.role),
        "session_id":    session.session_id,
        "csrf_token":    csrf_token,
    }


# ── DELETE /orgs/members/:user_id ────────────────────────
@router.delete("/members/{user_id}")
def remove_member(
    user_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove a member from the org. Owners cannot be removed."""
    if current_user.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only owners and admins can remove members")

    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot remove yourself")

    member = db.query(OrgMember).filter(
        OrgMember.org_id  == current_user.org_id,
        OrgMember.user_id == user_id,
    ).first()

    if not member:
        raise HTTPException(status_code=404, detail="Member not found")

    if member.role == "owner":
        raise HTTPException(status_code=403, detail="Cannot remove the org owner")

    db.delete(member)

    # Clear org_id from user
    user = db.query(User).filter(User.id == user_id).first()
    if user and user.org_id == current_user.org_id:
        user.org_id = None
        user.role   = None
        AuthService.revoke_user_sessions(db, user.id, "removed_from_organization")

    _audit(db, action="org.member_removed", resource_type="user", org_id=current_user.org_id, user_id=current_user.id, resource_id=user_id, request=request)
    db.commit()
    return {"message": "Member removed"}


# ── PUT /orgs/members/:user_id/role ──────────────────────
@router.put("/members/{user_id}/role")
def change_member_role(
    user_id: str,
    body: ChangeRoleRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Change a member's role. Only owners can make admins."""
    if current_user.role != "owner":
        raise HTTPException(status_code=403, detail="Only owners can change member roles")

    role = normalize_role(body.role)
    if role not in ("admin", "auditor", "read_only"):
        raise HTTPException(status_code=400, detail="Role must be 'admin', 'auditor', or 'read_only'")

    member = db.query(OrgMember).filter(
        OrgMember.org_id  == current_user.org_id,
        OrgMember.user_id == user_id,
    ).first()

    if not member:
        raise HTTPException(status_code=404, detail="Member not found")

    if member.role == "owner":
        raise HTTPException(status_code=403, detail="Cannot change the owner's role")

    member.role = role

    # Sync role to user record
    user = db.query(User).filter(User.id == user_id).first()
    if user and user.org_id == current_user.org_id:
        user.role = role

    _audit(db, action="org.role_changed", resource_type="user", org_id=current_user.org_id, user_id=current_user.id, resource_id=user_id, request=request, details={"role": role})
    db.commit()
    return {"message": f"Role updated to {role}"}


# ── DELETE /orgs/members/:user_id/two-factor ─────────────
@router.delete("/members/{user_id}/two-factor")
def reset_member_two_factor(
    user_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Help a member who lost both their phone and their recovery codes."""
    if current_user.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only owners and admins can reset two-factor sign-in")
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Turn off your own two-factor sign-in under Your account")

    user = AuthService.lock_user(db, user_id)
    if not user or user.org_id != current_user.org_id:
        raise HTTPException(status_code=404, detail="Member not found")
    if user.role in ("owner", "admin") and current_user.role != "owner":
        raise HTTPException(status_code=403, detail="Only the owner can reset two-factor sign-in of an admin or owner")
    if not user.two_factor_enabled:
        raise HTTPException(status_code=400, detail="This member does not use two-factor sign-in")

    two_factor_service.disable(db, user)
    AuthService.revoke_user_sessions(db, user.id, "two_factor_reset")
    _audit(db, action="auth.two_factor_reset", resource_type="user", org_id=current_user.org_id, user_id=current_user.id, resource_id=user.id, request=request)
    db.commit()
    background_tasks.add_task(send_security_notice, user.email, "Two-factor sign-in was reset", f"{current_user.email} reset it. Sign in with your password, then set it up again in Settings.")
    return {"message": "Two-factor sign-in was reset"}


# ── DELETE /orgs/invite/:invite_id ───────────────────────
@router.delete("/invite/{invite_id}")
def revoke_invite(
    invite_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Revoke a pending invite."""
    if current_user.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only owners and admins can revoke invites")

    invite = db.query(OrgInvite).filter(
        OrgInvite.id     == invite_id,
        OrgInvite.org_id == current_user.org_id,
    ).first()

    if not invite:
        raise HTTPException(status_code=404, detail="Invite not found")

    _audit(db, action="org.invite_revoked", resource_type="invite", org_id=current_user.org_id, user_id=current_user.id, request=request, details={"name": invite.email})
    db.delete(invite)
    db.commit()
    return {"message": "Invite revoked"}
