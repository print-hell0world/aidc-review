#!/usr/bin/env python3
"""Render the aidc-review input-to-output demo from real run artifacts only.

Run from any directory with the repository's .venv Python. The workbench frames
are produced separately by capture_workbench.py from the real application.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
RUN = REPO / ".runs/review-2026-12-07"
PAGES = RUN / "runs/review-2026-12-07/round-7/pages"
EQUIPMENT = RUN / "runs/review-2026-12-07/round-8-equipment"
SHOWCASE = RUN / "showcase"
CACHE = HERE / ".cache"
OUTPUT = HERE / "aidc-review-demo-2026-12-09.mp4"
W, H, FPS = 1920, 1080, 30
FONT_REGULAR = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
FONT_BOLD = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc")

INK = "#162720"
MUTED = "#64736b"
GREEN = "#087a5b"
GREEN_DARK = "#103b30"
GREEN_PALE = "#e9f5ee"
BLUE = "#3167c9"
BLUE_PALE = "#edf3ff"
RED = "#b34b42"
RED_PALE = "#fff0ec"
AMBER = "#956514"
AMBER_PALE = "#fff6df"
PAPER = "#f3f3ed"
LINE = "#d5ded7"
WHITE = "#ffffff"

# scene name, duration in seconds, plain-language caption
SCENES = [
    ("输入", 12.0, "输入是一份 PDF 图纸。这一页的小字、符号和位置，都会成为后续证据。"),
    ("三条读图路", 16.0, "同一页同时拆文件、用本机识字、联网看图；先找线索，不直接下结论。"),
    ("认出符号", 18.0, "形状特征与标准小图在同一处互证，再由本机识字读出旁边的设备标签。"),
    ("规则与候选", 13.0, "规则把候选和资料缺口分开；资料不足就明说，不猜符合或不符合。"),
    ("人工复核", 22.0, "点候选回到原图，再由人接受、修改或驳回；每一步都留下审计记录。"),
    ("输出", 19.0, "输出设备材料候选清单和审图问题单，每条结果都能点回原图复核。"),
]
STARTS = [0.0]
for _, duration, _ in SCENES[:-1]:
    STARTS.append(STARTS[-1] + duration)
TOTAL = sum(x[1] for x in SCENES)


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def ease(value):
    x = clamp(value)
    return x * x * (3 - 2 * x)


def ramp(t, start, duration=0.6):
    return ease((t - start) / duration)


@lru_cache(maxsize=80)
def font(size: int, bold: bool = False):
    path = FONT_BOLD if bold else FONT_REGULAR
    if not path.exists():
        raise FileNotFoundError("Install fonts-noto-cjk: sudo apt-get install -y fonts-noto-cjk")
    # TTC index 2 is Noto Sans CJK SC.
    return ImageFont.truetype(str(path), size=size, index=2)


def text(image, xy, value, size=30, fill=INK, bold=False, anchor=None, spacing=8, align="left"):
    ImageDraw.Draw(image).multiline_text(
        xy, str(value), font=font(size, bold), fill=fill, anchor=anchor,
        spacing=spacing, align=align,
    )


def text_width(value, size=30, bold=False):
    box = font(size, bold).getbbox(str(value))
    return box[2] - box[0]


def fit_text(image, box, value, size=30, fill=INK, bold=False, align="left", min_size=18):
    x0, y0, x1, y1 = box
    actual = size
    while actual > min_size and text_width(value, actual, bold) > x1 - x0:
        actual -= 1
    x = {"left": x0, "center": (x0 + x1) / 2, "right": x1}[align]
    anchor = {"left": "la", "center": "ma", "right": "ra"}[align]
    text(image, (x, (y0 + y1) / 2), value, actual, fill, bold, anchor=anchor)


def rect(image, box, fill=WHITE, outline=None, radius=18, width=2):
    ImageDraw.Draw(image).rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def line(image, points, fill=GREEN, width=4):
    ImageDraw.Draw(image).line(points, fill=fill, width=width, joint="curve")


def circle(image, center, radius, fill=GREEN, outline=None, width=2):
    x, y = center
    ImageDraw.Draw(image).ellipse((x - radius, y - radius, x + radius, y + radius), fill=fill, outline=outline, width=width)


def chip(image, xy, value, color=GREEN, background=GREEN_PALE, size=23, padding=14):
    x, y = xy
    width = text_width(value, size, True) + padding * 2
    rect(image, (x, y, x + width, y + size + 22), background, None, 18)
    text(image, (x + padding, y + 8), value, size, color, True)
    return width


def base(section, title_value, subtitle=None, dark=False):
    image = Image.new("RGB", (W, H), GREEN_DARK if dark else PAPER)
    if not dark:
        text(image, (70, 38), f"AIDC-REVIEW  /  {section}", 21, GREEN, True)
        text(image, (70, 78), title_value, 48, INK, True)
        if subtitle:
            text(image, (72, 143), subtitle, 25, MUTED)
        ImageDraw.Draw(image).line((70, 1036, 1850, 1036), fill=LINE, width=2)
    return image


def subtitle(image, value, section_index):
    # Burned-in Chinese captions; there is deliberately no audio stream.
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    draw.rounded_rectangle((55, 944, 1865, 1025), radius=18, fill=(16, 43, 36, 238))
    image.paste(Image.alpha_composite(image.convert("RGBA"), layer).convert("RGB"))
    text(image, (84, 962), value, 29, WHITE, False)
    for i, (_, _, _) in enumerate(SCENES):
        color = "#77d4b2" if i == section_index else "#678078"
        circle(image, (1775 + i * 13, 1008), 4, color)


def paste_contain(image, source, box, background=WHITE, allow_upscale=False):
    x0, y0, x1, y1 = [int(v) for v in box]
    target = Image.new("RGB", (x1 - x0, y1 - y0), background)
    item = source.convert("RGB").copy()
    scale = min(target.width / item.width, target.height / item.height)
    if allow_upscale or scale < 1.0:
        item = item.resize((max(1, round(item.width * scale)), max(1, round(item.height * scale))), Image.Resampling.LANCZOS)
    pos = ((target.width - item.width) // 2, (target.height - item.height) // 2)
    target.paste(item, pos)
    image.paste(target, (x0, y0))
    return (x0 + pos[0], y0 + pos[1], item.width, item.height)


def paste_cover(image, source, box):
    x0, y0, x1, y1 = [int(v) for v in box]
    tw, th = x1 - x0, y1 - y0
    scale = max(tw / source.width, th / source.height)
    resized = source.resize((math.ceil(source.width * scale), math.ceil(source.height * scale)), Image.Resampling.LANCZOS)
    left = (resized.width - tw) // 2
    top = (resized.height - th) // 2
    image.paste(resized.crop((left, top, left + tw, top + th)), (x0, y0))


def pdf_box_to_pixels(box, page_width=3382.0, page_height=2395.0, dpi=150):
    scale = dpi / 72
    return (
        box[0] * scale,
        (page_height - box[3]) * scale,
        box[2] * scale,
        (page_height - box[1]) * scale,
    )


def map_pdf_box(box, crop_pdf, placement):
    """Map a real PDF evidence rectangle into a contained page-crop image."""
    px, py, pw, ph = placement
    crop_w = crop_pdf[2] - crop_pdf[0]
    crop_h = crop_pdf[3] - crop_pdf[1]
    sx = pw / crop_w
    sy = ph / crop_h
    return (
        px + (box[0] - crop_pdf[0]) * sx,
        py + (crop_pdf[3] - box[3]) * sy,
        px + (box[2] - crop_pdf[0]) * sx,
        py + (crop_pdf[3] - box[1]) * sy,
    )


def overlay(image, opacity=1.0):
    layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    return layer, ImageDraw.Draw(layer)


def composite(image, layer, opacity=1.0):
    if opacity < 1.0:
        alpha = layer.getchannel("A").point(lambda x: int(x * clamp(opacity)))
        layer = layer.copy()
        layer.putalpha(alpha)
    return Image.alpha_composite(image.convert("RGBA"), layer).convert("RGB")


def cursor(image, xy, scale=1.0):
    x, y = xy
    points = [(x, y), (x + 3 * scale, y + 34 * scale), (x + 12 * scale, y + 25 * scale),
              (x + 21 * scale, y + 43 * scale), (x + 29 * scale, y + 39 * scale),
              (x + 20 * scale, y + 22 * scale), (x + 34 * scale, y + 20 * scale)]
    draw = ImageDraw.Draw(image)
    draw.polygon(points, fill=WHITE, outline=INK)
    draw.line(points + [points[0]], fill=INK, width=max(2, int(2 * scale)))


def checkmark(image, center, color=GREEN, radius=22):
    circle(image, center, radius, color)
    x, y = center
    line(image, [(x - radius * .45, y), (x - radius * .1, y + radius * .36), (x + radius * .52, y - radius * .4)], WHITE, max(3, radius // 5))


def cross(image, center, color=RED, radius=20):
    circle(image, center, radius, color)
    x, y = center
    line(image, [(x - 7, y - 7), (x + 7, y + 7)], WHITE, 4)
    line(image, [(x + 7, y - 7), (x - 7, y + 7)], WHITE, 4)


class Assets:
    def __init__(self):
        self.page = Image.open(PAGES / "p017.png").convert("RGB")
        self.page.thumbnail((4200, 3200), Image.Resampling.LANCZOS)
        # The source page is 3382×2395 PDF points, rendered at 150 dpi.
        self.page_scale = self.page.width / 7046
        self.crop_pdf = (720.0, 1160.0, 1000.0, 1310.0)
        self.detail_pdf = (620.0, 1130.0, 1260.0, 1465.0)
        self.detail = self.crop_page(self.detail_pdf)
        self.route_crop = self.crop_page(self.crop_pdf)
        self.transformer = Image.open(SHOWCASE / "transformer-glyph-p017.jpg").convert("RGB")
        self.transformer_tag = Image.open(SHOWCASE / "transformer-tag-p017.jpg").convert("RGB")
        self.breaker = Image.open(SHOWCASE / "breaker-mark-p017.jpg").convert("RGB")
        self.breaker_ka = Image.open(SHOWCASE / "breaker-mark-ka-p017.jpg").convert("RGB")
        self.template = Image.open(RUN / "symbols/round-3-full/transformer-template.png").convert("RGB")
        self.result = json.loads((EQUIPMENT / "result.json").read_text(encoding="utf-8"))
        self.symbols = json.loads((RUN / "symbols/round-3-full/p017-symbols.json").read_text(encoding="utf-8"))
        self.route_data = json.loads((RUN / "round-8/p017-left-candidate-block.json").read_text(encoding="utf-8"))
        with (EQUIPMENT / "exports/equipment-items.csv").open(encoding="utf-8-sig", newline="") as handle:
            self.items = list(csv.DictReader(handle))
        self.ocr = {o["raw_text"]: o for o in self.route_data["ocr"]["observations"]}
        self.glm = self.route_data["glm"]["observations"]
        self.rule = next(r for r in self.result["rule_evaluations"] if r["rule_id"] == "ELEC-02")
        self.workbench = self.load_workbench()

    def crop_page(self, box):
        return self.page.crop(tuple(round(v * self.page_scale) for v in pdf_box_to_pixels(box)))

    def load_workbench(self):
        folder = CACHE / "workbench"
        stages = []
        for name in ["01-overview", "02-items", "03-selected", "04-located", "05-accepted", "06-audit"]:
            path = folder / f"{name}.png"
            if path.exists():
                stages.append((name, Image.open(path).convert("RGB")))
        meta_path = folder / "stages.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        return stages, meta


def scene_input(a, t):
    image = base("01  输入", "一份 PDF，就是全部输入", "先看第 17 页的真实供电系统图，再推进到设备块。")
    if t < 2.8:
        # Opening statement over a real page, not a synthetic title-only intro.
        image = Image.new("RGB", (W, H), GREEN_DARK)
        page = a.page.copy()
        paste_cover(image, page, (1030, 0, 1920, 1080))
        shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shade)
        for x in range(850, 1450, 10):
            alpha = int(255 * (1 - (x - 850) / 600))
            sd.rectangle((x, 0, x + 10, H), fill=(16, 59, 48, max(0, alpha)))
        image = composite(image, shade)
        text(image, (90, 105), "AIDC-REVIEW · 端到端演示", 26, "#8ed9bd", True)
        text(image, (90, 210), "从图纸，到可回查的清单", 62, WHITE, True)
        text(image, (92, 325), "让机器找证据，让人来做决定。", 34, "#d9eee5")
        chip(image, (92, 420), "真实图纸 · 真实运行结果", "#bce9d7", "#28594b", 24)
        text(image, (92, 910), "无旁白 · 看中文字幕即可", 23, "#a8c7ba")
        return image
    # A continuous crop-window push from the entire real page into the equipment block.
    rect(image, (65, 190, 1855, 914), WHITE, LINE, 20)
    if t < 4.2:
        placement = paste_contain(image, a.page, (95, 210, 1825, 884), WHITE)
        text(image, (110, 846), "第 17 页 · 总体供电系统接线示意图（二）", 25, INK, True)
    else:
        p = ramp(t, 4.2, 2.0)
        full = (0.0, 0.0, 3382.0, 2395.0)
        crop = tuple(full[i] + (a.detail_pdf[i] - full[i]) * p for i in range(4))
        moving = a.crop_page(crop)
        placement = paste_contain(image, moving, (95, 210, 1825, 884), WHITE)
        if p > .75:
            chip(image, (116, 222), "设备块", GREEN, GREEN_PALE, 24)
            text(image, (116, 820), "文字：设备编号、容量    符号：圆对、×    同时保留原图位置", 27, INK, True)
    return image


def draw_route_panel(image, a, index, title_value, subtitle_value, accent, t):
    x0 = 65 + index * 605
    y0, x1, y1 = 205, x0 + 565, 875
    rect(image, (x0, y0, x1, y1), WHITE, LINE, 18)
    text(image, (x0 + 24, y0 + 18), title_value, 31, accent, True)
    text(image, (x0 + 24, y0 + 65), subtitle_value, 22, MUTED)
    placement = paste_contain(image, a.route_crop, (x0 + 20, y0 + 112, x1 - 20, y0 + 410), "#fbfcf9")
    return (x0, y0, x1, y1), placement


def scene_routes(a, t):
    image = base("02  三条读图路", "同一张图，三种看法", "三路取出不同的线索；没有可靠位置，就不能当作可回查证据。")
    panels = []
    specs = [
        ("直接拆文件", "取出图里已有的线条", BLUE),
        ("本机识字", "把页面当照片读", GREEN),
        ("联网看图", "请外部模型补候选", AMBER),
    ]
    for i, (title_value, sub, color) in enumerate(specs):
        panels.append(draw_route_panel(image, a, i, title_value, sub, color, t))

    # Real native vector/template locations around the transformer and nearby breaker.
    native_boxes = [
        [869.76, 1239.64, 878.88, 1254.04],
        a.symbols["candidates"]["breaker"]["vector"] and next(
            (x["bbox"] for x in a.symbols["candidates"]["breaker"]["vector"]
             if 871 < x["bbox"][0] < 878 and 1227 < x["bbox"][1] < 1234),
            [872.4, 1229.4, 874.0, 1231.0],
        ),
        [838.8, 1245.6, 870.4, 1252.2],
    ]
    native_panel, native_place = panels[0]
    for i, box in enumerate(native_boxes):
        alpha = ramp(t, 2.0 + i * .7, .45)
        if alpha <= 0:
            continue
        layer, draw = overlay(image)
        mapped = map_pdf_box(box, a.crop_pdf, native_place)
        pad = 7 if i < 2 else 4
        mapped = (mapped[0] - pad, mapped[1] - pad, mapped[2] + pad, mapped[3] + pad)
        draw.rounded_rectangle(mapped, radius=5, outline=BLUE, width=4)
        image = composite(image, layer, alpha)
    x0, _, x1, _ = native_panel
    if t > 3.8:
        chip(image, (x0 + 28, 650), "线条和位置已标出", BLUE, BLUE_PALE, 23)
        text(image, (x0 + 28, 715), "圆对、导线上的×\n都保留在原图坐标中", 25, INK, False, spacing=14)

    # Real OCR boxes and the exact strings read by the local OCR run.
    ocr_panel, ocr_place = panels[1]
    words = [("MLVR303-3A-TR17", 2.7), ("3150kVA", 3.7), ("* kA1", 4.7), (" KA2", 5.4)]
    for i, (word, start) in enumerate(words):
        obs = a.ocr.get(word)
        if not obs:
            continue
        alpha = ramp(t, start, .4)
        if alpha <= 0:
            continue
        layer, draw = overlay(image)
        mapped = map_pdf_box(obs["evidence"]["bbox"], a.crop_pdf, ocr_place)
        draw.rounded_rectangle((mapped[0] - 4, mapped[1] - 4, mapped[2] + 4, mapped[3] + 4), radius=4, outline=GREEN, width=4)
        image = composite(image, layer, alpha)
        if alpha > .2:
            shown = word.strip()
            chip(image, (ocr_panel[0] + 25, 648 + i * 47), shown, GREEN, GREEN_PALE, 22)
    if t > 6.4:
        text(image, (ocr_panel[0] + 290, 741), "读到的字\n逐个留位置", 25, INK, True, spacing=12)

    # Real external-model candidates, all with missing/invalid evidence positions.
    glm_panel, _ = panels[2]
    candidates = ["MLVR303-3A-TR17", "3150kVA", "UPS/600kVA"]
    for i, value in enumerate(candidates):
        start = 3.0 + i * .85
        if t < start:
            continue
        y = 644 + i * 59
        rect(image, (glm_panel[0] + 24, y, glm_panel[2] - 24, y + 47), AMBER_PALE, None, 9)
        text(image, (glm_panel[0] + 40, y + 7), value, 22, INK, True)
        cross(image, (glm_panel[2] - 53, y + 23), RED, 16)
    if t > 5.8:
        text(image, (glm_panel[0] + 26, 830), "✗ 没有有效位置，不能点回原图", 22, RED, True)
    return image


def scene_symbols(a, t):
    image = base("03  认出符号", "先认形状，再读旁边写了什么", "真实设备块放大：圆对、×、相邻标签，均来自同一页。")
    rect(image, (65, 195, 1110, 910), WHITE, LINE, 20)
    # Use the actual red-boxed showcase crop, with restrained explanatory overlays.
    if t < 10.8:
        placement = paste_contain(image, a.transformer, (85, 215, 1090, 890), WHITE)
        px, py, pw, ph = placement
        # Existing crop box_px identifies the true transformer glyph.
        show = json.loads((SHOWCASE / "showcase.json").read_text(encoding="utf-8"))
        item = next(x for x in show["items"] if x["id"] == "transformer-glyph-p017")
        bx = item["box_px"]
        mapped = (
            px + bx[0] / a.transformer.width * pw,
            py + bx[1] / a.transformer.height * ph,
            px + bx[2] / a.transformer.width * pw,
            py + bx[3] / a.transformer.height * ph,
        )
        if t > 1.0:
            layer, draw = overlay(image)
            cx = (mapped[0] + mapped[2]) / 2
            cy = (mapped[1] + mapped[3]) / 2
            rw = (mapped[2] - mapped[0]) * .62
            rh = (mapped[3] - mapped[1]) * .27
            draw.ellipse((cx - rw, cy - rh * 1.9, cx + rw, cy - rh * .05), outline=GREEN, width=6)
            draw.ellipse((cx - rw, cy + rh * .05, cx + rw, cy + rh * 1.9), outline=GREEN, width=6)
            image = composite(image, layer, ramp(t, 1.0, .6))
        if t > 4.6:
            # Real template-match rectangle from the actual matcher output.
            chip(image, (108, 230), "形状：上下相切的圆对", GREEN, GREEN_PALE, 25)
            chip(image, (108, 294), "模板：同一处也命中", BLUE, BLUE_PALE, 25)
    else:
        placement = paste_contain(image, a.breaker, (85, 215, 1090, 890), WHITE)
        if t > 11.5:
            chip(image, (108, 230), "断路器：导线上的×", RED, RED_PALE, 25)
            chip(image, (108, 294), "旁边的 KB2 作为旁证", GREEN, GREEN_PALE, 25)

    # Right-hand explanation is data from real artifacts, not another UI.
    rect(image, (1140, 195, 1855, 910), "#fbfcf9", LINE, 20)
    if t < 4.6:
        text(image, (1180, 235), "① 形状特征", 32, GREEN, True)
        text(image, (1180, 305), "找到上下相切的两个圆\n上圆有三角，下圆有 Y", 31, INK, False, spacing=18)
        line(image, [(1180, 465), (1810, 465)], LINE, 2)
        text(image, (1180, 510), "先找到可能的图元\n不直接当成设备台数", 27, MUTED, False, spacing=15)
    elif t < 8.8:
        text(image, (1180, 230), "② 标准小图找相似", 32, BLUE, True)
        rect(image, (1180, 305, 1430, 600), WHITE, LINE, 12)
        paste_contain(image, a.template, (1200, 325, 1410, 565), WHITE, allow_upscale=True)
        text(image, (1465, 340), "工程师挑的\n真实图元模板", 29, INK, True, spacing=14)
        text(image, (1465, 485), "本地程序按多个大小\n在页面找相似图形", 25, MUTED, False, spacing=14)
        rect(image, (1180, 650, 1815, 800), BLUE_PALE, None, 14)
        text(image, (1210, 683), "形状命中  +  模板命中", 31, BLUE, True)
        text(image, (1210, 740), "同一处互证，才成为图元候选", 25, INK)
    elif t < 10.8:
        text(image, (1180, 230), "③ 本机识字读标签", 32, GREEN, True)
        text(image, (1180, 320), "MLVR303-3A-TR17", 38, INK, True)
        text(image, (1180, 390), "3150 kVA", 44, GREEN, True)
        rect(image, (1180, 500, 1815, 690), GREEN_PALE, None, 14)
        text(image, (1210, 535), "设备编号和容量\n都回指到这一小块原图", 30, INK, True, spacing=18)
        text(image, (1180, 760), "仍是候选，尚未人工确认", 26, AMBER, True)
    else:
        text(image, (1180, 230), "断路器有不同做法", 32, RED, True)
        text(image, (1180, 320), "× 太小，不做模板", 36, INK, True)
        text(image, (1180, 405), "改由本机识字\n读旁边的 KB 编号作旁证", 29, MUTED, False, spacing=16)
        rect(image, (1180, 580, 1815, 755), RED_PALE, None, 14)
        text(image, (1210, 617), "形状：×\n旁证：KB2", 34, RED, True, spacing=20)
        text(image, (1180, 820), "识别方法不同，证据要求不变", 25, INK, True)
    return image


def scene_rules(a, t):
    image = base("04  规则与候选", "机器整理候选，人保留决定权", "先做硬校验；证据不够时，输出资料缺口，而不是编一个结论。")
    # Candidate side, read directly from the real exported CSV.
    rect(image, (65, 205, 965, 900), WHITE, LINE, 20)
    text(image, (100, 235), "设备材料候选清单", 34, GREEN, True)
    chip(image, (760, 230), "待确认", AMBER, AMBER_PALE, 23)
    for i, item in enumerate(a.items):
        start = 1.0 + i * .55
        if t < start:
            continue
        y = 315 + i * 120
        rect(image, (100, y, 930, y + 100), "#fbfcf9", LINE, 12)
        text(image, (125, y + 13), "变压器", 26, GREEN, True)
        text(image, (270, y + 12), item["tag"], 27, INK, True)
        text(image, (270, y + 55), "3150 kVA · 1 台 · 第 17 页" if i < 2 else "3150 kVA · 1 台 · 第 22 页", 22, MUTED)
        chip(image, (795, y + 27), "候选", AMBER, AMBER_PALE, 20)
    text(image, (105, 823), "四条均已读对标签；仍不是签认清单。", 24, MUTED)

    # Actual ELEC-02 missing-information results.
    rect(image, (995, 205, 1855, 900), WHITE, LINE, 20)
    text(image, (1030, 235), "审图问题单", 34, RED, True)
    chip(image, (1630, 230), "资料不足", RED, RED_PALE, 23)
    names = ["UPS 怎么分组、怎么编号", "电子信息设备回路属于哪组", "正常／测试负荷怎么标识"]
    for i, name in enumerate(names):
        if t < 3.4 + i * .6:
            continue
        y = 330 + i * 130
        circle(image, (1055, y + 24), 19, RED_PALE, RED, 2)
        text(image, (1055, y + 23), str(i + 1), 20, RED, True, anchor="mm")
        text(image, (1095, y), name, 28, INK, True)
        action = a.rule["missing"][i]["required_action"]
        text(image, (1095, y + 50), action, 22, MUTED)
    rect(image, (1030, 746, 1820, 855), RED_PALE, None, 12)
    text(image, (1060, 773), "没有足够资料，就只写“资料不足”。", 28, RED, True)
    return image


def workbench_placeholder():
    image = Image.new("RGB", (W, H), GREEN_DARK)
    text(image, (W / 2, H / 2 - 40), "真实工作台截帧尚未生成", 48, WHITE, True, anchor="mm")
    text(image, (W / 2, H / 2 + 40), "先运行 capture_workbench.py", 28, "#b8d8ca", anchor="mm")
    return image


def scene_workbench(a, t):
    stages, meta = a.workbench
    if len(stages) != 6:
        return workbench_placeholder()
    # Timing: overview → item tab → selected → located → accepted → audit.
    cuts = [0.0, 2.2, 5.0, 8.2, 13.0, 16.5]
    index = max(i for i, start in enumerate(cuts) if t >= start)
    name, shot = stages[index]
    image = shot.copy().resize((W, H), Image.Resampling.LANCZOS) if shot.size != (W, H) else shot.copy()
    # Plain-language caption band doubles as a clear disclosure that acceptance is a demo action.
    layer, draw = overlay(image)
    draw.rectangle((0, 942, W, H), fill=(13, 43, 35, 244))
    image = composite(image, layer)
    captions = [
        "真实工作台：左选页面，中间看证据，右边处理清单和问题单。",
        "打开设备材料清单，选择一条变压器候选。",
        "点候选后，原图对应位置出现高亮。",
        "整页定位并放大到元件；看到的不是孤立的一行文字。",
        "点击“接受”只是演示人工操作，不代表项目验收。",
        "审计记录新增一行：谁、何时、对哪条候选做了什么。",
    ]
    text(image, (55, 960), captions[index], 29, WHITE)
    text(image, (55, 1007), "05  人工复核 · 真实界面操作", 20, "#9ed7c0", True)
    # Cursor coordinates are captured from the browser, so the motion follows real controls.
    points = meta.get("points", {})
    point_name = [None, "items_tab", "candidate", "candidate", "accept", None][index]
    if point_name and point_name in points:
        point = points[point_name]
        sx, sy = point["x"] * W / shot.width, point["y"] * H / shot.height
        local = t - cuts[index]
        if index in (1, 2, 3):
            start = (W * .74, H * .50)
        else:
            start = (W * .74, H * .58)
        p = ramp(local, .25, .8)
        xy = (start[0] + (sx - start[0]) * p, start[1] + (sy - start[1]) * p)
        cursor(image, xy, 1.15)
        if .95 < local < 1.45:
            circle(image, (sx, sy), int(24 + (local - .95) * 35), None, "#f4c64f", 4)
    return image


def output_table(image, a, t):
    text(image, (70, 40), "AIDC-REVIEW  /  06  输出", 21, GREEN, True)
    text(image, (70, 82), "清单与问题单，都能回到原图", 47, INK, True)
    rect(image, (65, 175, 1230, 900), WHITE, LINE, 20)
    text(image, (100, 205), "设备材料候选清单", 33, GREEN, True)
    headers = [(105, "设备"), (275, "设备编号"), (720, "容量"), (900, "数量"), (1030, "状态")]
    for x, value in headers:
        text(image, (x, 272), value, 22, MUTED, True)
    line(image, [(100, 315), (1195, 315)], LINE, 2)
    for i, item in enumerate(a.items):
        y = 340 + i * 102
        if i == 0:
            rect(image, (90, y - 10, 1205, y + 76), GREEN_PALE, GREEN, 12, 2)
        text(image, (105, y), "变压器", 25, INK, True)
        text(image, (275, y), item["tag"], 26, GREEN if i == 0 else INK, True)
        text(image, (720, y + 2), "3150 kVA", 23, INK)
        text(image, (915, y + 2), "1 台", 23, INK)
        text(image, (1030, y + 2), "待确认", 23, AMBER, True)
        text(image, (275, y + 44), "第 17 页 · 可点回原图" if i < 2 else "第 22 页 · 可点回原图", 20, MUTED)
    rect(image, (100, 780, 1195, 860), GREEN_PALE, None, 12)
    text(image, (125, 801), "点设备编号  →  原图高亮并放大到证据", 28, GREEN, True)

    rect(image, (1260, 175, 1855, 560), WHITE, LINE, 20)
    text(image, (1290, 205), "审图问题单", 32, RED, True)
    text(image, (1290, 267), "资料不足 · 需要补件", 25, RED, True)
    for i, value in enumerate(["UPS 分组与编号", "电子信息设备回路归属", "正常／测试负荷标识"]):
        text(image, (1295, 330 + i * 61), f"{i + 1}. {value}", 25, INK)
    rect(image, (1260, 590, 1855, 900), WHITE, LINE, 20)
    paste_contain(image, a.transformer_tag, (1280, 610, 1835, 840), WHITE)
    text(image, (1290, 850), "真实证据：编号、容量和符号同处可见", 21, MUTED)


def scene_output(a, t):
    if t < 11.0:
        image = Image.new("RGB", (W, H), PAPER)
        output_table(image, a, t)
        return image
    image = Image.new("RGB", (W, H), GREEN_DARK)
    text(image, (90, 70), "最后，把边界说清楚", 48, WHITE, True)
    text(image, (92, 142), "这不是自动签字，也不是已经验收过的生产系统。", 28, "#b9d9cc")
    cards = [
        ("都是候选", "机器输出不等于设备结论"),
        ("未逐框核对", "不能据此宣称识别准确率"),
        ("人工门未过", "最终清单仍需工程师确认"),
        ("联网看图本轮未参与", "本次清单整理未再调用外部模型"),
    ]
    for i, (title_value, note) in enumerate(cards):
        x = 90 + (i % 2) * 890
        y = 225 + (i // 2) * 230
        rect(image, (x, y, x + 850, y + 190), "#1c5042", "#3b6c5e", 18)
        circle(image, (x + 55, y + 56), 21, "#75d2ae")
        text(image, (x + 55, y + 56), "✓", 23, GREEN_DARK, True, anchor="mm")
        text(image, (x + 100, y + 30), title_value, 34, WHITE, True)
        text(image, (x + 100, y + 96), note, 25, "#c3dfd4")
    text(image, (90, 755), "输入图纸  →  找到证据  →  人工决定", 43, "#8ed9bd", True)
    text(image, (90, 850), "让图纸上的每个结果，都能点回原图。", 52, WHITE, True)
    text(image, (92, 965), "AIDC-REVIEW · 真实运行产物演示", 23, "#a8c7ba")
    return image


SCENE_FUNCTIONS = [scene_input, scene_routes, scene_symbols, scene_rules, scene_workbench, scene_output]


def render(a, t):
    index = min(len(SCENES) - 1, max(0, next((i for i in range(len(SCENES)) if t < STARTS[i] + SCENES[i][1]), len(SCENES) - 1)))
    local = t - STARTS[index]
    image = SCENE_FUNCTIONS[index](a, local)
    # Gentle crossfade between chapters, without adding audio or altering evidence images.
    fade_duration = .35
    if index > 0 and local < fade_duration:
        previous_index = index - 1
        previous = SCENE_FUNCTIONS[previous_index](a, SCENES[previous_index][1] - .001)
        image = Image.blend(previous, image, ease(local / fade_duration))
    elif index < len(SCENES) - 1 and SCENES[index][1] - local < fade_duration:
        # The next scene is introduced only after this scene's full display time.
        pass
    if index != 4 and not (index == 0 and local < 2.8) and not (index == 5 and local >= 11.0):
        subtitle(image, SCENES[index][2], index)
    return image


def save_storyboard(a):
    folder = CACHE / "storyboard"
    folder.mkdir(parents=True, exist_ok=True)
    times = [6.8, 20.0, 33.0, 52.0, 70.0, 84.0, 96.0]
    paths = []
    for i, t in enumerate(times, 1):
        path = folder / f"{i:02d}-{t:05.1f}s.jpg"
        render(a, t).save(path, quality=91, subsampling=0)
        paths.append(path)
        print(path)
    # A compact contact sheet for quick review.
    thumbs = []
    for path in paths:
        im = Image.open(path)
        im.thumbnail((640, 360), Image.Resampling.LANCZOS)
        thumbs.append(im)
    sheet = Image.new("RGB", (1280, math.ceil(len(thumbs) / 2) * 360), PAPER)
    for i, im in enumerate(thumbs):
        sheet.paste(im, ((i % 2) * 640, (i // 2) * 360))
    sheet_path = folder / "contact-sheet.jpg"
    sheet.save(sheet_path, quality=90)
    print(sheet_path)


def encode(a, output, crf=20, preset="medium"):
    if len(a.workbench[0]) != 6:
        raise RuntimeError("Missing real workbench frames. Run capture_workbench.py after the locator feature is merged.")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required: sudo apt-get install -y ffmpeg")
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        ffmpeg, "-hide_banner", "-loglevel", "warning", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s:v", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-an", "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-metadata", "title=AIDC Review 输入到输出演示",
        str(output),
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    frames = round(TOTAL * FPS)
    try:
        for frame_index in range(frames):
            t = frame_index / FPS
            frame = render(a, t)
            process.stdin.write(np.asarray(frame, dtype=np.uint8).tobytes())
            if frame_index % 150 == 0:
                print(f"frame {frame_index}/{frames}  {t:5.1f}/{TOTAL:.0f}s", flush=True)
    except BrokenPipeError:
        pass
    finally:
        if process.stdin:
            process.stdin.close()
    code = process.wait()
    if code:
        raise RuntimeError(f"ffmpeg failed with exit status {code}")
    if output.stat().st_size > 60_000_000:
        raise RuntimeError(f"Video exceeds 60 MB: {output.stat().st_size}")
    print(json.dumps({"output": str(output), "seconds": TOTAL, "frames": frames, "bytes": output.stat().st_size}, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--storyboard", action="store_true", help="write review frames under .cache instead of encoding video")
    parser.add_argument("--crf", type=int, default=20)
    parser.add_argument("--preset", default="medium")
    args = parser.parse_args()
    assets = Assets()
    if args.storyboard:
        save_storyboard(assets)
    else:
        encode(assets, args.output, args.crf, args.preset)


if __name__ == "__main__":
    main()
