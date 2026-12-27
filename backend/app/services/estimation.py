from decimal import Decimal, ROUND_CEILING
from itertools import combinations
from uuid import UUID

import cv2
import numpy as np
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.models.assignment_estimate_setting import (
    AssignmentEstimateSetting,
)
from backend.app.models.design_assignment import DesignAssignment
from backend.app.models.design_version import DesignVersion
from backend.app.models.region import Region
from backend.app.models.region_measurement import RegionMeasurement
from backend.app.schemas.estimation import (
    EstimateRequest,
)
from backend.app.services.measurements import (
    InvalidMeasurementError,
    polygon_area,
    save_measurements,
)


_ZERO = Decimal("0")
_HUNDRED = Decimal("100")
_WALL_DEDUCTIONS = {"window", "door", "balcony", "pillar", "parapet", "gate"}
_LINEAR_UNITS = {"running ft", "linear ft", "ft"}


def _positive(value: Decimal, label: str) -> Decimal:
    if value <= 0:
        raise ValueError(f"{label} must be greater than zero.")
    return value


def _non_negative(value: Decimal, label: str) -> Decimal:
    if value < 0:
        raise ValueError(f"{label} cannot be negative.")
    return value


def calculate_quantity(
    *,
    category: str,
    area_sqft: Decimal,
    length_ft: Decimal,
    coverage: Decimal,
    wastage_percentage: Decimal,
    coats: int,
) -> Decimal:
    coverage = _positive(coverage, "Coverage")
    wastage_percentage = _non_negative(
        wastage_percentage, "Wastage percentage"
    )
    if coats < 1:
        raise ValueError("Coats must be greater than zero.")
    factor = Decimal(1) + wastage_percentage / _HUNDRED

    if category == "paint":
        area_sqft = _positive(area_sqft, "Area")
        return area_sqft * Decimal(coats) / coverage * factor
    if category == "tile":
        area_sqft = _positive(area_sqft, "Area")
        return (area_sqft / coverage * factor).to_integral_value(
            rounding=ROUND_CEILING
        )
    base_quantity = area_sqft if area_sqft > 0 else length_ft
    return _positive(base_quantity, "Area or length") * factor


def calculate_cost(
    *,
    quantity: Decimal,
    category: str,
    coverage: Decimal,
    material_rate: Decimal,
    labour_basis: Decimal,
    labour_rate: Decimal,
) -> Decimal:
    quantity = _positive(quantity, "Quantity")
    material_rate = _non_negative(material_rate, "Material rate")
    labour_rate = _non_negative(labour_rate, "Labour rate")
    material_quantity = quantity * coverage if category == "tile" else quantity
    return material_quantity * material_rate + labour_basis * labour_rate


def _wall_raster(
    wall: dict, blockers: list[dict]
) -> tuple[np.ndarray, list[np.ndarray]]:
    min_x = min(point[0] for point in wall["points"])
    min_y = min(point[1] for point in wall["points"])
    max_x = max(point[0] for point in wall["points"])
    max_y = max(point[1] for point in wall["points"])
    scale = 4
    shape = (max(1, (max_y - min_y + 1) * scale), max(1, (max_x - min_x + 1) * scale))

    def mask(region: dict) -> np.ndarray:
        polygon = np.asarray(
            [
                [
                    (point[0] - min_x) * scale,
                    (point[1] - min_y) * scale,
                ]
                for point in region["points"]
            ],
            dtype=np.int32,
        )
        result = np.zeros(shape, dtype=np.uint8)
        cv2.fillPoly(result, [polygon], 1)
        return result

    return mask(wall), [mask(blocker) for blocker in blockers]


def _as_decimal_polygon(points: list[list[int]]) -> list[tuple[Decimal, Decimal]]:
    return [(Decimal(x), Decimal(y)) for x, y in points]


def _signed_polygon_area(
    polygon: list[tuple[Decimal, Decimal]],
) -> Decimal:
    return sum(
        (
            polygon[index][0] * polygon[(index + 1) % len(polygon)][1]
            - polygon[(index + 1) % len(polygon)][0] * polygon[index][1]
            for index in range(len(polygon))
        ),
        _ZERO,
    ) / Decimal(2)


