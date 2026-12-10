#!/usr/bin/env python3
"""Capture six real workbench stages with headless Chromium.

The locator implementation must be committed in main. The original run is copied
into .cache before any click, so accepting a candidate cannot alter .runs.
Browser-only CSS/text cleanup hides internal identifiers and translates statuses;
it adds no application behaviour. The last frame annotates the actual audit.jsonl
entry created by the real Accept click.
"""
from __future__ import annotations

import json
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

import generate_demo as demo

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
RUN = REPO / ".runs/review-2026-12-07"
SOURCE_RUN = RUN / "runs/review-2026-12-07/round-8-equipment"
SOURCE_PAGES = RUN / "runs/review-2026-12-07/round-7/pages"
CACHE = HERE / ".cache"
WORK_RUN = CACHE / "workbench-run"
OUT = CACHE / "workbench"

DEMO_CSS = r"""
/* Hide label information only; every functional area and control stays real. */
#run,.state,.page .small,.card>span.small:not(.muted){display:none!important}
#demo-note{margin-left:auto;font-size:11px;color:#c8e0e8;white-space:nowrap}
header{padding:7px 20px}.warn{padding:4px 20px;font-size:12px}.gates{padding:6px 20px;gap:8px}
.gate{padding:4px;font-size:12px}.gate button{margin-top:2px;padding:2px 7px}
.routes{padding:0 20px 6px}.route{padding:5px;font-size:12px}
.workspace{grid-template-columns:190px minmax(500px,1fr) 430px;gap:10px;padding:0 14px}
.col{min-height:0;padding:8px}.col h3{margin:3px 0 6px}.record{padding:7px}.record p{margin:4px 0}
#viewport{min-height:320px}#stage{will-change:auto!important}.vbar{gap:4px}.vbar button{padding:2px 6px}
.viewer>span.small{font-size:10px}.card{margin-top:4px;font-size:11px}.card p{margin:4px 0}
"""

# One display mapping for all existing English statuses/routes/kinds. Other
# replacements only remove internal coordinate/file wording from existing labels.
DEMO_CLEANER = r"""
window.DISPLAY_MAP = {
  pending:'待确认', accepted:'已接受', rejected:'已驳回', edited:'已修改', needs_info:'需补件',
  completed:'已完成', blocked:'未运行',
  native:'直接拆文件', local_ocr:'本机识字', multimodal:'联网看图', transformer:'变压器',
};
window.cleanDemo = () => {
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  for (const node of nodes) {
    let value = node.nodeValue, changed = value;
    changed = changed.replace(/公开技术穿刺/g, '公开图纸原型');
    changed = changed.replace(/整页图为程序渲染的 pages\/pNNN\.png，框按 pdf_pt_bl 结合旋转与裁切框换算/g,
      '整页图由程序渲染，证据框已对应到原图位置');
    changed = changed.replace(/证据由实体回溯来源观察；最终坐标空间：pdf_pt_bl。/g, '证据可回溯到原图位置。');
    changed = changed.replace(/坐标空间 pdf_pt_bl/g, '位置已对应原图');
    for (const [source, target] of Object.entries(window.DISPLAY_MAP)) {
      changed = changed.replace(new RegExp('\\b' + source + '\\b', 'g'), target);
    }
    changed = changed.replace(/pdf_pt_bl/g, '原图坐标').replace(/pages\/p\d+\.png/g, '整页图');
    if (changed !== value) node.nodeValue = changed;
  }
  if (!document.getElementById('demo-note')) {
    const note = document.createElement('span');
    note.id = 'demo-note';
    note.textContent = '界面为真实工作台录制，仅隐藏内部编号';
    document.querySelector('header').appendChild(note);
  }
};
window.cleanDemo();
if (!window.demoObserver) {
  window.demoObserver = new MutationObserver(() => window.cleanDemo());
  window.demoObserver.observe(document.body, {subtree:true,childList:true,characterData:true});
}
"""


