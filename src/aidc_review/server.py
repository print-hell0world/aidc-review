from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from importlib.resources import files
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .artifacts import export_csv
from .audit import append_audit
from .io import read_json, write_json
from .locate import LocateError, Locator

GATES = [("G1", "图包与图号索引"), ("G2", "实体归并与数量口径"), ("G3", "规则卡及适用性"), ("G4", "最终清单与导出")]


def gates(run_dir: Path) -> list[dict]:
    path = run_dir / "gates.json"
    if not path.exists():
        write_json(path, [{"gate_id": key, "name": name, "status": "pending"} for key, name in GATES])
    return read_json(path)


def persist(run_dir: Path, result: dict) -> str:
    result["human_review"] = [*result.get("human_review", [])]
    result_hash = write_json(run_dir / "result.json", result)
    (run_dir / "result.sha256").write_text(f"{result_hash}  result.json\n", encoding="utf-8")
    export_csv(run_dir, result)
    return result_hash


def handler_for(run_dir: Path):
    locator = Locator(run_dir)

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status: int, body: bytes, content_type: str = "application/json; charset=utf-8", extra=None):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def json_reply(self, value, status=200, extra=None):
            self.reply(status, json.dumps(value, ensure_ascii=False).encode("utf-8"), extra=extra)

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path
            if path == "/":
                body = files("aidc_review").joinpath("static/index.html").read_bytes()
                self.reply(200, body, "text/html; charset=utf-8")
                return
            if path == "/api/locate":
                self.handle_locate(parse_qs(parsed.query))
                return
            if path.startswith("/api/pages/") and path.endswith(".png"):
                self.handle_page_image(path[len("/api/pages/"):-len(".png")])
                return
            result = locator.result()
            if path == "/api/run":
                self.json_reply({**result, "human_gates": gates(run_dir)})
                return
            if path == "/api/export":
                fingerprint = (run_dir / "result.sha256").read_text().split()[0]
                self.json_reply(result, extra={"X-Result-SHA256": fingerprint})
                return
            if path == "/api/equipment.csv":
                self.reply(200, (run_dir / "exports" / "equipment-items.csv").read_bytes(), "text/csv; charset=utf-8")
                return
            self.json_reply({"error": "not found"}, 404)

        def handle_locate(self, query: dict):
            target_id = (query.get("target_id") or [None])[0]
            page = (query.get("page") or [None])[0]
            try:
                self.json_reply(locator.locate(target_id, int(page) if page else None))
            except LocateError as exc:
                self.json_reply({"error": str(exc)}, exc.status)
            except ValueError:
                self.json_reply({"error": "page must be an integer"}, 400)

        def handle_page_image(self, number_text: str):
            try:
                number = int(number_text)
                png = locator.page_png(number)
            except ValueError:
                self.json_reply({"error": "page must be an integer"}, 400)
                return
            except LocateError as exc:
                self.json_reply({"error": str(exc)}, exc.status)
                return
            self.reply(200, png.read_bytes(), "image/png", {"Cache-Control": "public, max-age=31536000, immutable"})

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length) or b"{}")
                if urlparse(self.path).path == "/api/action":
                    self.handle_action(payload)
                elif urlparse(self.path).path == "/api/gate":
                    self.handle_gate(payload)
                else:
                    self.json_reply({"error": "not found"}, 404)
            except (ValueError, KeyError) as exc:
                self.json_reply({"error": str(exc)}, 400)

        def handle_action(self, payload):
            action = payload.get("action")
            if action not in {"accepted", "rejected", "edited", "needs_info"}:
                raise ValueError("invalid action")
            result = read_json(run_dir / "result.json")
            target_id = payload["target_id"]
            collections = [result["equipment_items"], result["review_issues"]]
            target = next((item for group in collections for item in group if item.get("item_id") == target_id or item.get("issue_id") == target_id), None)
            if target is None:
                raise ValueError("target not found")
            before = {"status": target.get("status"), "title": target.get("title"), "name_raw": target.get("name_raw")}
            target["status"] = action
            if action == "edited":
                replacement = str(payload.get("new_text") or "").strip()
                if not replacement:
                    raise ValueError("edited action requires new_text")
                if "title" in target:
                    target["title"] = replacement
                else:
                    target["name_raw"] = replacement
            after = {"status": target.get("status"), "title": target.get("title"), "name_raw": target.get("name_raw")}
            event = append_audit(run_dir, target_id, action, before, after, payload.get("reviewer", "anonymous"), float(payload.get("active_seconds", 0)), str(payload.get("comment") or ""))
            result["human_review"] = [*result.get("human_review", []), event]
            checks_path = run_dir / "checks.json"
            checks = read_json(checks_path)
            for group_name in ("equipment_items", "review_issues"):
                for item in checks.get(group_name, []):
                    if item.get("item_id") == target_id or item.get("issue_id") == target_id:
                        item.update(target)
            write_json(checks_path, checks)
            fingerprint = persist(run_dir, result)
            self.json_reply({"ok": True, "event": event, "result_sha256": fingerprint})

        def handle_gate(self, payload):
            gate_id = payload["gate_id"]
            current = gates(run_dir)
            target = next((item for item in current if item["gate_id"] == gate_id), None)
            if target is None:
                raise ValueError("gate not found")
            before = target["status"]
            target["status"] = "done"
            write_json(run_dir / "gates.json", current)
            event = append_audit(run_dir, gate_id, "gate_passed", before, "done", payload.get("reviewer", "anonymous"), float(payload.get("active_seconds", 0)), str(payload.get("comment") or ""))
            result = read_json(run_dir / "result.json")
            result["human_review"] = [*result.get("human_review", []), event]
            fingerprint = persist(run_dir, result)
            self.json_reply({"ok": True, "event": event, "result_sha256": fingerprint})

        def log_message(self, fmt, *args):
            print(f"{self.address_string()} {fmt % args}")

    return Handler


def serve(run_dir_arg: str, host: str, port: int) -> None:
    run_dir = Path(run_dir_arg).resolve()
    if not (run_dir / "result.json").exists():
        raise FileNotFoundError("run assemble/check before serve")
    server = HTTPServer((host, port), handler_for(run_dir))
    print(f"AIDC prototype workbench: http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def add_serve_parser(subparsers) -> None:
    parser = subparsers.add_parser("serve", help="serve the local single-process review workbench")
    parser.add_argument("--run-dir", required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.set_defaults(handler=lambda args: serve(args.run_dir, args.host, args.port))
