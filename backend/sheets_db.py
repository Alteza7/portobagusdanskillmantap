"""
backend/sheets_db.py
Database terpadu untuk portobagusdanskillmantap:
  - Cache lokal cepat di data/db.json (selalu konsisten, thread-safe).
  - 3 mode integrasi ke Google Sheets:
      1. "gspread"                 : 2-arah penuh via Service Account JSON
      2. "apps_script"             : 2-arah penuh via Google Apps Script Web App
      3. "public_read_local_cache" : Baca CSV publik (jika sheet diisi manual) + cache lokal
"""
import copy
import csv
import io
import json
import threading
import uuid
from datetime import date, datetime, timedelta
from typing import Any

import requests

from backend import config as cfg


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _default_deadlines() -> list[dict]:
    today = date.today()
    return [
        {
            "id": "dl-proposal-kp",
            "title": "Batas Pengumpulan Proposal KP / Magang Industri",
            "category": "Administrasi PENS",
            "due_date": (today + timedelta(days=6)).isoformat(),
            "notes": "Pastikan lembar pengesahan dosen wali & koordinator KP sudah lengkap.",
            "done": False,
        },
        {
            "id": "dl-porto-sem15",
            "title": "Finalisasi CV & Portofolio Proyek Semester 1-5",
            "category": "Portofolio",
            "due_date": (today + timedelta(days=14)).isoformat(),
            "notes": "Standarisasi minimal 3 proyek praktikum dari semester 1-5 lalu export PDF.",
            "done": False,
        },
        {
            "id": "dl-daftar-magang",
            "title": "Periode Pendaftaran Magang Industri Gelombang 1",
            "category": "Lamaran Industri",
            "due_date": (today + timedelta(days=28)).isoformat(),
            "notes": "Siapkan portofolio HTML/PDF, transkrip nilai, dan surat pengantar PENS.",
            "done": False,
        },
    ]


def _default_checklist() -> list[dict]:
    return [
        {"id": "chk-1", "category": "Portofolio", "title": "Kumpulkan catatan & repo proyek semester 1-5 ke modul Proyek", "done": False},
        {"id": "chk-2", "category": "Portofolio", "title": "Standarisasi deskripsi & teknologi tiap proyek", "done": False},
        {"id": "chk-3", "category": "CV & Resume", "title": "Lengkapi data pribadi & summary di AI Portofolio", "done": False},
        {"id": "chk-4", "category": "CV & Resume", "title": "Export CV PDF format Government Standard", "done": False},
        {"id": "chk-5", "category": "Skill Teknis", "title": "Pilih target industri & simpan minimal 2 kursus relevan", "done": False},
        {"id": "chk-6", "category": "Skill Teknis", "title": "Minta rekomendasi skill gap dari AI Mentor", "done": False},
        {"id": "chk-7", "category": "Administrasi PENS", "title": "Siapkan transkrip nilai semester 1-4 & surat pengantar KP", "done": False},
        {"id": "chk-8", "category": "Administrasi PENS", "title": "Catat seluruh jadwal deadline pengajuan magang", "done": False},
    ]


def _load_seed_courses() -> list[dict]:
    seed_path = cfg.DATA_DIR / "courses_seed.json"
    if not seed_path.exists():
        return []
    courses = json.loads(seed_path.read_text(encoding="utf-8"))
    for c in courses:
        c.setdefault("saved", False)
        c.setdefault("completed", False)
    return courses


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("true", "1", "yes", "ya")


def _parse_float(val: Any, fallback: float = 0.0) -> float:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    s = str(val or "").strip().lstrip("'")
    if not s:
        return float(fallback or 0.0)
    try:
        return float(s)
    except (ValueError, TypeError):
        return float(fallback or 0.0)


def _parse_int(val: Any, fallback: int = 0) -> int:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return int(val)
    s = str(val or "").strip().lstrip("'")
    if not s:
        return int(fallback or 0)
    try:
        return int(float(s))
    except (ValueError, TypeError):
        return int(fallback or 0)


def _parse_sheet_date(val: Any) -> str:
    s = str(val or "").strip().lstrip("'")
    if not s:
        return ""
    if "T" in s:
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            return dt.astimezone().date().isoformat()
        except ValueError:
            pass
    return s


