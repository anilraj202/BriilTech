const form = document.getElementById("resume");
const errorBox = document.getElementById("error");
const LISTS = ["core_skills", "libraries", "tools_skills", "secondary_skills", "certifications"];
const PERSONAL = ["name", "full_name", "mobile", "email", "title", "linkedin", "leetcode"];

// Pings tell the admin page that this person is here right now.
async function ping() {
  try {
    const res = await fetch("/api/ping", { method: "POST" });
    if (res.status === 401) location.href = "/login";
  } catch { /* offline: try again on the next tick */ }
}

async function load() {
  const res = await fetch("/api/me");
  if (!res.ok) { location.href = "/login"; return; }
  const me = await res.json();
  document.getElementById("greeting").textContent = `Welcome, ${me.name}`;
  document.getElementById("email").textContent = ` as ${me.email}`;
  document.getElementById("who").textContent = me.email;
}

document.getElementById("logout").addEventListener("click", async () => {
  await fetch("/api/logout", { method: "POST" });
  location.href = "/login";
});

function showError(message) { errorBox.textContent = message; }

function addRow(kind, values = {}) {
  const row = document.getElementById(kind + "-row").content.firstElementChild.cloneNode(true);
  for (const field of row.querySelectorAll("[data-key]")) {
    const value = values[field.dataset.key] ?? "";
    field.value = Array.isArray(value) ? value.join("\n") : value;
  }
  row.querySelector(".remove").addEventListener("click", () => row.remove());
  document.getElementById(kind).append(row);
}

function rows(kind) {
  return [...document.getElementById(kind).children].map(row =>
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
    document.getElementById(kind).replaceChildren();
    for (const row of d[kind] || []) addRow(kind, row);
  }
  showError("");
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

document.querySelectorAll("[data-add]").forEach(b => b.addEventListener("click", () => addRow(b.dataset.add)));
document.getElementById("example").addEventListener("click", () => fill(EXAMPLE));
document.getElementById("clear").addEventListener("click", () => { form.reset(); fill(); });

document.getElementById("import").addEventListener("change", async event => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file) return;
  showError("");
  const res = await fetch("/api/resume/parse", { method: "POST", body: await file.text() });
  if (res.ok) fill(await res.json());
  else showError((await res.json().catch(() => ({}))).error || "Could not read that file.");
});

form.addEventListener("submit", async event => {
  event.preventDefault();
  showError("");
  const button = document.getElementById("download");
  button.disabled = true;
  try {
    const res = await fetch("/api/resume/pdf", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(collect()) });
    if (res.status === 401) { location.href = "/login"; return; }
    if (!res.ok) { showError((await res.json().catch(() => ({}))).error || "Could not make the PDF."); return; }
    const link = document.createElement("a");
    link.href = URL.createObjectURL(await res.blob());
    link.download = "resume.pdf";
    link.click();
    URL.revokeObjectURL(link.href);
  } catch {
    showError("Could not reach the server. Please try again.");
  } finally {
    button.disabled = false;
  }
});

addEventListener("pagehide", () => navigator.sendBeacon("/api/leave"));
addEventListener("pageshow", ping);
setInterval(ping, 20000);
addRow("education");
addRow("experience");
load();
