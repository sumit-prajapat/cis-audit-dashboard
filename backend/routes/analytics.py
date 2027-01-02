"""Fleet-wide posture, computed from stored scan results."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from database import get_db
from models import User
from routes.auth import get_current_user
from services.posture_service import build_overview

router = APIRouter()


@router.get("/analytics/overview")
def get_overview(
    days: int = Query(30, ge=7, le=180),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Score, trend, open findings and per-device risk for the caller's organization."""
    return build_overview(db, current_user.org_id, days)
