import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .detector import DAMAGE_TYPES

Angle = Literal["front", "back", "left", "right"]
Verdict = Literal["existing", "possibly_new", "uncertain"]
DamageType = Literal[DAMAGE_TYPES]
Fraction = Annotated[float, Field(ge=0, le=1)]
Polygon = Annotated[list[tuple[Fraction, Fraction]], Field(min_length=3, max_length=200)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True, protected_namespaces=())


class Login(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class UserOut(Out):
    id: uuid.UUID
    email: str


class VehicleIn(BaseModel):
    plate: Text
    make: Text
    model: Text
    year: int | None = Field(None, ge=1900, le=2100)


class VehicleOut(Out):
    id: uuid.UUID
    plate: str
    make: str
    model: str
    year: int | None
    photo_id: uuid.UUID | None = None  # latest front photo, for lists


class InspectionIn(BaseModel):
    vehicle_id: uuid.UUID
    kind: Literal["pickup", "return"]
    pickup_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def pickup_matches_kind(self):
        if (self.kind == "return") != (self.pickup_id is not None):
            raise ValueError("A return needs a pickup_id; a pickup must not have one.")
        return self


class InspectionSummary(Out):
    id: uuid.UUID
    vehicle_id: uuid.UUID
    kind: str
    pickup_id: uuid.UUID | None
    status: str
    created_at: datetime
    completed_at: datetime | None


class VehicleDetail(VehicleOut):
    inspections: list[InspectionSummary]


class FindingOut(Out):
    id: uuid.UUID
    damage_type: str
    polygon: list
    confidence: float | None
    source: str
    review_status: str
    model_version: str


class Redaction(BaseModel):
    kind: Literal["face", "plate"]
    box: tuple[Fraction, Fraction, Fraction, Fraction]  # x, y, width, height


class PhotoOut(Out):
    id: uuid.UUID
    angle: str
    width: int
    height: int
    captured_at: datetime
    quality_overridden: bool
    redactions: list
    redaction_confirmed_at: datetime | None
    detection_status: str = "queued"
    detection_error: str | None = None
    model_version: str = ""
    mock: bool = False
    by_hand: bool = False  # no model looked at this photo
    findings: list[FindingOut] = []


class InspectionOut(InspectionSummary):
    photos: list[PhotoOut]
    comparison_id: uuid.UUID | None = None


class FindingIn(BaseModel):
    damage_type: DamageType
    polygon: Polygon


class FindingPatch(BaseModel):
    damage_type: DamageType | None = None
    polygon: Polygon | None = None


class RedactionsIn(BaseModel):
    redactions: list[Redaction] = Field(max_length=50)


class ItemOut(Out):
    id: uuid.UUID
    angle: str
    pickup_finding_id: uuid.UUID | None
    return_finding_id: uuid.UUID | None
    verdict: str
    reason: str
    overlap: float | None
    decided_by: uuid.UUID | None


class ItemPatch(BaseModel):
    verdict: Verdict


class ComparisonOut(Out):
    id: uuid.UUID
    pickup_id: uuid.UUID
    return_id: uuid.UUID
    items: list[ItemOut]


class ReportOut(Out):
    id: uuid.UUID
    created_at: datetime


Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=200,
                                         pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
Password = Annotated[str, StringConstraints(min_length=10, max_length=200)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Role = Literal["owner", "manager", "inspector"]
Plan = Literal["free", "pro", "business"]


class Me(UserOut):
    role: str
    organisation: str
    plan: str


class Signup(BaseModel):
    organisation: Text
    email: Email
    password: Password


class PasswordChange(BaseModel):
    current: str = Field(max_length=200)
    new: Password


class MemberOut(Out):
    id: uuid.UUID
    email: str
    role: str
    created_at: datetime


class MemberIn(BaseModel):
    email: Email
    role: Role


class MemberPatch(BaseModel):
    role: Role | None = None
    reset_password: bool = False


class NewPassword(MemberOut):
    password: str | None = None  # shown once


class DisputeIn(BaseModel):
    reason: LongText
    finding_id: uuid.UUID | None = None


class Resolution(BaseModel):
    resolution: LongText


class DisputeOut(Out):
    id: uuid.UUID
    inspection_id: uuid.UUID
    finding_id: uuid.UUID | None
    reason: str
    status: str
    resolution: str | None
    created_at: datetime
    resolved_at: datetime | None


class InspectionRow(InspectionSummary):
    plate: str
    make: str
    model: str
    photo_id: uuid.UUID | None = None


class Dashboard(BaseModel):
    vehicles: int
    drafts: int
    completed: int
    open_disputes: int
    usage: dict[str, int]
    limits: dict | None  # None when billing is off
    recent: list[InspectionRow]


class AuditOut(Out):
    id: uuid.UUID
    created_at: datetime
    email: str | None = None
    action: str
    target_id: str | None
    detail: dict


class BillingOut(BaseModel):
    mode: str
    plan: str
    plans: dict[str, dict[str, int]]
    usage: dict[str, int]
    has_subscription: bool


class PlanChoice(BaseModel):
    plan: Plan


class Redirect(BaseModel):
    url: str | None


class DeleteOrganisation(BaseModel):
    password: str = Field(max_length=200)
    organisation: str = Field(max_length=80)