def _parse_json_cell(val: Any, fallback: Any):
    if isinstance(val, (list, dict)):
        return val
    s = str(val or "").strip()
    if not s:
        return fallback
    try:
        return json.loads(s)
    except Exception:
        return [x.strip() for x in s.split(",") if x.strip()] if isinstance(fallback, list) else fallback


def compute_readiness(db: dict) -> dict:
    """Hitung persentase kesiapan magang mahasiswa secara deterministik."""
    checklist = db.get("checklist") or []
    chk_done = sum(1 for c in checklist if c.get("done"))
    chk_total = len(checklist)
    checklist_pct = round((chk_done / chk_total) * 100) if chk_total else 0

    portfolio = db.get("portfolio") or {}
    basics = portfolio.get("basics") or {}
    checks = [
        bool((basics.get("name") or "").strip()),
        bool((basics.get("email") or "").strip()),
        bool((basics.get("label") or "").strip()),
        bool((basics.get("summary") or "").strip()),
        bool(portfolio.get("education")),
        bool(portfolio.get("skills")),
        bool(portfolio.get("projects") or portfolio.get("work")),
    ]
    portfolio_pct = round((sum(checks) / len(checks)) * 100)

    projects = db.get("projects") or []
    projects_pct = min(100, len(projects) * 25)

    overall_pct = round(checklist_pct * 0.4 + portfolio_pct * 0.4 + projects_pct * 0.2)

    today = date.today()
    upcoming = []
    for dl in db.get("deadlines") or []:
        if dl.get("done"):
            continue
        due_str = (dl.get("due_date") or "").strip()
        try:
            due = date.fromisoformat(due_str)
            days_left = (due - today).days
        except ValueError:
            days_left = 999
        upcoming.append({**dl, "days_left": days_left})
    upcoming.sort(key=lambda x: x["days_left"])
    nearest = upcoming[0] if upcoming else None

    courses = db.get("courses") or []
    saved_count = sum(1 for c in courses if c.get("saved") or c.get("completed"))

    return {
        "overall_pct": overall_pct,
        "checklist_pct": checklist_pct,
        "checklist_done": chk_done,
        "checklist_total": chk_total,
        "portfolio_pct": portfolio_pct,
        "projects_pct": projects_pct,
        "projects_count": len(projects),
        "courses_count": len(courses),
        "saved_courses_count": saved_count,
        "nearest_deadline": nearest,
        "urgent_count": sum(1 for u in upcoming if 0 <= u["days_left"] <= 7),
    }