def _is_convex(polygon: list[tuple[Decimal, Decimal]]) -> bool:
    crosses = []
    for index, point in enumerate(polygon):
        following = polygon[(index + 1) % len(polygon)]
        after_following = polygon[(index + 2) % len(polygon)]
        cross = (
            (following[0] - point[0]) * (after_following[1] - following[1])
            - (following[1] - point[1]) * (after_following[0] - following[0])
        )
        if cross:
            crosses.append(cross > 0)
    return not crosses or all(value == crosses[0] for value in crosses)


def _clip_polygon(
    subject: list[tuple[Decimal, Decimal]],
    clipper: list[tuple[Decimal, Decimal]],
) -> list[tuple[Decimal, Decimal]]:
    orientation = Decimal(1) if _signed_polygon_area(clipper) >= 0 else Decimal(-1)
    output = subject
    for index, edge_start in enumerate(clipper):
        edge_end = clipper[(index + 1) % len(clipper)]
        source = output
        output = []
        if not source:
            break

        def edge_cross(point: tuple[Decimal, Decimal]) -> Decimal:
            return (
                (edge_end[0] - edge_start[0]) * (point[1] - edge_start[1])
                - (edge_end[1] - edge_start[1]) * (point[0] - edge_start[0])
            ) * orientation

        previous = source[-1]
        previous_cross = edge_cross(previous)
        for current in source:
            current_cross = edge_cross(current)
            if (current_cross >= 0) != (previous_cross >= 0):
                segment_x = current[0] - previous[0]
                segment_y = current[1] - previous[1]
                edge_x = edge_end[0] - edge_start[0]
                edge_y = edge_end[1] - edge_start[1]
                denominator = segment_x * edge_y - segment_y * edge_x
                if denominator:
                    distance = (
                        (edge_start[0] - previous[0]) * edge_y
                        - (edge_start[1] - previous[1]) * edge_x
                    ) / denominator
                    output.append(
                        (
                            previous[0] + distance * segment_x,
                            previous[1] + distance * segment_y,
                        )
                    )
            if current_cross >= 0:
                output.append(current)
            previous = current
            previous_cross = current_cross
    return output


def _convex_union_intersection_area(
    wall: dict, blockers: list[dict]
) -> tuple[Decimal, Decimal, list[Decimal]] | None:
    wall_polygon = _as_decimal_polygon(wall["points"])
    blocker_polygons = [
        _as_decimal_polygon(blocker["points"]) for blocker in blockers
    ]
    if not _is_convex(wall_polygon) or any(
        not _is_convex(polygon) for polygon in blocker_polygons
    ):
        return None

    wall_polygon_area = abs(_signed_polygon_area(wall_polygon))
    clipped_areas = [
        abs(_signed_polygon_area(_clip_polygon(wall_polygon, polygon)))
        for polygon in blocker_polygons
    ]
    union_area = _ZERO
    for size in range(1, len(blockers) + 1):
        sign = Decimal(1) if size % 2 else Decimal(-1)
        for selected in combinations(blocker_polygons, size):
            intersection = wall_polygon
            for polygon in selected:
                intersection = _clip_polygon(intersection, polygon)
                if not intersection:
                    break
            if intersection:
                union_area += sign * abs(_signed_polygon_area(intersection))
    return wall_polygon_area, union_area, clipped_areas


