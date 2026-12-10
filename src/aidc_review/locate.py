from __future__ import annotations

import shutil
import threading
from collections import defaultdict
from pathlib import Path

from PIL import Image

from .config import LOCKED_PAGES
from .io import read_json, sha256_file, write_json
from .rendering import page_pixel_size, pdf_bbox_to_pixels, render_page

RECORD_GROUPS = (("item", "equipment_items", "item_id"), ("issue", "review_issues", "issue_id"))
LABEL_TEXT_LIMIT = 80


class LocateError(Exception):
    status = 404


class PageLocked(LocateError):
    status = 403


class PageImageUnavailable(LocateError):
    status = 409


def _ids(value) -> list[str]:
    """The id strings in whatever a record lists as evidence ids; anything else in there is not an id and is skipped."""
    return [item for item in (value if isinstance(value, list) else []) if isinstance(item, str)]


def record_evidence_ids(record: dict, entities: dict) -> list[str]:
    """Evidence a candidate entry stands on: its own references plus those of its entities (issues only carry entity ids)."""
    ids = _ids(record.get("evidence_ids"))
    for entity_id in _ids(record.get("entity_ids")):
        ids.extend(_ids(entities.get(entity_id, {}).get("evidence_ids")))
    references = record.get("evidence")
    if isinstance(references, list):
        for reference in references:
            if isinstance(reference, dict):
                ids.extend(_ids(reference.get("evidence_ids")))
    return list(dict.fromkeys(ids))


def union(boxes: list[list[float]]) -> list[float] | None:
    if not boxes:
        return None
    return [min(box[0] for box in boxes), min(box[1] for box in boxes), max(box[2] for box in boxes), max(box[3] for box in boxes)]


def dpi_of_page_image(crop_box: list[float], rotation: int, width: int, height: int) -> float | None:
    """The dpi a full-page render of this cropbox must have to be width × height pixels; None when the image is not such a render."""
    x0, y0, x1, y1 = crop_box
    width_pt, height_pt = x1 - x0, y1 - y0
    if rotation in (90, 270):
        width_pt, height_pt = height_pt, width_pt
    scales = (width * 72.0 / width_pt, height * 72.0 / height_pt)
    if abs(scales[0] - scales[1]) > 0.01 * scales[0]:
        return None
    return round(scales[0], 4)


