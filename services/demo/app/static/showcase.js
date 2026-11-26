// Showcase page: polls /api/showcase and draws map, regions, history. Decision 016.
"use strict";

const REFRESH_MS = 3000;
const COLORS = { best: "#2ea043", mid: "#d29922", worst: "#da3633", none: "#8b98a5" };

const map = L.map("map", { zoomControl: false }).setView([45.5, 6.5], 5);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 8,
  attribution: "© OpenStreetMap contributors",
}).addTo(map);

const circles = {}; // region -> L.circleMarker
const markers = {}; // service name -> L.marker
let hubMarker = null;
let linkLayer = L.layerGroup().addTo(map);
let fitted = false;

// Simple white icons (24x24 viewBox) drawn on a coloured badge, one per kind of service.
const ICONS = {
  web: {
    color: "#58a6ff",
    svg: '<rect x="3" y="4" width="18" height="14" rx="2"/><path d="M3 8h18M7 21h10M12 18v3"/>',
  },
  database: {
    color: "#a371f7",
    svg: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  },
  scheduler: {
    color: "#d29922",
    svg: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1"/>',
  },
  data: { color: "#2ea043", svg: '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>' },
  monitoring: { color: "#f778ba", svg: '<path d="M3 3v18h18"/><path d="m7 15 4-4 3 3 5-6"/>' },
  external: {
    color: "#8b98a5",
    svg: '<path d="M7 18a5 5 0 1 1 1-9.9A6 6 0 0 1 19.5 10 4 4 0 0 1 18 18z"/>',
  },
};

function serviceIcon(service, isHere) {
  const icon = ICONS[service.kind] || ICONS.web;
  const svg = `<svg viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${icon.svg}</svg>`;
  return L.divIcon({
    className: "",
    iconSize: [40, 54],
    iconAnchor: [20, 20],
    html: `<div class="service ${service.moves ? "moves" : ""}">
             <div class="badge-icon" style="background:${icon.color}">${svg}</div>
             <div class="service-name">${service.name}</div>
           </div>`,
  });
}

function scoreColor(score) {
  if (score === null || score === undefined) return COLORS.none;
  if (score < 0.2) return COLORS.best;
  if (score < 0.6) return COLORS.mid;
  return COLORS.worst;
}

function fmt(value, digits = 0) {
  return value === null || value === undefined ? "–" : Number(value).toFixed(digits);
}

function regionLabel(r) {
  return `<b>${r.name}</b> (${r.region})<br>${fmt(r.carbon_gco2_kwh)} g · ${fmt(
    r.price_eur_mwh,
  )} € · score ${fmt(r.score, 2)}`;
}

function drawMap(data) {
  for (const r of data.regions) {
    const style = {
      radius: 34,
      color: scoreColor(r.score),
      fillColor: scoreColor(r.score),
      fillOpacity: 0.35,
      weight: r.region === data.best_region ? 4 : 2,
    };
    if (!circles[r.region]) {
      circles[r.region] = L.circleMarker([r.lat, r.lon], style)
        .bindTooltip("", {
          permanent: true,
          direction: "top",
          offset: [0, -30],
          className: "region-label",
        })
        .addTo(map);
    }
    circles[r.region].setStyle(style).setTooltipContent(regionLabel(r));
  }

  drawHub(data.platform_hub);
  drawServices(data.services);
  drawLinks(data.services, data.links);
}

function drawHub(hub) {
  if (!hub || hubMarker) return;
  hubMarker = L.circleMarker([hub.lat, hub.lon], {
    radius: 46,
    color: "#58a6ff",
    weight: 1,
    dashArray: "4 6",
    fillOpacity: 0.06,
  })
    .bindTooltip("<b>Platform node</b><br>never moves", {
      permanent: true,
      direction: "top",
      offset: [0, -42],
      className: "region-label",
    })
    .addTo(map);
}