class SheetsDB:
    """Thread-safe JSON cache + 3-mode Google Sheets database adapter."""

    TABS = ("courses", "projects", "deadlines", "checklist", "portfolio")

    def __init__(self, db_path=None):
        self.db_path = db_path or (cfg.DATA_DIR / "db.json")
        self._lock = threading.RLock()
        self._write_gen = 0
        self.last_sync_at = ""
        self.last_sync_msg = "Belum disinkronkan dalam sesi ini."
        self.db = self._load_or_init()
        if self.get_mode() in ("gspread", "apps_script"):
            threading.Thread(
                target=self.pull_from_sheets, kwargs={"force": False}, daemon=True
            ).start()

    def _load_or_init(self) -> dict:
        if self.db_path.exists():
            try:
                data = json.loads(self.db_path.read_text(encoding="utf-8"))
                data.setdefault("target_industry", cfg.INDUSTRIES[0])
                data.setdefault("courses", _load_seed_courses())
                data.setdefault("projects", [])
                data.setdefault("deadlines", _default_deadlines())
                data.setdefault("checklist", _default_checklist())
                data.setdefault("portfolio", copy.deepcopy(cfg.EMPTY_RESUME))
                return data
            except Exception:
                pass
        data = {
            "target_industry": cfg.INDUSTRIES[0],
            "courses": _load_seed_courses(),
            "projects": [],
            "deadlines": _default_deadlines(),
            "checklist": _default_checklist(),
            "portfolio": copy.deepcopy(cfg.EMPTY_RESUME),
        }
        self._save_local(data)
        return data

    def _save_local(self, data=None):
        target = data if data is not None else self.db
        self.db_path.write_text(
            json.dumps(target, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def _commit_mutation(self):
        """Simpan lokal, naikkan generasi write, dan trigger push async."""
        self._write_gen += 1
        self._save_local()
        self._trigger_bg_push()

    def get_mode(self) -> str:
        if cfg.GOOGLE_SERVICE_ACCOUNT_FILE.exists():
            try:
                import gspread  # noqa: F401
                return "gspread"
            except ImportError:
                pass
        if cfg.GOOGLE_APPS_SCRIPT_URL:
            return "apps_script"
        return "public_read_local_cache"

    def status(self) -> dict:
        with self._lock:
            mode = self.get_mode()
            return {
                "mode": mode,
                "writable": mode in ("gspread", "apps_script"),
                "sheet_id": cfg.GOOGLE_SHEET_ID,
                "sheet_url": cfg.GOOGLE_SHEET_URL,
                "last_sync_at": self.last_sync_at,
                "last_sync_msg": self.last_sync_msg,
                "counts": {
                    "courses": len(self.db["courses"]),
                    "projects": len(self.db["projects"]),
                    "deadlines": len(self.db["deadlines"]),
                    "checklist": len(self.db["checklist"]),
                    "portfolio_filled": bool((self.db["portfolio"].get("basics") or {}).get("name")),
                },
            }

    def bootstrap(self) -> dict:
        with self._lock:
            return {
                "target_industry": self.db.get("target_industry", cfg.INDUSTRIES[0]),
                "industries": cfg.INDUSTRIES,
                "courses": self.db["courses"],
                "projects": self.db["projects"],
                "deadlines": self.db["deadlines"],
                "checklist": self.db["checklist"],
                "portfolio": self.db["portfolio"],
                "readiness": compute_readiness(self.db),
                "db_status": self.status(),
            }

    def _trigger_bg_push(self):
        if self.get_mode() in ("gspread", "apps_script"):
            threading.Thread(target=self.push_to_sheets, daemon=True).start()

    # ── Target industry ───────────────────────────────────────────────────
    def set_target_industry(self, industry: str) -> dict:
        with self._lock:
            if industry in cfg.INDUSTRIES:
                self.db["target_industry"] = industry
                self._commit_mutation()
            return {"target_industry": self.db["target_industry"], "readiness": compute_readiness(self.db)}

    # ── Courses ───────────────────────────────────────────────────────────
    def list_courses(self) -> list[dict]:
        with self._lock:
            return copy.deepcopy(self.db["courses"])

    def toggle_course_flag(self, slug: str, field: str, value: bool | None = None) -> dict | None:
        if field not in ("saved", "completed"):
            return None
        with self._lock:
            for c in self.db["courses"]:
                if c.get("slug") == slug:
                    c[field] = (not bool(c.get(field))) if value is None else bool(value)
                    self._commit_mutation()
                    return copy.deepcopy(c)
        return None

    def upsert_courses(self, new_courses: list[dict]) -> int:
        if not new_courses:
            return 0
        added = 0
        with self._lock:
            by_slug = {c["slug"]: idx for idx, c in enumerate(self.db["courses"])}
            for item in new_courses:
                slug = (item.get("slug") or "").strip()
                if not slug:
                    continue
                if slug in by_slug:
                    idx = by_slug[slug]
                    saved = self.db["courses"][idx].get("saved", False)
                    completed = self.db["courses"][idx].get("completed", False)
                    merged = {**self.db["courses"][idx], **item, "saved": saved, "completed": completed}
                    self.db["courses"][idx] = merged
                else:
                    item.setdefault("saved", False)
                    item.setdefault("completed", False)
                    self.db["courses"].insert(0, item)
                    by_slug[slug] = 0
                    added += 1
            self._commit_mutation()
        return added

    # ── Projects (Semester 1-5) ───────────────────────────────────────────
    def list_projects(self) -> list[dict]:
        with self._lock:
            return copy.deepcopy(self.db["projects"])

    def add_project(self, payload: dict) -> dict:
        with self._lock:
            item = self._normalize_project(payload, new_id=True)
            self.db["projects"].insert(0, item)
            self._commit_mutation()
            return copy.deepcopy(item)

    def update_project(self, pid: str, payload: dict) -> dict | None:
        with self._lock:
            for idx, p in enumerate(self.db["projects"]):
                if p.get("id") == pid:
                    updated = self._normalize_project({**p, **payload}, existing_id=pid)
                    self.db["projects"][idx] = updated
                    self._commit_mutation()
                    return copy.deepcopy(updated)
        return None

    def delete_project(self, pid: str) -> bool:
        with self._lock:
            before = len(self.db["projects"])
            self.db["projects"] = [p for p in self.db["projects"] if p.get("id") != pid]
            if len(self.db["projects"]) != before:
                self._commit_mutation()
                return True
        return False

    def _normalize_project(self, p: dict, new_id=False, existing_id=None) -> dict:
        kws = p.get("keywords") or []
        if isinstance(kws, str):
            kws = [x.strip() for x in kws.split(",") if x.strip()]
        hl = p.get("highlights") or []
        if isinstance(hl, str):
            hl = [x.strip() for x in hl.splitlines() if x.strip()]
        try:
            sem = max(1, min(5, int(p.get("semester") or 5)))
        except (ValueError, TypeError):
            sem = 5
        return {
            "id": existing_id or (f"prj-{uuid.uuid4().hex[:8]}" if new_id else str(p.get("id") or f"prj-{uuid.uuid4().hex[:8]}")),
            "name": str(p.get("name") or "").strip(),
            "semester": sem,
            "course_name": str(p.get("course_name") or "").strip(),
            "role": str(p.get("role") or "").strip(),
            "startDate": str(p.get("startDate") or "").strip(),
            "endDate": str(p.get("endDate") or "").strip(),
            "description": str(p.get("description") or "").strip(),
            "keywords": [str(x).strip() for x in kws if str(x).strip()],
            "highlights": [str(x).strip() for x in hl if str(x).strip()],
            "url": str(p.get("url") or "").strip(),
            "updated_at": _now_iso(),
        }

    def sync_projects_to_portfolio(self) -> dict:
        """Gabungkan seluruh proyek Sem 1-5 ke bagian projects di portfolio JSON Resume."""
        with self._lock:
            mapped = []
            for p in self.db["projects"]:
                desc_parts = []
                if p.get("course_name"):
                    desc_parts.append(f"[Sem {p.get('semester', '')} - {p['course_name']}]")
                if p.get("role"):
                    desc_parts.append(f"Peran: {p['role']}.")
                if p.get("description"):
                    desc_parts.append(p["description"])
                mapped.append({
                    "name": p.get("name", ""),
                    "description": " ".join(desc_parts).strip(),
                    "url": p.get("url", ""),
                    "startDate": p.get("startDate", ""),
                    "endDate": p.get("endDate", ""),
                    "keywords": p.get("keywords", []),
                    "highlights": p.get("highlights", []),
                })
            self.db["portfolio"]["projects"] = mapped
            self._commit_mutation()
            return copy.deepcopy(self.db["portfolio"])

    # ── Deadlines ─────────────────────────────────────────────────────────
    def list_deadlines(self) -> list[dict]:
        with self._lock:
            return copy.deepcopy(self.db["deadlines"])

    def add_deadline(self, payload: dict) -> dict:
        with self._lock:
            item = {
                "id": f"dl-{uuid.uuid4().hex[:8]}",
                "title": str(payload.get("title") or "").strip(),
                "category": str(payload.get("category") or "Magang Industri").strip(),
                "due_date": str(payload.get("due_date") or date.today().isoformat()).strip(),
                "notes": str(payload.get("notes") or "").strip(),
                "done": bool(payload.get("done", False)),
            }
            self.db["deadlines"].append(item)
            self._commit_mutation()
            return copy.deepcopy(item)

    def update_deadline(self, did: str, payload: dict) -> dict | None:
        with self._lock:
            for idx, d in enumerate(self.db["deadlines"]):
                if d.get("id") == did:
                    updated = {
                        "id": did,
                        "title": str(payload.get("title", d["title"])).strip(),
                        "category": str(payload.get("category", d["category"])).strip(),
                        "due_date": str(payload.get("due_date", d["due_date"])).strip(),
                        "notes": str(payload.get("notes", d.get("notes", ""))).strip(),
                        "done": bool(payload.get("done", d.get("done", False))),
                    }
                    self.db["deadlines"][idx] = updated
                    self._commit_mutation()
                    return copy.deepcopy(updated)
        return None

    def delete_deadline(self, did: str) -> bool:
        with self._lock:
            before = len(self.db["deadlines"])
            self.db["deadlines"] = [d for d in self.db["deadlines"] if d.get("id") != did]
            if len(self.db["deadlines"]) != before:
                self._commit_mutation()
                return True
        return False

    # ── Checklist ─────────────────────────────────────────────────────────
    def list_checklist(self) -> list[dict]:
        with self._lock:
            return copy.deepcopy(self.db["checklist"])

    def add_checklist_item(self, payload: dict) -> dict:
        with self._lock:
            item = {
                "id": f"chk-{uuid.uuid4().hex[:8]}",
                "category": str(payload.get("category") or "Umum").strip(),
                "title": str(payload.get("title") or "").strip(),
                "done": bool(payload.get("done", False)),
            }
            self.db["checklist"].append(item)
            self._commit_mutation()
            return copy.deepcopy(item)

    def update_checklist_item(self, cid: str, payload: dict) -> dict | None:
        with self._lock:
            for idx, c in enumerate(self.db["checklist"]):
                if c.get("id") == cid:
                    updated = {
                        "id": cid,
                        "category": str(payload.get("category", c["category"])).strip(),
                        "title": str(payload.get("title", c["title"])).strip(),
                        "done": bool(payload.get("done", c.get("done", False))),
                    }
                    self.db["checklist"][idx] = updated
                    self._commit_mutation()
                    return copy.deepcopy(updated)
        return None

    def delete_checklist_item(self, cid: str) -> bool:
        with self._lock:
            before = len(self.db["checklist"])
            self.db["checklist"] = [c for c in self.db["checklist"] if c.get("id") != cid]
            if len(self.db["checklist"]) != before:
                self._commit_mutation()
                return True
        return False

    # ── Portfolio (JSON Resume) ───────────────────────────────────────────
    def get_portfolio(self) -> dict:
        with self._lock:
            return copy.deepcopy(self.db["portfolio"])

    def save_portfolio(self, resume: dict) -> dict:
        with self._lock:
            base = copy.deepcopy(cfg.EMPTY_RESUME)
            if isinstance(resume, dict):
                for k, v in resume.items():
                    base[k] = v
            self.db["portfolio"] = base
            self._commit_mutation()
            return copy.deepcopy(self.db["portfolio"])

    # ── Google Sheets Push / Pull ─────────────────────────────────────────
    def push_to_sheets(self) -> dict:
        mode = self.get_mode()
        with self._lock:
            snapshot = copy.deepcopy(self.db)

        if mode == "gspread":
            try:
                import gspread
                gc = gspread.service_account(filename=str(cfg.GOOGLE_SERVICE_ACCOUNT_FILE))
                sh = gc.open_by_key(cfg.GOOGLE_SHEET_ID)
                self._gspread_write_all(sh, snapshot)
                self.last_sync_at = _now_iso()
                self.last_sync_msg = "Berhasil push seluruh data ke Google Sheets via Service Account."
                return {"ok": True, "mode": mode, "message": self.last_sync_msg}
            except Exception as e:
                self.last_sync_msg = f"Gagal push via gspread: {e}"
                return {"ok": False, "mode": mode, "message": self.last_sync_msg}

        if mode == "apps_script":
            try:
                resp = requests.post(
                    cfg.GOOGLE_APPS_SCRIPT_URL,
                    json={"action": "sync_all", "data": self._serialize_tables(snapshot, for_apps_script=True)},
                    timeout=30,
                )
                if not resp.ok:
                    raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
                self.last_sync_at = _now_iso()
                self.last_sync_msg = "Berhasil push seluruh data ke Google Sheets via Apps Script."
                return {"ok": True, "mode": mode, "message": self.last_sync_msg}
            except Exception as e:
                self.last_sync_msg = f"Gagal push via Apps Script: {e}"
                return {"ok": False, "mode": mode, "message": self.last_sync_msg}

        self.last_sync_msg = (
            "Mode saat ini: Baca Publik + Cache Lokal. Untuk menulis 2-arah ke Google Sheets, "
            "deploy scripts/google_apps_script.gs ke GOOGLE_APPS_SCRIPT_URL di .env, "
            "atau letakkan credentials/service_account.json."
        )
        return {"ok": False, "mode": mode, "needs_setup": True, "message": self.last_sync_msg}

    def pull_from_sheets(self, force: bool = False) -> dict:
        mode = self.get_mode()
        with self._lock:
            gen_before = self._write_gen

        if mode == "gspread":
            try:
                import gspread
                gc = gspread.service_account(filename=str(cfg.GOOGLE_SERVICE_ACCOUNT_FILE))
                sh = gc.open_by_key(cfg.GOOGLE_SHEET_ID)
                tables = {}
                existing = {ws.title: ws for ws in sh.worksheets()}
                for tab in self.TABS:
                    if tab in existing:
                        tables[tab] = existing[tab].get_all_records()
                applied = self._apply_pulled_tables(tables, expected_gen=None if force else gen_before)
                self.last_sync_at = _now_iso()
                self.last_sync_msg = f"Pull gspread selesai: {applied}"
                return {"ok": True, "mode": mode, "message": self.last_sync_msg}
            except Exception as e:
                self.last_sync_msg = f"Pull gspread gagal: {e}"
                return {"ok": False, "mode": mode, "message": self.last_sync_msg}

        if mode == "apps_script":
            try:
                resp = requests.get(
                    cfg.GOOGLE_APPS_SCRIPT_URL, params={"action": "read_all"}, timeout=30
                )
                if not resp.ok:
                    raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
                tables = resp.json()
                applied = self._apply_pulled_tables(tables, expected_gen=None if force else gen_before)
                self.last_sync_at = _now_iso()
                self.last_sync_msg = f"Pull Apps Script selesai: {applied}"
                return {"ok": True, "mode": mode, "message": self.last_sync_msg}
            except Exception as e:
                self.last_sync_msg = f"Pull Apps Script gagal: {e}"
                return {"ok": False, "mode": mode, "message": self.last_sync_msg}

        # Public CSV read fallback
        tables = {}
        try:
            for tab in self.TABS:
                url = (
                    f"https://docs.google.com/spreadsheets/d/{cfg.GOOGLE_SHEET_ID}"
                    f"/gviz/tq?tqx=out:csv&sheet={tab}"
                )
                r = requests.get(url, timeout=15)
                if r.ok and r.text.strip():
                    reader = csv.DictReader(io.StringIO(r.text))
                    rows = [row for row in reader if any(str(v).strip() for v in row.values())]
                    if rows:
                        tables[tab] = rows
            if not tables:
                self.last_sync_at = _now_iso()
                self.last_sync_msg = "Spreadsheet masih kosong (0 baris). Cache lokal tetap dipertahankan."
                return {"ok": True, "mode": mode, "empty": True, "message": self.last_sync_msg}
            applied = self._apply_pulled_tables(tables, expected_gen=None if force else gen_before)
            self.last_sync_at = _now_iso()
            self.last_sync_msg = f"Berhasil pull CSV publik: {applied}"
            return {"ok": True, "mode": mode, "message": self.last_sync_msg}
        except Exception as e:
            self.last_sync_msg = f"Pull CSV publik gagal: {e}"
            return {"ok": False, "mode": mode, "message": self.last_sync_msg}

    def _serialize_tables(self, snapshot: dict, for_apps_script: bool = False) -> dict:
        courses_rows = [
            {
                "slug": c.get("slug", ""),
                "name": c.get("name", ""),
                "provider": c.get("provider", ""),
                "institution": c.get("institution", ""),
                "industry": c.get("industry", ""),
                "is_free": c.get("is_free", True),
                "price_label": c.get("price_label", ""),
                "rating": f"'{c.get('rating', 0)}" if for_apps_script else c.get("rating", 0),
                "review_count": int(c.get("review_count") or 0),
                "duration_text": c.get("duration_text", ""),
                "subjects": c.get("subjects", ""),
                "url": c.get("url", ""),
                "image_url": c.get("image_url", ""),
                "description": c.get("description", ""),
                "saved": bool(c.get("saved", False)),
                "completed": bool(c.get("completed", False)),
            }
            for c in snapshot.get("courses", [])
        ]
        project_rows = [
            {
                "id": p.get("id", ""),
                "name": p.get("name", ""),
                "semester": p.get("semester", 5),
                "course_name": p.get("course_name", ""),
                "role": p.get("role", ""),
                "startDate": (f"'{p.get('startDate', '')}" if (for_apps_script and p.get("startDate")) else p.get("startDate", "")),
                "endDate": (f"'{p.get('endDate', '')}" if (for_apps_script and p.get("endDate")) else p.get("endDate", "")),
                "description": p.get("description", ""),
                "keywords": json.dumps(p.get("keywords", []), ensure_ascii=False),
                "highlights": json.dumps(p.get("highlights", []), ensure_ascii=False),
                "url": p.get("url", ""),
                "updated_at": p.get("updated_at", ""),
            }
            for p in snapshot.get("projects", [])
        ]
        if not project_rows:
            project_rows = [{
                "id": "_template",
                "name": "(Contoh baris panduan - silakan tambah proyek dari web atau isi baris baru di bawah)",
                "semester": 5,
                "course_name": "Nama Mata Kuliah",
                "role": "Peran Kamu",
                "startDate": "'2026-08" if for_apps_script else "2026-08",
                "endDate": "'2026-11" if for_apps_script else "2026-11",
                "description": "Deskripsi singkat proyek",
                "keywords": '["Python", "IoT"]',
                "highlights": '["Pencapaian 1"]',
                "url": "https://github.com/...",
                "updated_at": _now_iso(),
            }]
        deadline_rows = [
            {
                **d,
                "due_date": (f"'{d.get('due_date', '')}" if (for_apps_script and d.get("due_date")) else d.get("due_date", "")),
            }
            for d in snapshot.get("deadlines", [])
        ]
        checklist_rows = snapshot.get("checklist", [])
        porto = snapshot.get("portfolio") or {}
        b = porto.get("basics") or {}
        loc = b.get("location") or {}
        skills_summary = ", ".join(
            f"{s.get('name', '')}: {', '.join(s.get('keywords') or [])}".strip(": ")
            for s in (porto.get("skills") or [])
            if s.get("name") or s.get("keywords")
        )
        rd = compute_readiness(snapshot)
        phone_val = b.get("phone", "")
        portfolio_rows = [
            {
                "key": "main_resume",
                "nama_lengkap": b.get("name", ""),
                "bidang_profesional": b.get("label", ""),
                "email": b.get("email", ""),
                "telepon": f"'{phone_val}" if (for_apps_script and phone_val) else phone_val,
                "kota": loc.get("city", ""),
                "provinsi": loc.get("region", ""),
                "target_industry": snapshot.get("target_industry", cfg.INDUSTRIES[0]),
                "skor_kesiapan_pct": rd.get("overall_pct", 0),
                "ringkasan_profil": b.get("summary", ""),
                "ringkasan_skill": skills_summary,
                "jumlah_proyek_sem1_5": len(snapshot.get("projects") or []),
                "updated_at": _now_iso(),
                "resume_json": json.dumps(porto, ensure_ascii=False),
            }
        ]
        return {
            "courses": courses_rows,
            "projects": project_rows,
            "deadlines": deadline_rows,
            "checklist": checklist_rows,
            "portfolio": portfolio_rows,
        }

    def _gspread_write_all(self, sh, snapshot: dict):
        tables = self._serialize_tables(snapshot, for_apps_script=False)
        existing = {ws.title: ws for ws in sh.worksheets()}
        for tab, rows in tables.items():
            ws = existing.get(tab) or sh.add_worksheet(title=tab, rows=max(50, len(rows) + 10), cols=20)
            ws.clear()
            if not rows:
                continue
            headers = list(rows[0].keys())
            values = [headers] + [[str(r.get(h, "")) for h in headers] for r in rows]
            ws.update("A1", values)

    def _apply_pulled_tables(self, tables: dict, expected_gen: int | None = None) -> str:
        updated = []
        with self._lock:
            if expected_gen is not None and self._write_gen != expected_gen:
                return "dilewati (ada perubahan lokal lebih baru)"
            existing_courses = {c.get("slug"): c for c in self.db.get("courses", []) if c.get("slug")}

            if tables.get("courses"):
                parsed = []
                for r in tables["courses"]:
                    slug = str(r.get("slug") or "").strip()
                    if not slug:
                        continue
                    prev = existing_courses.get(slug, {})
                    parsed.append({
                        "slug": slug,
                        "name": str(r.get("name") or "").strip(),
                        "provider": str(r.get("provider") or "").strip(),
                        "institution": str(r.get("institution") or "").strip(),
                        "industry": str(r.get("industry") or cfg.classify_industry(r.get("name", ""), r.get("subjects", ""), r.get("description", ""))).strip(),
                        "is_free": _parse_bool(r.get("is_free", True)),
                        "price_label": str(r.get("price_label") or "Free").strip(),
                        "rating": _parse_float(r.get("rating"), fallback=prev.get("rating", 0.0)),
                        "review_count": _parse_int(r.get("review_count"), fallback=prev.get("review_count", 0)),
                        "duration_text": str(r.get("duration_text") or "").strip(),
                        "subjects": str(r.get("subjects") or "").strip(),
                        "url": str(r.get("url") or "").strip(),
                        "image_url": str(r.get("image_url") or "").strip(),
                        "description": str(r.get("description") or "").strip(),
                        "level": str(r.get("level") if "level" in r else prev.get("level", "")).strip(),
                        "language": str(r.get("language") if "language" in r else prev.get("language", "")).strip(),
                        "certificate": str(r.get("certificate") if "certificate" in r else prev.get("certificate", "")).strip(),
                        "reviews": prev.get("reviews", []),
                        "scraped_at": prev.get("scraped_at", ""),
                        "saved": _parse_bool(r.get("saved", False)),
                        "completed": _parse_bool(r.get("completed", False)),
                    })
                if parsed:
                    self.db["courses"] = parsed
                    updated.append(f"courses({len(parsed)})")

            if tables.get("projects"):
                projs = []
                for r in tables["projects"]:
                    rid = str(r.get("id") or "").strip()
                    if rid.startswith("_"):
                        continue
                    if not str(r.get("name") or "").strip():
                        continue
                    projs.append(self._normalize_project({
                        **r,
                        "startDate": _parse_sheet_date(r.get("startDate")),
                        "endDate": _parse_sheet_date(r.get("endDate")),
                        "keywords": _parse_json_cell(r.get("keywords"), []),
                        "highlights": _parse_json_cell(r.get("highlights"), []),
                    }))
                self.db["projects"] = projs
                updated.append(f"projects({len(projs)})")

            if tables.get("deadlines"):
                dls = [
                    {
                        "id": str(r.get("id") or f"dl-{uuid.uuid4().hex[:6]}"),
                        "title": str(r.get("title") or "").strip(),
                        "category": str(r.get("category") or "Magang").strip(),
                        "due_date": _parse_sheet_date(r.get("due_date")),
                        "notes": str(r.get("notes") or "").strip(),
                        "done": _parse_bool(r.get("done", False)),
                    }
                    for r in tables["deadlines"] if str(r.get("title") or "").strip()
                ]
                self.db["deadlines"] = dls
                updated.append(f"deadlines({len(dls)})")

            if tables.get("checklist"):
                chks = [
                    {
                        "id": str(r.get("id") or f"chk-{uuid.uuid4().hex[:6]}"),
                        "category": str(r.get("category") or "Umum").strip(),
                        "title": str(r.get("title") or "").strip(),
                        "done": _parse_bool(r.get("done", False)),
                    }
                    for r in tables["checklist"] if str(r.get("title") or "").strip()
                ]
                self.db["checklist"] = chks
                updated.append(f"checklist({len(chks)})")

            if tables.get("portfolio"):
                row = tables["portfolio"][0]
                ti = str(row.get("target_industry") or "").strip()
                if ti in cfg.INDUSTRIES:
                    self.db["target_industry"] = ti
                rj = _parse_json_cell(row.get("resume_json"), None)
                porto = rj if isinstance(rj, dict) else copy.deepcopy(cfg.EMPTY_RESUME)
                basics = porto.setdefault("basics", copy.deepcopy(cfg.EMPTY_RESUME["basics"]))
                loc = basics.setdefault("location", {"city": "", "countryCode": "ID", "region": ""})
                if "nama_lengkap" in row and str(row.get("nama_lengkap") or "").strip():
                    basics["name"] = str(row["nama_lengkap"]).strip()
                if "bidang_profesional" in row and str(row.get("bidang_profesional") or "").strip():
                    basics["label"] = str(row["bidang_profesional"]).strip()
                if "email" in row and str(row.get("email") or "").strip():
                    basics["email"] = str(row["email"]).strip()
                if "telepon" in row and str(row.get("telepon") or "").strip():
                    basics["phone"] = str(row["telepon"]).strip().lstrip("'")
                if "kota" in row and str(row.get("kota") or "").strip():
                    loc["city"] = str(row["kota"]).strip()
                if "provinsi" in row and str(row.get("provinsi") or "").strip():
                    loc["region"] = str(row["provinsi"]).strip()
                if "ringkasan_profil" in row and str(row.get("ringkasan_profil") or "").strip():
                    basics["summary"] = str(row["ringkasan_profil"]).strip()
                self.db["portfolio"] = porto
                updated.append("portfolio")

            if updated:
                self._save_local()
        return ", ".join(updated) if updated else "tidak ada tab yang berubah"