class Locator:
    """Read-only view of one run for the workbench: which candidate entry owns which evidence box, and where that box lands on the rendered page."""

    def __init__(self, run_dir: Path):
        self.run_dir = run_dir
        self._render_lock = threading.Lock()
        self._result_key = None
        self._result = None
        self._index = None

    def result(self) -> dict:
        """result.json, parsed once per file version (it is tens of MB for development runs)."""
        path = self.run_dir / "result.json"
        stat = path.stat()
        key = (stat.st_mtime_ns, stat.st_size)
        if key != self._result_key:
            self._result = read_json(path)
            self._index = None
            self._result_key = key
        return self._result

    def index(self) -> dict:
        if self._index is None:
            result = self.result()
            pages = {page["physical_page"]: page for page in result.get("pages", [])}
            evidence = {item["evidence_id"]: item for item in result.get("evidence", [])}
            entities = {item["entity_id"]: item for item in result.get("derived_entities", [])}
            page_of = {page["page_id"]: number for number, page in pages.items()}
            records = {}
            owners = defaultdict(list)
            for kind, group, id_key in RECORD_GROUPS:
                for record in result.get(group, []):
                    record_id = record.get(id_key)
                    if not record_id:
                        continue
                    evidence_ids = [evidence_id for evidence_id in record_evidence_ids(record, entities) if evidence_id in evidence]
                    record_pages = sorted({page_of[evidence[evidence_id]["page_id"]] for evidence_id in evidence_ids if evidence[evidence_id].get("bbox") and evidence[evidence_id].get("page_id") in page_of})
                    records[record_id] = {"id": record_id, "kind": kind, "evidence_ids": evidence_ids, "pages": record_pages}
                    for evidence_id in evidence_ids:
                        owners[evidence_id].append(record_id)
            self._index = {"pages": pages, "page_of": page_of, "evidence": evidence, "observations": {item["observation_id"]: item for item in result.get("source_observations", [])}, "records": records, "owners": owners, "page_boxes": {}}
        return self._index

    def check_page(self, number: int) -> None:
        """Only pages frozen into this run may be shown or rendered; locked pages never, even if an image exists."""
        if number in LOCKED_PAGES:
            raise PageLocked(f"physical page {number} is locked: not read, not rendered")
        if number not in self.index()["pages"]:
            raise LocateError(f"physical page {number} is not part of this run")

    def page_image(self, number: int) -> dict:
        """
        The page's full render at the run's dpi, kept as this run's pages/pNNN.png:
        taken from there when present, else copied from another run under the same runs root that rendered the same frozen source
        at the same dpi, else rendered from the frozen PDF on demand (serial, one page at a time).
        """
        self.check_page(number)
        png, meta = self._page_paths(number)
        if png.exists():
            return self._image_info(number, png, meta, "file")
        with self._render_lock:
            if png.exists():
                return self._image_info(number, png, meta, "file")
            manifest = read_json(self.run_dir / "input-manifest.json")
            dpi = self.index()["pages"][number]["geometry"].get("render_dpi") or manifest["render_dpi"]
            reused = self._reusable_render(number, dpi, manifest)
            if reused:
                other_png, info = reused
                png.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(other_png, png)
                write_json(meta, {**info, "path": str(png), "reused_from": str(other_png)})
                return self._image_info(number, png, meta, "reused")
            source = self._source_pdf(manifest)
            if source is None:
                recorded = manifest["source"]["source_path"]
                raise PageImageUnavailable(f"no page image for physical page {number} and the frozen source PDF (digest {manifest['source'].get('sha256', '?')[:12]}) is neither at its recorded path {recorded} nor under a source/ folder above the run")
            info = render_page(source, number, dpi, png)
            write_json(meta, info)
            return {"url": f"/api/pages/{number}.png", "width": info["width"], "height": info["height"], "dpi": dpi, "available": True, "source": "rendered"}

    def page_png(self, number: int) -> Path:
        self.page_image(number)
        return self._page_paths(number)[0]

    def _page_paths(self, number: int) -> tuple[Path, Path]:
        return self.run_dir / "pages" / f"p{number:03d}.png", self.run_dir / "pages" / f"p{number:03d}-image.json"

    def _image_info(self, number: int, png: Path, meta: Path, source: str) -> dict:
        """Boxes are placed with the dpi this file was really rendered at: the sidecar's, else the run's, corrected from the pixel size when the two disagree."""
        try:
            saved = read_json(meta) if meta.exists() else {}
        except ValueError:
            saved = {}
        if not isinstance(saved, dict):
            saved = {}
        geometry = self.index()["pages"][number]["geometry"]
        width, height = saved.get("width"), saved.get("height")
        if not (width and height):
            try:
                with Image.open(png) as image:  # reads the PNG header only
                    width, height = image.size
            except OSError as exc:
                raise PageImageUnavailable(f"pages/p{number:03d}.png cannot be read as an image: {exc}") from exc
        dpi = saved.get("dpi") or geometry["render_dpi"]
        if (width, height) != page_pixel_size(geometry["crop_box"], geometry["rotation"], dpi):
            actual = dpi_of_page_image(geometry["crop_box"], geometry["rotation"], width, height)
            if actual is None:
                raise PageImageUnavailable(f"pages/p{number:03d}.png is {width} × {height} px, which is not a full-page render of this page: boxes cannot be placed on it")
            dpi = actual
        return {"url": f"/api/pages/{number}.png", "width": width, "height": height, "dpi": dpi, "available": True, "source": source}

    def _reusable_render(self, number: int, dpi, manifest: dict) -> tuple[Path, dict] | None:
        """A run is stored as <runs root>/<run id>/round-<n>: another round there that rendered this page from the same frozen source at the same dpi holds the identical image."""
        wanted = manifest["source"].get("sha256")
        if not wanted or not self.run_dir.name.startswith("round-"):
            return None
        geometry = self.index()["pages"][number]["geometry"]
        size = page_pixel_size(geometry["crop_box"], geometry["rotation"], dpi)
        name = self._page_paths(number)[0].name
        for other_png in sorted(self.run_dir.parent.parent.glob(f"*/round-*/pages/{name}")):
            other_run = other_png.parent.parent
            if other_run == self.run_dir:
                continue
            sidecar = other_png.with_name(f"p{number:03d}-image.json")
            try:
                info = read_json(sidecar) if sidecar.exists() else {}
                frozen = read_json(other_run / "input-manifest.json")["source"].get("sha256")
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if frozen == wanted and info.get("dpi") == dpi and (info.get("width"), info.get("height")) == size:
                return other_png, info
        return None

    def _source_pdf(self, manifest: dict) -> Path | None:
        """The frozen input PDF where the manifest recorded it, else under a source/ folder above the run (runs frozen before the repository moved machines record the old path); only a file with the frozen digest."""
        source = manifest["source"]
        wanted = source.get("sha256")
        recorded = Path(source["source_path"])
        candidates = [recorded, *(parent / "source" / source.get("source_ref", recorded.name) for parent in self.run_dir.resolve().parents)]
        for candidate in candidates:
            if candidate.is_file() and (not wanted or sha256_file(candidate) == wanted):
                return candidate
        return None

    def page_boxes(self, number: int, dpi: int) -> list[dict]:
        """Every evidence box on the page that belongs to a candidate entry, in render pixels of the page image."""
        index = self.index()
        cached = index["page_boxes"].get((number, dpi))
        if cached is None:
            geometry = index["pages"][number]["geometry"]
            boxes = []
            for evidence_id, owners in index["owners"].items():
                item = index["evidence"][evidence_id]
                bbox = item.get("bbox")
                if not bbox or index["page_of"].get(item.get("page_id")) != number:
                    continue
                observation = index["observations"].get(item.get("observation_id"), {})
                boxes.append({
                    "evidence_id": evidence_id,
                    "observation_id": item.get("observation_id"),
                    "px": [round(value, 2) for value in pdf_bbox_to_pixels(bbox, geometry["crop_box"], geometry["rotation"], dpi)],
                    "owners": owners,
                    "kind": observation.get("kind", item.get("route_id", "")),
                    "text": str(observation.get("raw", {}).get("text", ""))[:LABEL_TEXT_LIMIT],
                    "route_id": item.get("route_id", ""),
                })
            boxes.sort(key=lambda box: (box["px"][1], box["px"][0], box["evidence_id"]))
            index["page_boxes"][(number, dpi)] = boxes
            cached = boxes
        return cached

    def locate(self, target_id: str | None = None, page: int | None = None) -> dict:
        """
        Where a candidate entry (item or issue) sits on the page: the page image, every box on it, and the entry's own boxes flagged.
        The page is the one asked for, else the entry's first evidence page, else (no entry) the run's first page; an entry without
        any located evidence has no page (page None) and nothing is drawn for it.
        """
        index = self.index()
        target = index["records"].get(target_id) if target_id else None
        if target_id and target is None:
            raise LocateError(f"target not found: {target_id}")
        if page is None:
            page = target["pages"][0] if target and target["pages"] else (None if target else (min(index["pages"]) if index["pages"] else None))
        if page is None:
            if not target_id:
                raise LocateError("this run has no pages")
            return {"target_id": target_id, "target_pages": [], "page": None, "image": {"available": False, "source": "none", "error": "no evidence with coordinates"}, "boxes": [], "focus": None, "space": "render_pixels_of_page_image"}
        self.check_page(page)
        try:
            image = self.page_image(page)
        except PageImageUnavailable as exc:
            geometry = index["pages"][page]["geometry"]
            width, height = page_pixel_size(geometry["crop_box"], geometry["rotation"], geometry["render_dpi"])
            image = {"url": None, "width": width, "height": height, "dpi": geometry["render_dpi"], "available": False, "source": "unavailable", "error": str(exc)}
        boxes = [dict(box, selected=bool(target_id and target_id in box["owners"])) for box in self.page_boxes(page, image["dpi"])]
        focus = union([box["px"] for box in boxes if box["selected"]])
        return {
            "target_id": target_id,
            "target_pages": target["pages"] if target else [],
            "page": page,
            "image": image,
            "boxes": boxes,
            "focus": focus,
            "space": "render_pixels_of_page_image",
        }
