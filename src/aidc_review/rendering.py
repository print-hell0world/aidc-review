from __future__ import annotations

import math
from pathlib import Path

import pymupdf

from .io import sha256_file


def matrix_values(matrix: pymupdf.Matrix) -> list[float]:
    return [matrix.a, matrix.b, matrix.c, matrix.d, matrix.e, matrix.f]


def render_page(source: Path, physical_page: int, dpi: int, target: Path) -> dict:
    target.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(source) as document:
        page = document[physical_page - 1]
        pixmap = page.get_pixmap(dpi=dpi, alpha=False)
        pixmap.save(target)
        width, height = pixmap.width, pixmap.height
    return {
        "path": str(target),
        "artifact_ref": f"pages/p{physical_page:03d}.png",
        "sha256": sha256_file(target),
        "width": width,
        "height": height,
        "dpi": dpi,
    }


def _pdf_bbox_from_unrotated_top_left(page: pymupdf.Page, points: list[tuple[float, float]], source: str, transform_id: str) -> dict:
    crop = page.cropbox
    xs = [point[0] - crop.x0 for point in points]
    y_tops = [point[1] - crop.y0 for point in points]
    x0, x1 = min(xs), max(xs)
    y0 = crop.height - max(y_tops)
    y1 = crop.height - min(y_tops)
    return {
        "space": "pdf_pt_bl",
        "bbox": [round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4)],
        "coordinate_source": source,
        "origin_box": "cropbox",
        "transform_id": transform_id,
        "rounding_precision_pt": 0.0001,
    }


def native_evidence(page: pymupdf.Page, bbox: list[float]) -> dict:
    return _pdf_bbox_from_unrotated_top_left(
        page,
        [(bbox[0], bbox[1]), (bbox[2], bbox[3])],
        "native",
        "native-unrotated-v1",
    )


def image_evidence(page: pymupdf.Page, bbox_pixels: list[float], dpi: int) -> dict:
    scale = 72.0 / dpi
    points = []
    derotate = page.derotation_matrix
    for x, y in [(bbox_pixels[0], bbox_pixels[1]), (bbox_pixels[2], bbox_pixels[3])]:
        unrotated = pymupdf.Point(x * scale, y * scale) * derotate
        points.append((unrotated.x, unrotated.y))
    return _pdf_bbox_from_unrotated_top_left(page, points, "render_estimated", "render-derotate-v1")


def pdf_bbox_to_image(page: pymupdf.Page, bbox: list[float], dpi: int) -> list[float]:
    """Map final PDF-bottom-left evidence back to displayed pixels for review."""
    crop = page.cropbox
    scale = dpi / 72.0
    points = []
    for x, y_bl in [(bbox[0], bbox[1]), (bbox[2], bbox[3])]:
        unrotated = pymupdf.Point(x + crop.x0, crop.y0 + crop.height - y_bl)
        rotated = unrotated * page.rotation_matrix
        points.append((rotated.x * scale, rotated.y * scale))
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return [min(xs), min(ys), max(xs), max(ys)]


def unrotated_rect_from_pdf_pt_bl(page: pymupdf.Page, bbox_bl: list[float]) -> pymupdf.Rect:
    crop = page.cropbox
    rect = pymupdf.Rect(bbox_bl[0] + crop.x0, crop.y0 + crop.height - bbox_bl[3], bbox_bl[2] + crop.x0, crop.y0 + crop.height - bbox_bl[1])
    if rect.width < 1 or rect.height < 1:  # a straight line has no extent; give it one so clips and crops stay valid
        rect = pymupdf.Rect(rect.x0 - 0.5, rect.y0 - 0.5, rect.x1 + 0.5, rect.y1 + 0.5)
    return rect


def displayed_point(x: float, y: float, rotation: int, width: float, height: float) -> tuple[float, float]:
    """Cropbox-relative unrotated point (y down) → displayed point, as PyMuPDF's page.rotation_matrix does for the four PDF rotations."""
    if rotation == 0:
        return x, y
    if rotation == 90:
        return height - y, x
    if rotation == 180:
        return width - x, height - y
    if rotation == 270:
        return y, width - x
    raise ValueError(f"unsupported page rotation: {rotation}")


def pdf_bbox_to_pixels(bbox_bl: list[float], crop_box: list[float], rotation: int, dpi: int) -> list[float]:
    """
    Inverse of image_evidence / native_evidence without opening the PDF: a pdf_pt_bl bbox (cropbox origin, y up)
    becomes the pixel box in the page rendered at dpi in its displayed orientation (y down).
    Same math as pdf_bbox_to_image; pixel boxes are in render pixels, never in pt.
    """
    x0, y0, x1, y1 = crop_box
    width, height = x1 - x0, y1 - y0
    scale = dpi / 72.0
    points = [displayed_point(bbox_bl[index] + x0, y0 + height - y_bl, rotation, width, height) for index, y_bl in ((0, bbox_bl[3]), (2, bbox_bl[1]))]
    xs = [point[0] * scale for point in points]
    ys = [point[1] * scale for point in points]
    return [min(xs), min(ys), max(xs), max(ys)]


def page_pixel_size(crop_box: list[float], rotation: int, dpi: int) -> tuple[int, int]:
    """Size of the pixmap pymupdf renders for this cropbox, rotation and dpi (pymupdf rounds up)."""
    x0, y0, x1, y1 = crop_box
    scale = dpi / 72.0
    width, height = math.ceil((x1 - x0) * scale), math.ceil((y1 - y0) * scale)
    return (height, width) if rotation in (90, 270) else (width, height)


def displayed_box(page: pymupdf.Page, bbox_bl: list[float], dpi: int) -> tuple[int, int, int, int]:
    """Pixel box of a pdf_pt_bl bbox in the displayed (rotated) rendering at the given dpi."""
    rect = unrotated_rect_from_pdf_pt_bl(page, bbox_bl)
    scale = dpi / 72.0
    points = [pymupdf.Point(x, y) * page.rotation_matrix for x, y in ((rect.x0, rect.y0), (rect.x1, rect.y0), (rect.x0, rect.y1), (rect.x1, rect.y1))]
    return (int(round(min(p.x for p in points) * scale)), int(round(min(p.y for p in points) * scale)), int(round(max(p.x for p in points) * scale)), int(round(max(p.y for p in points) * scale)))