function drawServices(services) {
  const seen = new Set();
  for (const s of services) {
    seen.add(s.name);
    if (!markers[s.name]) {
      markers[s.name] = L.marker([s.lat, s.lon], { icon: serviceIcon(s), zIndexOffset: 1000 })
        .bindTooltip(`${s.name} · ${s.kind} · ${s.moves ? "moves with its region" : s.where}`, {
          direction: "right",
          offset: [18, 0],
        })
        .addTo(map);
    }
    markers[s.name].setLatLng([s.lat, s.lon]);
  }
  for (const name of Object.keys(markers)) {
    if (!seen.has(name)) {
      markers[name].remove();
      delete markers[name];
    }
  }
  if (!fitted && services.length) {
    map.fitBounds(L.latLngBounds(services.map((s) => [s.lat, s.lon])).pad(0.25));
    fitted = true;
  }
}

function drawLinks(services, links) {
  const at = Object.fromEntries(services.map((s) => [s.name, [s.lat, s.lon]]));
  linkLayer.clearLayers();
  for (const link of links) {
    if (!at[link.from] || !at[link.to]) continue;
    L.polyline([at[link.from], at[link.to]], {
      className: link.faint ? "flow faint" : "flow",
      weight: link.faint ? 1 : 2.5,
      interactive: true,
    })
      .bindTooltip(`${link.from} → ${link.to}: ${link.label}`, { sticky: true })
      .addTo(linkLayer);
  }
}

function drawRegions(data) {
  const box = document.getElementById("regions");
  box.replaceChildren(
    ...data.regions.map((r) => {
      const el = document.createElement("div");
      el.className = "region" + (r.region === data.current_region ? " here" : "");
      el.style.borderLeftColor = scoreColor(r.score);
      const tags = [];
      if (r.region === data.best_region) tags.push("best");
      if (r.region === data.current_region) tags.push("demo here");
      el.innerHTML = `
        <span class="name">${r.name} · ${r.region}</span>
        <span class="badge ${r.source || ""}">${r.source || "no data"}</span>
        <span class="values">${fmt(r.carbon_gco2_kwh)} gCO₂/kWh · ${fmt(r.price_eur_mwh)} €/MWh ·
          score ${fmt(r.score, 2)}${tags.length ? " · " + tags.join(", ") : ""}</span>`;
      return el;
    }),
  );
}

function drawHistory(data) {
  const list = document.getElementById("history");
  if (data.history === null) {
    list.innerHTML = "<li>History not available (monitoring stack not running).</li>";
    return;
  }
  if (data.history.length === 0) {
    list.innerHTML = "<li>No moves in the last 6 hours.</li>";
    return;
  }
  list.replaceChildren(
    ...data.history.map((m) => {
      const li = document.createElement("li");
      const time = new Date(m.time * 1000).toLocaleTimeString();
      li.innerHTML = `<time>${time}</time>${m.from} → <b>${m.to}</b>`;
      return li;
    }),
  );
}

function drawStatus(data) {
  const reason = document.getElementById("reason");
  if (!data.available.scheduler) {
    reason.textContent = "Scheduler not available — no decisions right now.";
  } else {
    reason.innerHTML = `demo is in <strong>${data.current_region}</strong> · last decision: <strong>${
      data.last_reason || "–"
    }</strong>`;
  }
  document.getElementById("served-by").textContent =
    `This page was served by pod ${data.served_by.pod} on node ${data.served_by.node}`;
  document.getElementById("attribution").textContent = data.attribution || "";
}

async function refresh() {
  try {
    const response = await fetch("/api/showcase", { cache: "no-store" });
    const data = await response.json();
    drawMap(data);
    drawRegions(data);
    drawHistory(data);
    drawStatus(data);
  } catch (err) {
    document.getElementById("reason").textContent = "Cannot reach the demo service: " + err;
  }
}

async function postScenario(name) {
  const response = await fetch(`/api/scenario/${name}`, { method: "POST" });
  if (!response.ok) throw new Error((await response.json()).detail || response.status);
}

