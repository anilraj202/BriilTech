const $ = (id) => document.getElementById(id);
const when = (seconds) => seconds
  ? new Date(seconds * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })
  : "Never";

function cell(text, className) {
  const td = document.createElement("td");
  td.textContent = text;
  if (className) td.className = className;
  return td;
}

function show(stats) {
  for (const key of ["online", "signups", "signups_today"]) $(key).textContent = stats[key].toLocaleString();
  $("users").replaceChildren(...stats.users.map((u) => {
    const tr = document.createElement("tr");
    tr.append(cell(u.name), cell(u.email), cell(u.online ? "Online" : "Offline", u.online ? "on" : "off"),
      cell(when(u.created_at)), cell(when(u.last_login)));
    return tr;
  }));
  $("note").textContent = !stats.signups ? "No one has signed up yet."
    : stats.signups > stats.users.length ? `Showing ${stats.users.length} of ${stats.signups} people.` : "";
}

const source = new EventSource("/api/admin/stream");
source.onopen = () => { $("status").textContent = "Live"; };
source.onmessage = (event) => show(JSON.parse(event.data));
source.onerror = async () => {
  $("status").textContent = "Connection lost. Reconnecting…";
  try {
    const res = await fetch("/api/me");
    if (res.status === 401) location.href = "/login";
    else if (source.readyState === EventSource.CLOSED) setTimeout(() => location.reload(), 3000);
  } catch { /* server is down: EventSource keeps retrying */ }
};

$("logout").addEventListener("click", async () => {
  await fetch("/api/logout", { method: "POST" });
  location.href = "/login";
});
