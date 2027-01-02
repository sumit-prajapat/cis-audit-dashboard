from pydantic import BaseModel, BeforeValidator, EmailStr, Field
from typing import Annotated, Optional, List
from datetime import datetime
from enum import Enum


def Clipped(max_length: int):
    """
    Text from the agent, cut to the column size.
    PostgreSQL rejects longer values, and one long finding should not lose the whole scan.
    """
    def clip(value):
        # PostgreSQL text cannot hold NUL bytes, which some Windows tools print.
        return value.replace("\x00", "").strip()[:max_length] if isinstance(value, str) else value
    return Annotated[str, BeforeValidator(clip)]


class SeverityEnum(str, Enum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"
    info = "info"


class StatusEnum(str, Enum):
    pass_ = "PASS"
    fail = "FAIL"
    warn = "WARN"
    skip = "SKIP"


# ── Auth ──────────────────────────────────────────────────────────────
class UserCreate(BaseModel):
    email: EmailStr
    username: str
    password: str


class UserOut(BaseModel):
    id: str
    email: str
    full_name: Optional[str] = None
    org_id: Optional[str] = None
    role: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class Token(BaseModel):
    access_token: str
    token_type: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


# ── Device ────────────────────────────────────────────────────────────
class DeviceCreate(BaseModel):
    hostname: Clipped(255) = Field(min_length=1)
    os_type: Clipped(20) = Field(min_length=1)
    os_version: Optional[Clipped(100)] = None
    ip_address: Optional[Clipped(64)] = None


class DeviceOut(DeviceCreate):
    id: str
    org_id: Optional[str] = None
    user_id: Optional[str] = None
    agent_version: Optional[str] = None
    last_seen: Optional[datetime] = None
    is_active: bool = True
    created_at: datetime

    class Config:
        from_attributes = True


# ── Check Result ──────────────────────────────────────────────────────
class CheckResultIn(BaseModel):
    check_id: Clipped(50) = Field(min_length=1)
    title: Clipped(255) = Field(min_length=1)
    description: Optional[Clipped(4000)] = None
    status: StatusEnum
    severity: SeverityEnum
    actual_value: Optional[Clipped(500)] = None
    expected_value: Optional[Clipped(500)] = None
    remediation: Optional[Clipped(4000)] = None


class CheckResultOut(CheckResultIn):
    id: str
    scan_id: str

    class Config:
        from_attributes = True


# ── Scan ──────────────────────────────────────────────────────────────
class ScanCreate(BaseModel):
    device: DeviceCreate
    results: List[CheckResultIn] = Field(min_length=1, max_length=1000)


class ScanSummary(BaseModel):
    id: str
    device_id: str
    hostname: Optional[str] = None
    os_type: Optional[str] = None
    score: float
    total_checks: int
    passed: int
    failed: int
    warnings: int
    critical_count: Optional[int] = 0
    high_count: Optional[int] = 0
    medium_count: Optional[int] = 0
    low_count: Optional[int] = 0
    status: Optional[str] = None
    scanned_at: datetime

    class Config:
        from_attributes = True


class ScanOut(ScanSummary):
    results: List[CheckResultOut] = []
