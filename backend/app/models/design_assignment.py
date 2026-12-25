import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.models.base import Base


class DesignAssignment(Base):
    __tablename__ = "design_assignments"
    __table_args__ = (
        UniqueConstraint(
            "design_version_id",
            "region_id",
            name="uq_design_assignment_version_region",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    design_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("design_versions.id", ondelete="CASCADE"),
        index=True,
    )
    region_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("regions.id", ondelete="CASCADE"),
        index=True,
    )
    material_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("materials.id")
    )
    material_name: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(30))
    unit: Mapped[str] = mapped_column(String(30))
    coverage: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    material_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    labour_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    wastage_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    colour: Mapped[str | None] = mapped_column(String(50), nullable=True)
    description: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    design_version: Mapped["DesignVersion"] = relationship(
        back_populates="assignments"
    )
