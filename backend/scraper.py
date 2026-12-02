"""
backend/scraper.py
Scraper katalog kursus Class Central yang patuh robots.txt, menggunakan cache lokal,
dan jeda sopan antar request. Dipakai secara mandiri oleh web app portobagusdanskillmantap.
"""
import json
import re
import time
from datetime import datetime
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from backend import config as cfg

BASE_URL = "https://www.classcentral.com"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
COLLECTION_SOURCES = [
    ("/collection/top-free-online-courses", "Best of All Time"),
    ("/collection/free-certificates", "Free Certificates"),
    ("/subject/ai", "AI"),
    ("/subject/web-development", "Web Development"),
]


class CourseScraper:
    def __init__(self, delay: float = 1.5, timeout: int = 20):
        self.delay = delay
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self._robots: RobotFileParser | None = None

    def init_robots(self, log_cb=None):
        try:
            r = self.session.get(f"{BASE_URL}/robots.txt", timeout=self.timeout)
            if r.status_code == 200:
                rp = RobotFileParser()
                rp.parse(r.text.splitlines())
                self._robots = rp
                if log_cb:
                    log_cb("[robots] robots.txt berhasil dimuat.")
            else:
                if log_cb:
                    log_cb(f"[robots] status {r.status_code}, lanjut hati-hati.")
        except requests.RequestException as e:
            if log_cb:
                log_cb(f"[robots] gagal membaca robots.txt: {e}")

    def allowed(self, url: str) -> bool:
        return self._robots is None or self._robots.can_fetch(USER_AGENT, url)

    def _cache_path(self, url: str):
        parsed = urlparse(url)
        name = re.sub(r"[^a-zA-Z0-9]+", "_", parsed.path.strip("/")) or "home"
        return cfg.CACHE_DIR / f"{name}.html"

    def get_soup(self, url: str, refresh: bool = False, log_cb=None):
        if not self.allowed(url):
            if log_cb:
                log_cb(f"[skip] Dilarang robots.txt: {url}")
            return None
        cache_f = self._cache_path(url)
        if cache_f.exists() and not refresh:
            if log_cb:
                log_cb(f"[cache] Membaca dari cache: {cache_f.name}")
            return BeautifulSoup(cache_f.read_text(encoding="utf-8"), "html.parser")

        for attempt in range(1, 3):
            try:
                r = self.session.get(url, timeout=self.timeout)
                if r.status_code == 403:
                    raise RuntimeError("Diblokir Cloudflare / HTTP 403 oleh situs target.")
                r.raise_for_status()
                r.encoding = "utf-8"
                cache_f.write_text(r.text, encoding="utf-8")
                if log_cb:
                    log_cb(f"[ok] Diambil: {url}")
                time.sleep(self.delay)
                return BeautifulSoup(r.text, "html.parser")
            except requests.RequestException as e:
                if log_cb:
                    log_cb(f"[retry {attempt}/2] {url} -> {e}")
                time.sleep(self.delay * attempt)
        return None

    def parse_course_detail(self, url: str, refresh: bool = False, log_cb=None) -> dict | None:
        soup = self.get_soup(url, refresh=refresh, log_cb=log_cb)
        if soup is None:
            return None

        slug = urlparse(url).path.rstrip("/").split("/")[-1]
        row = {
            "slug": slug,
            "name": "",
            "url": url,
            "provider": "",
            "institution": "",
            "description": "",
            "rating": 0.0,
            "review_count": 0,
            "price": 0.0,
            "price_currency": "USD",
            "price_label": "Free",
            "is_free": True,
            "image_url": "",
            "level": "",
            "language": "",
            "certificate": "",
            "subjects": "",
            "duration_text": "",
            "industry": "General & Soft Skills",
            "reviews": [],
            "scraped_at": datetime.now().isoformat(timespec="seconds"),
            "saved": False,
            "completed": False,
        }

        ld_items = []
        for tag in soup.find_all("script", type="application/ld+json"):
            try:
                parsed = json.loads(tag.string or "{}")
                if isinstance(parsed, list):
                    ld_items.extend(parsed)
                elif isinstance(parsed, dict):
                    ld_items.append(parsed)
            except json.JSONDecodeError:
                pass

        product = next((x for x in ld_items if x.get("@type") == "Product"), {})
        if product:
            row["name"] = product.get("name", "")
            row["description"] = product.get("description", "")
            row["image_url"] = product.get("image", "")
            agg = product.get("aggregateRating") or {}
            if agg:
                row["rating"] = float(agg.get("ratingValue") or 0)
                row["review_count"] = int(agg.get("reviewCount") or 0)
            offers = product.get("offers") or {}
            if offers:
                row["price"] = float(offers.get("price") or 0)
                row["price_currency"] = offers.get("priceCurrency") or "USD"
                row["is_free"] = row["price"] == 0
                row["provider"] = (offers.get("seller") or {}).get("name", "")
                row["price_label"] = "Free" if row["is_free"] else f"{row['price_currency']} {row['price']}"
            prov = product.get("provider") or {}
            if prov:
                row["institution"] = prov.get("name", "")
            reviews = []
            for rv in (product.get("review") or [])[:3]:
                reviews.append({
                    "author": (rv.get("author") or {}).get("name", ""),
                    "date": rv.get("datePublished", ""),
                    "rating": (rv.get("reviewRating") or {}).get("ratingValue", ""),
                    "body": re.sub(r"<[^>]+>", "", rv.get("reviewBody") or "")[:500],
                })
            row["reviews"] = reviews

        crumbs = next((x for x in ld_items if x.get("@type") == "BreadcrumbList"), {})
        subjects = []
        for el in crumbs.get("itemListElement") or []:
            item_url = el.get("item", "")
            if isinstance(item_url, dict):
                item_url = item_url.get("@id", "")
            if "/subject/" in str(item_url):
                subjects.append(el.get("name", ""))
        row["subjects"] = ", ".join(subjects)

        for el in soup.find_all(attrs={"data-track-props": True}):
            try:
                props = json.loads(el["data-track-props"])
                if "course_name" in props:
                    row["provider"] = row["provider"] or props.get("course_provider", "")
                    row["institution"] = row["institution"] or props.get("course_institution", "")
                    row["level"] = props.get("course_level", "") or ""
                    row["certificate"] = props.get("course_certificate", "") or ""
                    lang = props.get("course_language", "")
                    row["language"] = ", ".join(lang) if isinstance(lang, list) else (lang or "")
                    break
            except (json.JSONDecodeError, TypeError):
                continue

        if not row["name"]:
            h1 = soup.find("h1")
            og_title = soup.find("meta", attrs={"property": "og:title"})
            row["name"] = h1.get_text(strip=True) if h1 else (og_title.get("content", "") if og_title else slug)
        if not row["description"]:
            desc_tag = soup.find("meta", attrs={"name": "description"}) or soup.find("meta", attrs={"property": "og:description"})
            row["description"] = desc_tag.get("content", "") if desc_tag else ""
        if not row["image_url"]:
            og_img = soup.find("meta", attrs={"property": "og:image"})
            row["image_url"] = og_img.get("content", "") if og_img else ""

        text = soup.get_text(" ", strip=True)
        for pat in (r"(\d+\s*(?:week|minggu)s?)", r"(\d+\s*hours?)", r"(\d+\s*months?)"):
            m = re.search(pat, text, re.I)
            if m:
                row["duration_text"] = m.group(1).strip()
                break

        row["industry"] = cfg.classify_industry(row["name"], row["subjects"], row["description"])
        return row

    def scrape_batch(self, max_courses: int = 8, refresh: bool = False, log_cb=None) -> list[dict]:
        self.init_robots(log_cb=log_cb)
        links = []
        seen = set()
        for path, label in COLLECTION_SOURCES:
            soup = self.get_soup(urljoin(BASE_URL, path), refresh=refresh, log_cb=log_cb)
            if soup is None:
                continue
            for a in soup.find_all("a", href=True):
                href = a["href"].split("?")[0]
                if "/course/" not in href:
                    continue
                full = urljoin(BASE_URL, href)
                if full not in seen:
                    seen.add(full)
                    links.append(full)
            if log_cb:
                log_cb(f"[list] {label}: total link terkumpul {len(links)}")
            if len(links) >= max_courses:
                break

        results = []
        for url in links[:max_courses]:
            item = self.parse_course_detail(url, refresh=refresh, log_cb=log_cb)
            if item and item.get("name"):
                results.append(item)
        return results
