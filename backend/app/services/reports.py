from datetime import datetime, timezone
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape as escape_xml

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image as PdfImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.design_version import DesignVersion
from backend.app.models.project import Project
from backend.app.models.region import Region
from backend.app.models.region_measurement import RegionMeasurement
from backend.app.schemas.estimation import EstimateRequest
from backend.app.services import estimation as estimation_service
from backend.app.services import images, previews


class MissingReportPreviewError(FileNotFoundError):
    pass


class MissingReportImageError(FileNotFoundError):
    pass


class MissingReportMeasurementsError(ValueError):
    pass


_METHOD_LABELS = {
    "user_measured": "User measured",
    "reference_based": "Reference based",
    "assumption_based": "Assumption based",
    "manual_correction": "Manual correction",
}


def _pdf_text(value: object) -> str:
    text = str(value).replace("₹", "Rs.")
    return text.encode("cp1252", errors="replace").decode("cp1252")


def _paragraph(value: object, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape_xml(_pdf_text(value)), style)


def _money(value: Decimal) -> str:
    return f"Rs. {value:,.2f}"


def _number(value: Decimal | None) -> str:
    if value is None:
        return "Not recorded"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def _image(path: Path, max_width: float, max_height: float) -> PdfImage:
    image = PdfImage(str(path))
    scale = min(max_width / image.imageWidth, max_height / image.imageHeight)
    image.drawWidth = image.imageWidth * scale
    image.drawHeight = image.imageHeight * scale
    image.hAlign = "CENTER"
    return image