def calculate_wall_net_area(wall: dict, blockers: list[dict]) -> Decimal:
    wall_area = _positive(Decimal(wall["area_sqft"]), "Wall area")
    if not blockers:
        return wall_area
    if len(blockers) <= 8:
        clipped = _convex_union_intersection_area(wall, blockers)
        if clipped is not None:
            wall_polygon_area, union_area, clipped_areas = clipped
            individual_deduction = sum(
                (
                    Decimal(blocker["area_sqft"])
                    * clipped_area
                    / abs(
                        _signed_polygon_area(
                            _as_decimal_polygon(blocker["points"])
                        )
                    )
                    for blocker, clipped_area in zip(blockers, clipped_areas)
                    if clipped_area > 0
                    and abs(
                        _signed_polygon_area(
                            _as_decimal_polygon(blocker["points"])
                        )
                    )
                    > 0
                ),
                _ZERO,
            )
            if union_area == sum(clipped_areas, _ZERO):
                deduction = individual_deduction
            else:
                deduction = (
                    wall_area * union_area / wall_polygon_area
                    if wall_polygon_area > 0
                    else _ZERO
                )
            return max(_ZERO, wall_area - deduction)
    wall_mask, blocker_masks = _wall_raster(wall, blockers)
    wall_pixels = int(np.count_nonzero(wall_mask))
    if wall_pixels == 0:
        raise ValueError("Wall polygon must enclose a non-zero area.")
    clipped_masks = [mask & wall_mask for mask in blocker_masks]
    total_pixels = sum(int(np.count_nonzero(mask)) for mask in clipped_masks)
    union = np.zeros_like(wall_mask)
    for mask in clipped_masks:
        union |= mask
    union_pixels = int(np.count_nonzero(union))
    if union_pixels == total_pixels:
        deduction = sum(
            (
                Decimal(blocker["area_sqft"])
                * Decimal(int(np.count_nonzero(clipped)))
                / Decimal(max(1, int(np.count_nonzero(raw))))
                for blocker, raw, clipped in zip(
                    blockers, blocker_masks, clipped_masks
                )
            ),
            _ZERO,
        )
    else:
        deduction = wall_area * Decimal(union_pixels) / Decimal(wall_pixels)
    return max(_ZERO, wall_area - deduction)


def _setting_values(
    assignment: DesignAssignment, setting: AssignmentEstimateSetting | None
) -> tuple[Decimal, Decimal, Decimal, Decimal, int]:
    return (
        setting.coverage if setting and setting.coverage is not None else assignment.coverage,
        setting.material_rate if setting and setting.material_rate is not None else assignment.material_rate,
        setting.labour_rate if setting and setting.labour_rate is not None else assignment.labour_rate,
        setting.wastage_percentage
        if setting and setting.wastage_percentage is not None
        else assignment.wastage_percentage,
        setting.coats if setting and setting.coats is not None else 1,
    )


