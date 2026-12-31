const $ = id => document.getElementById(id);
const form = $("resume");
const errorBox = $("error");
const LISTS = ["core_skills", "libraries", "tools_skills", "secondary_skills", "certifications"];
const PERSONAL = ["name", "full_name", "mobile", "email", "title", "linkedin", "leetcode"];
const TITLES = { dashboard: "Dashboard", builder: "CV Builder", resumes: "My Resumes", templates: "Templates",
  settings: "Settings", help: "Help & Support" };

let me = null;          // who is logged in
let saved = [];         // resumes saved on this device: { id, title, status, updated, details }
let currentId = null;   // the saved resume open in the builder (null = not saved yet)
let dirty = false;      // the form has changes that are not saved yet

// ---------- who is here ----------

// Pings tell the admin page that this person is here right now.
async function ping() {
  try {
    const res = await fetch("/api/ping", { method: "POST" });
    if (res.status === 401) location.href = "/login";
  } catch { /* offline: try again on the next tick */ }
}

function initials(name) {
  const parts = (name || "").trim().split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] || "?") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

async function load() {
  const res = await fetch("/api/me");
  if (!res.ok) { location.href = "/login"; return; }
  me = await res.json();
  $("greeting").textContent = `Welcome back, ${me.name}`;
  $("user-name").textContent = me.name;
  $("who").textContent = me.email;
  $("avatar").textContent = initials(me.name);
  $("set-name").textContent = me.name;
  $("set-email").textContent = me.email;
  readSaved();
}

$("logout").addEventListener("click", async () => {
  await fetch("/api/logout", { method: "POST" });
  location.href = "/login";
});

// ---------- saved resumes (in this browser, one list per account) ----------

const storeKey = () => `cvgen.resumes.${me.email}`;

function readSaved() {
  try { saved = JSON.parse(localStorage.getItem(storeKey()) || "[]"); } catch { saved = []; }
  if (!Array.isArray(saved)) saved = [];
  saved.sort((a, b) => b.updated - a.updated);
}

function writeSaved() {
  try {
    localStorage.setItem(storeKey(), JSON.stringify(saved));
    return true;
  } catch {
    showError("Could not save on this device (the browser's storage is full or blocked).");
    return false;
  }
}

function saveCurrent(status) {
  const details = collect();
  const title = form.elements.resume_title.value.trim() || (details.personal.name ? `${details.personal.name} CV` : "Untitled CV");
  let item = saved.find(r => r.id === currentId);
  if (item && form.elements.resume_title.value.trim() && title !== item.title) item = null; // a new name means a separate copy
  if (!item) {
    item = { id: crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random(), status: "draft" };
    saved.push(item);
    currentId = item.id;
  }
  Object.assign(item, { title, details, updated: Date.now() });
  if (status) item.status = status;
  else if (item.status === "ready") item.status = "draft"; // changed since it was downloaded
  saved.sort((a, b) => b.updated - a.updated);
  form.elements.resume_title.value = title;
  if (!writeSaved()) return false;
  dirty = false;
  return true;
}

function flashSaved(text) {
  $("saved").textContent = text;
  setTimeout(() => { $("saved").textContent = ""; }, 2500);
}

// ---------- small page helpers ----------

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

const sameDay = (a, b) => new Date(a).toDateString() === new Date(b).toDateString();
const dateText = ms => sameDay(ms, Date.now()) ? "Today"
  : new Date(ms).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });

function pill(status) { return el("span", { className: "pill " + status, textContent: status === "ready" ? "Ready" : "Draft" }); }

const DOC_ICON = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M16 13H8"/><path d="M16 17H8"/></svg>';
const DOTS_ICON = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="5" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="12" cy="19" r="1"/></svg>';

function emptyState(text) {
  return el("div", { className: "empty" }, text, el("br"),
    el("a", { className: "button primary", href: "#/builder/new", textContent: "Create your first CV" }));
}

function actionButton(label, onClick, extra = "") {
  const b = el("button", { type: "button", textContent: label, className: extra });
  b.addEventListener("click", onClick);
  return b;
}

function resumeTable(items) {
  const body = el("tbody");
  for (const r of items) {
    const menu = el("details", { className: "row-menu" }, el("summary", { ariaLabel: `Actions for ${r.title}` }),
      el("div", { className: "pop" },
        el("a", { className: "item", href: `#/builder/${r.id}`, textContent: "Edit" }),
        actionButton("Download PDF", () => downloadSaved(r)),
        actionButton("Delete", () => removeSaved(r), "danger")));
    menu.querySelector("summary").innerHTML = DOTS_ICON;
    const link = el("a", { href: `#/builder/${r.id}`, textContent: r.title, className: "link" });
    const name = el("div", { className: "name" }, el("span", { className: "doc" }), link);
    name.firstChild.innerHTML = DOC_ICON;
    body.append(el("tr", {}, el("td", {}, name), el("td", {}, pill(r.status)),
      el("td", { textContent: dateText(r.updated) }), el("td", { className: "row-menu-cell" }, menu)));
  }
  const head = el("thead", {}, el("tr", {}, ...["Resume", "Status", "Last edited", ""].map(t => el("th", { textContent: t }))));
  return el("div", { className: "list", tabIndex: 0 }, el("table", {}, head, body));
}

