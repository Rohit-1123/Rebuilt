import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, ForeignKeyConstraint, MetaData, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "pk": "pk_%(table_name)s",
        "ix": "ix_%(table_name)s_%(column_0_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "fk": "fk_%(table_name)s_%(column_0_N_name)s",
    })
    type_annotation_map = {datetime: DateTime(timezone=True), list: JSON, dict: JSON}


class Organisation(Base):
    __tablename__ = "organisations"
    # An organisation's org_id is its own id.
    org_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    name: Mapped[str]
    plan: Mapped[str] = mapped_column(default="free", server_default="free")
    currency: Mapped[str | None]  # shown next to repair costs, for example INR
    stripe_customer_id: Mapped[str | None]
    stripe_subscription_id: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(default=now)

    @property
    def id(self) -> uuid.UUID:
        return self.org_id


class Scoped:
    """Every other record carries an id and its organisation."""

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisations.org_id"), index=True)
    created_at: Mapped[datetime] = mapped_column(default=now)


def args(*refs: tuple[str, str], extra: tuple = ()):
    """unique(org_id, id) plus (org_id, x_id) foreign keys, so rows cannot link across organisations."""
    fks = [
        ForeignKeyConstraint(["org_id", col], [f"{table}.org_id", f"{table}.id"], ondelete="CASCADE")
        for col, table in refs
    ]
    return (UniqueConstraint("org_id", "id"), *fks, *extra)


class User(Scoped, Base):
    __tablename__ = "users"
    __table_args__ = args()
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    role: Mapped[str] = mapped_column(default="inspector", server_default="owner")
    active: Mapped[bool] = mapped_column(default=True, server_default="true")
    recovery_hash: Mapped[str | None]  # one-use code for a forgotten password


class LoginSession(Scoped, Base):
    __tablename__ = "sessions"
    __table_args__ = args(("user_id", "users"))
    user_id: Mapped[uuid.UUID]
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime]


class Vehicle(Scoped, Base):
    __tablename__ = "vehicles"
    __table_args__ = args(extra=(UniqueConstraint("org_id", "plate"),))
    plate: Mapped[str]
    make: Mapped[str]
    model: Mapped[str]
    year: Mapped[int | None]


class Inspection(Scoped, Base):
    __tablename__ = "inspections"
    __table_args__ = args(("vehicle_id", "vehicles"), ("pickup_id", "inspections"), ("created_by", "users"))
    vehicle_id: Mapped[uuid.UUID]
    kind: Mapped[str]  # pickup | return
    pickup_id: Mapped[uuid.UUID | None]
    status: Mapped[str] = mapped_column(default="draft")  # draft | completed
    created_by: Mapped[uuid.UUID]
    completed_at: Mapped[datetime | None]
    customer_name: Mapped[str | None]
    booking_ref: Mapped[str | None]
    odometer: Mapped[int | None]
    fuel: Mapped[int | None]  # eighths of a tank
    notes: Mapped[str | None]
    signature: Mapped[list | None]  # pen strokes: [[[x, y], ...], ...] as fractions of the box
    signed_name: Mapped[str | None]
    signed_at: Mapped[datetime | None]


class Photo(Scoped, Base):
    __tablename__ = "photos"
    __table_args__ = args(("inspection_id", "inspections"), extra=(UniqueConstraint("inspection_id", "angle"),))
    inspection_id: Mapped[uuid.UUID]
    angle: Mapped[str]  # one of schemas.ANGLES
    storage_key: Mapped[str]
    sha256: Mapped[str]
    width: Mapped[int]
    height: Mapped[int]
    captured_at: Mapped[datetime] = mapped_column(default=now)
    blur_score: Mapped[float]
    brightness: Mapped[float]
    quality_overridden: Mapped[bool] = mapped_column(default=False)
    redactions: Mapped[list] = mapped_column(default=list)  # [{kind, box: [x, y, w, h]}], 0-1
    redaction_confirmed_by: Mapped[uuid.UUID | None]
    redaction_confirmed_at: Mapped[datetime | None]


