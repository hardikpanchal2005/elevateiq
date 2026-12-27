import uuid
from decimal import Decimal

from sqlalchemy import ForeignKey, Integer, Numeric, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base


class AssignmentEstimateSetting(Base):
    __tablename__ = "assignment_estimate_settings"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    assignment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("design_assignments.id", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    coverage: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 4), nullable=True
    )
    material_rate: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 4), nullable=True
    )
    labour_rate: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 4), nullable=True
    )
    wastage_percentage: Mapped[Decimal | None] = mapped_column(
        Numeric(7, 3), nullable=True
    )
    coats: Mapped[int | None] = mapped_column(Integer, nullable=True)
