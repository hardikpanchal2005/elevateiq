import uuid
from decimal import Decimal

from sqlalchemy import Numeric, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base


class Material(Base):
    __tablename__ = "materials"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    category: Mapped[str] = mapped_column(String(30), index=True)
    unit: Mapped[str] = mapped_column(String(30))
    coverage: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    material_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    labour_rate: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    wastage_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    colour: Mapped[str | None] = mapped_column(String(50), nullable=True)
    description: Mapped[str] = mapped_column(String(500))
