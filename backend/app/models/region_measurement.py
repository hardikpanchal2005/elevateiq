import uuid
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base


class RegionMeasurement(Base):
    __tablename__ = "region_measurements"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    region_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("regions.id", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    width_ft: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 4), nullable=True
    )
    height_ft: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 4), nullable=True
    )
    length_ft: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 4), nullable=True
    )
    area_sqft: Mapped[Decimal | None] = mapped_column(
        Numeric(16, 4), nullable=True
    )
    perimeter_ft: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 4), nullable=True
    )
    method: Mapped[str] = mapped_column(String(30))
    plane: Mapped[str | None] = mapped_column(String(100), nullable=True)