def generate_design_report(
    db: Session, project: Project, design: DesignVersion
) -> bytes:
    preview_path = previews.get_preview_path(project.id, design.id)
    if (
        preview_path.is_symlink()
        or preview_path.parent.is_symlink()
        or preview_path.parent.parent.is_symlink()
        or not preview_path.is_file()
    ):
        raise MissingReportPreviewError

    original_path = images.get_project_image_path(db, project)
    if original_path is None or original_path.is_symlink():
        raise MissingReportImageError

    regions_and_measurements = db.execute(
        select(Region, RegionMeasurement)
        .outerjoin(
            RegionMeasurement, RegionMeasurement.region_id == Region.id
        )
        .where(Region.project_id == project.id)
        .order_by(Region.region_type, Region.id)
    ).all()
    measurements = {
        measurement.region_id: measurement
        for _, measurement in regions_and_measurements
        if measurement is not None
    }
    missing_measurements = [
        assignment.region_id
        for assignment in design.assignments
        if assignment.region_id not in measurements
    ]
    if missing_measurements:
        raise MissingReportMeasurementsError(
            "Save measurements for every material-assigned region before "
            "downloading the report."
        )

    estimate = estimation_service.estimate_design(
        db, project.id, design, EstimateRequest()
    )
    regions = {region.id: region for region, _ in regions_and_measurements}
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=letter,
        rightMargin=0.55 * inch,
        leftMargin=0.55 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title=(
            f"{_pdf_text(project.name)} - {_pdf_text(design.name)} estimate"
        ),
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        alignment=TA_CENTER,
        textColor=colors.HexColor("#064e3b"),
    )
    small_style = ParagraphStyle(
        "ReportSmall",
        parent=styles["BodyText"],
        fontSize=7,
        leading=9,
    )
    story = [
        _paragraph("ElevateIQ Exterior Design Report", title_style),
        _paragraph(
            f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}",
            styles["Normal"],
        ),
        Spacer(1, 10),
        _paragraph("Project details", styles["Heading2"]),
        _paragraph(f"Project: {project.name}", styles["BodyText"]),
        _paragraph(f"Project ID: {project.id}", styles["BodyText"]),
        _paragraph(f"Project status: {project.status}", styles["BodyText"]),
        _paragraph(f"Design: {design.name}", styles["BodyText"]),
        _paragraph(f"Design ID: {design.id}", styles["BodyText"]),
        Spacer(1, 8),
        _paragraph("Original and redesigned images", styles["Heading2"]),
    ]

    image_width = (document.width - 18) / 2
    image_table = Table(
        [
            [
                _paragraph("Original exterior", styles["Heading3"]),
                _paragraph("Redesigned preview", styles["Heading3"]),
            ],
            [
                _image(original_path, image_width, 2.1 * inch),
                _image(preview_path, image_width, 2.1 * inch),
            ],
        ],
        colWidths=[image_width + 9, image_width + 9],
    )
    image_table.setStyle(
        TableStyle(
            [
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
            ]
        )
    )
    story.extend([image_table, Spacer(1, 10)])

    story.append(_paragraph("Measurements", styles["Heading2"]))
    measurement_rows = [[
        _paragraph("Region", small_style),
        _paragraph("Dimensions (ft)", small_style),
        _paragraph("Area / length", small_style),
        _paragraph("Method", small_style),
        _paragraph("Plane", small_style),
    ]]
    for region, measurement in regions_and_measurements:
        if measurement is None:
            dimensions = "Not recorded"
            area_length = "Not recorded"
            method = "Not recorded"
            plane = "Not recorded"
        else:
            dimensions = (
                f"W {_number(measurement.width_ft)} x "
                f"H {_number(measurement.height_ft)}; "
                f"L {_number(measurement.length_ft)}; "
                f"P {_number(measurement.perimeter_ft)}"
            )
            area_length = (
                f"{_number(measurement.area_sqft)} sq ft; "
                f"{_number(measurement.length_ft)} ft"
            )
            method = _METHOD_LABELS.get(measurement.method, measurement.method)
            plane = measurement.plane or "Not specified"
        measurement_rows.append(
            [
                _paragraph(
                    region.region_type.replace("_", " ").title(), small_style
                ),
                _paragraph(dimensions, small_style),
                _paragraph(area_length, small_style),
                _paragraph(method, small_style),
                _paragraph(plane, small_style),
            ]
        )
    measurement_table = Table(
        measurement_rows,
        colWidths=[
            document.width * 0.16,
            document.width * 0.34,
            document.width * 0.19,
            document.width * 0.17,
            document.width * 0.14,
        ],
        repeatRows=1,
    )
    measurement_table.setStyle(_table_style())
    story.extend([measurement_table, Spacer(1, 10)])

    story.append(_paragraph("Materials and cost breakdown", styles["Heading2"]))
    estimate_rows = [[
        _paragraph("Region / material", small_style),
        _paragraph("Quantity", small_style),
        _paragraph("Material rate", small_style),
        _paragraph("Labour rate", small_style),
        _paragraph("Material cost", small_style),
        _paragraph("Labour cost", small_style),
        _paragraph("Total", small_style),
    ]]
    for line in estimate["lines"]:
        region = regions[line["region_id"]]
        estimate_rows.append(
            [
                _paragraph(
                    f"{region.region_type.replace('_', ' ').title()} / "
                    f"{line['material_name']}",
                    small_style,
                ),
                _paragraph(
                    f"{_number(line['quantity'])} {line['unit']}", small_style
                ),
                _paragraph(
                    f"{_money(line['material_rate'])} / "
                    f"{line['material_rate_unit']}",
                    small_style,
                ),
                _paragraph(
                    f"{_money(line['labour_rate'])} / "
                    f"{'sq ft' if line['category'] in {'paint', 'tile'} else line['unit']}",
                    small_style,
                ),
                _paragraph(_money(line["material_cost"]), small_style),
                _paragraph(_money(line["labour_cost"]), small_style),
                _paragraph(_money(line["total_cost"]), small_style),
            ]
        )
    estimate_table = Table(
        estimate_rows,
        colWidths=[
            document.width * 0.24,
            document.width * 0.12,
            document.width * 0.16,
            document.width * 0.14,
            document.width * 0.12,
            document.width * 0.12,
            document.width * 0.10,
        ],
        repeatRows=1,
    )
    estimate_table.setStyle(_table_style())
    story.extend([estimate_table, Spacer(1, 8)])

    total_rows = [
        [
            _paragraph(f"{category.title()} total", styles["BodyText"]),
            _paragraph(_money(total), styles["BodyText"]),
        ]
        for category, total in estimate["category_totals"].items()
    ]
    total_rows.append(
        [
            _paragraph("Grand total", styles["Heading3"]),
            _paragraph(_money(estimate["grand_total"]), styles["Heading3"]),
        ]
    )
    totals_table = Table(
        total_rows,
        colWidths=[document.width * 0.72, document.width * 0.28],
    )
    totals_table.setStyle(
        TableStyle(
            [
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("LINEABOVE", (0, -1), (-1, -1), 0.75, colors.HexColor("#064e3b")),
                ("TOPPADDING", (0, -1), (-1, -1), 7),
            ]
        )
    )
    story.extend([totals_table, Spacer(1, 10)])

    story.append(_paragraph("Assumptions", styles["Heading2"]))
    assumptions = [
        "Costs and quantities are recalculated from saved measurements and design rates using the same estimator as the app.",
        "Paint quantities include saved coats, coverage, and wastage; tile quantities are rounded up and priced on purchased tile area.",
        "Net wall area subtracts overlapping windows, doors, balconies, pillars, parapets, and gates once.",
        "Assumption-based methods indicate that an assumption was used for that region; reference-based measurements apply to the named plane.",
        "Rates are indicative and may differ from supplier and contractor quotes.",
    ]
    limitations = [
        "The redesign is a conceptual preview, not a construction drawing or promise of final appearance.",
        "Measurements depend on image quality, marked regions, and user-provided dimensions or reference scale.",
        "Site conditions, taxes, delivery, surface preparation, and structural work are not included unless reflected in the entered rates.",
    ]
    for item in assumptions:
        story.append(_paragraph(f"- {item}", styles["BodyText"]))
    story.extend([Spacer(1, 6), _paragraph("Limitations", styles["Heading2"])])
    for item in limitations:
        story.append(_paragraph(f"- {item}", styles["BodyText"]))

    document.build(story)
    return output.getvalue()


def _table_style() -> TableStyle:
    return TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]
    )