async function applyScenario(button) {
  const toast = document.getElementById("toast");
  const buttons = document.querySelectorAll("button[data-scenario]");
  buttons.forEach((b) => (b.disabled = true));
  try {
    await postScenario(button.dataset.scenario);
    toast.textContent = `"${button.textContent}" applied — the scheduler decides within a minute.`;
    refresh();
  } catch (err) {
    toast.textContent = "Could not apply scenario: " + err.message;
  } finally {
    buttons.forEach((b) => (b.disabled = demo.active));
  }
}

// Demo mode (README -> Demo mode): Enter demo, then each Next applies one scenario and
// highlights one part of the page with a small box. Exit demo or Esc goes back to live data.
const demo = { active: false, steps: [], index: -1 };
const demoBox = document.getElementById("demo-box");

function placeDemoBox() {
  const target = document.querySelector(".demo-focus");
  if (!target) return;
  const rect = target.getBoundingClientRect();
  const box = demoBox.getBoundingClientRect();
  const gap = 12;
  let top = rect.bottom + gap; // under the part, or above it when there is no room
  if (top + box.height > window.innerHeight) top = Math.max(gap, rect.top - box.height - gap);
  if (top + box.height > window.innerHeight) top = window.innerHeight - box.height - gap; // tall part
  const left = Math.min(Math.max(gap, rect.left), window.innerWidth - box.width - gap);
  demoBox.style.top = `${top}px`;
  demoBox.style.left = `${left}px`;
}

function showStep(step) {
  document.querySelectorAll(".demo-focus").forEach((e) => e.classList.remove("demo-focus"));
  const target = document.getElementById(step.highlight);
  target.classList.add("demo-focus");
  target.scrollIntoView({ block: "nearest" });
  document.getElementById("demo-count").textContent = `${step.number} of ${demo.steps.length}`;
  document.getElementById("demo-title").textContent = step.title;
  document.getElementById("demo-text").textContent = step.text;
  const last = demo.index === demo.steps.length - 1;
  document.getElementById("demo-next").textContent = last ? "Finish" : "Next";
  demoBox.hidden = false;
  placeDemoBox();
}

async function nextStep() {
  if (demo.index === demo.steps.length - 1) return exitDemo(false); // the last step is live data
  demo.index += 1;
  const step = demo.steps[demo.index];
  try {
    await postScenario(step.scenario);
  } catch (err) {
    document.getElementById("toast").textContent = "Could not apply scenario: " + err.message;
  }
  showStep(step);
  refresh();
}

async function enterDemo() {
  try {
    const response = await fetch("/api/tour", { cache: "no-store" });
    demo.steps = (await response.json()).steps;
  } catch (err) {
    document.getElementById("toast").textContent = "Demo not available: " + err;
    return;
  }
  demo.active = true;
  demo.index = -1;
  document.querySelectorAll("button[data-scenario]").forEach((b) => (b.disabled = true));
  document.getElementById("demo-enter").hidden = true;
  nextStep();
}

async function exitDemo(backToLive = true) {
  if (!demo.active) return;
  demo.active = false;
  demoBox.hidden = true;
  document.querySelectorAll(".demo-focus").forEach((e) => e.classList.remove("demo-focus"));
  document.querySelectorAll("button[data-scenario]").forEach((b) => (b.disabled = false));
  document.getElementById("demo-enter").hidden = false;
  if (backToLive) await postScenario("live").catch(() => {});
  refresh();
}

document.getElementById("demo-enter").addEventListener("click", enterDemo);
document.getElementById("demo-next").addEventListener("click", nextStep);
document.getElementById("demo-exit").addEventListener("click", () => exitDemo());
window.addEventListener("resize", placeDemoBox);
// Esc exits; a presentation clicker sends PageDown or the right arrow for Next.
document.addEventListener("keydown", (event) => {
  if (!demo.active) return;
  if (event.key === "Escape") exitDemo();
  if (["PageDown", "ArrowRight"].includes(event.key)) nextStep();
});

document.querySelectorAll("button[data-scenario]").forEach((b) => {
  b.addEventListener("click", () => applyScenario(b));
});

refresh();
setInterval(refresh, REFRESH_MS);
