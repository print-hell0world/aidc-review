#!/usr/bin/env python3
"""Build a seven-screen, plain-language, offline briefing for aidc-review.

This reads only existing real crops from the earlier explainer and the development-page
run artifacts. The old explainer and its generator are not modified.
"""
from __future__ import annotations

import base64
import io
import json
import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path

from PIL import Image, ImageDraw

import importlib.util

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent
OLD_SCRIPT = ASSETS / "explainer-2026-12-08" / "generate_explainer.py"
OUTPUT = ASSETS / "agent-brief-2026-12-09.html"
MAX_BYTES = 3_000_000
WORKBENCH_CLIP = ASSETS / "demo" / "aidc-review-workbench-clip-2026-12-10.mp4"

spec = importlib.util.spec_from_file_location("explainer_assets", OLD_SCRIPT)
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
BUILDER = old.Builder()
FONT_BYTES = old.FONT_BYTES


def font(size: int):
    return old.ImageFont.truetype(io.BytesIO(FONT_BYTES), size=size)


def text(draw, xy, value, size=28, fill="#172521"):
    draw.text(xy, value, font=font(size), fill=fill)


def contain(image: Image.Image, size, background="#ffffff"):
    image = image.convert("RGB").copy()
    image.thumbnail(size, Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", size, background)
    canvas.paste(image, ((size[0] - image.width) // 2, (size[1] - image.height) // 2))
    return canvas


def jpeg(image: Image.Image, max_bytes=210_000):
    image = image.convert("RGB")
    if image.width > 1600:
        image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    for quality in (82, 76, 70, 64, 58, 52):
        buf = io.BytesIO()
        image.save(buf, "JPEG", quality=quality, optimize=True, progressive=True, subsampling=2)
        if buf.tell() <= max_bytes:
            return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    raise RuntimeError("could not fit image budget")


def showcase(index: int):
    """Use the actual red-boxed crop but remove the old file-name header."""
    path = ASSETS / "explainer-2026-12-08" / f"05-showcase-{index:02d}.jpg"
    image = Image.open(path).convert("RGB")
    return image.crop((0, 85, image.width, image.height))


def route_failures():
    """One image with three real failures and only plain-language annotations."""
    canvas = Image.new("RGB", (1500, 660), "#f5f3ed")
    draw = ImageDraw.Draw(canvas)
    titles = [
        "直接拆文件｜图上清楚，拆字乱码",
        "本机识字｜同一小块，左错右对",
        "联网看图｜编出别的项目名",
    ]
    notes = [
        "文件里有字，不等于字能读",
        "位置和清晰度都要选对",
        "说得像，也不等于图上真有",
    ]
    for i, title in enumerate(titles):
        x = 20 + i * 495
        draw.rounded_rectangle((x, 20, x + 465, 635), radius=16, fill="#ffffff", outline="#d5ddd7", width=2)
        text(draw, (x + 18, 40), title, 24, ["#a9433b", "#087a5b", "#a9433b"][i])
        # Source page of each real case, on its own row below the tallest image so nothing overlaps.
        page = ["3D强电专业图纸 P08", "3D强电专业图纸 P17", "3D强电专业图纸 P17"][i]
        tw = draw.textlength(page, font=font(19))
        draw.rounded_rectangle((x + 18, 536, x + 18 + tw + 20, 570), radius=6, fill="#e9efeb")
        text(draw, (x + 28, 541), page, 19, "#41534b")
        text(draw, (x + 18, 590), notes[i], 23, "#5d6a65")

    # Real page-8 title block: readable to a person, garbled in the file's text layer.
    p8 = Image.open(old.TITLE / "p008-dpi288-rot90.png").convert("RGB")
    crop = (int(p8.width * .735), int(p8.height * .635), int(p8.width * .975), int(p8.height * .96))
    native = contain(p8.crop(crop), (425, 405), "#ffffff")
    canvas.paste(native, (40, 115))
    draw.rectangle((38, 113, 468, 523), outline="#a9433b", width=3)

    # Real OCR crops with the original evidence boxes, but no technical acronym labels.
    low = contain(BUILDER.fixed_detail_panel(150), (425, 175), "#ffffff")
    high = contain(BUILDER.fixed_detail_panel(288), (425, 175), "#ffffff")
    canvas.paste(low, (535, 120))
    canvas.paste(high, (535, 325))
    text(draw, (548, 92), "较低清晰度：右侧读错", 21, "#a9433b")
    text(draw, (548, 297), "较高清晰度：两个都读对", 21, "#087a5b")

    # Real page-17 title block and the actual wrong model output.
    glm = contain(BUILDER.title_crop(), (405, 320), "#ffffff")
    canvas.paste(glm, (1060, 195))
    draw.rounded_rectangle((1045, 105, 1465, 175), radius=10, fill="#fff2ef", outline="#a9433b", width=2)
    text(draw, (1060, 120), "模型错写：OC19 / DYG-002", 23, "#a9433b")
    draw.line((1250, 175, 1250, 205), fill="#a9433b", width=4)
    draw.polygon(((1243, 199), (1257, 199), (1250, 210)), fill="#a9433b")
    return jpeg(canvas, 230_000)


def workbench_poster():
    """First frame of the clip, so the printed deck still shows the workbench."""
    frame = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(WORKBENCH_CLIP), "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
        check=True, capture_output=True,
    ).stdout
    return jpeg(Image.open(io.BytesIO(frame)).convert("RGB"), 150_000)


def template_scales():
    """Show the actual eight scale ratios used by the local template matcher."""
    source = Image.open(old.RUNS / "symbols" / "round-3-full" / "transformer-template.png").convert("RGB")
    ratios = (0.35, 0.5, 0.65, 0.85, 0.95, 1.0, 1.05, 1.15)
    canvas = Image.new("RGB", (1400, 500), "#f5f3ed")
    draw = ImageDraw.Draw(canvas)
    base = source.resize((round(source.width * 150 / source.height), 150), Image.Resampling.LANCZOS)
    for i, ratio in enumerate(ratios):
        x = 20 + (i % 4) * 345
        y = 15 + (i // 4) * 245
        draw.rounded_rectangle((x, y, x + 325, y + 220), radius=12, fill="#ffffff", outline="#c9d6cd", width=2)
        tile = base.resize((max(1, round(base.width * ratio)), max(1, round(base.height * ratio))), Image.Resampling.LANCZOS)
        canvas.paste(tile, (x + (325 - tile.width) // 2, y + 12 + (165 - tile.height) // 2))
        text(draw, (x + 135, y + 185), f"{ratio:g}×", 23, "#087a5b")
    return jpeg(canvas, 180_000)


class SlideText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = 0
        self.current = None
        self.texts = {}
        self.titles = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("style", "script"):
            self.skip += 1
        if tag == "section" and attrs.get("id", "").startswith("slide-"):
            self.current = attrs["id"]
            self.texts[self.current] = []
        if not self.skip and self.current and tag == "h2" and "title" not in self.titles:
            self.titles[self.current] = self.texts[self.current]
            self.titles[self.current + ":in_h2"] = True

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self.skip = max(0, self.skip - 1)
        if tag == "section":
            self.current = None
        if tag == "h2" and self.current:
            self.titles[self.current + ":in_h2"] = False

    def handle_data(self, data):
        if not self.skip and self.current:
            self.texts[self.current].append(data)


def build():
    images = {
        "cover": jpeg(Image.open(ASSETS / "explainer-2026-12-08" / "00-page17-overview.jpg"), 180_000),
        "input": jpeg(Image.open(old.ROUND7 / "pages" / "p017-glm.jpg"), 190_000),
        "failures": route_failures(),
        "template_scales": template_scales(),
        "workbench_poster": workbench_poster(),
    }
    evidence = {
        "ups": 1,
        "transformer": 4,
        "breaker": 13,
        "generator": 15,
        "generator_row": 16,
        "transformer_glyph": 12,
    }
    for key, index in evidence.items():
        images[key] = jpeg(showcase(index), 130_000)

    template = r'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>aidc-review｜强电专业清单算量 demo 展示</title>
<style>
@font-face{font-family:"BriefSans";font-style:normal;font-weight:400;font-display:swap;src:url("data:font/woff2;base64,__FONT__") format("woff2")}
:root{--ink:#15241f;--muted:#61716a;--green:#087a5b;--blue:#3167c9;--red:#a9433b;--paper:#f3f2ec;--line:#d8dfd9}
*{box-sizing:border-box}html{scroll-behavior:smooth;background:var(--paper)}html.presentation{scroll-snap-type:y proximity}body{margin:0;color:var(--ink);font-family:"BriefSans","PingFang SC","Microsoft YaHei",sans-serif;font-size:18px;line-height:1.6}button{font:inherit}.controls{position:fixed;z-index:20;top:12px;left:50%;transform:translateX(-50%);display:flex;align-items:center;gap:8px;padding:7px 10px;background:rgba(255,255,255,.94);border:1px solid var(--line);border-radius:999px;box-shadow:0 6px 24px #17351f18;font-size:13px;white-space:nowrap}.controls button{border:1px solid var(--line);background:#fff;border-radius:999px;padding:3px 10px;color:var(--ink);cursor:pointer}.controls button:hover{border-color:var(--green)}.counter{font-variant-numeric:tabular-nums;color:var(--muted);padding:0 4px}.dots{position:fixed;z-index:19;right:15px;top:50%;transform:translateY(-50%);display:grid;gap:9px}.dots button{width:10px;height:10px;padding:0;border:0;border-radius:50%;background:#aab7b0;cursor:pointer}.dots button.active{background:var(--green);transform:scale(1.45)}.slide{min-height:100svh;scroll-snap-align:start;scroll-snap-stop:always;display:flex;align-items:center;justify-content:center;padding:64px 28px 28px}.frame{position:relative;width:min(1180px,calc(100vw - 56px),calc((100svh - 100px) * 1.7778));aspect-ratio:16/9;background:#fff;border:1px solid var(--line);border-radius:22px;box-shadow:0 20px 60px #1b312514;padding:28px 32px;overflow:clip;display:flex;flex-direction:column}.eyebrow{font-size:13px;letter-spacing:.12em;color:var(--green);font-weight:700;margin-bottom:6px}.frame h2{font-size:32px;line-height:1.25;margin:0 0 8px;letter-spacing:-.02em}.lead{font-size:19px;color:var(--muted);margin:0 0 18px}.frame p{margin:8px 0}.big{font-size:24px;line-height:1.5}.note{font-size:15px;color:var(--muted)}.conclusion{border-left:4px solid var(--green);background:#eef7f1;border-radius:8px;padding:11px 16px;font-size:20px;margin-top:14px}.warning{border-left-color:var(--red);background:#fff1ed}.image{width:100%;height:100%;object-fit:contain;display:block;border-radius:12px;background:#fafbf8}.caption{font-size:14px;color:var(--muted);margin-top:7px}.figure{display:flex;flex-direction:column;min-width:0;position:relative}.page-tag{position:absolute;z-index:2;top:8px;left:8px;padding:2px 9px;border-radius:999px;background:rgba(21,36,31,.82);color:#fff;font-size:12px;line-height:1.5;letter-spacing:.02em;white-space:nowrap;pointer-events:none}.candidate{position:relative}.candidate .page-tag{top:6px;left:6px;font-size:11px;padding:1px 7px}.cover-tag{z-index:3;top:auto;right:36px;bottom:24px;left:auto;background:rgba(13,42,35,.78);color:#d8eee3;border:1px solid #ffffff44}.cover{padding:0;background:#102c25}.cover img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:.28;filter:saturate(.7)}.cover:after{content:"";position:absolute;inset:0;background:linear-gradient(90deg,#0d2a23f2 0%,#0d2a23c8 48%,#0d2a2338 100%)}.cover-content{position:relative;z-index:2;width:64%;padding:26px 20px;color:#fff}.cover h1{font-size:clamp(34px,5.6vh,52px);line-height:1.13;margin:0 0 22px;letter-spacing:-.035em;white-space:nowrap}.cover .big{color:#e5f2ec;max-width:620px;font-size:clamp(18px,2.8vh,24px)}.cover .small{position:absolute;z-index:2;bottom:24px;left:52px;color:#bad4c9;font-size:14px}.video-panel{flex:1;min-height:0;display:flex;flex-direction:column}.video-panel .figure{flex:1;min-height:0;position:relative}.video-panel video{width:100%;height:100%;object-fit:contain;display:block;border-radius:12px;background:#0b1f19}.video-panel .poster{display:none;position:absolute;inset:0}.video-foot{display:flex;align-items:center;justify-content:space-between;gap:16px;margin-top:10px}.video-foot .caption{margin:0}.two-col{display:grid;grid-template-columns:1.45fr 1fr;gap:22px;flex:1;min-height:0}.two-col>*{min-height:0}.two-col.equal{grid-template-columns:1fr 1fr}.two-col.equal>div{display:flex;flex-direction:column}.panel{border:1px solid var(--line);border-radius:14px;padding:16px;background:#fbfcf9;min-width:0}.panel h3{font-size:20px;margin:0 0 10px}.input-panel{display:flex;flex-direction:column}.input-panel .figure{flex:1;min-height:0}.figure>img{height:100%;min-height:0}.showcase{flex:1 1 0;min-height:0}.showcase .candidate{display:flex;flex-direction:column;min-height:0}.showcase .candidate img{flex:1;min-height:0;height:auto}.showcase .candidate .card-text{min-height:0}.showcase .card-text{flex:none}.two-col.fill{flex:1.15 1 0;min-height:0}.two-col.fill>table{align-self:start;flex:none}.input-points{display:grid;gap:10px;align-content:start}.point{padding:13px;border-radius:10px;background:#eef5f0}.point b{display:block;color:var(--green)}.candidate-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.candidate{border:1px solid var(--line);border-radius:11px;overflow:hidden;background:#fff;cursor:pointer}.candidate:hover{border-color:var(--green)}.candidate:focus{outline:3px solid #8ed9bd;outline-offset:2px}.lightbox{position:fixed;inset:0;z-index:100;background:#07140edb;display:grid;place-items:center;padding:24px}.lightbox[hidden]{display:none}.lightbox img{max-width:92vw;max-height:82vh;object-fit:contain;background:#fff;border-radius:12px}.lightbox p{color:#fff;text-align:center}.lightbox button{position:fixed;top:18px;right:18px;border:1px solid #ffffff66;background:#102c25;color:#fff;border-radius:999px;padding:6px 14px;cursor:pointer}.candidate img{width:100%;height:clamp(64px,15vh,118px);object-fit:contain;background:#fafbf8}.candidate .card-text{padding:7px 10px;font-size:13px;line-height:1.4}.candidate b{font-size:15px;color:var(--green)}.candidate code{font-family:inherit;font-weight:700}.issue-panel{display:flex;flex-direction:column;gap:clamp(6px,1.4vh,12px)}.zero{font-size:clamp(22px,4.4vh,32px);color:var(--green);font-weight:700}.issue-panel ul{padding-left:20px;margin:5px 0}.issue-panel li{margin:7px 0}.route{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:center}.route-row{display:flex;align-items:center;gap:8px}.route-node{flex:1;min-width:0;border:2px solid var(--line);border-radius:14px;padding:16px 10px;text-align:center;background:#fbfcf9}.route-node b{display:block;font-size:20px;margin-bottom:5px}.route-node span{font-size:14px;color:var(--muted)}.route-node.green{border-color:var(--green);background:#eef7f1}.route-arrow{font-size:25px;color:#7c8d84}.route-lanes{display:flex;flex:2;gap:6px}.route-lanes .route-node{padding:14px 6px}.route-lanes b{font-size:17px}.route-foot{display:flex;justify-content:space-between;gap:12px;margin-top:22px}.route-foot .point{flex:1;text-align:center}.failures{display:flex;flex-direction:column;flex:1;min-height:0}.failures .figure{flex:1;min-height:0}.showcase{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}.showcase .candidate img{height:clamp(96px,17vh,180px)}.showcase .card-text{font-size:14px;min-height:56px}.count-table{width:100%;border-collapse:collapse;margin-top:8px;font-size:16px}.count-table th,.count-table td{padding:6px 12px;border-bottom:1px solid var(--line);text-align:left}.count-table th{color:var(--muted);font-weight:400}.count-table td:last-child{text-align:right;font-weight:700}.count-table .total td{font-size:19px;color:var(--green);border-bottom:0}.next{display:grid;grid-template-columns:1fr 1fr 1fr;gap:16px;margin-top:26px}.next-card{position:relative;border:2px solid var(--line);border-radius:16px;padding:22px 18px;background:#fbfcf9;min-height:230px}.next-card .num{display:inline-grid;place-items:center;width:38px;height:38px;border-radius:50%;background:var(--green);color:#fff;font-size:20px;margin-bottom:14px}.next-card h3{font-size:23px;margin:0 0 10px}.next-card p{font-size:16px;color:var(--muted)}.next-arrow{align-self:center;font-size:28px;color:#82928a}.next-wrap{display:grid;grid-template-columns:1fr 30px 1fr 30px 1fr;align-items:center}.footer-note{margin-top:22px;text-align:center;color:var(--muted)}@media(max-height:760px) and (min-width:901px){.frame{padding:20px 32px;overflow:auto}.frame h2{font-size:28px}.lead{font-size:17px;margin-bottom:12px}.eyebrow{margin-bottom:4px}}
@media(max-width:900px){.frame{display:block}.cover h1{white-space:normal;font-size:39px}.two-col,.route,.failures,.video-panel{flex:none}.controls{top:8px;font-size:12px}.controls .hint{display:none}.dots{display:none}.slide{padding:58px 10px 16px;min-height:100svh}.frame{width:100%;aspect-ratio:auto;min-height:calc(100svh - 74px);padding:20px 18px;border-radius:16px}.frame h2{font-size:27px}.lead{font-size:17px}.cover h1{font-size:39px}.cover-content{width:85%;padding:10px}.cover .small{left:32px}.two-col,.two-col.equal{grid-template-columns:1fr;height:auto}.input-panel .figure{min-height:340px}.candidate-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.candidate img{height:140px}.route{height:auto}.route-row{flex-direction:column}.route-node{width:100%}.route-arrow{transform:rotate(90deg)}.route-lanes{width:100%}.route-foot{flex-direction:column}.failures{height:auto}.failures .figure{min-height:300px}.video-panel{height:auto}.video-panel .figure{min-height:0}.video-panel video{aspect-ratio:16/9}.video-foot{flex-direction:column;align-items:flex-start;gap:4px}.video-foot .source{display:none}.showcase{grid-template-columns:repeat(2,1fr)}.showcase .candidate img{height:160px}.next-wrap{grid-template-columns:1fr}.next-arrow{transform:rotate(90deg);text-align:center}.next-card{min-height:0}.next{gap:10px}.big{font-size:21px}}
@media print{html,body{background:#fff}.controls,.dots{display:none}.slide{min-height:0;padding:0;page-break-after:always}.frame{width:100%;height:100vh;aspect-ratio:16/9;box-shadow:none;border:0;border-radius:0;overflow:hidden}.video-panel video{display:none}.video-panel .poster{display:block}.video-foot .source{display:none}.video-foot{margin-top:0}.video-foot .caption{margin-top:7px}.cover{padding:0}.next-card{break-inside:avoid}}
</style>
</head>
<body class="presentation">
<nav class="controls" aria-label="翻页控制"><button id="prev" aria-label="上一屏">←</button><span class="counter"><span id="current">1</span> / <span id="total">10</span></span><button id="next" aria-label="下一屏">→</button><button id="mode">滚动阅读</button><span class="hint">方向键 / 滚轮</span></nav>
<nav class="dots" aria-label="屏导航"></nav>
<main id="deck">
<section class="slide" id="slide-1" data-title="这是什么" aria-label="第 1 屏：这是什么" tabindex="-1">
  <div class="frame cover">
    <img src="__COVER__" alt="第 17 页真实图纸与设备、图签的放大证据"><span class="page-tag cover-tag">3D强电专业图纸 P17</span>
    <div class="cover-content"><h1>强电专业清单算量 demo 展示</h1><p class="big">这是给工程师用的审图助手：从厚厚一份图纸里，整理设备材料候选和需要人看的疑点。</p></div>
    <div class="small">不是让 AI 签字，而是让 AI 找证据、人来做决定。</div>
  </div>
</section>
<section class="slide" id="slide-2" data-title="输入是什么" aria-label="第 2 屏：输入是什么" tabindex="-1">
  <div class="frame"><div class="eyebrow">02 · 输入</div><h2>输入为 PDF 图纸</h2><p class="lead">这一页是真实的供电系统图。小字、符号、图签，都可能在后续用到。</p>
    <div class="two-col"><div class="panel input-panel"><h3>真实一页</h3><div class="figure"><span class="page-tag">3D强电专业图纸 P17</span><img class="image" src="__INPUT__" alt="第 17 页真实供电系统图"></div><div class="caption">图纸来自公开资料；程序按页读取，不靠人去翻找这一页。</div></div>
    <div class="input-points"><div class="point"><b>看文字</b>设备编号、容量、图号、图名。</div><div class="point"><b>看符号</b>变压器、发电机、断路器、UPS 的图形。</div><div class="point"><b>留位置</b>读到什么，都要能回到原图那一处。</div></div></div>
  </div>
</section>
<section class="slide" id="slide-3" data-title="输出是什么" aria-label="第 3 屏：输出是什么" tabindex="-1">
  <div class="frame"><div class="eyebrow">03 · 输出</div><h2>设备材料候选清单 + 审图问题单</h2><p class="lead">证据图均出自 3D强电专业图纸；文字标签由“本机识字”读出。</p>
    <div class="two-col"><div><div class="candidate-grid">
      <article class="candidate"><span class="page-tag">图纸 P17</span><img src="__TRANSFORMER__" alt="第 17 页变压器标签的真实证据框"><div class="card-text"><b>变压器</b><br><code>MLVR303-3A-TR17</code><br>3150 千伏安</div></article>
      <article class="candidate"><span class="page-tag">图纸 P17</span><img src="__BREAKER__" alt="第 17 页断路器标记的真实证据框"><div class="card-text"><b>断路器</b><br>导线上的“×”记号<br>旁有 KB2 标签</div></article>
      <article class="candidate"><span class="page-tag">图纸 P22</span><img src="__GENERATOR__" alt="第 22 页发电机图元的真实证据框"><div class="card-text"><b>发电机</b><br>环内含 1800 千瓦</div></article>
      <article class="candidate"><span class="page-tag">图纸 P17</span><img src="__UPS__" alt="第 17 页 UPS 图元的真实证据框"><div class="card-text"><b>UPS（不间断电源）</b><br>600 千伏安图元</div></article>
    </div><p class="note">候选，非签认清单；点图放大。</p></div>
    <aside class="panel issue-panel"><h3>审图问题单</h3><div class="zero">目前没有已确认的问题</div><p>三项资料不足，需补件：</p><ul><li>UPS 怎么分组、怎么编号</li><li>电子信息设备回路属于哪组</li><li>正常负荷和测试负荷怎么标识</li></ul><p class="note">资料不足就明说，不能猜“符合”或“不符合”。</p></aside></div>
  </div>
</section>
<section class="slide" id="slide-4" data-title="三条读图路" aria-label="第 4 屏：三条读图路" tabindex="-1">
  <div class="frame"><div class="eyebrow">04 · 三条读图路</div><h2>同一份图，三种看法</h2><p class="lead">上游先把文字、线条和位置拿出来，不直接给设备结论。</p>
    <div class="route"><div class="route-row"><div class="route-node green"><b>PDF 图纸</b><span>同一页</span></div><span class="route-arrow">→</span><div class="route-lanes"><div class="route-node"><b>直接拆文件</b><span>取现成的字和线</span></div><div class="route-node"><b>本机识字</b><span>把页面当照片读</span></div><div class="route-node"><b>联网看图</b><span>请外部模型补候选</span></div></div><span class="route-arrow">→</span><div class="route-node green"><b>文字、线条、位置</b><span>留给下一步核对</span></div></div>
    <div class="route-foot"><div class="point"><b>不是三种设备结论</b>它们只是三种读图方式。</div><div class="point"><b>联网看图这次未参与</b>到目前也没有贡献过一条有效条目。</div></div></div>
  </div>
</section>
<section class="slide" id="slide-5" data-title="为什么三路并行" aria-label="第 5 屏：为什么三路并行" tabindex="-1">
  <div class="frame"><div class="eyebrow">05 · 路线对比</div><h2>三条路都会翻车，所以不能只信一条</h2><p class="lead">下面都是实际发生过的错误，不是虚构示例。</p>
    <div class="failures"><div class="figure"><img class="image" src="__FAILURES__" alt="第 8 页图签直接拆文件乱码、第 17 页本机识字切小块后读对、联网模型编造项目名的真实对照，每个案例各标来源页码"></div><div class="conclusion"><b>没有一条单独可靠。</b>所以三路并行找候选，再用固定规则和人工确认把住最后两关。</div></div>
  </div>
</section>
<section class="slide" id="slide-6" data-title="认出符号" aria-label="第 6 屏：认出符号" tabindex="-1">
  <div class="frame"><div class="eyebrow">06 · 认出符号</div><h2>形状 + 模板，两种方法在同一处互证</h2><p class="lead">这是“直接拆文件”之后的下一步，不是另外两条读图路。</p>
    <div class="two-col equal"><div class="panel input-panel"><h3>① 看形状特征</h3><div class="figure"><span class="page-tag">3D强电专业图纸 P17</span><img class="image" src="__TRANSFORMER_GLYPH__" alt="第 17 页变压器的圆对形状"></div><p>程序找外框、圆、环、“×”等图形特征，先找到可能的图元。</p></div><div class="panel input-panel"><h3>② 拿标准小图找相似</h3><div class="figure"><span class="page-tag">3D强电专业图纸 P17</span><img class="image" src="__UPS__" alt="第 17 页用作相似比对的真实图元"></div><p class="note">（该页原图为横放版式）</p><p>本地程序做模板匹配，在同一位置找相似图形，印证第一种方法。</p></div></div>
    <div class="conclusion"><b>断路器例外：</b>“×”太小，不做模板；改用“本机识字”读旁边的编号来印证。</div>
  </div>
</section>
<section class="slide" id="slide-7" data-title="模板从哪来" aria-label="第 7 屏：模板从哪来" tabindex="-1">
  <div class="frame"><div class="eyebrow">07 · 模板从哪来</div><h2>模板不是学出来的，是人挑的标准小图</h2><p class="lead">工程师从同一本图纸的练习页挑一个标准图元，切下来当样子。</p>
    <div class="two-col"><div class="panel input-panel"><h3>同一样例，按 8 个缩放档去比对</h3><div class="figure"><span class="page-tag">3D强电专业图纸 P17</span><img class="image" src="__TEMPLATE_SCALES__" alt="第 17 页同一真实变压器图元按八个缩放档排列"></div><div class="caption">样例取自这一页；本地程序在页面上找相似图形，不是训练了一个新模型。</div></div>
    <div class="input-points"><div class="point"><b>样例来自人</b>先挑一个画得标准的图元。</div><div class="point"><b>大小多试几档</b>同一张小图按 8 种大小去找。</div><div class="point"><b>硬局限</b>换版式、换一卷、画法变了，就要重新挑样例。</div><div class="point warning"><b>所以只能当旁证</b>不能像规则一样到处套用。</div></div></div>
  </div>
</section>
<section class="slide" id="slide-8" data-title="采信规则" aria-label="第 8 屏：采信规则" tabindex="-1">
  <div class="frame"><div class="eyebrow">08 · 采信规则</div><h2>不投票、不选赢家</h2><p class="lead">程序先做硬校验，最后由工程师在四道门上拍板。</p>
    <div class="next-wrap"><article class="next-card"><span class="num">1</span><h3>位置无效</h3><p>直接降级，不能当成有效证据。</p></article><span class="next-arrow">→</span><article class="next-card"><span class="num">2</span><h3>同处互证</h3><p>两种方法在同一处都命中才成为候选；只有一种命中，留在底层。</p></article><span class="next-arrow">→</span><article class="next-card"><span class="num">3</span><h3>结果矛盾</h3><p>不同来源的结果对不上时不裁决，原样记成疑点。</p></article></div>
    <div class="next" style="grid-template-columns:1fr;margin-top:14px"><article class="next-card" style="min-height:0"><span class="num">4</span><h3>四道人工门</h3><p>工程师选择接受、修改、驳回或要求补件；每一步都留下记录，机器不能自行放行。</p></article></div>
  </div>
</section>
<section class="slide" id="slide-9" data-title="真实工作台" aria-label="第 9 屏：真实工作台" tabindex="-1">
  <div class="frame"><div class="eyebrow">09 · 真实工作台</div><h2>点候选回到原图，再由人决定</h2><p class="lead">22 秒真实界面录屏：左选页面，中间看证据，右边处理清单和问题单。</p>
    <div class="video-panel"><div class="figure"><span class="page-tag">3D强电专业图纸 P17 · P22</span><video controls muted loop playsinline preload="metadata" src="__WORKBENCH_CLIP__" aria-label="真实工作台录屏：选择变压器候选，原图高亮并定位放大，点击接受后审计记录新增一行"></video><img class="image poster" src="__WORKBENCH_POSTER__" alt=""></div>
    <div class="video-foot"><div class="caption">画面只隐藏了内部编号；点击“接受”只是演示人工操作，不代表项目验收。</div><div class="caption source">素材：demo/aidc-review-workbench-clip-2026-12-10.mp4</div></div></div>
  </div>
</section>
<section class="slide" id="slide-10" data-title="当前结果" aria-label="第 10 屏：当前结果" tabindex="-1">
  <div class="frame"><div class="eyebrow">10 · 当前结果</div><h2>1468 个图元候选，来源都写清楚</h2><p class="lead">来自 3D强电专业图纸 P17–P22；都有真实位置，不是设备台数。</p>
    <div class="showcase">
      <article class="candidate"><span class="page-tag">P17</span><img src="__TRANSFORMER_GLYPH__" alt="第 17 页变压器图元"><div class="card-text"><b>变压器</b><br>圆对 + 相邻标签</div></article>
      <article class="candidate"><span class="page-tag">P22</span><img src="__GENERATOR__" alt="第 22 页发电机图元"><div class="card-text"><b>发电机</b><br>环套环 + 相似图形</div></article>
      <article class="candidate"><span class="page-tag">P17</span><img src="__BREAKER__" alt="第 17 页断路器图元"><div class="card-text"><b>断路器</b><br>“×” + 相邻编号</div></article>
      <article class="candidate"><span class="page-tag">P17</span><img src="__UPS__" alt="第 17 页 UPS 图元"><div class="card-text"><b>UPS</b><br>外框 + 相似图形</div></article>
    </div>
    <div class="two-col equal fill" style="margin-top:10px"><table class="count-table"><thead><tr><th>候选类型</th><th>数量</th></tr></thead><tbody><tr><td>变压器</td><td>82</td></tr><tr><td>发电机</td><td>86</td></tr><tr><td>断路器</td><td>860</td></tr><tr><td>UPS</td><td>440</td></tr><tr class="total"><td>合计</td><td>1468</td></tr></tbody></table><div><p class="note"><b>来源：</b>直接拆文件找矢量形状，本地模板印证；断路器由本机识字读旁编号印证。联网看图未参与，也没有有效条目。</p><p class="note"><b>前提：</b>这套是矢量 PDF（字和线是数据），所以拆文件能当主力；扫描件要另行验证。</p><div class="conclusion warning"><b>都是候选，等人工确认。</b></div></div></div>
  </div>
</section>
</main>
<div class="lightbox" id="lightbox" hidden role="dialog" aria-modal="true" aria-label="原图证据放大"><button id="close-lightbox">关闭</button><img id="lightbox-image" alt="放大的原图证据"><p>点击空白处或按 Esc 关闭</p></div>
<script>
(() => {
  const slides = [...document.querySelectorAll('.slide')];
  const dots = document.querySelector('.dots');
  const counter = document.getElementById('current');
  document.getElementById('total').textContent = slides.length;
  const modeButton = document.getElementById('mode');
  let index = 0;
  let slideMode = true;
  let wheelLocked = false;
  slides.forEach((slide, i) => {
    const dot = document.createElement('button');
    dot.title = `${i + 1}. ${slide.dataset.title}`;
    dot.setAttribute('aria-label', dot.title);
    dot.addEventListener('click', () => go(i));
    dots.appendChild(dot);
  });
  const dotButtons = [...dots.children];
  function go(next) {
    index = Math.max(0, Math.min(slides.length - 1, next));
    slides[index].scrollIntoView({behavior:'smooth', block:'start'});
    update();
  }
  function update() {
    counter.textContent = index + 1;
    dotButtons.forEach((dot, i) => dot.classList.toggle('active', i === index));
    document.getElementById('prev').disabled = index === 0;
    document.getElementById('next').disabled = index === slides.length - 1;
  }
  function setMode(value) {
    slideMode = value;
    document.documentElement.classList.toggle('presentation', value);
    document.body.classList.toggle('presentation', value);
    modeButton.textContent = value ? '滚动阅读' : '幻灯片模式';
  }
  document.getElementById('prev').addEventListener('click', () => go(index - 1));
  document.getElementById('next').addEventListener('click', () => go(index + 1));
  modeButton.addEventListener('click', () => setMode(!slideMode));
  document.addEventListener('keydown', event => {
    if (['ArrowRight','ArrowDown','PageDown',' '].includes(event.key)) { event.preventDefault(); go(index + 1); }
    if (['ArrowLeft','ArrowUp','PageUp'].includes(event.key)) { event.preventDefault(); go(index - 1); }
    if (event.key === 'Home') { event.preventDefault(); go(0); }
    if (event.key === 'End') { event.preventDefault(); go(slides.length - 1); }
  });
  window.addEventListener('wheel', event => {
    if (!slideMode || window.innerWidth <= 900 || wheelLocked || Math.abs(event.deltaY) < 18) return;
    const frame = slides[index].querySelector('.frame');
    if (frame.scrollHeight > frame.clientHeight + 8) return;
    // Let the pointer reach the player's volume/seek controls instead of turning the page.
    if (event.target.closest('video')) return;
    event.preventDefault();
    wheelLocked = true;
    go(index + (event.deltaY > 0 ? 1 : -1));
    setTimeout(() => { wheelLocked = false; }, 650);
  }, {passive:false});
  const observer = new IntersectionObserver(entries => {
    const visible = entries.filter(entry => entry.isIntersecting).sort((a,b) => b.intersectionRatio - a.intersectionRatio)[0];
    if (visible) { index = slides.indexOf(visible.target); update(); }
  }, {threshold:[.45,.65]});
  slides.forEach(slide => observer.observe(slide));
  const lightbox = document.getElementById('lightbox');
  const lightboxImage = document.getElementById('lightbox-image');
  function closeLightbox() { lightbox.hidden = true; }
  document.querySelectorAll('.candidate').forEach(card => {
    card.setAttribute('role', 'button');
    card.tabIndex = 0;
    card.setAttribute('aria-label', '放大这张原图证据');
    function open() { lightboxImage.src = card.querySelector('img').src; lightbox.hidden = false; }
    card.addEventListener('click', open);
    card.addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); event.stopPropagation(); open(); }
    });
  });
  document.getElementById('close-lightbox').addEventListener('click', closeLightbox);
  lightbox.addEventListener('click', event => { if (event.target === lightbox) closeLightbox(); });
  document.addEventListener('keydown', event => { if (event.key === 'Escape') closeLightbox(); });
  setMode(window.innerWidth > 900);
  update();
})();
</script>
</body>
</html>'''
    for key, uri in images.items():
        template = template.replace(f"__{key.upper()}__", uri)
    template = template.replace("__FONT__", base64.b64encode(FONT_BYTES).decode("ascii"))
    # The deck is a single offline file, so the clip is embedded like every image.
    template = template.replace("__WORKBENCH_CLIP__", "data:video/mp4;base64," + base64.b64encode(WORKBENCH_CLIP.read_bytes()).decode("ascii"))
    if re.search(r"__[A-Z_]+__", template):
        raise RuntimeError("unreplaced template marker")
    OUTPUT.write_text(template, encoding="utf-8")

    parser = SlideText()
    parser.feed(template)
    titles = {
        "slide-1": "封面：强电专业清单算量 demo 展示",
        "slide-2": "输入：输入为 PDF 图纸",
        "slide-3": "输出：设备材料候选清单 + 审图问题单",
        "slide-4": "三条读图路：同一份图，三种看法",
        "slide-5": "为什么三路并行：三条路都会翻车",
        "slide-6": "认出符号：形状 + 模板在同一处互证",
        "slide-7": "模板从哪来：人挑标准小图，8 档缩放",
        "slide-8": "采信规则：不投票、不选赢家",
        "slide-9": "真实工作台：点候选回原图，再由人接受",
        "slide-10": "当前结果：1468 个图元候选及来源前提",
    }
    report = {"html": str(OUTPUT), "html_bytes": OUTPUT.stat().st_size, "slides": []}
    for key, title in titles.items():
        visible = re.sub(r"\s+", "", "".join(parser.texts.get(key, [])))
        if len(visible) > 250:
            raise RuntimeError(f"{key} exceeds 250 visible characters: {len(visible)}")
        report["slides"].append({"id": key, "title": title, "characters_no_whitespace": len(visible)})
    if report["html_bytes"] > MAX_BYTES:
        raise RuntimeError(f"HTML too large: {report['html_bytes']}")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    build()