class DetectionRun(Scoped, Base):
    __tablename__ = "detection_runs"
    __table_args__ = args(("photo_id", "photos"))
    photo_id: Mapped[uuid.UUID]
    status: Mapped[str] = mapped_column(default="queued")  # queued | done | failed
    model_name: Mapped[str]
    model_version: Mapped[str]
    error: Mapped[str | None]


class Finding(Scoped, Base):
    __tablename__ = "findings"
    __table_args__ = args(("photo_id", "photos"), ("run_id", "detection_runs"))
    photo_id: Mapped[uuid.UUID]
    run_id: Mapped[uuid.UUID | None]
    damage_type: Mapped[str]
    polygon: Mapped[list]  # [[x, y], ...] as fractions of the image
    confidence: Mapped[float | None]
    source: Mapped[str]  # model | manual
    review_status: Mapped[str] = mapped_column(default="pending")  # pending | accepted | corrected | deleted
    model_version: Mapped[str]  # "manual" for findings a person added
    reviewed_by: Mapped[uuid.UUID | None]
    severity: Mapped[str | None]  # minor | moderate | severe
    repair_cost: Mapped[int | None]  # hundredths of the currency


class FindingEvent(Scoped, Base):
    __tablename__ = "finding_events"
    __table_args__ = args(("finding_id", "findings"), ("user_id", "users"))
    finding_id: Mapped[uuid.UUID]
    user_id: Mapped[uuid.UUID]
    action: Mapped[str]  # added | accepted | corrected | assessed | deleted
    before: Mapped[dict | None]
    after: Mapped[dict | None]


class Comparison(Scoped, Base):
    __tablename__ = "comparisons"
    __table_args__ = args(("pickup_id", "inspections"), ("return_id", "inspections"),
                          extra=(UniqueConstraint("return_id"),))
    pickup_id: Mapped[uuid.UUID]
    return_id: Mapped[uuid.UUID]


class ComparisonItem(Scoped, Base):
    __tablename__ = "comparison_items"
    __table_args__ = args(("comparison_id", "comparisons"), ("pickup_finding_id", "findings"),
                          ("return_finding_id", "findings"))
    comparison_id: Mapped[uuid.UUID]
    angle: Mapped[str]
    pickup_finding_id: Mapped[uuid.UUID | None]
    return_finding_id: Mapped[uuid.UUID | None]
    verdict: Mapped[str]  # existing | possibly_new | uncertain
    reason: Mapped[str]
    overlap: Mapped[float | None]
    decided_by: Mapped[uuid.UUID | None]  # set when a person overrides the verdict


class Report(Scoped, Base):
    __tablename__ = "reports"
    __table_args__ = args(("inspection_id", "inspections"))
    inspection_id: Mapped[uuid.UUID]
    storage_key: Mapped[str]


class Dispute(Scoped, Base):
    __tablename__ = "disputes"
    __table_args__ = args(("inspection_id", "inspections"), ("finding_id", "findings"),
                          ("created_by", "users"))
    inspection_id: Mapped[uuid.UUID]
    finding_id: Mapped[uuid.UUID | None]
    reason: Mapped[str]
    status: Mapped[str] = mapped_column(default="open")  # open | resolved
    resolution: Mapped[str | None]
    created_by: Mapped[uuid.UUID]
    resolved_by: Mapped[uuid.UUID | None]
    resolved_at: Mapped[datetime | None]


class AuditEntry(Scoped, Base):
    """Append-only for the application role. user_id has no foreign key so entries outlive accounts."""

    __tablename__ = "audit_log"
    __table_args__ = args()
    user_id: Mapped[uuid.UUID]
    action: Mapped[str] = mapped_column(index=True)
    target_id: Mapped[str | None]
    detail: Mapped[dict] = mapped_column(default=dict)