async function removeSaved(r) {
  if (!confirm(`Delete "${r.title}"? This cannot be undone.`)) return;
  saved = saved.filter(x => x.id !== r.id);
  if (currentId === r.id) currentId = null;
  writeSaved();
  render();
}

async function downloadSaved(r) {
  const ok = await makePdf(r.details, r.title);
  if (ok) {
    r.status = "ready";
    writeSaved();
    render();
  } else if (location.hash !== "#/builder") {
    alert(errorBox.textContent || "Could not make the PDF.");
  }
}

// ---------- the views ----------

function renderDashboard() {
  const drafts = saved.filter(r => r.status === "draft");
  const last = drafts[0] || saved[0];
  const box = $("continue");
  if (!last) { box.replaceChildren(emptyState("You have no resumes yet.")); }
  else {
    const edit = el("a", { className: "button", href: `#/builder/${last.id}`, textContent: "Continue editing" });
    box.replaceChildren(el("div", { className: "continue" }, el("span", { className: "thumb" }),
      el("div", { className: "info" }, el("h3", { textContent: last.title }), pill(last.status),
        el("p", { textContent: `Edited ${dateText(last.updated).toLowerCase()}` })), edit));
  }
  $("recent").replaceChildren(saved.length ? resumeTable(saved.slice(0, 5)) : el("p", { className: "muted", textContent: "Resumes you save will show up here." }));
}

function renderResumes() {
  $("all").replaceChildren(saved.length ? resumeTable(saved) : emptyState("Nothing saved yet."));
}

function render() {
  renderDashboard();
  renderResumes();
}

// ---------- routing: #/dashboard, #/builder, #/builder/new, #/builder/<id>, ... ----------

