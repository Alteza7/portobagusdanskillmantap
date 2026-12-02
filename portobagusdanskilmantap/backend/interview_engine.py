"""
backend/interview_engine.py
Mesin wawancara AI tanpa GUI untuk mengumpulkan data portofolio mahasiswa satu per satu.
"""
import json
import re
import threading
import uuid

STEPS = [
    {
        "key": "basics", "kind": "single", "label": "data pribadi",
        "intro": "Mulai dari data pribadi.",
        "fields": {
            "name": ("Nama lengkap", True, "str"),
            "label": ("Jabatan atau bidang profesional (mis. Embedded Systems Engineer)", True, "str"),
            "email": ("Email", True, "str"),
            "phone": ("Nomor telepon", False, "str"),
            "city": ("Kota domisili", False, "str"),
            "region": ("Provinsi", False, "str"),
            "url": ("Website atau portfolio pribadi", False, "str"),
            "profiles": ("Akun GitHub/LinkedIn/dll beserta username atau URL-nya", False, "profiles"),
        },
    },
    {
        "key": "work", "kind": "list", "label": "pengalaman kerja/magang/organisasi",
        "intro": "Sekarang pengalaman kerja atau organisasi. Kita bahas satu per satu.",
        "fields": {
            "name": ("Nama perusahaan atau organisasi", True, "str"),
            "position": ("Posisi atau peranmu", True, "str"),
            "startDate": ("Kapan mulai (bulan dan tahun)", True, "str"),
            "endDate": ("Kapan selesai, atau masih berjalan", False, "str"),
            "summary": ("Gambaran singkat tempat atau perannya", False, "str"),
            "highlights": ("Apa saja yang kamu kerjakan atau capai di sana", True, "list"),
        },
    },
    {
        "key": "education", "kind": "list", "label": "pendidikan",
        "intro": "Selanjutnya pendidikan.",
        "fields": {
            "institution": ("Nama institusi", True, "str"),
            "studyType": ("Jenjang (D3/D4/S1/dll)", True, "str"),
            "area": ("Jurusan atau program studi", True, "str"),
            "startDate": ("Tahun mulai", False, "str"),
            "endDate": ("Tahun lulus atau perkiraan lulus", False, "str"),
            "score": ("IPK", False, "str"),
            "courses": ("Mata kuliah yang relevan", False, "list"),
        },
    },
    {
        "key": "projects", "kind": "list", "label": "proyek",
        "intro": "Sekarang proyek-proyekmu.",
        "fields": {
            "name": ("Nama proyek", True, "str"),
            "description": ("Proyek itu tentang apa", True, "str"),
            "keywords": ("Teknologi atau tools yang dipakai", False, "list"),
            "highlights": ("Hasil atau bagian yang kamu kerjakan", False, "list"),
            "url": ("Link proyek (GitHub/demo)", False, "str"),
        },
    },
    {
        "key": "skills", "kind": "list", "label": "kategori skill",
        "intro": "Terakhir, skill. Kita kelompokkan per kategori.",
        "fields": {
            "name": ("Nama kategori (mis. Bahasa Pemrograman, Embedded, Networking)", True, "str"),
            "keywords": ("Skill-skill di kategori itu", True, "list"),
        },
    },
]
STEPS_BY_KEY = {s["key"]: s for s in STEPS}

EXTRA_DEFAULTS = {
    "skills": {"level": ""},
    "projects": {"startDate": "", "endDate": ""},
}

NEG = re.compile(
    r"^\s*(-|—|(tidak|nggak|gak|ga|enggak|engga|belum|no|nope|sudah|udah|cukup|"
    r"lewati|skip|itu\s+saja|itu\s+aja)(\s+(ada|punya|lagi|dulu|cukup))?)\s*[.!]*\s*$",
    re.I,
)
YES = re.compile(r"^\s*(ya|iya|yes|y|ada|punya|yap|oke|ok)\s*[.!]*\s*$", re.I)
PRESENT = {"sekarang", "saat ini", "present", "now", "current", "masih berjalan"}


def _parse_json(raw: str):
    clean = (raw or "").strip()
    if clean.startswith("```"):
        clean = clean.split("\n", 1)[1] if "\n" in clean else clean[3:]
    if clean.endswith("```"):
        clean = clean.rsplit("```", 1)[0]
    try:
        return json.loads(clean.strip())
    except (json.JSONDecodeError, ValueError):
        return None


def _norm(v, t):
    if v is None:
        return None
    if t == "str":
        if isinstance(v, (list, dict)):
            return None
        s = str(v).strip()
        return s if s and s.lower() not in ("null", "none", "n/a") else None
    if t == "list":
        if isinstance(v, str):
            v = [v]
        if not isinstance(v, list):
            return None
        out = [str(x).strip() for x in v if x is not None and str(x).strip()]
        return out or None
    if t == "profiles":
        if not isinstance(v, list):
            return None
        out = []
        for p in v:
            if isinstance(p, dict) and (p.get("network") or p.get("username")):
                out.append({k: str(p.get(k) or "").strip() for k in ("network", "username", "url")})
        return out or None
    return None