def require_committed_locator():
    files = ["src/aidc_review/locate.py", "src/aidc_review/server.py", "src/aidc_review/static/index.html", "src/aidc_review/rendering.py"]
    for name in files:
        result = subprocess.run(["git", "ls-files", "--error-unmatch", name], cwd=REPO, capture_output=True)
        if result.returncode:
            raise RuntimeError(f"{name} is not committed in main; wait for the coordinator's merge notice")
    result = subprocess.run(["git", "diff", "--quiet", "--", *files], cwd=REPO)
    if result.returncode:
        raise RuntimeError("Locator sources have uncommitted changes; refusing to record a development work-in-progress")
    static = (REPO / "src/aidc_review/static/index.html").read_text(encoding="utf-8")
    if "/api/locate?target_id=" not in static or "定位到证据" not in static:
        raise RuntimeError("The real workbench does not expose candidate-to-page location")


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def prepare_copy():
    if WORK_RUN.exists():
        shutil.rmtree(WORK_RUN)
    shutil.copytree(SOURCE_RUN, WORK_RUN)
    # All frozen pages already exist, so the server only reads these copies and
    # never needs the obsolete absolute source-PDF path in the old manifest.
    shutil.copytree(SOURCE_PAGES, WORK_RUN / "pages")
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)


def wait_server(url, process):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Workbench server exited with {process.returncode}")
        try:
            with urllib.request.urlopen(url + "/api/run", timeout=1) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(.15)
    raise TimeoutError("Workbench server did not become ready")


def point(locator):
    box = locator.bounding_box()
    if not box:
        raise RuntimeError("Cannot capture an invisible workbench control")
    return {"x": box["x"] + box["width"] / 2, "y": box["y"] + box["height"] / 2}


def capture(page, name):
    page.evaluate("window.cleanDemo()")
    page.wait_for_timeout(650)
    page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    path = OUT / f"{name}.png"
    page.screenshot(path=str(path), full_page=False, animations="disabled")
    with Image.open(path) as image:
        if image.size != (1920, 1080):
            raise RuntimeError(f"Unexpected capture size for {name}: {image.size}")
    visible = page.locator("body").inner_text()
    (OUT / f"{name}-visible.txt").write_text(visible, encoding="utf-8")
    for forbidden in ("pending", "bbox", "pdf_pt_bl", "strong-current:", "pages/p", "round 8"):
        if forbidden in visible:
            raise RuntimeError(f"Internal label {forbidden!r} remains visible in {name}")
    print(path)


def audit_frame(event):
    """Annotate the actual accepted screenshot with the actual appended audit row.

    This is explicitly labelled as a video explanation, not an invented audit tab.
    """
    image = Image.open(OUT / "05-accepted.png").convert("RGB")
    # Opaque explanation card over the lower part of the real screen.
    demo.rect(image, (210, 625, 1710, 914), "#ffffff", "#087a5b", 20, 3)
    demo.text(image, (250, 650), "审计记录 · 本次真实点击实际新增 1 行", 34, demo.GREEN, True)
    demo.chip(image, (1450, 646), "追加成功", demo.GREEN, demo.GREEN_PALE, 23)
    demo.line(image, [(250, 713), (1670, 713)], demo.LINE, 2)
    demo.text(image, (255, 740), "操作", 22, demo.MUTED, True)
    demo.text(image, (470, 735), "接受候选", 29, demo.INK, True)
    demo.text(image, (790, 740), "设备编号", 22, demo.MUTED, True)
    demo.text(image, (980, 735), "MLVR303-3A-TR17", 29, demo.INK, True)
    demo.text(image, (255, 800), "状态变化", 22, demo.MUTED, True)
    demo.text(image, (470, 795), "待确认  →  已接受", 29, demo.GREEN, True)
    stamp = datetime.fromisoformat(event["timestamp"]).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    demo.text(image, (980, 800), stamp, 23, demo.MUTED)
    demo.text(image, (255, 860), "演示副本中的操作，不作为项目验收；原始运行结果未被改写。", 23, demo.RED, True)
    image.save(OUT / "06-audit.png")


