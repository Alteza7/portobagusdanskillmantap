"""
backend/render_portfolio.py
Resume (dict JSON Resume) -> HTML bergaya tema "Government Standard" -> PDF lokal.
Port mandiri untuk web app portobagusdanskillmantap (tanpa dependensi eksternal selain Edge/Chrome untuk PDF).
"""
import html
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlparse

PAPER = "A4"
_NOWIN = {"creationflags": 0x08000000} if os.name == "nt" else {}

MONTHS = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]

TITLES = {
    "summary": "Professional Summary",
    "work": "Professional Experience",
    "education": "Education",
    "skills": "Professional Skills",
    "projects": "Projects",
    "volunteer": "Volunteer Experience",
    "awards": "Awards and Honors",
    "publications": "Publications",
    "certificates": "Certifications",
    "languages": "Languages",
    "interests": "Professional Interests",
    "references": "References",
}
PRESENT = "Present"

CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { margin: 0; padding: 0; background: #ffffff; font-family: 'Times New Roman', Georgia, serif; }
.page { max-width: 8.5in; margin: 0 auto; padding: 1in; background: #ffffff;
        font-family: 'Times New Roman', Georgia, serif; font-size: 12pt; color: #000000; line-height: 1.4; }
header { text-align: center; margin-bottom: 24pt; padding-bottom: 12pt; border-bottom: 2pt solid #000000; }
h1 { font-size: 18pt; font-weight: bold; color: #000000; margin: 0 0 6pt 0; text-transform: uppercase; }
.label { font-size: 12pt; color: #000000; margin-bottom: 8pt; }
.contact { display: flex; justify-content: center; flex-wrap: wrap; gap: 12px; font-size: 11pt; color: #333333; }
.contact a { color: #000000; text-decoration: underline; }
.contact .item { display: inline-flex; align-items: center; gap: 4px; }
.contact .sep { color: #999999; }
section { margin-bottom: 2rem; }
h2 { font-size: 14pt; font-weight: bold; color: #000000; margin: 18pt 0 12pt 0; padding-bottom: 4pt;
     border-bottom: 1pt solid #000000; text-transform: uppercase; }
.summary { font-size: 12pt; line-height: 1.4; color: #000000; margin: 12pt 0 0 0; text-align: left; }
.entry { margin-bottom: 18pt; page-break-inside: avoid; }
.entry:last-child { margin-bottom: 0; }
.entry-head { margin-bottom: 6pt; }
h3 { font-size: 13pt; font-weight: bold; color: #000000; margin: 0 0 3pt 0; }
.org { font-size: 12pt; color: #000000; margin-bottom: 3pt; }
.dates { font-size: 11pt; color: #111827; font-style: italic; }
.dates span { font-size: 10pt; color: #666666; white-space: nowrap; }
.entry p { margin: 6pt 0; color: #000000; line-height: 1.4; font-size: 12pt; }
.entry ul { margin: 6pt 0 0 18pt; padding: 0; list-style-type: disc; }
.entry li { margin: 3pt 0; color: #000000; line-height: 1.4; font-size: 12pt; }
.edu { margin-bottom: 12pt; page-break-inside: avoid; }
.edu:last-child { margin-bottom: 0; }
.edu .degree { font-size: 12pt; color: #000000; margin-bottom: 3pt; }
.row { margin-bottom: 12pt; }
.row:last-child { margin-bottom: 0; }
h4 { font-size: 12pt; font-weight: bold; color: #000000; margin: 0 0 3pt 0; }
.row h4 { display: inline; }
.row .val { font-size: 12pt; color: #000000; font-weight: normal; }
.card { margin-bottom: 12pt; }
.card:last-child { margin-bottom: 0; }
.card p, .note { font-size: 12pt; color: #000000; margin: 3pt 0; line-height: 1.4; }
a { color: inherit; }
@media print {
  body { background: white; }
  .page { padding: 0; margin: 0; }
  section { page-break-inside: avoid; }
  h2 { page-break-after: avoid; }
  @page { size: __PAPER__; margin: 1in; }
}
"""


def _h(v) -> str:
    return html.escape(str(v if v is not None else "").strip())


def _safe_url(u):
    u = str(u or "").strip()
    if not u:
        return None
    if re.match(r"^[a-z][a-z0-9+.\-]*:", u, re.I):
        return u if u.lower().startswith(("http://", "https://")) else None
    return "https://" + u


def _link(url, text=None) -> str:
    safe = _safe_url(url)
    if not safe:
        return _h(text or url)
    shown = text or (urlparse(safe).netloc + urlparse(safe).path).rstrip("/")
    return (
        f'<a href="{html.escape(safe, quote=True)}" target="_blank" '
        f'rel="noopener noreferrer">{_h(shown)}</a>'
    )


def _fmt_date(d) -> str:
    d = str(d or "").strip()
    m = re.match(r"^(\d{4})-(\d{1,2})", d)
    if m and 1 <= int(m.group(2)) <= 12:
        return f"{MONTHS[int(m.group(2)) - 1]} {m.group(1)}"
    return d


def _dates(start, end) -> str:
    s, e = _fmt_date(start), _fmt_date(end)
    if s and not e:
        e = PRESENT
    text = " - ".join(x for x in (s, e) if x)
    return f'<div class="dates"><span>{_h(text)}</span></div>' if text else ""


def _lst(items) -> list:
    return [str(x).strip() for x in (items or []) if str(x).strip()]


def _bullets(items) -> str:
    items = _lst(items)
    return "<ul>" + "".join(f"<li>{_h(x)}</li>" for x in items) + "</ul>" if items else ""


def _section(key: str, body: str) -> str:
    return f"<section><h2>{_h(TITLES[key])}</h2>{body}</section>" if body.strip() else ""


def _header(b: dict) -> str:
    items = []
    if b.get("email"):
        items.append(
            f'<a href="mailto:{html.escape(str(b["email"]).strip(), quote=True)}">'
            f'{_h(b["email"])}</a>'
        )
    if b.get("phone"):
        tel = re.sub(r"[^\d+]", "", str(b["phone"]))
        items.append(f'<a href="tel:{tel}">{_h(b["phone"])}</a>')
    loc = b.get("location") or {}
    place = ", ".join(
        str(x).strip()
        for x in (loc.get("city"), loc.get("region"), loc.get("countryCode"))
        if x
    )
    if place:
        items.append(_h(place))
    if b.get("url"):
        items.append(_link(b["url"]))
    for p in b.get("profiles") or []:
        net = str(p.get("network") or "").strip()
        user = str(p.get("username") or "").strip()
        if _safe_url(p.get("url")):
            items.append(_link(p["url"], net or user or None))
        elif net or user:
            items.append(_h(": ".join(x for x in (net, user) if x)))
    sep = '<span class="sep" aria-hidden="true">|</span>'
    contact = sep.join(f'<span class="item">{i}</span>' for i in items)
    return (
        "<header>"
        f"<h1>{_h(b.get('name'))}</h1>"
        + (f'<div class="label">{_h(b.get("label"))}</div>' if b.get("label") else "")
        + (f'<div class="contact">{contact}</div>' if contact else "")
        + "</header>"
    )


def _entry(title, org, start, end, summary, highlights, extra="") -> str:
    head = (
        f"<h3>{_h(title)}</h3>"
        + (f'<div class="org">{_h(org)}</div>' if org else "")
        + _dates(start, end)
    )
    return (
        '<div class="entry">'
        f'<div class="entry-head">{head}</div>'
        + (f"<p>{_h(summary)}</p>" if summary else "")
        + _bullets(highlights)
        + extra
        + "</div>"
    )


def render_html(r: dict) -> str:
    b = r.get("basics") or {}
    summary = f'<p class="summary">{_h(b.get("summary"))}</p>' if b.get("summary") else ""

    work = "".join(
        _entry(
            w.get("position") or w.get("name"),
            w.get("name") if w.get("position") else "",
            w.get("startDate"),
            w.get("endDate"),
            w.get("summary"),
            w.get("highlights"),
        )
        for w in r.get("work") or []
    )

    edu = ""
    for e in r.get("education") or []:
        st, area, score = (str(e.get(k) or "").strip() for k in ("studyType", "area", "score"))
        degree = f"{st} in {area}" if st and area else (st or area)
        if score:
            degree = f"{degree} - {score}" if degree else score
        courses = _lst(e.get("courses"))
        edu += (
            '<div class="edu">'
            f"<h3>{_h(e.get('institution'))}</h3>"
            + (f'<div class="degree">{_h(degree)}</div>' if degree else "")
            + _dates(e.get("startDate"), e.get("endDate"))
            + (f'<p class="note">Relevant coursework: {_h(", ".join(courses))}</p>' if courses else "")
            + "</div>"
        )

    skills = ""
    for s in r.get("skills") or []:
        kws = _lst(s.get("keywords"))
        if s.get("name") or kws:
            skills += (
                '<div class="row">'
                f"<h4>{_h(s.get('name'))}:</h4> "
                + (f'<span class="val">{_h(", ".join(kws))}</span>' if kws else "")
                + "</div>"
            )

    projects = ""
    for p in r.get("projects") or []:
        kws = _lst(p.get("keywords"))
        extra = (
            (f'<p class="note">Technologies: {_h(", ".join(kws))}</p>' if kws else "")
            + (f'<p class="note">{_link(p["url"])}</p>' if _safe_url(p.get("url")) else "")
        )
        projects += _entry(
            p.get("name"),
            "",
            p.get("startDate"),
            p.get("endDate") if p.get("startDate") else "",
            p.get("description"),
            p.get("highlights"),
            extra,
        )

    volunteer = "".join(
        _entry(
            v.get("position") or v.get("organization"),
            v.get("organization") if v.get("position") else "",
            v.get("startDate"),
            v.get("endDate"),
            v.get("summary"),
            v.get("highlights"),
        )
        for v in r.get("volunteer") or []
    )

    def cards(items, title_key, lines):
        out = ""
        for it in items or []:
            body = "".join(
                f"<p>{html.escape(label)}{_h(it.get(k))}</p>"
                for label, k in lines
                if str(it.get(k) or "").strip()
            )
            out += f'<div class="card"><h4>{_h(it.get(title_key))}</h4>{body}</div>'
        return out

    awards = cards(
        r.get("awards"),
        "title",
        [("Awarded by: ", "awarder"), ("Date: ", "date"), ("", "summary")],
    )
    pubs = cards(
        r.get("publications"),
        "name",
        [("Publisher: ", "publisher"), ("Published: ", "releaseDate"), ("", "summary")],
    )
    certs = cards(r.get("certificates"), "name", [("Issuer: ", "issuer"), ("Date: ", "date")])
    refs = cards(r.get("references"), "name", [("", "reference")])

    langs = "".join(
        f'<div class="row"><h4>{_h(l.get("language"))}:</h4> '
        f'<span class="val">{_h(l.get("fluency"))}</span></div>'
        for l in r.get("languages") or []
        if l.get("language")
    )
    interests = "".join(
        f'<div class="row"><h4>{_h(i.get("name"))}</h4>'
        + (
            f': <span class="val">{_h(", ".join(_lst(i.get("keywords"))))}</span>'
            if _lst(i.get("keywords"))
            else ""
        )
        + "</div>"
        for i in r.get("interests") or []
        if i.get("name")
    )

    body = (
        _header(b)
        + _section("summary", summary)
        + _section("work", work)
        + _section("education", edu)
        + _section("skills", skills)
        + _section("projects", projects)
        + _section("volunteer", volunteer)
        + _section("awards", awards)
        + _section("publications", pubs)
        + _section("certificates", certs)
        + _section("languages", langs)
        + _section("interests", interests)
        + _section("references", refs)
    )
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{(_h(b.get("name")) + " - Resume") if b.get("name") else "Resume"}</title>'
        f'<style>{CSS.replace("__PAPER__", PAPER)}</style></head>'
        f'<body><div class="page">{body}</div></body></html>'
    )


def _find_browser():
    cands = [
        os.environ.get("CHROME_PATH", ""),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    ]
    for c in cands:
        if c and Path(c).exists():
            return c
    for name in ("msedge", "chrome", "google-chrome", "chromium", "chromium-browser"):
        p = shutil.which(name)
        if p:
            return p
    return None


def html_to_pdf(html_path: Path, pdf_path: Path) -> None:
    exe = _find_browser()
    if not exe:
        raise RuntimeError(
            "Edge/Chrome tidak ditemukan. Install Chrome/Edge atau gunakan tombol "
            "Print / Save PDF di browser."
        )
    pdf_path.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory() as profile:
        cmd = [
            exe,
            "--headless",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--user-data-dir={profile}",
            f"--print-to-pdf={pdf_path}",
            Path(html_path).resolve().as_uri(),
        ]
        if getattr(os, "geteuid", lambda: 1)() == 0:
            cmd.insert(1, "--no-sandbox")
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=90, **_NOWIN)
    if not pdf_path.exists() or pdf_path.stat().st_size == 0:
        raise RuntimeError(f"Gagal membuat PDF: {(res.stderr or res.stdout)[-300:]}")


def make_pdf(resume: dict, pdf_path: Path, html_path: Path | None = None) -> Path:
    html_path = html_path or pdf_path.with_suffix(".html")
    html_path.write_text(render_html(resume), encoding="utf-8")
    html_to_pdf(html_path, pdf_path)
    return pdf_path
