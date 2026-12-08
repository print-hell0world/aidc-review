from __future__ import annotations

import argparse
import json
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw


def _unrotated_rect(page: pymupdf.Page, bbox_bl: list[float]) -> pymupdf.Rect:
    crop = page.cropbox
    rect = pymupdf.Rect(bbox_bl[0] + crop.x0, crop.y0 + crop.height - bbox_bl[3], bbox_bl[2] + crop.x0, crop.y0 + crop.height - bbox_bl[1])
    if rect.width < 1 or rect.height < 1:  # a straight line has no extent; give it one so clips and crops stay valid
        rect = pymupdf.Rect(rect.x0 - 0.5, rect.y0 - 0.5, rect.x1 + 0.5, rect.y1 + 0.5)
    return rect


def displayed_box(page: pymupdf.Page, bbox_bl: list[float], dpi: int) -> tuple[int, int, int, int]:
    """Pixel box of a pdf_pt_bl bbox in the displayed (rotated) rendering at the given dpi."""
    rect = _unrotated_rect(page, bbox_bl)
    scale = dpi / 72.0
    points = [pymupdf.Point(x, y) * page.rotation_matrix for x, y in ((rect.x0, rect.y0), (rect.x1, rect.y0), (rect.x0, rect.y1), (rect.x1, rect.y1))]
    return (int(round(min(p.x for p in points) * scale)), int(round(min(p.y for p in points) * scale)), int(round(max(p.x for p in points) * scale)), int(round(max(p.y for p in points) * scale)))


def crop_with_box(page: pymupdf.Page, bbox_bl: list[float], pad_pt: float, max_width: int) -> tuple[Image.Image, tuple[int, int, int, int], int]:
    rect = _unrotated_rect(page, bbox_bl)
    clip_unrotated = pymupdf.Rect(rect.x0 - pad_pt, rect.y0 - pad_pt, rect.x1 + pad_pt, rect.y1 + pad_pt) & page.cropbox
    clip_bl = [clip_unrotated.x0 - page.cropbox.x0, page.cropbox.height - (clip_unrotated.y1 - page.cropbox.y0), clip_unrotated.x1 - page.cropbox.x0, page.cropbox.height - (clip_unrotated.y0 - page.cropbox.y0)]
    clip_box = displayed_box(page, clip_bl, 72)  # PyMuPDF clips are given in displayed (rotated) coordinates
    width_pt = max(1, clip_box[2] - clip_box[0])
    dpi = max(24, min(150, int(72 * max_width / width_pt)))
    pixmap = page.get_pixmap(dpi=dpi, clip=pymupdf.Rect(clip_box), alpha=False)
    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    if image.width > max_width:
        ratio = max_width / image.width
        image = image.resize((max_width, int(image.height * ratio)), Image.LANCZOS)
        dpi_scale = ratio
    else:
        dpi_scale = 1.0
    offset = displayed_box(page, clip_bl, dpi)
    box = displayed_box(page, bbox_bl, dpi)
    box_px = tuple(int(round((value - offset[index % 2]) * dpi_scale)) for index, value in enumerate(box))
    return image, box_px, dpi


def build_showcase(pdf_arg: str, items: list[dict], output_arg: str, extras: dict[str, str] | None = None, pad_pt: float = 30.0, max_width: int = 1200) -> dict:
    output = Path(output_arg).resolve()
    output.mkdir(parents=True, exist_ok=True)
    records = []
    with pymupdf.open(pdf_arg) as document:
        for item in items:
            page = document[item["page"] - 1]
            image, box, dpi = crop_with_box(page, item["bbox_pdf_pt_bl"], item.get("pad_pt", pad_pt), max_width)
            ImageDraw.Draw(image).rectangle(box, outline=(220, 30, 30), width=max(2, image.width // 400))
            target = output / f"{item['id']}.jpg"
            image.save(target, "JPEG", quality=88)
            records.append({**item, "file": target.name, "width": image.width, "height": image.height, "crop_dpi": dpi, "box_px": list(box)})
    for name, content in (extras or {}).items():
        (output / name).write_text(content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest = {
        "scope": "强电卷开发页 5–10、12–15、17–22 的候选裁图；未做逐框目视核对；不是清单条目或审查结论",
        "coordinate_space": "bbox_pdf_pt_bl = 以未旋转 CropBox 左下角为原点的 PDF 点",
        "item_count": len(records),
        "items": records,
    }
    (output / "showcase.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"output_dir": str(output), "item_count": len(records), "files": [record["file"] for record in records]}


def add_showcase_parser(subparsers) -> None:
    parser = subparsers.add_parser("showcase", help="write boxed candidate crops and a showcase manifest from development pages")
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--items", required=True, help="JSON file: list of {id, page, label, route, text, bbox_pdf_pt_bl, note}")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--extra-file", action="append", default=[], help="name=path pairs copied next to the crops")
    parser.add_argument("--max-width", type=int, default=1200)
    parser.set_defaults(handler=lambda args: print(json.dumps(build_showcase(args.pdf, json.loads(Path(args.items).read_text(encoding="utf-8")), args.output_dir, {name: Path(path).read_text(encoding="utf-8") for name, path in (pair.split("=", 1) for pair in args.extra_file)}, max_width=args.max_width), ensure_ascii=False)))
