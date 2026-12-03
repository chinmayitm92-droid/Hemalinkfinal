const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
let user = null, areas = {};

async function api(path, body) {
  const options = body ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)} : {};
  let res, json;
  try { res = await fetch("/api/" + path, options); json = await res.json(); }
  catch { throw new Error("Cannot reach the server"); }
  if (!json.success) throw new Error(json.error);
  return json.data;
}
let timer;
function toast(message, error) {
  const t = $("#toast"); t.textContent = message; t.className = error ? "error" : "";
  clearTimeout(timer); timer = setTimeout(() => t.textContent = "", 4000);
}
function el(tag, text, cls) {  // textContent only, so user input is never run as HTML
  const e = document.createElement(tag); if (text != null) e.textContent = text; if (cls) e.className = cls; return e;
}
function button(text, action) {
  const b = el("button", text, "btn");
  b.onclick = async () => { b.disabled = true; try { await action(); await loadDashboard(); } catch (e) { toast(e.message, true); b.disabled = false; } };
  return b;
}
const fill = (select, list) => select.replaceChildren(...list.map(v => new Option(v)));

async function loadStats() {
  try {
    const s = await api("stats");
    $("#stats").replaceChildren(...[["Registered Donors", s.donors], ["Active Blood Requests", s.active_requests],
      ["Successful Connections", s.connections], ["Requests Fulfilled", s.fulfilled]].map(([label, n]) => {
      const c = el("div", null, "card stat"); c.append(el("b", n), el("span", label)); return c; }));
  } catch (e) { $("#stats").textContent = e.message; }
}

async function loadUser() {
  user = await api("auth/me");
  $("#authlink").textContent = user ? "Logout (" + user.name + ")" : "Login / Sign Up";
}

async function loadDashboard() {
  const box = $("#dash");
  if (!user) { box.replaceChildren(el("p", "Please log in to see your dashboard.")); return; }
  box.replaceChildren(el("p", "Loading…"));
  const d = await api("dashboard");
  const section = (title, items, render, empty) => {
    const c = el("div", null, "card"); c.append(el("h3", title));
    if (!items.length) c.append(el("p", empty)); else items.forEach(i => c.append(render(i)));
    return c;
  };
  const row = (text, ...buttons) => { const r = el("div", null, "row"); r.append(el("span", text), ...buttons); return r; };
  const p = d.donor;
  box.replaceChildren(
    section("My donor profile", p ? [p] : [], () => row(`${p.blood_group} · ${p.area}, ${p.city} · ${p.available ? "Available" : "Unavailable"}`), "No donor profile yet."),
    section("Requests for my help", d.matches, m => row(`${m.patient_group} · ${m.units} unit(s) at ${m.hospital}, ${m.area} · ${m.status} · your reply: ${m.response}`,
      ...(m.status === "active" && m.response === "pending" ? ["accepted", "declined"].map(a =>
        button(a === "accepted" ? "Accept" : "Decline", () => api(`matches/${m.id}/respond`, {response: a}))) : [])), "None yet."),
    section("My blood requests", d.requests, r => row(`${r.patient_group} · ${r.hospital} · ${r.status} · ${r.accepted} accepted`,
      ...(r.status === "active" ? ["fulfilled", "cancelled"].map(s =>
        button(s === "fulfilled" ? "Mark fulfilled" : "Cancel", () => api(`requests/${r.id}/close`, {status: s}))) : [])), "None yet."),
    section("Notifications", d.notifications, n => row((n.is_read ? "" : "🔴 ") + n.message), "No notifications."));
  if (d.notifications.some(n => !n.is_read)) box.append(button("Mark all read", () => api("notifications/read", {})));
}

function onSubmit(id, handler) {
  const form = $(id);
  form.onsubmit = async e => {
    e.preventDefault();
    const b = form.querySelector("button"), label = b.textContent;
    b.disabled = true; b.textContent = "Please wait…";
    const data = Object.fromEntries(new FormData(form));
    form.querySelectorAll("[type=checkbox]").forEach(c => data[c.name] = c.checked);
    try { await handler(data, form); } catch (err) { toast(err.message, true); }
    b.disabled = false; b.textContent = label;
  };
}

onSubmit("#searchForm", async data => {
  $("#results").replaceChildren(el("p", "Searching…"));
  try {
    const found = await api("donors/search?" + new URLSearchParams(data));
    $("#results").replaceChildren(el("h3", found.length + " potential donor(s)"), ...found.map(d => {
      const c = el("div", null, "card row");
      c.append(el("b", d.blood_group), el("span", `${d.area}, ${d.city} · about ${d.distance_km} km`),
        el("span", (d.exact ? "Exact match" : "Compatible") + " · score " + d.score));
      return c; }));
  } catch (e) { $("#results").replaceChildren(); throw e; }
});
onSubmit("#donorForm", async (data, f) => { await api("donors", data); toast("Donor profile saved"); location.hash = "dashboard"; });
onSubmit("#requestForm", async (data, f) => {
  const r = await api("requests", data); f.reset(); fillAreas(f);
  toast(`Request saved. ${r.notified} matching donor(s) notified.`); location.hash = "dashboard";
});
for (const [id, path] of [["#loginForm", "auth/login"], ["#signupForm", "auth/signup"]])
  onSubmit(id, async (data, f) => { await api(path, data); f.reset(); await loadUser(); toast("Welcome, " + user.name); location.hash = "dashboard"; });

$("#authlink").onclick = async e => {
  if (!user) return;
  e.preventDefault();
  try { await api("auth/logout", {}); await loadUser(); $$("form").forEach(f => { f.reset(); fillAreas(f); }); $("#dash").replaceChildren(); location.hash = "home"; toast("Logged out"); }
  catch (err) { toast(err.message, true); }
};
$("#menu").onclick = () => $("nav").classList.toggle("open");

function fillAreas(form) {
  const c = form.querySelector(".city"); if (c) fill(form.querySelector(".area"), areas[c.value]);
}
async function route() {
  let id = location.hash.slice(1) || "home";
  const anchor = id === "how" ? "how-block" : null;
  if (anchor || !$$(".page").some(p => p.id === id)) id = "home";
  $$(".page").forEach(p => p.classList.toggle("show", p.id === id));
  $("nav").classList.remove("open");
  anchor ? $("#" + anchor).scrollIntoView() : scrollTo({top: 0, behavior: "instant"});
  try {
    if (id === "home") await loadStats();
    if (id === "dashboard") await loadDashboard();
    if (id === "donate" && user) {
      const p = (await api("dashboard")).donor, f = $("#donorForm");
      if (p) { f.city.value = p.city; fillAreas(f);
        for (const k of ["blood_group", "area", "phone", "last_donation"]) f.elements[k].value = p[k] || "";
        f.available.checked = !!p.available; }
    }
  } catch (e) { toast(e.message, true); }
}

(async () => {
  try {
    const o = await api("options"); areas = o.areas;
    $$(".groups").forEach(s => fill(s, o.groups));
    $$(".city").forEach(s => { fill(s, Object.keys(areas)); s.onchange = () => fillAreas(s.form); fillAreas(s.form); });
    await loadUser();
  } catch (e) { toast(e.message, true); }
  addEventListener("hashchange", route); route();
})();