class Interview:
    def __init__(self, chat):
        self.chat = chat
        self.step_i = 0
        self.state = "fill"
        self.data = {s["key"]: ({} if s["kind"] == "single" else []) for s in STEPS}
        self.item = {}
        self.resolved = set()
        self.asked = {}
        self.chunk = []
        self.last_q = ""
        self.summary = ""
        self.done = False

    def start(self) -> str:
        return (
            "Halo! Aku akan menanyakan datamu satu per satu supaya portofolio lengkap. "
            "Jawab seadanya, dan ketik 'lewati' kalau tidak ada. "
            "Aku hanya memakai apa yang kamu sampaikan, tidak mengarang.\n\n"
            + self._start_step()
        )

    def answer(self, text: str) -> str:
        if self.done:
            return "Wawancara sudah selesai."
        text = text.strip()
        if self.state == "gate":
            if NEG.match(text):
                return self._next_step()
            self._begin_item()
            return self._fill(text)
        return self._fill(text)

    def finish(self) -> str:
        if self.state == "fill" and self.item and self.step_i < len(STEPS):
            self._commit_item(STEPS[self.step_i])
        self.done = True
        facts = {k: v for k, v in self.data.items() if v}
        msg = "Selesai! Semua jawabanmu sudah masuk ke editor portofolio. Periksa tiap tab, lalu cetak atau publish."
        if facts:
            s = self.chat(
                "You are a professional resume writer. Write a concise summary using "
                "ONLY the facts provided. Never add facts, numbers, or achievements "
                "that are not in the data.",
                "Write a 2-3 sentence professional summary in English for this resume "
                "data:\n" + json.dumps(facts, ensure_ascii=False)
                + "\nReturn only the summary text.",
                temperature=0.3,
            )
            self.summary = (s or "").strip()
            if self.summary:
                msg += " Ringkasan profil dibuat otomatis dari jawabanmu, boleh kamu edit."
        return msg

    def get_progress(self) -> dict:
        idx = min(self.step_i, len(STEPS) - 1)
        st = STEPS[idx]
        return {
            "step_index": len(STEPS) if self.done else idx,
            "total_steps": len(STEPS),
            "step_key": st["key"],
            "step_label": st["label"],
            "done": self.done,
            "steps": [{"key": s["key"], "label": s["label"]} for s in STEPS],
            "filled_counts": {
                "basics": 1 if self.data["basics"] else (1 if self.step_i == 0 and self.item else 0),
                "work": len(self.data["work"]),
                "education": len(self.data["education"]),
                "projects": len(self.data["projects"]),
                "skills": len(self.data["skills"]),
            },
        }

    def to_resume(self, base: dict) -> dict:
        r = json.loads(json.dumps(base))
        b = self.data["basics"]
        for k in ("name", "label", "email", "phone", "url"):
            if b.get(k):
                r["basics"][k] = b[k]
        for k in ("city", "region"):
            if b.get(k):
                r["basics"].setdefault("location", {})[k] = b[k]
        if b.get("profiles"):
            r["basics"]["profiles"] = b["profiles"]
        if self.summary:
            r["basics"]["summary"] = self.summary
        for key in ("work", "education", "projects", "skills"):
            items = self.data[key]
            if items:
                r[key] = [self._full(key, it) for it in items]
        return r

    def _start_step(self) -> str:
        st = STEPS[self.step_i]
        if st["kind"] == "single":
            self._begin_item()
            return st["intro"] + "\n" + self._next_question()
        self.state = "gate"
        return (
            f"{st['intro']}\nApakah kamu punya {st['label']}? "
            "(jawab 'tidak' untuk melewati bagian ini)"
        )

    def _begin_item(self):
        self.item, self.resolved, self.asked, self.chunk = {}, set(), {}, []
        self.state = "fill"

    def _fill(self, text: str) -> str:
        st = STEPS[self.step_i]
        if NEG.match(text):
            self.resolved.update(self.chunk)
        elif YES.match(text):
            self._bump()
        else:
            got = self._extract(st, text)
            if got is None:
                return (
                    "Maaf, aku gagal memproses jawaban itu (mungkin koneksi ke AI "
                    "sedang bermasalah). Coba kirim ulang ya."
                )
            self._merge(st, got)
        return self._next_question()

    def _next_question(self) -> str:
        st = STEPS[self.step_i]
        todo = [
            f
            for f, (_, req, _) in st["fields"].items()
            if f not in self.resolved and self.asked.get(f, 0) < (2 if req else 1)
        ]
        if not todo:
            return self._close_item()
        self.chunk = todo[:3]
        return self._phrase(st, self.chunk)

    def _close_item(self) -> str:
        st = STEPS[self.step_i]
        self._commit_item(st)
        if st["kind"] == "single":
            return self._next_step()
        self.state = "gate"
        return (
            f"Oke, tercatat. Ada {st['label']} lain yang mau ditambahkan? "
            "(jawab 'tidak' kalau sudah cukup)"
        )

    def _commit_item(self, st):
        if st["kind"] == "single":
            self.data[st["key"]] = self.item
        else:
            first = next(iter(st["fields"]))
            if self.item.get(first):
                self.data[st["key"]].append(self.item)
        self.item = {}

    def _next_step(self) -> str:
        self.step_i += 1
        if self.step_i >= len(STEPS):
            return self.finish()
        return self._start_step()

    def _bump(self):
        for f in self.chunk:
            self.asked[f] = self.asked.get(f, 0) + 1

    def _phrase(self, st, fields) -> str:
        descs = [
            st["fields"][f][0] + ("" if st["fields"][f][1] else " (opsional)")
            for f in fields
        ]
        fallback = "Tolong sebutkan: " + "; ".join(descs) + ". (Ketik 'lewati' kalau tidak ada.)"
        known = {k: v for k, v in self.item.items() if v}
        try:
            q = self.chat(
                "Kamu pewawancara ramah yang membantu user menyusun CV. Tulis SATU "
                "pesan singkat (maksimal 2 kalimat) dalam Bahasa Indonesia yang HANYA "
                "menanyakan hal-hal yang diminta. Jangan menebak atau menyarankan "
                "jawaban. Jika ada konteks yang sudah diketahui, boleh disebut agar "
                "terasa nyambung.",
                f"Bagian CV: {st['label']}\n"
                f"Sudah diketahui: {json.dumps(known, ensure_ascii=False)}\n"
                f"Tanyakan: {'; '.join(descs)}",
                temperature=0.4,
            )
        except Exception:
            q = ""
        self.last_q = (q or fallback).strip()
        return self.last_q

    def _extract(self, st, text: str):
        lines, example = [], {}
        for f, (d, _, t) in st["fields"].items():
            lines.append(f"- {f}: {d}")
            example[f] = (
                ["..."] if t == "list"
                else [{"network": "", "username": "", "url": ""}] if t == "profiles"
                else "..."
            )
        system = (
            "Kamu mengekstrak data untuk CV dari jawaban user (Bahasa Indonesia).\n"
            "ATURAN KETAT:\n"
            "- Hanya pakai informasi yang benar-benar ada di jawaban user. Jika suatu "
            "field tidak disebut, isi null.\n"
            "- Jangan mengarang nama, tanggal, angka, teknologi, atau pencapaian. "
            "Boleh merapikan kalimat, tapi jangan menambah fakta.\n"
            "- Tanggal ditulis YYYY-MM (atau YYYY jika bulan tidak disebut). Jika masih "
            'berjalan/sekarang, isi endDate dengan "sekarang".\n'
            "- Field berupa daftar: array string pendek, satu poin per item.\n"
            "- Balas HANYA JSON dengan kunci persis seperti contoh."
        )
        user = (
            f"Field:\n" + "\n".join(lines)
            + f"\n\nContoh format JSON:\n{json.dumps(example, ensure_ascii=False)}"
            + f"\n\nPertanyaan terakhir (konteks): {self.last_q}"
            + f'\nJawaban user:\n"""{text}"""'
        )
        try:
            raw = self.chat(system, user, json_mode=True, temperature=0)
        except Exception:
            return None
        got = _parse_json(raw)
        return got if isinstance(got, dict) else None

    def _merge(self, st, got: dict):
        for f, (_, _, t) in st["fields"].items():
            if f in self.item and f not in self.chunk:
                continue
            v = _norm(got.get(f), t)
            if v is None:
                continue
            if t == "str" and v.lower() in PRESENT:
                v = ""
            self.item[f] = v
            self.resolved.add(f)
        self._bump()

    def _full(self, key, item: dict) -> dict:
        out = {}
        for f, (_, _, t) in STEPS_BY_KEY[key]["fields"].items():
            out[f] = item.get(f, [] if t == "list" else "")
        out.update(EXTRA_DEFAULTS.get(key, {}))
        return out


class InterviewSessionManager:
    """Kelola sesi wawancara multi-request di web server."""

    def __init__(self):
        self._sessions: dict[str, Interview] = {}
        self._lock = threading.Lock()

    def create_session(self, chat_fn) -> tuple[str, Interview]:
        sid = uuid.uuid4().hex[:12]
        engine = Interview(chat_fn)
        with self._lock:
            self._sessions[sid] = engine
        return sid, engine

    def get_session(self, sid: str) -> Interview | None:
        with self._lock:
            return self._sessions.get(sid)

    def delete_session(self, sid: str):
        with self._lock:
            self._sessions.pop(sid, None)
