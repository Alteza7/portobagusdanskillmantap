"""
app.py
Web server mandiri portobagusdanskillmantap (Platform Kesiapan Magang & Portofolio Mahasiswa PENS).
Menyajikan static SPA (static/) dan REST JSON API (/api/*) dalam satu perintah:
    python app.py
"""
import argparse
import json
import mimetypes
import socket
import threading
import webbrowser
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from backend import ai_service as ai
from backend import config as cfg
from backend.interview_engine import InterviewSessionManager
from backend.render_portfolio import make_pdf, render_html
from backend.scraper import CourseScraper
from backend.sheets_db import SheetsDB, compute_readiness

DB = SheetsDB()
INTERVIEWS = InterviewSessionManager()
SCRAPE_LOCK = threading.Lock()
SCRAPE_STATE = {
    "running": False,
    "logs": [],
    "added": 0,
    "error": "",
    "finished_at": "",
}


def _scrape_log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    with SCRAPE_LOCK:
        SCRAPE_STATE["logs"].append(f"[{ts}] {msg}")
        SCRAPE_STATE["logs"] = SCRAPE_STATE["logs"][-80:]


def _run_batch_scrape(max_courses: int, refresh: bool):
    try:
        scraper = CourseScraper(delay=1.5)
        items = scraper.scrape_batch(max_courses=max_courses, refresh=refresh, log_cb=_scrape_log)
        added = DB.upsert_courses(items)
        with SCRAPE_LOCK:
            SCRAPE_STATE["added"] = added
            SCRAPE_STATE["running"] = False
            SCRAPE_STATE["finished_at"] = datetime.now().isoformat(timespec="seconds")
        _scrape_log(f"[selesai] {len(items)} kursus diproses, {added} kursus baru ditambahkan.")
    except Exception as e:
        with SCRAPE_LOCK:
            SCRAPE_STATE["error"] = str(e)
            SCRAPE_STATE["running"] = False
            SCRAPE_STATE["finished_at"] = datetime.now().isoformat(timespec="seconds")
        _scrape_log(f"[error] {e}")


class ReusableHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class PortoHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        # Ringkas agar terminal tetap bersih
        return

    def _send_json(self, payload, status: int = HTTPStatus.OK):
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_bytes(self, data: bytes, content_type: str, status: int = HTTPStatus.OK, filename: str = ""):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _serve_static(self, req_path: str):
        rel = "index.html" if req_path in ("", "/") else req_path.lstrip("/")
        target = (cfg.STATIC_DIR / rel).resolve()
        if not str(target).startswith(str(cfg.STATIC_DIR.resolve())) or not target.is_file():
            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            return
        mime, _ = mimetypes.guess_type(str(target))
        if target.suffix == ".css":
            mime = "text/css; charset=utf-8"
        elif target.suffix == ".js":
            mime = "application/javascript; charset=utf-8"
        elif target.suffix == ".html":
            mime = "text/html; charset=utf-8"
        self._send_bytes(target.read_bytes(), mime or "application/octet-stream")

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if not path.startswith("/api/"):
            return self._serve_static(path)

        try:
            if path == "/api/bootstrap":
                return self._send_json(DB.bootstrap())

            if path == "/api/courses":
                courses = DB.list_courses()
                industry = (qs.get("industry") or [""])[0].strip()
                q = (qs.get("q") or [""])[0].strip().lower()
                free_only = (qs.get("free") or [""])[0].lower() in ("1", "true")
                if industry and industry != "Semua":
                    courses = [c for c in courses if c.get("industry") == industry]
                if free_only:
                    courses = [c for c in courses if c.get("is_free")]
                if q:
                    courses = [
                        c for c in courses
                        if q in (c.get("name", "") + " " + c.get("provider", "") + " " + c.get("subjects", "")).lower()
                    ]
                return self._send_json({"courses": courses, "total": len(courses)})

            if path == "/api/courses/scrape/status":
                with SCRAPE_LOCK:
                    return self._send_json(dict(SCRAPE_STATE))

            if path == "/api/projects":
                return self._send_json({"projects": DB.list_projects()})

            if path == "/api/deadlines":
                return self._send_json({"deadlines": DB.list_deadlines()})

            if path == "/api/checklist":
                return self._send_json({"checklist": DB.list_checklist()})

            if path == "/api/portfolio":
                return self._send_json({"portfolio": DB.get_portfolio()})

            if path == "/api/db/status":
                return self._send_json(DB.status())

            return self._send_json({"error": "Endpoint tidak ditemukan"}, HTTPStatus.NOT_FOUND)
        except Exception as e:
            return self._send_json({"error": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_POST(self):
        path = urlparse(self.path).path
        qs = parse_qs(urlparse(self.path).query)
        try:
            body = self._read_json()
        except json.JSONDecodeError:
            return self._send_json({"error": "Body JSON tidak valid"}, HTTPStatus.BAD_REQUEST)

        try:
            if path == "/api/preferences":
                res = DB.set_target_industry(body.get("target_industry", ""))
                return self._send_json(res)

            if path == "/api/courses/toggle-save":
                slug = body.get("slug", "")
                field = body.get("field", "saved")
                updated = DB.toggle_course_flag(slug, field, body.get("value"))
                if not updated:
                    return self._send_json({"error": "Kursus tidak ditemukan"}, HTTPStatus.NOT_FOUND)
                return self._send_json({"course": updated, "readiness": compute_readiness(DB.db)})

            if path == "/api/courses/scrape":
                url = (body.get("url") or "").strip()
                refresh = bool(body.get("refresh", False))
                if url:
                    scraper = CourseScraper(delay=1.0)
                    scraper.init_robots()
                    item = scraper.parse_course_detail(url, refresh=refresh)
                    if not item:
                        return self._send_json(
                            {"error": "Gagal mengambil data kursus dari URL tersebut (cek robots.txt atau proteksi Cloudflare)."},
                            HTTPStatus.BAD_GATEWAY,
                        )
                    added = DB.upsert_courses([item])
                    return self._send_json({"ok": True, "added": added, "course": item, "courses": DB.list_courses()})

                with SCRAPE_LOCK:
                    if SCRAPE_STATE["running"]:
                        return self._send_json({"error": "Proses scraping sedang berjalan"}, HTTPStatus.CONFLICT)
                    SCRAPE_STATE.update({
                        "running": True,
                        "logs": ["[mulai] Mempersiapkan scraper Class Central..."],
                        "added": 0,
                        "error": "",
                        "finished_at": "",
                    })
                max_c = max(1, min(15, int(body.get("max_courses") or 6)))
                threading.Thread(target=_run_batch_scrape, args=(max_c, refresh), daemon=True).start()
                return self._send_json({"ok": True, "started": True})

            if path == "/api/courses/ai-recommend":
                industry = body.get("industry") or DB.db.get("target_industry") or cfg.INDUSTRIES[0]
                res = ai.recommend_courses_and_skills(
                    industry=industry,
                    portfolio=DB.get_portfolio(),
                    projects=DB.list_projects(),
                    courses=DB.list_courses(),
                )
                return self._send_json(res)

            if path == "/api/projects":
                if not (body.get("name") or "").strip():
                    return self._send_json({"error": "Nama proyek wajib diisi"}, HTTPStatus.BAD_REQUEST)
                item = DB.add_project(body)
                return self._send_json({"project": item, "readiness": compute_readiness(DB.db)}, HTTPStatus.CREATED)

            if path == "/api/projects/sync-to-portfolio":
                portfolio = DB.sync_projects_to_portfolio()
                return self._send_json({"portfolio": portfolio, "readiness": compute_readiness(DB.db)})

            if path == "/api/deadlines":
                if not (body.get("title") or "").strip():
                    return self._send_json({"error": "Judul deadline wajib diisi"}, HTTPStatus.BAD_REQUEST)
                item = DB.add_deadline(body)
                return self._send_json({"deadline": item, "readiness": compute_readiness(DB.db)}, HTTPStatus.CREATED)

            if path == "/api/checklist":
                if not (body.get("title") or "").strip():
                    return self._send_json({"error": "Judul tugas wajib diisi"}, HTTPStatus.BAD_REQUEST)
                item = DB.add_checklist_item(body)
                return self._send_json({"item": item, "readiness": compute_readiness(DB.db)}, HTTPStatus.CREATED)

            if path == "/api/portfolio/render":
                resume = body.get("portfolio") or DB.get_portfolio()
                html_str = render_html(resume)
                if (qs.get("raw") or [""])[0] == "1":
                    return self._send_bytes(html_str.encode("utf-8"), "text/html; charset=utf-8")
                return self._send_json({"html": html_str})

            if path == "/api/portfolio/pdf":
                resume = body.get("portfolio") or DB.get_portfolio()
                if not (resume.get("basics") or {}).get("name"):
                    return self._send_json({"error": "Isi Nama Lengkap pada portofolio dulu."}, HTTPStatus.BAD_REQUEST)
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                pdf_path = cfg.OUTPUT_DIR / f"portofolio_{ts}.pdf"
                html_path = cfg.OUTPUT_DIR / "portofolio.html"
                make_pdf(resume, pdf_path, html_path)
                return self._send_bytes(
                    pdf_path.read_bytes(),
                    "application/pdf",
                    filename=f"portofolio_{ts}.pdf",
                )

            if path == "/api/portfolio/publish":
                resume = body.get("portfolio") or DB.get_portfolio()
                if not (resume.get("basics") or {}).get("name"):
                    return self._send_json({"error": "Isi Nama Lengkap dulu sebelum publish."}, HTTPStatus.BAD_REQUEST)
                DB.save_portfolio(resume)
                return self._send_json(ai.publish_jsonresume(resume))

            if path == "/api/ai/summary":
                resume = body.get("portfolio") or DB.get_portfolio()
                summary = ai.generate_summary(resume)
                return self._send_json({"summary": summary})

            if path == "/api/ai/work-highlights":
                work = body.get("work") or (DB.get_portfolio().get("work") or [])
                if not work:
                    return self._send_json({"error": "Tambahkan pengalaman kerja dulu."}, HTTPStatus.BAD_REQUEST)
                return self._send_json({"work": ai.generate_work_highlights(work)})

            if path == "/api/ai/suggest-skills":
                resume = body.get("portfolio") or DB.get_portfolio()
                return self._send_json({"skills": ai.suggest_skills(resume)})

            if path == "/api/interview/start":
                sid, eng = INTERVIEWS.create_session(ai.safe_ai_chat)
                msg = eng.start()
                return self._send_json({"session_id": sid, "message": msg, "progress": eng.get_progress()})

            if path == "/api/interview/answer":
                eng = INTERVIEWS.get_session(body.get("session_id", ""))
                if not eng:
                    return self._send_json({"error": "Sesi wawancara tidak ditemukan atau kedaluwarsa"}, HTTPStatus.NOT_FOUND)
                reply = eng.answer(body.get("answer", ""))
                res = {"message": reply, "progress": eng.get_progress()}
                if eng.done:
                    merged = eng.to_resume(DB.get_portfolio())
                    DB.save_portfolio(merged)
                    res["portfolio"] = merged
                    res["readiness"] = compute_readiness(DB.db)
                return self._send_json(res)

            if path == "/api/interview/finish":
                eng = INTERVIEWS.get_session(body.get("session_id", ""))
                if not eng:
                    return self._send_json({"error": "Sesi wawancara tidak ditemukan"}, HTTPStatus.NOT_FOUND)
                reply = eng.finish()
                merged = eng.to_resume(DB.get_portfolio())
                DB.save_portfolio(merged)
                return self._send_json({
                    "message": reply,
                    "progress": eng.get_progress(),
                    "portfolio": merged,
                    "readiness": compute_readiness(DB.db),
                })

            if path == "/api/db/pull":
                result = DB.pull_from_sheets(force=bool(body.get("force", True)))
                return self._send_json({**result, "bootstrap": DB.bootstrap()})

            if path == "/api/db/push":
                result = DB.push_to_sheets()
                return self._send_json({**result, "status": DB.status()})

            return self._send_json({"error": "Endpoint tidak ditemukan"}, HTTPStatus.NOT_FOUND)
        except Exception as e:
            return self._send_json({"error": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_PUT(self):
        path = urlparse(self.path).path
        try:
            body = self._read_json()
        except json.JSONDecodeError:
            return self._send_json({"error": "Body JSON tidak valid"}, HTTPStatus.BAD_REQUEST)

        try:
            if path == "/api/portfolio":
                saved = DB.save_portfolio(body.get("portfolio", body))
                return self._send_json({"portfolio": saved, "readiness": compute_readiness(DB.db)})

            if path.startswith("/api/projects/"):
                pid = path.split("/")[-1]
                updated = DB.update_project(pid, body)
                if not updated:
                    return self._send_json({"error": "Proyek tidak ditemukan"}, HTTPStatus.NOT_FOUND)
                return self._send_json({"project": updated, "readiness": compute_readiness(DB.db)})

            if path.startswith("/api/deadlines/"):
                did = path.split("/")[-1]
                updated = DB.update_deadline(did, body)
                if not updated:
                    return self._send_json({"error": "Deadline tidak ditemukan"}, HTTPStatus.NOT_FOUND)
                return self._send_json({"deadline": updated, "readiness": compute_readiness(DB.db)})

            if path.startswith("/api/checklist/"):
                cid = path.split("/")[-1]
                updated = DB.update_checklist_item(cid, body)
                if not updated:
                    return self._send_json({"error": "Item checklist tidak ditemukan"}, HTTPStatus.NOT_FOUND)
                return self._send_json({"item": updated, "readiness": compute_readiness(DB.db)})

            return self._send_json({"error": "Endpoint tidak ditemukan"}, HTTPStatus.NOT_FOUND)
        except Exception as e:
            return self._send_json({"error": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_DELETE(self):
        path = urlparse(self.path).path
        try:
            if path.startswith("/api/projects/"):
                pid = path.split("/")[-1]
                if not DB.delete_project(pid):
                    return self._send_json({"error": "Proyek tidak ditemukan"}, HTTPStatus.NOT_FOUND)
                return self._send_json({"ok": True, "readiness": compute_readiness(DB.db)})

            if path.startswith("/api/deadlines/"):
                did = path.split("/")[-1]
                if not DB.delete_deadline(did):
                    return self._send_json({"error": "Deadline tidak ditemukan"}, HTTPStatus.NOT_FOUND)
                return self._send_json({"ok": True, "readiness": compute_readiness(DB.db)})

            if path.startswith("/api/checklist/"):
                cid = path.split("/")[-1]
                if not DB.delete_checklist_item(cid):
                    return self._send_json({"error": "Item checklist tidak ditemukan"}, HTTPStatus.NOT_FOUND)
                return self._send_json({"ok": True, "readiness": compute_readiness(DB.db)})

            return self._send_json({"error": "Endpoint tidak ditemukan"}, HTTPStatus.NOT_FOUND)
        except Exception as e:
            return self._send_json({"error": str(e)}, HTTPStatus.INTERNAL_SERVER_ERROR)


def _get_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


def main():
    parser = argparse.ArgumentParser(description="portobagusdanskillmantap Web Server")
    parser.add_argument("--host", default=cfg.HOST)
    parser.add_argument("--port", type=int, default=cfg.PORT)
    parser.add_argument("--open", action="store_true", help="Buka browser otomatis saat server mulai")
    args = parser.parse_args()

    server = ReusableHTTPServer((args.host, args.port), PortoHandler)
    local_url = f"http://127.0.0.1:{args.port}"
    lan_ip = _get_lan_ip()
    st = DB.status()
    print("=" * 64)
    print("  portobagusdanskillmantap Web Platform aktif!")
    print(f"  Lokal (laptop ini) : {local_url}")
    if args.host == "0.0.0.0" and lan_ip != "127.0.0.1":
        print(f"  Satu Wi-Fi / LAN   : http://{lan_ip}:{args.port}")
    elif args.host not in ("127.0.0.1", "0.0.0.0"):
        print(f"  Alamat Server      : http://{args.host}:{args.port}")
    print(f"  Mode Database      : {st['mode']} (Sheet ID: {cfg.GOOGLE_SHEET_ID})")
    print(f"  Katalog Skill      : {st['counts']['courses']} kursus siap jelajah")
    print("  Tekan Ctrl+C untuk menghentikan server.")
    print("=" * 64)

    if args.open:
        threading.Timer(0.8, lambda: webbrowser.open(local_url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer dihentikan.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
