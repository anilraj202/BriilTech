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
}

document.getElementById("logout").addEventListener("click", async () => {
  await fetch("/api/logout", { method: "POST" });
  location.href = "/login";
});
addEventListener("pagehide", () => navigator.sendBeacon("/api/leave"));
addEventListener("pageshow", ping);
setInterval(ping, 20000);
load();