function route() {
  const [, name = "dashboard", arg] = location.hash.split("/");
  const view = TITLES[name] ? name : "dashboard";
  if (view === "builder" && arg) {
    if (arg === "new") startNew();
    else openSaved(arg);
    history.replaceState(null, "", "#/builder");
  } else if (view === "builder" && currentId && !dirty) {
    startNew();  // the last CV is already saved, so the menu's "CV Builder" gives a fresh page, not a copy to overwrite
  }
  document.querySelectorAll(".view").forEach(v => { v.hidden = v.id !== "view-" + view; });
  document.querySelectorAll("[data-route]").forEach(a => {
    if (a.dataset.route === view) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  $("crumb").textContent = TITLES[view];
  document.title = `${TITLES[view]} · CV-generator`;
  document.body.classList.remove("menu-open");
  $("user-menu").open = false;
  if (!me) return;
  render();
  scrollTo(0, 0);
}

function startNew() {
  currentId = null;
  dirty = false;
  form.reset();
  fill();
  addRowsIfEmpty();
}

function openSaved(id) {
  const item = saved.find(r => r.id === id);
  if (!item) { startNew(); return; }
  currentId = id;
  dirty = false;
  fill(item.details);
  form.elements.resume_title.value = item.title;
  addRowsIfEmpty();
}

addEventListener("hashchange", route);
$("menu-btn").addEventListener("click", () => document.body.classList.toggle("menu-open"));
$("scrim").addEventListener("click", () => document.body.classList.remove("menu-open"));
addEventListener("keydown", e => { if (e.key === "Escape") document.body.classList.remove("menu-open"); });
// a dropdown (account or row menu) closes when you click anywhere else
addEventListener("click", e => {
  document.querySelectorAll("details.user[open], details.row-menu[open]").forEach(d => { if (!d.contains(e.target)) d.open = false; });
});

$("clear-all").addEventListener("click", () => {
  if (!saved.length || !confirm("Delete all saved resumes on this device? This cannot be undone.")) return;
  saved = [];
  currentId = null;
  writeSaved();
  render();
});

// ---------- the builder form ----------

function showError(message) { errorBox.textContent = message; }

function addRow(kind, values = {}) {
  const row = $(kind + "-row").content.firstElementChild.cloneNode(true);
  for (const field of row.querySelectorAll("[data-key]")) {
    const value = values[field.dataset.key] ?? "";
    field.value = Array.isArray(value) ? value.join("\n") : value;
  }
  row.querySelector(".remove").addEventListener("click", () => { row.remove(); dirty = true; });
  $(kind).append(row);
}

function addRowsIfEmpty() {
  for (const kind of ["education", "experience"]) if (!$(kind).children.length) addRow(kind);
}

function rows(kind) {
  return [...$(kind).children].map(row =>
    Object.fromEntries([...row.querySelectorAll("[data-key]")].map(f => [f.dataset.key, f.value])));
}

function collect() {
  const field = name => form.elements[name].value;
  return {
    personal: Object.fromEntries(PERSONAL.map(k => [k, field(k)])),
    summary: field("summary"),
    ...Object.fromEntries(LISTS.map(k => [k, field(k).split("\n")])),
    education: rows("education"),
    experience: rows("experience"),
  };
}

function fill(d = {}) {
  const personal = d.personal || {};
  for (const k of PERSONAL) form.elements[k].value = personal[k] || "";
  form.elements.summary.value = d.summary || "";
  for (const k of LISTS) form.elements[k].value = (d[k] || []).join("\n");
  for (const kind of ["education", "experience"]) {
    $(kind).replaceChildren();
    for (const row of d[kind] || []) addRow(kind, row);
  }
  showError("");
  $("saved").textContent = "";
}

const EXAMPLE = {
  personal: { name: "Asha Rao", full_name: "Asha Kumari Rao", mobile: "000-000-0000", email: "asha@example.com",
    title: "Senior Software Engineer | Team Lead", linkedin: "https://www.linkedin.com/in/example", leetcode: "" },
  summary: "Hands-on engineer with 10+ years of experience building and shipping web services, from design to release. Enjoys mentoring teams and simplifying systems.",
  core_skills: ["Python (8+ yrs)", "SQL", "REST APIs", "Docker"],
  libraries: ["Django", "FastAPI", "pandas"],
  tools_skills: ["Git, GitHub", "Jenkins", "JIRA"],
  secondary_skills: ["JavaScript", "PostgreSQL"],
  certifications: ["Cloud Practitioner: https://example.com/certificate/123", "Scrum Master"],
  education: [{ degree: "B.Tech Computer Science", school: "Example University", year: "2008 - 2012" }],
  experience: [
    { position: "Senior Software Engineer", company: "Example Corp", dates: "Jan 2020 – Present",
      achievements: ["Led a team of 6 building a billing service.", "Cut report generation time by 70%."] },
    { position: "Software Engineer", company: "Sample Systems", dates: "Jul 2012 – Dec 2019",
      achievements: ["Built internal tools used by 300+ staff."] },
  ],
};

form.addEventListener("input", () => { dirty = true; });
document.querySelectorAll("[data-add]").forEach(b => b.addEventListener("click", () => { addRow(b.dataset.add); dirty = true; }));
$("example").addEventListener("click", () => { fill(EXAMPLE); dirty = true; });
$("clear").addEventListener("click", () => { currentId = null; form.reset(); fill(); addRowsIfEmpty(); dirty = false; });  // an empty form is a new CV

$("import").addEventListener("change", async event => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  showError("");
  const res = await fetch("/api/resume/parse", { method: "POST", body: await file.text() });
  if (res.ok) { fill(await res.json()); dirty = true; }
  else showError((await res.json().catch(() => ({}))).error || "Could not read that file.");
});

$("save").addEventListener("click", () => {
  showError("");
  if (saveCurrent()) flashSaved("Saved");
});

// Ask the server for the PDF and hand it to the browser as a download. Returns true if it worked.
async function makePdf(details, title) {
  showError("");
  try {
    const res = await fetch("/api/resume/pdf", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(details) });
    if (res.status === 401) { location.href = "/login"; return false; }
    if (!res.ok) { showError((await res.json().catch(() => ({}))).error || "Could not make the PDF."); return false; }
    const link = document.createElement("a");
    link.href = URL.createObjectURL(await res.blob());
    link.download = (title || "resume").replace(/[^\w.-]+/g, "_") + ".pdf";
    link.click();
    URL.revokeObjectURL(link.href);
    return true;
  } catch {
    showError("Could not reach the server. Please try again.");
    return false;
  }
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  const button = $("download");
  button.disabled = true;
  try {
    const details = collect();
    const title = form.elements.resume_title.value.trim() || `${details.personal.name || "resume"} CV`;
    if (await makePdf(details, title) && saveCurrent("ready")) flashSaved("Downloaded and saved as Ready");
  } finally {
    button.disabled = false;
  }
});

addEventListener("pagehide", () => navigator.sendBeacon("/api/leave"));
addEventListener("pageshow", ping);
setInterval(ping, 20000);
addRowsIfEmpty();
load().then(route);
