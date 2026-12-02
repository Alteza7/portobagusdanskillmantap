"""
backend/ai_service.py
Integrasi Groq AI (LLM) dan publikasi JSON Resume API.
"""
import json
import requests

from backend import config as cfg


def ai_chat(
    system_prompt: str,
    user_prompt: str,
    json_mode: bool = False,
    temperature: float = 0.7,
) -> str:
    """Kirim permintaan chat ke Groq API. Kembalikan teks atau raise RuntimeError."""
    if not cfg.GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY belum diisi di file .env.")

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {cfg.GROQ_API_KEY}",
    }
    payload = {
        "model": cfg.GROQ_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": 4096,
        "temperature": temperature,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    resp = requests.post(
        f"{cfg.GROQ_BASE_URL}/chat/completions",
        headers=headers,
        json=payload,
        timeout=60,
    )
    if not resp.ok:
        raise RuntimeError(f"Groq HTTP {resp.status_code}: {resp.text[:300]}")
    data = resp.json()
    content = (data["choices"][0]["message"].get("content") or "").strip()
    return content


def safe_ai_chat(
    system_prompt: str,
    user_prompt: str,
    json_mode: bool = False,
    temperature: float = 0.2,
) -> str:
    """Versi aman untuk Interview engine: kembalikan string kosong saat error."""
    try:
        return ai_chat(system_prompt, user_prompt, json_mode=json_mode, temperature=temperature)
    except Exception:
        return ""


def clean_ai_json(raw: str) -> str:
    clean = (raw or "").strip()
    if clean.startswith("```"):
        clean = clean.split("\n", 1)[1] if "\n" in clean else clean[3:]
    if clean.endswith("```"):
        clean = clean.rsplit("```", 1)[0]
    return clean.strip()


def generate_summary(resume_data: dict) -> str:
    basics = resume_data.get("basics") or {}
    prompt = (
        f"Buatkan summary/ringkasan profil profesional untuk resume/CV mahasiswa/lulusan.\n"
        f"Nama: {basics.get('name', '')}\n"
        f"Jabatan: {basics.get('label', '')}\n"
        f"Pengalaman kerja: {json.dumps(resume_data.get('work', []), ensure_ascii=False)}\n"
        f"Pendidikan: {json.dumps(resume_data.get('education', []), ensure_ascii=False)}\n"
        f"Proyek: {json.dumps(resume_data.get('projects', []), ensure_ascii=False)}\n"
        f"Skills: {json.dumps(resume_data.get('skills', []), ensure_ascii=False)}\n\n"
        f"Gunakan HANYA fakta dari data di atas (jangan mengarang angka atau pengalaman). "
        f"Buat dalam 2-4 kalimat profesional dalam bahasa Inggris. Kembalikan teks summary saja."
    )
    return ai_chat(
        "You are a professional resume writer. Write concise, factual, impactful summaries.",
        prompt,
        temperature=0.4,
    )


def generate_work_highlights(work_list: list[dict]) -> list[dict]:
    if not work_list:
        return []
    prompt = (
        f"Berikut data pengalaman kerja:\n"
        f"{json.dumps(work_list, ensure_ascii=False, indent=2)}\n\n"
        f"Untuk setiap pekerjaan, rapikan dan buat 3-5 highlights pencapaian yang profesional "
        f"berdasarkan informasi yang ada.\n"
        f'Kembalikan JSON object: {{"work": [...]}} dengan urutan item yang sama dan highlights terisi.'
    )
    raw = ai_chat(
        "You are a career coach. Improve work highlights strictly based on provided facts. Return valid JSON.",
        prompt,
        json_mode=True,
        temperature=0.3,
    )
    parsed = json.loads(clean_ai_json(raw))
    if isinstance(parsed, dict) and isinstance(parsed.get("work"), list):
        return parsed["work"]
    if isinstance(parsed, list):
        return parsed
    raise ValueError("Format respons AI tidak berisi daftar work.")


def suggest_skills(resume_data: dict) -> list[dict]:
    basics = resume_data.get("basics") or {}
    prompt = (
        f"Berdasarkan data portofolio berikut:\n"
        f"Jabatan: {basics.get('label', '')}\n"
        f"Work: {json.dumps(resume_data.get('work', []), ensure_ascii=False)}\n"
        f"Education: {json.dumps(resume_data.get('education', []), ensure_ascii=False)}\n"
        f"Projects: {json.dumps(resume_data.get('projects', []), ensure_ascii=False)}\n\n"
        f"Sarankan 4-6 kategori skill beserta keywords yang relevan untuk persiapan magang.\n"
        f'Kembalikan JSON object: {{"skills": [{{"name":"...","level":"Intermediate","keywords":["..."]}}]}}'
    )
    raw = ai_chat(
        "You are a technical career advisor for polytechnic engineering students. Return valid JSON.",
        prompt,
        json_mode=True,
        temperature=0.4,
    )
    parsed = json.loads(clean_ai_json(raw))
    if isinstance(parsed, dict) and isinstance(parsed.get("skills"), list):
        return parsed["skills"]
    if isinstance(parsed, list):
        return parsed
    raise ValueError("Format respons AI tidak berisi daftar skills.")


def recommend_courses_and_skills(
    industry: str,
    portfolio: dict,
    projects: list[dict],
    courses: list[dict],
) -> dict:
    """Analisis gap skill mahasiswa & pilih kursus paling relevan dari katalog."""
    same_ind = [c for c in courses if c.get("industry") == industry]
    others = [c for c in courses if c.get("industry") != industry]
    candidates = (same_ind[:22] + others[:8])[:30]

    compact_courses = [
        {
            "slug": c.get("slug"),
            "name": c.get("name"),
            "provider": c.get("provider"),
            "industry": c.get("industry"),
            "is_free": c.get("is_free"),
            "rating": c.get("rating"),
            "subjects": c.get("subjects"),
        }
        for c in candidates
    ]

    profile = {
        "target_industry": industry,
        "label": (portfolio.get("basics") or {}).get("label", ""),
        "existing_skills": portfolio.get("skills", []),
        "projects_sem1_5": [
            {"name": p.get("name"), "keywords": p.get("keywords", [])}
            for p in projects[:10]
        ],
    }

    prompt = (
        f"Profil mahasiswa PENS semester 5:\n{json.dumps(profile, ensure_ascii=False)}\n\n"
        f"Katalog kursus tersedia:\n{json.dumps(compact_courses, ensure_ascii=False)}\n\n"
        f"Tugas:\n"
        f"1. Pilih 4 sampai 6 slug kursus PALING RELEVAN dari daftar di atas untuk target industri '{industry}'.\n"
        f"2. Identifikasi 3-5 skill gap penting yang perlu diperkuat sebelum magang.\n"
        f"3. Tulis ringkasan rencana belajar singkat (2-3 kalimat Bahasa Indonesia).\n"
        f'Kembalikan JSON object persis dengan kunci: '
        f'{{"recommended_slugs": ["..."], "skill_gaps": ["..."], "study_plan": "..."}}'
    )

    raw = ai_chat(
        "You are an internship readiness mentor for PENS students. Pick ONLY slugs that exist in the catalog.",
        prompt,
        json_mode=True,
        temperature=0.3,
    )
    parsed = json.loads(clean_ai_json(raw))
    valid_slugs = {c["slug"] for c in compact_courses}
    slugs = [s for s in parsed.get("recommended_slugs", []) if s in valid_slugs]
    return {
        "recommended_slugs": slugs,
        "skill_gaps": [str(g) for g in parsed.get("skill_gaps", [])][:6],
        "study_plan": str(parsed.get("study_plan") or "").strip(),
    }


def publish_jsonresume(resume_data: dict) -> dict:
    if not cfg.JSONRESUME_API_KEY:
        raise RuntimeError("JSONRESUME_API_KEY belum diisi di .env.")
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {cfg.JSONRESUME_API_KEY}",
    }
    resp = requests.put(
        "https://jsonresume.org/api/oauth/resume",
        headers=headers,
        json=resume_data,
        timeout=30,
    )
    if not resp.ok:
        raise RuntimeError(f"jsonresume.org HTTP {resp.status_code}: {resp.text[:300]}")
    return {"ok": True, "message": "Resume berhasil di-publish ke jsonresume.org!"}