def estimate_design(
    db: Session,
    project_id: UUID,
    design: DesignVersion,
    request: EstimateRequest,
) -> dict:
    try:
        regions = {
            region.id: region
            for region in db.scalars(
                select(Region).where(Region.project_id == project_id)
            )
        }
        assignments = list(
            db.scalars(
                select(DesignAssignment).where(
                    DesignAssignment.design_version_id == design.id
                )
            )
        )
        if not assignments:
            raise InvalidMeasurementError(
                "At least one material assignment is required to estimate a design."
            )

        measurement_records = save_measurements(db, regions, request)
        saved_measurements = {
            measurement.region_id: measurement
            for measurement in db.scalars(
                select(RegionMeasurement).where(
                    RegionMeasurement.region_id.in_(regions)
                )
            )
        }
        saved_measurements.update(measurement_records)
        settings = {
            setting.assignment_id: setting
            for setting in db.scalars(
                select(AssignmentEstimateSetting).where(
                    AssignmentEstimateSetting.assignment_id.in_(
                        [assignment.id for assignment in assignments]
                    )
                )
            )
        }
        overrides = {entry.region_id: entry for entry in request.assignment_overrides}
        if len(overrides) != len(request.assignment_overrides):
            raise ValueError("An assignment can only have one override.")
        assignments_by_region = {
            assignment.region_id: assignment for assignment in assignments
        }
        if not set(overrides).issubset(assignments_by_region):
            raise ValueError("Overrides must match an assignment in this design.")
        for region_id, override in overrides.items():
            assignment = assignments_by_region[region_id]
            setting = settings.get(assignment.id)
            values = override.model_dump(exclude={"region_id"}, exclude_unset=True)
            if setting is None:
                setting = AssignmentEstimateSetting(
                    assignment_id=assignment.id, **values
                )
                db.add(setting)
            else:
                for key, value in values.items():
                    setattr(setting, key, value)
            settings[assignment.id] = setting

        lines: list[dict] = []
        category_totals: dict[str, Decimal] = {}
        for assignment in assignments:
            region = regions[assignment.region_id]
            measurement = saved_measurements.get(region.id)
            if measurement is None:
                raise InvalidMeasurementError(
                    f"Region {region.id} needs a measurement before it can be estimated."
                )
            area = measurement.area_sqft or _ZERO
            length = measurement.length_ft or _ZERO
            if region.region_type == "main_wall":
                blockers: list[dict] = []
                for other in regions.values():
                    if other.region_type not in _WALL_DEDUCTIONS:
                        continue
                    blocker_measurement = saved_measurements.get(other.id)
                    if (
                        measurement.plane is not None
                        and blocker_measurement is not None
                        and blocker_measurement.plane is not None
                        and measurement.plane != blocker_measurement.plane
                    ):
                        continue
                    if (
                        measurement.method == "reference_based"
                        and (
                            blocker_measurement is None
                            or blocker_measurement.area_sqft is None
                        )
                    ):
                        continue
                    blocker_area = (
                        blocker_measurement.area_sqft
                        if blocker_measurement is not None
                        and blocker_measurement.area_sqft is not None
                        else area
                        * polygon_area(other.points)
                        / polygon_area(region.points)
                    )
                    blockers.append(
                        {
                            "region_type": other.region_type,
                            "points": other.points,
                            "area_sqft": blocker_area,
                        }
                    )
                area = calculate_wall_net_area(
                    {
                        "region_type": region.region_type,
                        "points": region.points,
                        "area_sqft": area,
                    },
                    blockers,
                )

            setting = settings.get(assignment.id)
            coverage, material_rate, labour_rate, wastage, coats = (
                _setting_values(assignment, setting)
            )
            coverage = _positive(coverage, "Coverage")
            material_rate = _non_negative(material_rate, "Material rate")
            labour_rate = _non_negative(labour_rate, "Labour rate")
            wastage = _non_negative(wastage, "Wastage percentage")

            linear = assignment.unit.lower() in _LINEAR_UNITS
            base_area = _ZERO if linear else area
            base_length = length if linear else _ZERO
            quantity = calculate_quantity(
                category=assignment.category,
                area_sqft=base_area,
                length_ft=base_length,
                coverage=coverage,
                wastage_percentage=wastage,
                coats=coats,
            )
            labour_basis = base_length if linear else base_area
            material_cost = (
                quantity * coverage * material_rate
                if assignment.category == "tile"
                else quantity * material_rate
            )
            labour_cost = labour_basis * labour_rate
            total_cost = calculate_cost(
                quantity=quantity,
                category=assignment.category,
                coverage=coverage,
                material_rate=material_rate,
                labour_basis=labour_basis,
                labour_rate=labour_rate,
            )
            lines.append(
                {
                    "region_id": region.id,
                    "material_name": assignment.material_name,
                    "category": assignment.category,
                    "unit": "tile" if assignment.category == "tile" else assignment.unit,
                    "material_rate_unit": (
                        "sq ft"
                        if assignment.category == "tile"
                        else assignment.unit
                    ),
                    "measurement_method": measurement.method,
                    "area_sqft": area,
                    "length_ft": length,
                    "quantity": quantity,
                    "material_rate": material_rate,
                    "labour_rate": labour_rate,
                    "material_cost": material_cost,
                    "labour_cost": labour_cost,
                    "total_cost": total_cost,
                }
            )
            category_totals[assignment.category] = (
                category_totals.get(assignment.category, _ZERO) + total_cost
            )
        db.commit()
        return {
            "lines": lines,
            "category_totals": category_totals,
            "grand_total": sum(category_totals.values(), _ZERO),
        }
    except (ValueError, SQLAlchemyError):
        db.rollback()
        raise
