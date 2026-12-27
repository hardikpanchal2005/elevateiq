import logging
from pathlib import Path
from threading import Lock

import cv2
import numpy as np
from PIL import Image
from sqlalchemy.orm import Session

from backend.app.models.project import Project
from backend.app.services.images import get_project_image_path

MODEL_ID = "facebook/sam2.1-hiera-tiny"
MAX_POLYGON_POINTS = 100

logger = logging.getLogger(__name__)
_model_components = None
_model_lock = Lock()


class SAMImageMissingError(FileNotFoundError):
    pass


class SAMModelUnavailableError(RuntimeError):
    pass


class SAMSelectionError(ValueError):
    pass


def _load_sam_components():
    global _model_components

    if _model_components is not None:
        return _model_components
    with _model_lock:
        if _model_components is not None:
            return _model_components
        try:
            import torch
            from transformers import Sam2Model, Sam2Processor

            processor = Sam2Processor.from_pretrained(MODEL_ID)
            model = Sam2Model.from_pretrained(MODEL_ID).to("cpu").eval()
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            logger.exception("Unable to load the local SAM2 Tiny model.")
            raise SAMModelUnavailableError from exc
        _model_components = model, processor, torch
    return _model_components


def _to_numpy(value) -> np.ndarray:
    if hasattr(value, "detach"):
        value = value.detach()
    if hasattr(value, "cpu"):
        value = value.cpu()
    if hasattr(value, "numpy"):
        value = value.numpy()
    return np.asarray(value)


def _simplify_mask(mask: np.ndarray) -> list[list[int]]:
    binary = np.asarray(mask > 0.5, dtype=np.uint8)
    contours, _ = cv2.findContours(
        binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    if not contours:
        raise SAMSelectionError("No region mask was found at that point.")

    contour = max(contours, key=cv2.contourArea)
    perimeter = cv2.arcLength(contour, True)
    if cv2.contourArea(contour) <= 0 or perimeter <= 0:
        raise SAMSelectionError("No region mask was found at that point.")

    epsilon = max(0.5, perimeter * 0.005)
    for _ in range(24):
        polygon = cv2.approxPolyDP(contour, epsilon, True)
        if 3 <= len(polygon) <= MAX_POLYGON_POINTS:
            return [
                [int(x), int(y)]
                for x, y in polygon.reshape((-1, 2)).tolist()
            ]
        if len(polygon) < 3:
            break
        epsilon *= 1.5
    raise SAMSelectionError("The selected mask could not be simplified.")


def suggest_region_polygon(
    db: Session, project: Project, x: int, y: int
) -> list[list[int]]:
    image_path: Path | None = get_project_image_path(db, project)
    if image_path is None:
        raise SAMImageMissingError("Project image not found.")
    with Image.open(image_path) as source:
        image = source.convert("RGB")

    if x >= image.width or y >= image.height:
        raise SAMSelectionError(
            "The selected point must be inside the project image."
        )

    model, processor, torch = _load_sam_components()
    inputs = processor(
        images=image,
        input_points=[[[[x, y]]]],
        input_labels=[[[1]]],
        return_tensors="pt",
    ).to("cpu")
    try:
        with torch.no_grad():
            outputs = model(**inputs)
        scores = _to_numpy(outputs.iou_scores[0]).reshape(-1)
        masks = processor.post_process_masks(
            outputs.pred_masks.cpu(), inputs["original_sizes"]
        )[0]
        candidates = _to_numpy(masks)
    except (RuntimeError, ValueError, OSError) as exc:
        logger.exception("Local SAM2 segmentation failed.")
        raise SAMModelUnavailableError from exc

    if candidates.ndim == 4:
        if candidates.shape[0] != 1:
            raise SAMSelectionError("SAM returned an invalid mask shape.")
        candidates = candidates[0]
    if (
        candidates.ndim != 3
        or candidates.shape[0] != scores.size
        or candidates.shape[1:] != (image.height, image.width)
    ):
        raise SAMSelectionError("SAM returned an invalid mask shape.")

    selected_mask = candidates[int(np.argmax(scores))]
    return _simplify_mask(selected_mask)
