from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.material import Material


def _material(
    name: str,
    category: str,
    unit: str,
    coverage: str,
    material_rate: str,
    labour_rate: str,
    wastage_percentage: str,
    colour: str | None,
    description: str,
) -> dict:
    return {
        "name": name,
        "category": category,
        "unit": unit,
        "coverage": Decimal(coverage),
        "material_rate": Decimal(material_rate),
        "labour_rate": Decimal(labour_rate),
        "wastage_percentage": Decimal(wastage_percentage),
        "colour": colour,
        "description": description,
    }


_MATERIALS = [
    _material(
        f"Exterior Paint - {colour}",
        "paint",
        "litre",
        "100",
        "350",
        "20",
        "10",
        colour,
        "Exterior paint; coverage is 100 sq ft per litre per coat.",
    )
    for colour in ("White", "Ivory", "Sand", "Light Grey", "Charcoal", "Terracotta")
] + [
    _material(
        "Stone Cladding",
        "cladding",
        "sq ft",
        "1",
        "180",
        "50",
        "10",
        None,
        "Natural stone exterior cladding.",
    ),
    _material(
        "Wall Tiles",
        "tile",
        "sq ft",
        "1",
        "120",
        "40",
        "10",
        None,
        "2 x 2 ft tile; material rate is per sq ft.",
    ),
    _material(
        "Texture Finish",
        "texture",
        "sq ft",
        "1",
        "90",
        "30",
        "10",
        None,
        "Decorative exterior texture finish.",
    ),
    _material(
        "Glass Railing",
        "railing",
        "running ft",
        "1",
        "1200",
        "200",
        "0",
        None,
        "Tempered glass railing.",
    ),
    _material(
        "Metal Railing",
        "railing",
        "running ft",
        "1",
        "700",
        "150",
        "0",
        None,
        "Powder-coated metal railing.",
    ),
    _material(
        "Panels",
        "panel",
        "sq ft",
        "1",
        "200",
        "60",
        "10",
        None,
        "Exterior decorative panels.",
    ),
]


def seed_materials(db: Session) -> None:
    existing_names = set(db.scalars(select(Material.name)))
    for material in _MATERIALS:
        if material["name"] not in existing_names:
            db.add(Material(**material))
    db.commit()


def list_materials(db: Session) -> list[Material]:
    return list(
        db.scalars(select(Material).order_by(Material.category, Material.name))
    )
