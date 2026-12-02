"""
backend/config.py
Konfigurasi terpusat, path direktori, env loader, dan taksonomi industri PENS.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
CACHE_DIR = DATA_DIR / "cache"
CREDENTIALS_DIR = BASE_DIR / "credentials"
STATIC_DIR = BASE_DIR / "static"

for _d in (DATA_DIR, OUTPUT_DIR, CACHE_DIR, CREDENTIALS_DIR, STATIC_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def _load_env():
    """Muat variabel dari file .env di root proyek tanpa bergantung python-dotenv."""
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k:
                os.environ.setdefault(k, v)


_load_env()

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_BASE_URL = os.environ.get("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")

JSONRESUME_API_KEY = os.environ.get("JSONRESUME_API_KEY", "")
JSONRESUME_THEME = "government-standard"

GOOGLE_SHEET_ID = os.environ.get(
    "GOOGLE_SHEET_ID", "1VJY2eZPfEQJQI2cIZTFN4dQMgBniGU0AEElmilG0v_o"
)
GOOGLE_SHEET_URL = f"https://docs.google.com/spreadsheets/d/{GOOGLE_SHEET_ID}/edit"

_sa_env = os.environ.get("GOOGLE_SERVICE_ACCOUNT_FILE", "credentials/service_account.json")
GOOGLE_SERVICE_ACCOUNT_FILE = (
    Path(_sa_env) if Path(_sa_env).is_absolute() else (BASE_DIR / _sa_env)
)
GOOGLE_APPS_SCRIPT_URL = os.environ.get("GOOGLE_APPS_SCRIPT_URL", "").strip()
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8000"))

INDUSTRIES = [
    "Software & Web",
    "AI & Data Science",
    "Computer Systems & CS",
    "STEM & Engineering",
    "General & Soft Skills",
]

_INDUSTRY_RULES = [
    (
        "AI & Data Science",
        [
            "artificial intelligence", "generative ai", "machine learning",
            "deep learning", "data science", "data analytics", "neural network",
            "nlp", "natural language", "computer vision", "llm", "chatgpt",
            "prompt engineering", "pytorch", "tensorflow", "pandas", "scikit",
            "big data", "ai ", " ai", "mlops",
        ],
    ),
    (
        "Software & Web",
        [
            "web development", "html", "css", "javascript", "typescript",
            "react", "next.js", "vue", "angular", "node.js", "frontend",
            "backend", "full stack", "fullstack", "devops", "cloud computing",
            "docker", "kubernetes", "cybersecurity", "security", "api",
            "software engineering", "mobile app", "flutter", "android", "git",
            "ui/ux", "ux design",
        ],
    ),
    (
        "Computer Systems & CS",
        [
            "computer science", "programming", "algorithm", "data structure",
            "database", "sql", "embedded", "microcontroller", "iot", "network",
            "networking", "operating system", "linux", "c++", "rust", "java",
            "python", "system", "compiler", "hardware", "robotics",
        ],
    ),
    (
        "STEM & Engineering",
        [
            "stem", "mathematics", "math", "calculus", "linear algebra",
            "statistics", "probability", "physics", "quantum", "engineering",
            "electronics", "chemistry", "biology", "environmental", "science",
            "signal processing", "control system",
        ],
    ),
]


def classify_industry(name: str = "", subjects: str = "", description: str = "") -> str:
    """Klasifikasikan kursus ke salah satu dari 5 target industri PENS."""
    blob = f" {name} {subjects} {description} ".lower()
    for industry, keywords in _INDUSTRY_RULES:
        for kw in keywords:
            if kw in blob:
                return industry
    return "General & Soft Skills"


EMPTY_RESUME = {
    "$schema": "https://raw.githubusercontent.com/jsonresume/resume-schema/v1.0.0/schema.json",
    "basics": {
        "name": "",
        "label": "",
        "email": "",
        "phone": "",
        "url": "",
        "summary": "",
        "location": {"city": "", "countryCode": "ID", "region": ""},
        "profiles": [],
    },
    "work": [],
    "education": [],
    "skills": [],
    "projects": [],
    "awards": [],
    "certificates": [],
    "languages": [],
    "interests": [],
    "references": [],
    "volunteer": [],
    "publications": [],
    "meta": {"theme": JSONRESUME_THEME},
}
