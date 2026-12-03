/* ==========================================================================
   portobagusdanskillmantap Frontend SPA — Terhubung ke REST API /api/*
   ========================================================================== */

const state = {
  view: "beranda",
  ptab: "wawancara",
  targetIndustry: "Software & Web",
  industries: [],
  courses: [],
  projects: [],
  deadlines: [],
  checklist: [],
  portfolio: null,
  readiness: null,
  dbStatus: null,
  aiRecommendedSlugs: [],
  semesterFilter: "all",
  activeCourseSlug: null,
  interviewSessionId: null,
  interviewBusy: false,
  scrapeTimer: null,
};

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

function esc(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function toast(msg, type = "info") {
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = msg;
  $("#toast-container").appendChild(el);
  setTimeout(() => el.remove(), 3800);
}

async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  const isJson = (res.headers.get("content-type") || "").includes("application/json");
  const data = isJson ? await res.json() : await res.text();
  if (!res.ok) {
    throw new Error((data && data.error) || `HTTP ${res.status}`);
  }
  return data;
}

/* --------------------------------------------------------------------------
   Navigation & Scroll Shadow + Liquid Glass Tooltip
   -------------------------------------------------------------------------- */
function switchView(view) {
  state.view = view;
  document.body.classList.toggle("subview", view !== "beranda");
  $$(".nav-link").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  $$(".view-pane").forEach((p) => p.classList.toggle("active", p.id === `view-${view}`));
  $("#hero-section").classList.toggle("compact", view !== "beranda");
  $("#mobile-drawer").classList.add("hidden");

  if (view === "portofolio" && state.ptab === "preview") {
    refreshPortfolioPreview();
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function switchPtab(tab) {
  state.ptab = tab;
  $$(".inner-tab").forEach((b) => b.classList.toggle("active", b.dataset.ptab === tab));
  $$(".ptab-pane").forEach((p) => p.classList.toggle("active", p.id === `ptab-${tab}`));
  if (tab === "preview") {
    refreshPortfolioPreview();
  }
}

function initThemeSwitcher() {
  const names = {
    sakura: "Sakura Milk",
    lavender: "Lilac Fog",
    matcha: "Oat Matcha",
    sky: "Cloud Blue",
    midnight: "Velvet Dusk",
  };
  const apply = (theme, notify = false) => {
    const valid = names[theme] ? theme : "sakura";
    document.documentElement.setAttribute("data-theme", valid);
    localStorage.setItem("portobagusdanskillmantap_theme", valid);
    $$(".theme-dot").forEach((btn) => btn.classList.toggle("active", btn.dataset.theme === valid));
    if (notify) toast(`Tema warna: ${names[valid]}`, "ok");
  };

  const saved =
    localStorage.getItem("portobagusdanskillmantap_theme") ||
    localStorage.getItem("portomantap_theme") ||
    "sakura";
  apply(saved, false);
  $$(".theme-dot").forEach((btn) => {
    btn.addEventListener("click", () => apply(btn.dataset.theme, true));
  });
}

function initAnimeLabInteractions() {
  // Scroll-reactive colored shadow on lower glass sheet (follows active color grading)
  window.addEventListener("scroll", () => {
    const spread = 14 + Math.min(36, window.scrollY * 0.12);
    const sheet = $("#blush-sheet");
    if (sheet) {
      sheet.style.setProperty("--scroll-spread", `${spread}px`);
    }
  });

  // Liquid Glass Cursor Tooltip on Hero CTA
  const cta = $("#btn-hero-start");
  const tip = $("#glass-tooltip");
  let hoverTimer = null;

  const moveTip = (e) => {
    const x = Math.min(Math.max(e.clientX, 140), window.innerWidth - 140);
    const y = Math.min(e.clientY + 34, window.innerHeight - 110);
    tip.style.left = `${x}px`;
    tip.style.top = `${y}px`;
  };

  cta.addEventListener("mouseenter", (e) => {
    moveTip(e);
    hoverTimer = setTimeout(() => {
      tip.classList.remove("hidden");
      tip.classList.add("fading");
      requestAnimationFrame(() => tip.classList.remove("fading"));
    }, 280);
  });
  cta.addEventListener("mousemove", moveTip);
  cta.addEventListener("mouseleave", () => {
    clearTimeout(hoverTimer);
    tip.classList.add("fading");
    setTimeout(() => tip.classList.add("hidden"), 250);
  });

  // Carousel arrows
  $$(".carousel-arrow").forEach((btn) => {
    btn.addEventListener("click", () => {
      const track = document.getElementById(btn.dataset.target);
      if (!track) return;
      const dir = btn.classList.contains("left") ? -340 : 340;
      track.scrollBy({ left: dir, behavior: "smooth" });
    });
  });
}

/* --------------------------------------------------------------------------
   Render: Hero Readiness & DB Pill
   -------------------------------------------------------------------------- */
function renderReadiness() {
  const r = state.readiness;
  if (!r) return;
  $("#hero-readiness-pct").textContent = `${r.overall_pct}%`;
  const circ = 2 * Math.PI * 46;
  $("#hero-ring-fg").style.strokeDashoffset = String(circ * (1 - r.overall_pct / 100));

  $("#stat-courses").textContent = r.courses_count;
  $("#stat-projects").textContent = r.projects_count;
  if (r.nearest_deadline) {
    const d = r.nearest_deadline.days_left;
    $("#stat-deadline").textContent = d < 0 ? `H+${Math.abs(d)}` : `H-${d}`;
  } else {
    $("#stat-deadline").textContent = "Aman";
  }

  // Tracker progress bar
  $("#tracker-overall-badge").textContent = `${r.overall_pct}%`;
  $("#tracker-progress-fill").style.width = `${r.overall_pct}%`;
  $("#tracker-breakdown").textContent =
    `Checklist ${r.checklist_done}/${r.checklist_total} (${r.checklist_pct}%) • Portofolio ${r.portfolio_pct}% • Proyek Sem 1–5 (${r.projects_pct}%)`;

  const urgent = $("#urgent-alert-banner");
  if (r.urgent_count > 0 && r.nearest_deadline) {
    urgent.textContent = `Pengingat: ${r.urgent_count} deadline dalam 7 hari ke depan! Terdekat: "${r.nearest_deadline.title}" (${r.nearest_deadline.due_date}).`;
    urgent.classList.remove("hidden");
  } else {
    urgent.classList.add("hidden");
  }
}

function renderDbStatus() {
  const st = state.dbStatus;
  if (!st) return;
  const dot = $(".db-dot");
  if (dot) dot.classList.toggle("synced", st.writable);
  $("#db-pill-label").textContent = st.writable ? "Cloud Ready" : "Local Cache";

  $("#db-mode-badge").textContent = st.mode;
  $("#db-last-sync").textContent = st.last_sync_at || "Belum disinkronkan";
  $("#db-last-msg").textContent = st.last_sync_msg || "";
  $("#db-open-sheet").href = st.sheet_url;
  const c = st.counts;
  $("#db-counts").innerHTML = `
    <span class="tag-chip">Kursus: ${c.courses}</span>
    <span class="tag-chip">Proyek: ${c.projects}</span>
    <span class="tag-chip">Deadline: ${c.deadlines}</span>
    <span class="tag-chip">Checklist: ${c.checklist}</span>
    <span class="tag-chip">Portofolio: ${c.portfolio_filled ? "Terisi" : "Kosong"}</span>
  `;
}

/* --------------------------------------------------------------------------
   Render: Course Cards & Carousels & Catalog
   -------------------------------------------------------------------------- */
function renderCourseCardHTML(c) {
  const isAi = state.aiRecommendedSlugs.includes(c.slug);
  const img = c.image_url || "";
  const rating = Number(c.rating || 0).toFixed(1);
  return `
    <div class="course-card" data-course-slug="${esc(c.slug)}">
      <div class="course-card-media">
        <div class="course-card-frame">
          ${img ? `<img src="${esc(img)}" alt="${esc(c.name)}" loading="lazy" />` : ""}
          <div class="course-card-grad"></div>
          <div class="course-card-badges">
            <span class="card-badge">${esc(c.provider || c.industry)}</span>
            ${
              isAi
                ? `<span class="card-badge ai-pick">Pilihan AI</span>`
                : c.is_free
                ? `<span class="card-badge free">Gratis</span>`
                : `<span class="card-badge">${esc(c.price_label || "Berbayar")}</span>`
            }
          </div>
          <div class="course-card-overlay">
            <h3>${esc(c.name)}</h3>
            <div class="course-rating">
              <svg width="16" height="16" viewBox="0 0 20 20" fill="#FACC15">
                <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z"/>
              </svg>
              <span>${rating} (${c.review_count || 0})</span>
            </div>
          </div>
        </div>
      </div>
      <div class="course-card-footer">
        <span>${esc(c.industry)}</span>
        <span>${c.completed ? "Selesai" : c.saved ? "Disimpan" : esc(c.duration_text || "Self-paced")}</span>
      </div>
    </div>
  `;
}

function renderIndustrySelectors() {
  const heroSel = $("#hero-industry-select");
  heroSel.innerHTML = state.industries
    .map((ind) => `<option value="${esc(ind)}" ${ind === state.targetIndustry ? "selected" : ""}>${esc(ind)}</option>`)
    .join("");

  const pillHTML = (includeAll) => {
    const list = includeAll ? ["Semua", ...state.industries] : state.industries;
    return list
      .map((ind) => {
        const active = includeAll ? ind === (state.katalogIndustry || "Semua") : ind === state.targetIndustry;
        return `<button class="pill ${active ? "active" : ""}" data-industry="${esc(ind)}">${esc(ind)}</button>`;
      })
      .join("");
  };
  $("#beranda-industry-pills").innerHTML = pillHTML(false);
  $("#katalog-industry-pills").innerHTML = pillHTML(true);
}

function renderHomeCarousels() {
  $("#home-ind-title").textContent = `Pilihan Skill: ${state.targetIndustry}`;
  const topCourses = state.courses
    .filter((c) => c.industry === state.targetIndustry)
    .sort((a, b) => {
      const aAi = state.aiRecommendedSlugs.includes(a.slug) ? 1 : 0;
      const bAi = state.aiRecommendedSlugs.includes(b.slug) ? 1 : 0;
      if (aAi !== bAi) return bAi - aAi;
      return (b.rating || 0) - (a.rating || 0);
    })
    .slice(0, 4);
  $("#home-skill-grid").innerHTML = topCourses.map(renderCourseCardHTML).join("");

  // Bento 1: Proyek Sem 1-5 (ringkas)
  const projBox = $("#home-projects-summary");
  if (!state.projects.length) {
    projBox.innerHTML = `<p class="muted-text">Belum ada proyek tercatat. Simpan proyek praktikum Sem 1–5 agar otomatis siap masuk CV.</p>`;
  } else {
    const items = state.projects
      .slice(0, 2)
      .map(
        (p) => `
      <div class="mini-pill-item">
        <strong>${esc(p.name)}</strong>
        <span class="sem-badge">Sem ${esc(p.semester)}</span>
      </div>`
      )
      .join("");
    projBox.innerHTML = `<p class="muted-text">${state.projects.length} proyek tersimpan.</p>${items}`;
  }

  // Bento 2: Deadline & Kesiapan (ringkas)
  const r = state.readiness || { overall_pct: 0, checklist_done: 0, checklist_total: 0 };
  const nextDls = [...state.deadlines]
    .filter((d) => !d.done)
    .sort((a, b) => (a.due_date || "").localeCompare(b.due_date || ""))
    .slice(0, 2);
  const dlHtml = nextDls
    .map((d) => {
      const days = daysUntil(d.due_date);
      const cls = days <= 7 ? "urgent" : "";
      const lbl = days < 0 ? `H+${Math.abs(days)}` : `H-${days}`;
      return `
      <div class="mini-pill-item">
        <strong>${esc(d.title)}</strong>
        <span class="days-pill ${cls}">${lbl}</span>
      </div>`;
    })
    .join("");
  $("#home-tracker-summary").innerHTML =
    `<p class="muted-text">Skor ${r.overall_pct}% • Checklist ${r.checklist_done}/${r.checklist_total}</p>` +
    (dlHtml || `<p class="muted-text">Semua deadline selesai.</p>`);

  // Bento 3: Studio AI Portofolio (ringkas)
  const porto = state.portfolio || {};
  const name = ((porto.basics || {}).name || "").trim();
  const skillCnt = (porto.skills || []).length;
  const portoProjCnt = (porto.projects || []).length;
  $("#home-porto-summary").innerHTML = name
    ? `<p class="muted-text">Profil <strong>${esc(name)}</strong> siap cetak.</p>
       <div class="mini-pill-item"><strong>Skill &amp; Proyek CV</strong><span class="sem-badge">${skillCnt} skill • ${portoProjCnt} proyek</span></div>`
    : `<p class="muted-text">Jawab wawancara AI ~3 menit untuk menyusun CV standar profesional siap cetak PDF tanpa mengarang fakta.</p>`;
}

function renderCatalog() {
  const q = ($("#course-search").value || "").trim().toLowerCase();
  const ind = state.katalogIndustry || "Semua";
  const prov = $("#course-provider").value || "Semua";
  const freeOnly = $("#course-free-only").checked;
  const sortBy = $("#course-sort").value || "rating";

  let list = state.courses.filter((c) => {
    if (ind !== "Semua" && c.industry !== ind) return false;
    if (prov !== "Semua" && c.provider !== prov) return false;
    if (freeOnly && !c.is_free) return false;
    if (q) {
      const hay = `${c.name} ${c.provider} ${c.institution} ${c.subjects} ${c.description}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  list.sort((a, b) => {
    const aAi = state.aiRecommendedSlugs.includes(a.slug) ? 1 : 0;
    const bAi = state.aiRecommendedSlugs.includes(b.slug) ? 1 : 0;
    if (aAi !== bAi) return bAi - aAi;
    if (sortBy === "reviews") return (b.review_count || 0) - (a.review_count || 0);
    if (sortBy === "saved") return (b.saved || b.completed ? 1 : 0) - (a.saved || a.completed ? 1 : 0);
    if (sortBy === "name") return (a.name || "").localeCompare(b.name || "");
    return (b.rating || 0) - (a.rating || 0);
  });

  $("#catalog-count").textContent = `Menampilkan ${list.length} dari ${state.courses.length} kursus`;
  $("#catalog-grid").innerHTML = list.length
    ? list.map(renderCourseCardHTML).join("")
    : `<div class="panel-card"><p class="muted-text">Tidak ada kursus yang cocok dengan filter saat ini.</p></div>`;
}

function populateProviders() {
  const providers = [...new Set(state.courses.map((c) => c.provider).filter(Boolean))].sort();
  $("#course-provider").innerHTML =
    `<option value="Semua">Semua Platform</option>` +
    providers.map((p) => `<option value="${esc(p)}">${esc(p)}</option>`).join("");
}

/* --------------------------------------------------------------------------
   Render: Projects Sem 1-5
   -------------------------------------------------------------------------- */
function renderProjectCardHTML(p, isCarousel = false) {
  const kws = (p.keywords || []).map((k) => `<span class="tag-chip">${esc(k)}</span>`).join("");
  return `
    <div class="project-card ${isCarousel ? "carousel-item" : ""}">
      <div>
        <div class="panel-head" style="margin-bottom:8px;">
          <span class="sem-badge">Semester ${esc(p.semester)}</span>
          <span class="muted-text">${esc(p.startDate || "")}${p.endDate ? ` – ${esc(p.endDate)}` : ""}</span>
        </div>
        <h4>${esc(p.name)}</h4>
        <p class="muted-text mt-4">${esc(p.course_name || "")}${p.role ? ` • ${esc(p.role)}` : ""}</p>
        <p class="mt-8" style="font-size:0.88rem;">${esc(p.description)}</p>
        ${kws ? `<div class="tag-list mt-8">${kws}</div>` : ""}
      </div>
      <div class="modal-foot" style="margin-top:8px;padding-top:10px;">
        <div>
          ${p.url ? `<a href="${esc(p.url)}" target="_blank" rel="noopener noreferrer" class="btn-see-all">Bukti / Repo &nearr;</a>` : ""}
        </div>
        <div class="head-actions">
          <button class="btn-outline-dark sm" data-edit-project="${esc(p.id)}">Edit</button>
          <button class="btn-ghost sm" data-del-project="${esc(p.id)}">Hapus</button>
        </div>
      </div>
    </div>
  `;
}

function renderProjects() {
  const filtered =
    state.semesterFilter === "all"
      ? state.projects
      : state.projects.filter((p) => String(p.semester) === String(state.semesterFilter));
  const grid = $("#projects-grid");
  if (!filtered.length) {
    grid.innerHTML = `
      <div class="panel-card" style="grid-column:1/-1;text-align:center;padding:36px;">
        <p class="muted-text mb-12">Belum ada proyek tercatat di filter ini.</p>
        <button class="btn-coral" onclick="openProjectModal()">+ Tambah Proyek Sekarang</button>
      </div>`;
    return;
  }
  grid.innerHTML = filtered.map((p) => renderProjectCardHTML(p, false)).join("");
}

/* --------------------------------------------------------------------------
   Render: Deadlines & Checklist
   -------------------------------------------------------------------------- */
function daysUntil(isoDate) {
  if (!isoDate) return 999;
  const now = new Date();
  now.setHours(0, 0, 0, 0);
  const due = new Date(`${isoDate}T00:00:00`);
  return Math.round((due - now) / 86400000);
}

function renderDeadlineRowHTML(d) {
  const days = daysUntil(d.due_date);
  const cls = d.done ? "done" : days <= 7 ? "urgent" : "";
  const label = d.done ? "Selesai" : days < 0 ? `Terlewat ${Math.abs(days)}h` : `H-${days}`;
  return `
    <div class="list-row ${d.done ? "done" : ""}">
      <div style="display:flex;gap:10px;align-items:flex-start;">
        <input type="checkbox" data-dl-toggle="${esc(d.id)}" ${d.done ? "checked" : ""} style="margin-top:4px;" />
        <div>
          <div class="row-title">${esc(d.title)}</div>
          <div class="muted-text">${esc(d.category)} • ${esc(d.due_date)}</div>
          ${d.notes ? `<div class="muted-text mt-4">${esc(d.notes)}</div>` : ""}
        </div>
      </div>
      <div style="display:flex;flex-direction:column;align-items:flex-end;gap:6px;">
        <span class="days-pill ${cls}">${label}</span>
        <div class="head-actions">
          <button class="btn-ghost" style="padding:2px 6px;font-size:0.75rem;" data-edit-dl="${esc(d.id)}">Edit</button>
          <button class="btn-ghost" style="padding:2px 6px;font-size:0.75rem;" data-del-dl="${esc(d.id)}">Hapus</button>
        </div>
      </div>
    </div>
  `;
}

function renderTracker() {
  const sorted = [...state.deadlines].sort((a, b) => (a.due_date || "").localeCompare(b.due_date || ""));
  $("#deadlines-list").innerHTML = sorted.map(renderDeadlineRowHTML).join("") || `<p class="muted-text">Belum ada deadline.</p>`;

  const groups = {};
  state.checklist.forEach((c) => {
    groups[c.category] = groups[c.category] || [];
    groups[c.category].push(c);
  });
  $("#checklist-groups").innerHTML = Object.entries(groups)
    .map(
      ([cat, items]) => `
      <div>
        <div class="sem-badge mb-12">${esc(cat)}</div>
        <div class="stack-list">
          ${items
            .map(
              (c) => `
            <div class="list-row ${c.done ? "done" : ""}">
              <label style="display:flex;gap:10px;align-items:center;cursor:pointer;flex:1;">
                <input type="checkbox" data-chk-toggle="${esc(c.id)}" ${c.done ? "checked" : ""} />
                <span class="row-title">${esc(c.title)}</span>
              </label>
              <button class="btn-ghost" style="padding:2px 6px;font-size:0.75rem;" data-del-chk="${esc(c.id)}">Hapus</button>
            </div>`
            )
            .join("")}
        </div>
      </div>`
    )
    .join("");
}

/* --------------------------------------------------------------------------
   Portfolio Editor Form <-> JSON Resume State
   -------------------------------------------------------------------------- */
function loadPortfolioToEditor() {
  const p = state.portfolio || {};
  const b = p.basics || {};
  const loc = b.location || {};

  $$("[data-basics]").forEach((el) => {
    el.value = b[el.dataset.basics] || "";
  });
  $$("[data-loc]").forEach((el) => {
    el.value = loc[el.dataset.loc] || (el.dataset.loc === "countryCode" ? "ID" : "");
  });
  $("#ed-summary").value = b.summary || "";

  // Profil sosial (3 baris di bawah Info Dasar)
  const profs = b.profiles || [];
  let profHTML = "";
  for (let i = 0; i < 3; i++) {
    const row = profs[i] || {};
    profHTML += `
      <div class="profile-row" data-profile-idx="${i}">
        <input type="text" class="input-field prof-net" placeholder="Network (GitHub)" value="${esc(row.network || "")}" />
        <input type="text" class="input-field prof-user" placeholder="Username" value="${esc(row.username || "")}" />
        <input type="url" class="input-field prof-url" placeholder="https://..." value="${esc(row.url || "")}" />
      </div>`;
  }
  $("#profiles-editor").innerHTML = profHTML;

  renderWorkEditor(p.work || []);
  renderEduEditor(p.education || []);
  renderSkillsEditor(p.skills || []);
  renderPortoProjectsEditor(p.projects || []);
}

function renderWorkEditor(items) {
  const list = items.length ? items : [{}];
  $("#work-editor").innerHTML = list
    .map(
      (w, idx) => `
    <div class="subentry-card work-item">
      <div class="subentry-head">
        <strong>Pengalaman #${idx + 1}</strong>
        <button type="button" class="btn-ghost" onclick="this.closest('.work-item').remove()">Hapus</button>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label>Perusahaan / Organisasi</label><input class="input-field wk-name" value="${esc(w.name || "")}" /></div>
        <div class="field-group"><label>Posisi</label><input class="input-field wk-pos" value="${esc(w.position || "")}" /></div>
        <div class="field-group"><label>Mulai (YYYY-MM)</label><input class="input-field wk-start" value="${esc(w.startDate || "")}" /></div>
        <div class="field-group"><label>Selesai (kosong = Present)</label><input class="input-field wk-end" value="${esc(w.endDate || "")}" /></div>
      </div>
      <div class="field-group"><label>Deskripsi Singkat</label><input class="input-field wk-summary" value="${esc(w.summary || "")}" /></div>
      <div class="field-group"><label>Highlights (satu per baris)</label><textarea class="input-field wk-hl" rows="3">${esc((w.highlights || []).join("\n"))}</textarea></div>
    </div>`
    )
    .join("");
}

function renderEduEditor(items) {
  const list = items.length ? items : [{}];
  $("#edu-editor").innerHTML = list
    .map(
      (e, idx) => `
    <div class="subentry-card edu-item">
      <div class="subentry-head">
        <strong>Pendidikan #${idx + 1}</strong>
        <button type="button" class="btn-ghost" onclick="this.closest('.edu-item').remove()">Hapus</button>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label>Institusi</label><input class="input-field ed-inst" value="${esc(e.institution || "")}" /></div>
        <div class="field-group"><label>Jurusan / Program Studi</label><input class="input-field ed-area" value="${esc(e.area || "")}" /></div>
        <div class="field-group"><label>Jenjang (D4/S1/dll)</label><input class="input-field ed-type" value="${esc(e.studyType || "")}" /></div>
        <div class="field-group"><label>IPK / Nilai</label><input class="input-field ed-score" value="${esc(e.score || "")}" /></div>
        <div class="field-group"><label>Tahun Mulai</label><input class="input-field ed-start" value="${esc(e.startDate || "")}" /></div>
        <div class="field-group"><label>Tahun Lulus / Perkiraan</label><input class="input-field ed-end" value="${esc(e.endDate || "")}" /></div>
      </div>
      <div class="field-group"><label>Mata Kuliah Relevan (pisahkan koma)</label><input class="input-field ed-courses" value="${esc((e.courses || []).join(", "))}" /></div>
    </div>`
    )
    .join("");
}

function renderSkillsEditor(items) {
  const list = items.length ? items : [{}];
  $("#skills-editor").innerHTML = list
    .map(
      (s, idx) => `
    <div class="subentry-card skill-item">
      <div class="subentry-head">
        <strong>Kategori Skill #${idx + 1}</strong>
        <button type="button" class="btn-ghost" onclick="this.closest('.skill-item').remove()">Hapus</button>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label>Kategori</label><input class="input-field sk-name" value="${esc(s.name || "")}" placeholder="cth. Embedded &amp; IoT" /></div>
        <div class="field-group"><label>Level</label><input class="input-field sk-level" value="${esc(s.level || "")}" placeholder="Intermediate / Advanced" /></div>
      </div>
      <div class="field-group"><label>Keywords (pisahkan koma)</label><input class="input-field sk-kw" value="${esc((s.keywords || []).join(", "))}" placeholder="C, ESP32, FreeRTOS, MQTT" /></div>
    </div>`
    )
    .join("");
}

function renderPortoProjectsEditor(items) {
  const list = items.length ? items : [{}];
  $("#porto-projects-editor").innerHTML = list
    .map(
      (p, idx) => `
    <div class="subentry-card pproj-item">
      <div class="subentry-head">
        <strong>Proyek #${idx + 1}</strong>
        <button type="button" class="btn-ghost" onclick="this.closest('.pproj-item').remove()">Hapus</button>
      </div>
      <div class="form-grid-2">
        <div class="field-group"><label>Nama Proyek</label><input class="input-field pp-name" value="${esc(p.name || "")}" /></div>
        <div class="field-group"><label>URL</label><input class="input-field pp-url" value="${esc(p.url || "")}" /></div>
        <div class="field-group"><label>Mulai</label><input class="input-field pp-start" value="${esc(p.startDate || "")}" /></div>
        <div class="field-group"><label>Selesai</label><input class="input-field pp-end" value="${esc(p.endDate || "")}" /></div>
      </div>
      <div class="field-group"><label>Deskripsi</label><input class="input-field pp-desc" value="${esc(p.description || "")}" /></div>
      <div class="field-group"><label>Teknologi (pisahkan koma)</label><input class="input-field pp-kw" value="${esc((p.keywords || []).join(", "))}" /></div>
      <div class="field-group"><label>Highlights (satu per baris)</label><textarea class="input-field pp-hl" rows="2">${esc((p.highlights || []).join("\n"))}</textarea></div>
    </div>`
    )
    .join("");
}

function collectPortfolioFromEditor() {
  const base = JSON.parse(JSON.stringify(state.portfolio || {}));
  base.basics = base.basics || {};
  base.basics.location = base.basics.location || {};

  $$("[data-basics]").forEach((el) => {
    base.basics[el.dataset.basics] = el.value.trim();
  });
  $$("[data-loc]").forEach((el) => {
    const val = el.value.trim();
    base.basics.location[el.dataset.loc] = el.dataset.loc === "countryCode" ? (val || "ID") : val;
  });
  base.basics.summary = $("#ed-summary").value.trim();

  base.basics.profiles = $$("#profiles-editor .profile-row")
    .map((r) => ({
      network: r.querySelector(".prof-net").value.trim(),
      username: r.querySelector(".prof-user").value.trim(),
      url: r.querySelector(".prof-url").value.trim(),
    }))
    .filter((p) => p.network || p.username || p.url);

  base.work = $$("#work-editor .work-item")
    .map((el) => ({
      name: el.querySelector(".wk-name").value.trim(),
      position: el.querySelector(".wk-pos").value.trim(),
      startDate: el.querySelector(".wk-start").value.trim(),
      endDate: el.querySelector(".wk-end").value.trim(),
      summary: el.querySelector(".wk-summary").value.trim(),
      highlights: el.querySelector(".wk-hl").value.split("\n").map((x) => x.trim()).filter(Boolean),
    }))
    .filter((w) => w.name || w.position);

  base.education = $$("#edu-editor .edu-item")
    .map((el) => ({
      institution: el.querySelector(".ed-inst").value.trim(),
      area: el.querySelector(".ed-area").value.trim(),
      studyType: el.querySelector(".ed-type").value.trim(),
      score: el.querySelector(".ed-score").value.trim(),
      startDate: el.querySelector(".ed-start").value.trim(),
      endDate: el.querySelector(".ed-end").value.trim(),
      courses: el.querySelector(".ed-courses").value.split(",").map((x) => x.trim()).filter(Boolean),
    }))
    .filter((e) => e.institution);

  base.skills = $$("#skills-editor .skill-item")
    .map((el) => ({
      name: el.querySelector(".sk-name").value.trim(),
      level: el.querySelector(".sk-level").value.trim(),
      keywords: el.querySelector(".sk-kw").value.split(",").map((x) => x.trim()).filter(Boolean),
    }))
    .filter((s) => s.name);

  base.projects = $$("#porto-projects-editor .pproj-item")
    .map((el) => ({
      name: el.querySelector(".pp-name").value.trim(),
      url: el.querySelector(".pp-url").value.trim(),
      startDate: el.querySelector(".pp-start").value.trim(),
      endDate: el.querySelector(".pp-end").value.trim(),
      description: el.querySelector(".pp-desc").value.trim(),
      keywords: el.querySelector(".pp-kw").value.split(",").map((x) => x.trim()).filter(Boolean),
      highlights: el.querySelector(".pp-hl").value.split("\n").map((x) => x.trim()).filter(Boolean),
    }))
    .filter((p) => p.name);

  return base;
}

async function savePortfolioDraft(silent = false) {
  const resume = collectPortfolioFromEditor();
  const res = await api("/api/portfolio", {
    method: "PUT",
    body: JSON.stringify({ portfolio: resume }),
  });
  state.portfolio = res.portfolio;
  state.readiness = res.readiness;
  renderReadiness();
  if (!silent) toast("Draft portofolio disimpan!", "ok");
  return res.portfolio;
}

async function refreshPortfolioPreview() {
  try {
    const resume = collectPortfolioFromEditor();
    const res = await api("/api/portfolio/render", {
      method: "POST",
      body: JSON.stringify({ portfolio: resume }),
    });
    const iframe = $("#portfolio-iframe");
    iframe.srcdoc = res.html;
  } catch (err) {
    toast(`Gagal render preview: ${err.message}`, "err");
  }
}

/* --------------------------------------------------------------------------
   AI Interview Flow
   -------------------------------------------------------------------------- */
function renderStepper(progress) {
  if (!progress) {
    $("#interview-stepper").innerHTML = "";
    return;
  }
  $("#interview-stepper").innerHTML = progress.steps
    .map((st, idx) => {
      const cls = progress.done || idx < progress.step_index ? "done" : idx === progress.step_index ? "active" : "";
      return `<span class="step-chip ${cls}">${idx + 1}. ${esc(st.label)}</span>`;
    })
    .join("");
}

function appendChatBubble(who, text) {
  const box = $("#chat-messages");
  const empty = box.querySelector(".chat-empty");
  if (empty) empty.remove();
  const div = document.createElement("div");
  div.className = `chat-bubble ${who}`;
  div.textContent = text;
  box.appendChild(div);
  box.scrollTop = box.scrollHeight;
}

function setInterviewControls(enabled) {
  $("#chat-input").disabled = !enabled;
  $("#btn-iv-send").disabled = !enabled;
  $("#btn-iv-skip").disabled = !enabled;
  $("#btn-iv-finish").disabled = !enabled;
}

async function startInterview() {
  state.interviewBusy = true;
  setInterviewControls(false);
  $("#chat-messages").innerHTML = "";
  appendChatBubble("bot", "Menyiapkan pewawancara AI...");
  try {
    const res = await api("/api/interview/start", { method: "POST", body: JSON.stringify({}) });
    state.interviewSessionId = res.session_id;
    $("#chat-messages").innerHTML = "";
    appendChatBubble("bot", res.message);
    renderStepper(res.progress);
    setInterviewControls(true);
    $("#chat-input").focus();
  } catch (err) {
    toast(`Gagal memulai wawancara: ${err.message}`, "err");
  } finally {
    state.interviewBusy = false;
  }
}

async function sendInterviewAnswer(customText = null) {
  if (state.interviewBusy || !state.interviewSessionId) return;
  const input = $("#chat-input");
  const text = (customText !== null ? customText : input.value).trim();
  if (!text) return;
  if (customText === null) input.value = "";
  appendChatBubble("user", text);

  state.interviewBusy = true;
  setInterviewControls(false);
  try {
    const res = await api("/api/interview/answer", {
      method: "POST",
      body: JSON.stringify({ session_id: state.interviewSessionId, answer: text }),
    });
    appendChatBubble("bot", res.message);
    renderStepper(res.progress);
    if (res.progress && res.progress.done && res.portfolio) {
      state.portfolio = res.portfolio;
      state.readiness = res.readiness;
      loadPortfolioToEditor();
      renderReadiness();
      toast("Wawancara selesai! Data sudah masuk ke Editor Form.", "ok");
    } else {
      setInterviewControls(true);
      input.focus();
    }
  } catch (err) {
    toast(`Error wawancara: ${err.message}`, "err");
    setInterviewControls(true);
  } finally {
    state.interviewBusy = false;
  }
}

async function finishInterviewNow() {
  if (state.interviewBusy || !state.interviewSessionId) return;
  state.interviewBusy = true;
  setInterviewControls(false);
  try {
    const res = await api("/api/interview/finish", {
      method: "POST",
      body: JSON.stringify({ session_id: state.interviewSessionId }),
    });
    appendChatBubble("bot", res.message);
    renderStepper(res.progress);
    if (res.portfolio) {
      state.portfolio = res.portfolio;
      state.readiness = res.readiness;
      loadPortfolioToEditor();
      renderReadiness();
      toast("Data wawancara diisi ke Editor Form!", "ok");
    }
  } catch (err) {
    toast(`Gagal menyelesaikan wawancara: ${err.message}`, "err");
  } finally {
    state.interviewBusy = false;
  }
}

/* --------------------------------------------------------------------------
   Modals (Course Detail, Project, Deadline, Scraper, DB)
   -------------------------------------------------------------------------- */
function openModal(id) {
  document.getElementById(id).classList.remove("hidden");
}

function closeModal(id) {
  document.getElementById(id).classList.add("hidden");
}

function openCourseModal(slug) {
  const c = state.courses.find((x) => x.slug === slug);
  if (!c) return;
  state.activeCourseSlug = slug;
  $("#mc-industry").textContent = c.industry || "General";
  $("#mc-img").src = c.image_url || "";
  $("#mc-title").textContent = c.name;
  $("#mc-org").textContent = [c.provider, c.institution].filter(Boolean).join(" • ");
  $("#mc-desc").textContent = c.description || "Tidak ada deskripsi singkat.";
  $("#mc-link").href = c.url || "#";

  const tags = [
    c.is_free ? "Gratis" : c.price_label,
    c.duration_text,
    c.level,
    c.rating ? `Rating ${Number(c.rating).toFixed(1)} (${c.review_count || 0})` : "",
    c.subjects,
  ].filter(Boolean);
  $("#mc-meta").innerHTML = tags.map((t) => `<span class="tag-chip">${esc(t)}</span>`).join("");

  const revs = c.reviews || [];
  $("#mc-reviews-wrap").classList.toggle("hidden", revs.length === 0);
  $("#mc-reviews").innerHTML = revs
    .map(
      (r) => `
    <div class="list-row">
      <div>
        <div class="row-title">${esc(r.author || "Peserta")} (${esc(r.rating || "-")}/5)</div>
        <div class="muted-text mt-4">${esc(r.body || "")}</div>
      </div>
    </div>`
    )
    .join("");

  $("#mc-btn-save").textContent = c.saved ? "Hapus dari Simpanan" : "Simpan Kursus";
  $("#mc-btn-done").textContent = c.completed ? "Batal Selesai" : "Tandai Selesai";
  openModal("modal-course");
}

window.openProjectModal = function openProjectModal(pid = null) {
  const p = pid ? state.projects.find((x) => x.id === pid) : null;
  $("#mp-heading").textContent = p ? "Edit Proyek Semester" : "Tambah Proyek Semester";
  $("#mp-id").value = p ? p.id : "";
  $("#mp-name").value = p ? p.name : "";
  $("#mp-sem").value = p ? String(p.semester || 5) : "5";
  $("#mp-course").value = p ? p.course_name || "" : "";
  $("#mp-role").value = p ? p.role || "" : "";
  $("#mp-start").value = p ? p.startDate || "" : "";
  $("#mp-end").value = p ? p.endDate || "" : "";
  $("#mp-desc").value = p ? p.description || "" : "";
  $("#mp-keywords").value = p ? (p.keywords || []).join(", ") : "";
  $("#mp-highlights").value = p ? (p.highlights || []).join("\n") : "";
  $("#mp-url").value = p ? p.url || "" : "";
  openModal("modal-project");
};

function openDeadlineModal(did = null) {
  const d = did ? state.deadlines.find((x) => x.id === did) : null;
  $("#md-id").value = d ? d.id : "";
  $("#md-title").value = d ? d.title : "";
  $("#md-cat").value = d ? d.category || "Magang Industri" : "Magang Industri";
  $("#md-date").value = d ? d.due_date || "" : new Date().toISOString().slice(0, 10);
  $("#md-notes").value = d ? d.notes || "" : "";
  openModal("modal-deadline");
}

/* --------------------------------------------------------------------------
   Event Wiring & Bootstrap
   -------------------------------------------------------------------------- */
function applyBootstrapData(data) {
  state.targetIndustry = data.target_industry;
  state.industries = data.industries || [];
  state.courses = data.courses || [];
  state.projects = data.projects || [];
  state.deadlines = data.deadlines || [];
  state.checklist = data.checklist || [];
  state.portfolio = data.portfolio;
  state.readiness = data.readiness;
  state.dbStatus = data.db_status;

  renderIndustrySelectors();
  populateProviders();
  renderReadiness();
  renderDbStatus();
  renderHomeCarousels();
  renderCatalog();
  renderProjects();
  renderTracker();
  loadPortfolioToEditor();
}

async function loadBootstrap() {
  const data = await api("/api/bootstrap");
  applyBootstrapData(data);
}

function bindEvents() {
  // Nav view switches
  document.addEventListener("click", (e) => {
    const viewBtn = e.target.closest("[data-view]");
    if (viewBtn) {
      switchView(viewBtn.dataset.view);
      return;
    }

    const closeBtn = e.target.closest("[data-close-modal]");
    if (closeBtn) {
      closeModal(closeBtn.dataset.closeModal);
      return;
    }

    const courseCard = e.target.closest("[data-course-slug]");
    if (courseCard) {
      openCourseModal(courseCard.dataset.courseSlug);
      return;
    }

    const editPrj = e.target.closest("[data-edit-project]");
    if (editPrj) {
      openProjectModal(editPrj.dataset.editProject);
      return;
    }

    const delPrj = e.target.closest("[data-del-project]");
    if (delPrj) {
      const pid = delPrj.dataset.delProject;
      api(`/api/projects/${pid}`, { method: "DELETE" })
        .then((res) => {
          state.projects = state.projects.filter((p) => p.id !== pid);
          state.readiness = res.readiness;
          renderProjects();
          renderHomeCarousels();
          renderReadiness();
          toast("Proyek dihapus.", "ok");
        })
        .catch((err) => toast(err.message, "err"));
      return;
    }

    const editDl = e.target.closest("[data-edit-dl]");
    if (editDl) {
      openDeadlineModal(editDl.dataset.editDl);
      return;
    }

    const delDl = e.target.closest("[data-del-dl]");
    if (delDl) {
      const did = delDl.dataset.delDl;
      api(`/api/deadlines/${did}`, { method: "DELETE" })
        .then((res) => {
          state.deadlines = state.deadlines.filter((d) => d.id !== did);
          state.readiness = res.readiness;
          renderTracker();
          renderHomeCarousels();
          renderReadiness();
          toast("Deadline dihapus.", "ok");
        })
        .catch((err) => toast(err.message, "err"));
      return;
    }

    const delChk = e.target.closest("[data-del-chk]");
    if (delChk) {
      const cid = delChk.dataset.delChk;
      api(`/api/checklist/${cid}`, { method: "DELETE" })
        .then((res) => {
          state.checklist = state.checklist.filter((c) => c.id !== cid);
          state.readiness = res.readiness;
          renderTracker();
          renderHomeCarousels();
          renderReadiness();
        })
        .catch((err) => toast(err.message, "err"));
    }
  });

  // Checkboxes for deadlines and checklist
  document.addEventListener("change", async (e) => {
    const dlToggle = e.target.closest("[data-dl-toggle]");
    if (dlToggle) {
      const did = dlToggle.dataset.dlToggle;
      try {
        const res = await api(`/api/deadlines/${did}`, {
          method: "PUT",
          body: JSON.stringify({ done: dlToggle.checked }),
        });
        state.deadlines = state.deadlines.map((d) => (d.id === did ? res.deadline : d));
        state.readiness = res.readiness;
        renderTracker();
        renderHomeCarousels();
        renderReadiness();
      } catch (err) {
        toast(err.message, "err");
      }
      return;
    }

    const chkToggle = e.target.closest("[data-chk-toggle]");
    if (chkToggle) {
      const cid = chkToggle.dataset.chkToggle;
      try {
        const res = await api(`/api/checklist/${cid}`, {
          method: "PUT",
          body: JSON.stringify({ done: chkToggle.checked }),
        });
        state.checklist = state.checklist.map((c) => (c.id === cid ? res.item : c));
        state.readiness = res.readiness;
        renderTracker();
        renderHomeCarousels();
        renderReadiness();
      } catch (err) {
        toast(err.message, "err");
      }
    }
  });

  // Mobile menu
  $("#btn-mobile-menu").addEventListener("click", () => {
    $("#mobile-drawer").classList.toggle("hidden");
  });

  // Nav search icon -> jump to katalog and focus search
  $("#btn-nav-search").addEventListener("click", () => {
    switchView("katalog");
    setTimeout(() => $("#course-search").focus(), 150);
  });

  // Hero buttons
  $("#btn-hero-start").addEventListener("click", () => {
    switchView("portofolio");
    switchPtab("wawancara");
    if (!state.interviewSessionId) startInterview();
  });

  $("#btn-hero-explore").addEventListener("click", () => switchView("katalog"));

  // Industry selector (Hero & Beranda pills)
  const changeIndustry = async (ind) => {
    try {
      const res = await api("/api/preferences", {
        method: "POST",
        body: JSON.stringify({ target_industry: ind }),
      });
      state.targetIndustry = res.target_industry;
      state.readiness = res.readiness;
      renderIndustrySelectors();
      renderHomeCarousels();
      renderReadiness();
    } catch (err) {
      toast(err.message, "err");
    }
  };

  $("#hero-industry-select").addEventListener("change", (e) => changeIndustry(e.target.value));
  $("#beranda-industry-pills").addEventListener("click", (e) => {
    const pill = e.target.closest("[data-industry]");
    if (pill) changeIndustry(pill.dataset.industry);
  });

  // Catalog filters
  $("#katalog-industry-pills").addEventListener("click", (e) => {
    const pill = e.target.closest("[data-industry]");
    if (!pill) return;
    state.katalogIndustry = pill.dataset.industry;
    renderIndustrySelectors();
    renderCatalog();
  });
  ["#course-search", "#course-provider", "#course-sort", "#course-free-only"].forEach((id) => {
    $(id).addEventListener("input", renderCatalog);
    $(id).addEventListener("change", renderCatalog);
  });

  // AI Recommend Courses
  $("#btn-ai-recommend").addEventListener("click", async () => {
    const btn = $("#btn-ai-recommend");
    btn.disabled = true;
    btn.textContent = "AI menganalisis...";
    try {
      const res = await api("/api/courses/ai-recommend", {
        method: "POST",
        body: JSON.stringify({ industry: state.targetIndustry }),
      });
      state.aiRecommendedSlugs = res.recommended_slugs || [];
      $("#ai-study-plan").textContent = res.study_plan || "Rekomendasi kursus terbaik telah dipilih.";
      $("#ai-skill-gaps").innerHTML = (res.skill_gaps || [])
        .map((g) => `<span class="tag-chip">Gap: ${esc(g)}</span>`)
        .join("");
      $("#ai-recommend-box").classList.remove("hidden");
      renderCatalog();
      renderHomeCarousels();
      toast("AI memilih kursus terbaik untuk target industrimu!", "ok");
    } catch (err) {
      toast(`AI gagal: ${err.message}`, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "AI Rekomendasi Skill";
    }
  });
  $("#btn-close-ai-rec").addEventListener("click", () => $("#ai-recommend-box").classList.add("hidden"));

  // Course detail save/done buttons
  const toggleCourseFlag = async (field) => {
    if (!state.activeCourseSlug) return;
    try {
      const res = await api("/api/courses/toggle-save", {
        method: "POST",
        body: JSON.stringify({ slug: state.activeCourseSlug, field }),
      });
      state.courses = state.courses.map((c) => (c.slug === state.activeCourseSlug ? res.course : c));
      state.readiness = res.readiness;
      renderReadiness();
      renderCatalog();
      renderHomeCarousels();
      openCourseModal(state.activeCourseSlug);
      toast("Status kursus diperbarui.", "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  };
  $("#mc-btn-save").addEventListener("click", () => toggleCourseFlag("saved"));
  $("#mc-btn-done").addEventListener("click", () => toggleCourseFlag("completed"));

  // Scraper Modal
  $("#btn-open-scraper").addEventListener("click", () => openModal("modal-scraper"));
  $("#btn-scrape-single").addEventListener("click", async () => {
    const url = $("#scrape-single-url").value.trim();
    if (!url) return toast("Masukkan URL Class Central dulu.", "err");
    $("#scrape-log-box").textContent = "Mengambil data dari URL...";
    try {
      const res = await api("/api/courses/scrape", { method: "POST", body: JSON.stringify({ url }) });
      state.courses = res.courses;
      populateProviders();
      renderCatalog();
      renderHomeCarousels();
      $("#scrape-log-box").textContent = `Berhasil mengambil: ${res.course.name}`;
      toast("Kursus berhasil ditambahkan ke katalog!", "ok");
    } catch (err) {
      $("#scrape-log-box").textContent = `Gagal: ${err.message}`;
      toast(err.message, "err");
    }
  });

  $("#btn-scrape-batch").addEventListener("click", async () => {
    const maxCourses = Number($("#scrape-batch-count").value || 6);
    try {
      await api("/api/courses/scrape", { method: "POST", body: JSON.stringify({ max_courses: maxCourses }) });
      clearInterval(state.scrapeTimer);
      state.scrapeTimer = setInterval(async () => {
        const st = await api("/api/courses/scrape/status");
        $("#scrape-log-box").textContent = (st.logs || []).join("\n");
        if (!st.running) {
          clearInterval(state.scrapeTimer);
          await loadBootstrap();
          toast(`Scraping selesai (${st.added} kursus baru).`, "ok");
        }
      }, 1500);
    } catch (err) {
      toast(err.message, "err");
    }
  });

  // Projects Sem 1-5
  $("#semester-pills").addEventListener("click", (e) => {
    const pill = e.target.closest("[data-sem]");
    if (!pill) return;
    state.semesterFilter = pill.dataset.sem;
    $$("#semester-pills .pill").forEach((b) => b.classList.toggle("active", b === pill));
    renderProjects();
  });
  $("#btn-add-project").addEventListener("click", () => openProjectModal());
  $("#btn-home-add-project").addEventListener("click", () => openProjectModal());

  $("#form-project").addEventListener("submit", async (e) => {
    e.preventDefault();
    const pid = $("#mp-id").value;
    const payload = {
      name: $("#mp-name").value.trim(),
      semester: Number($("#mp-sem").value),
      course_name: $("#mp-course").value.trim(),
      role: $("#mp-role").value.trim(),
      startDate: $("#mp-start").value.trim(),
      endDate: $("#mp-end").value.trim(),
      description: $("#mp-desc").value.trim(),
      keywords: $("#mp-keywords").value,
      highlights: $("#mp-highlights").value,
      url: $("#mp-url").value.trim(),
    };
    try {
      if (pid) {
        const res = await api(`/api/projects/${pid}`, { method: "PUT", body: JSON.stringify(payload) });
        state.projects = state.projects.map((p) => (p.id === pid ? res.project : p));
        state.readiness = res.readiness;
      } else {
        const res = await api("/api/projects", { method: "POST", body: JSON.stringify(payload) });
        state.projects.unshift(res.project);
        state.readiness = res.readiness;
      }
      closeModal("modal-project");
      renderProjects();
      renderHomeCarousels();
      renderReadiness();
      toast("Proyek tersimpan!", "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  });

  const syncProjectsToPorto = async () => {
    try {
      const res = await api("/api/projects/sync-to-portfolio", { method: "POST", body: JSON.stringify({}) });
      state.portfolio = res.portfolio;
      state.readiness = res.readiness;
      loadPortfolioToEditor();
      renderReadiness();
      toast("Proyek Sem 1–5 disinkronkan ke Portofolio!", "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  };
  $("#btn-sync-projects-porto").addEventListener("click", syncProjectsToPorto);
  $("#btn-pull-projects-to-form").addEventListener("click", syncProjectsToPorto);

  // Deadlines & Checklist
  $("#btn-add-deadline").addEventListener("click", () => openDeadlineModal());
  $("#form-deadline").addEventListener("submit", async (e) => {
    e.preventDefault();
    const did = $("#md-id").value;
    const payload = {
      title: $("#md-title").value.trim(),
      category: $("#md-cat").value.trim(),
      due_date: $("#md-date").value,
      notes: $("#md-notes").value.trim(),
    };
    try {
      if (did) {
        const res = await api(`/api/deadlines/${did}`, { method: "PUT", body: JSON.stringify(payload) });
        state.deadlines = state.deadlines.map((d) => (d.id === did ? res.deadline : d));
        state.readiness = res.readiness;
      } else {
        const res = await api("/api/deadlines", { method: "POST", body: JSON.stringify(payload) });
        state.deadlines.push(res.deadline);
        state.readiness = res.readiness;
      }
      closeModal("modal-deadline");
      renderTracker();
      renderHomeCarousels();
      renderReadiness();
      toast("Deadline tersimpan!", "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  });

  $("#form-add-checklist").addEventListener("submit", async (e) => {
    e.preventDefault();
    const title = $("#chk-new-title").value.trim();
    if (!title) return;
    try {
      const res = await api("/api/checklist", {
        method: "POST",
        body: JSON.stringify({ title, category: $("#chk-new-cat").value }),
      });
      state.checklist.push(res.item);
      state.readiness = res.readiness;
      $("#chk-new-title").value = "";
      renderTracker();
      renderHomeCarousels();
      renderReadiness();
    } catch (err) {
      toast(err.message, "err");
    }
  });

  // Portfolio inner tabs & Interview controls
  $$(".inner-tab").forEach((b) => b.addEventListener("click", () => switchPtab(b.dataset.ptab)));
  $("#btn-goto-preview").addEventListener("click", async () => {
    await savePortfolioDraft(true);
    switchPtab("preview");
  });

  $("#btn-iv-start").addEventListener("click", startInterview);
  $("#btn-iv-restart").addEventListener("click", startInterview);
  $("#chat-form").addEventListener("submit", (e) => {
    e.preventDefault();
    sendInterviewAnswer();
  });
  $("#btn-iv-skip").addEventListener("click", () => sendInterviewAnswer("lewati"));
  $("#btn-iv-finish").addEventListener("click", finishInterviewNow);

  // Portfolio Editor actions
  $("#btn-save-portfolio").addEventListener("click", () => savePortfolioDraft(false));
  $("#btn-add-work").addEventListener("click", () => {
    const cur = collectPortfolioFromEditor().work || [];
    cur.push({});
    renderWorkEditor(cur);
  });
  $("#btn-add-edu").addEventListener("click", () => {
    const cur = collectPortfolioFromEditor().education || [];
    cur.push({});
    renderEduEditor(cur);
  });
  $("#btn-add-skill").addEventListener("click", () => {
    const cur = collectPortfolioFromEditor().skills || [];
    cur.push({});
    renderSkillsEditor(cur);
  });
  $("#btn-add-porto-proj").addEventListener("click", () => {
    const cur = collectPortfolioFromEditor().projects || [];
    cur.push({});
    renderPortoProjectsEditor(cur);
  });

  // AI Portfolio Assistants
  $("#btn-ai-summary").addEventListener("click", async () => {
    const btn = $("#btn-ai-summary");
    btn.disabled = true;
    btn.textContent = "Membuat...";
    try {
      const resume = collectPortfolioFromEditor();
      const res = await api("/api/ai/summary", { method: "POST", body: JSON.stringify({ portfolio: resume }) });
      $("#ed-summary").value = res.summary || "";
      toast("Summary dibuat oleh AI!", "ok");
    } catch (err) {
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "AI: Buat Summary";
    }
  });

  $("#btn-ai-work-hl").addEventListener("click", async () => {
    const btn = $("#btn-ai-work-hl");
    const resume = collectPortfolioFromEditor();
    if (!resume.work.length) return toast("Isi pengalaman kerja dulu.", "err");
    btn.disabled = true;
    btn.textContent = "Memproses...";
    try {
      const res = await api("/api/ai/work-highlights", { method: "POST", body: JSON.stringify({ work: resume.work }) });
      renderWorkEditor(res.work || []);
      toast("Work highlights diperbarui oleh AI!", "ok");
    } catch (err) {
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "AI: Generate Highlights";
    }
  });

  $("#btn-ai-skills").addEventListener("click", async () => {
    const btn = $("#btn-ai-skills");
    btn.disabled = true;
    btn.textContent = "Memproses...";
    try {
      const resume = collectPortfolioFromEditor();
      const res = await api("/api/ai/suggest-skills", { method: "POST", body: JSON.stringify({ portfolio: resume }) });
      renderSkillsEditor(res.skills || []);
      toast("Saran skills ditambahkan!", "ok");
    } catch (err) {
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "AI: Suggest Skills";
    }
  });

  // Preview, Print, PDF, HTML, JSON, Publish
  $("#btn-print-porto").addEventListener("click", () => {
    const iframe = $("#portfolio-iframe");
    if (iframe && iframe.contentWindow) {
      iframe.contentWindow.focus();
      iframe.contentWindow.print();
    }
  });

  $("#btn-download-pdf").addEventListener("click", async () => {
    const btn = $("#btn-download-pdf");
    btn.disabled = true;
    btn.textContent = "Membuat PDF...";
    try {
      const resume = collectPortfolioFromEditor();
      const resp = await fetch("/api/portfolio/pdf", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ portfolio: resume }),
      });
      if (!resp.ok) {
        const err = await resp.json();
        throw new Error(err.error || `HTTP ${resp.status}`);
      }
      const blob = await resp.blob();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "portofolio_pens.pdf";
      a.click();
      toast("PDF portofolio berhasil diunduh!", "ok");
    } catch (err) {
      toast(`Gagal membuat PDF: ${err.message}. Gunakan Print / Save PDF.`, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "Download PDF Otomatis";
    }
  });

  $("#btn-download-html").addEventListener("click", async () => {
    const resume = collectPortfolioFromEditor();
    const res = await api("/api/portfolio/render", { method: "POST", body: JSON.stringify({ portfolio: resume }) });
    const blob = new Blob([res.html], { type: "text/html;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "index.html";
    a.click();
    toast("File index.html siap di-upload ke GitHub Pages!", "ok");
  });

  $("#btn-export-json").addEventListener("click", () => {
    const resume = collectPortfolioFromEditor();
    const blob = new Blob([JSON.stringify(resume, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "resume.json";
    a.click();
    toast("resume.json diekspor.", "ok");
  });

  $("#input-import-json").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      state.portfolio = parsed;
      loadPortfolioToEditor();
      await savePortfolioDraft(true);
      await refreshPortfolioPreview();
      toast("JSON Resume berhasil diimpor!", "ok");
    } catch (err) {
      toast(`File JSON tidak valid: ${err.message}`, "err");
    }
    e.target.value = "";
  });

  $("#btn-publish-jr").addEventListener("click", async () => {
    const btn = $("#btn-publish-jr");
    btn.disabled = true;
    btn.textContent = "Publishing...";
    try {
      const resume = collectPortfolioFromEditor();
      const res = await api("/api/portfolio/publish", { method: "POST", body: JSON.stringify({ portfolio: resume }) });
      toast(res.message || "Berhasil di-publish!", "ok");
    } catch (err) {
      toast(`Publish gagal: ${err.message}`, "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "Publish jsonresume.org";
    }
  });

  // Google Sheets Modal
  $("#btn-db-status").addEventListener("click", () => openModal("modal-db"));
  $("#btn-db-pull").addEventListener("click", async () => {
    try {
      const res = await api("/api/db/pull", { method: "POST", body: JSON.stringify({}) });
      await loadBootstrap();
      toast(res.message, res.ok ? "ok" : "err");
    } catch (err) {
      toast(err.message, "err");
    }
  });
  $("#btn-db-push").addEventListener("click", async () => {
    try {
      const res = await api("/api/db/push", { method: "POST", body: JSON.stringify({}) });
      state.dbStatus = res.status;
      renderDbStatus();
      toast(res.message, res.ok ? "ok" : "err");
    } catch (err) {
      toast(err.message, "err");
    }
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  initThemeSwitcher();
  initAnimeLabInteractions();
  bindEvents();
  try {
    await loadBootstrap();
    if (state.dbStatus && state.dbStatus.writable) {
      api("/api/db/pull", { method: "POST", body: JSON.stringify({ force: false }) })
        .then((res) => {
          if (res && res.ok && res.bootstrap) {
            applyBootstrapData(res.bootstrap);
          }
        })
        .catch(() => {});
    }
  } catch (err) {
    toast(`Gagal memuat data awal: ${err.message}`, "err");
  }
});