def run():
    require_committed_locator()
    prepare_copy()
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    log_path = CACHE / "workbench-server.log"
    with log_path.open("w") as log:
        process = subprocess.Popen(
            [str(REPO / ".venv/bin/python"), "-m", "aidc_review", "serve", "--run-dir", str(WORK_RUN), "--host", "127.0.0.1", "--port", str(port)],
            cwd=REPO, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            wait_server(url, process)
            executable = shutil.which("chromium-browser") or shutil.which("chromium")
            if not executable:
                raise RuntimeError("Install Chromium: sudo apt-get install -y chromium")
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    executable_path=executable, headless=True,
                    args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
                )
                page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
                page.goto(url, wait_until="networkidle")
                page.wait_for_function("document.querySelector('#pageimg')?.complete && document.querySelector('#pageimg')?.naturalWidth > 0")
                page.add_style_tag(content=DEMO_CSS)
                page.evaluate(DEMO_CLEANER)
                page.wait_for_timeout(500)
                # The real viewer caches its fit ratio. Recalculate after the
                # browser layout settles, then use the app's own fitPage().
                page.evaluate("window.dispatchEvent(new Event('resize')); fitPage()")
                page.wait_for_timeout(900)

                # Whole real page with the real candidate list.
                page.evaluate("fitPage()")
                capture(page, "01-overview")

                items_tab = page.locator('[data-tab="items"]')
                points = {"items_tab": point(items_tab)}
                items_tab.click()
                page.wait_for_timeout(250)
                page.evaluate("fitPage()")
                capture(page, "02-items")

                first = json.loads((SOURCE_RUN / "result.json").read_text(encoding="utf-8"))["equipment_items"][0]
                target_id = first["item_id"]
                candidate = page.locator(f'#records .record[data-id="{target_id}"]')
                candidate.wait_for(state="visible")
                points["candidate"] = point(candidate)
                candidate.click()
                page.wait_for_function("document.querySelectorAll('#overlay rect.selected').length > 0")
                page.wait_for_timeout(250)
                # Show the selected evidence in the context of the whole page first.
                page.evaluate("fitPage()")
                capture(page, "03-selected")

                locate_button = page.get_by_role("button", name="定位到证据", exact=True)
                locate_button.click()
                page.wait_for_timeout(450)
                capture(page, "04-located")

                accept = page.locator(f'#records .record[data-id="{target_id}"] button', has_text="接受")
                points["accept"] = point(accept)
                with page.expect_response(lambda response: response.url.endswith("/api/action") and response.request.method == "POST") as response_info:
                    accept.click()
                if response_info.value.status != 200:
                    raise RuntimeError(f"Accept action failed: {response_info.value.status}")
                page.wait_for_timeout(500)
                capture(page, "05-accepted")
                browser.close()

            audit_path = WORK_RUN / "audit.jsonl"
            events = [json.loads(line) for line in audit_path.read_text(encoding="utf-8").splitlines() if line.strip()]
            if len(events) != 1 or events[0]["action"] != "accepted" or events[0]["target_id"] != target_id:
                raise RuntimeError("The real Accept click did not append exactly the expected audit event")
            updated = json.loads((WORK_RUN / "result.json").read_text(encoding="utf-8"))
            updated_item = next(x for x in updated["equipment_items"] if x["item_id"] == target_id)
            if updated_item["status"] != "accepted":
                raise RuntimeError("The copied result did not persist the accepted state")
            (OUT / "audit-event.json").write_text(json.dumps(events[0], ensure_ascii=False, indent=2), encoding="utf-8")
            audit_frame(events[0])
            metadata = {
                "application_revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip(),
                "browser": "system Chromium via Playwright",
                "viewport": [1920, 1080],
                "points": points,
                "display_cleanup": "CSS hides internal identifiers/raw JSON; existing English statuses and equipment kind are translated; no behaviour added",
                "audit_annotation": "The last frame labels and displays the actual audit.jsonl event appended by the real Accept click",
            }
            (OUT / "stages.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps({"frames": 6, "audit_events": len(events), "output": str(OUT)}, ensure_ascii=False))
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    run()
