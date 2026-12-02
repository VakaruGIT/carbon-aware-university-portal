// Showcase page: polls /api/showcase and draws map, regions, history. Decision 016.
"use strict";

const REFRESH_MS = 3000;
// Score 0 (best) to 1 (worst). Same colours as the key under the map.
const SCORE_COLORS = [
  { below: 0.25, color: "#2ea043" },
  { below: 0.5, color: "#e3c229" },
  { below: 0.75, color: "#ee7f2d" },
  { below: Infinity, color: "#da3633" },
];
const NO_SCORE_COLOR = "#8b98a5";

const map = L.map("map", { zoomControl: false, maxZoom: 8, zoomSnap: 0.25 }).setView(
  [45.5, 6.5],
  5,
);
map.attributionControl.addAttribution(
  '<a href="https://openfreemap.org">OpenFreeMap</a> ' +
    '<a href="https://www.openmaptiles.org/">© OpenMapTiles</a> ' +
    'Data from <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
);

// Background map: OpenFreeMap "dark" with only these layers (no roads, cities, labels), in the
// page's colours. No internet or no WebGL: countries and services still show on a plain panel.
const MAP_STYLE = "https://tiles.openfreemap.org/styles/dark";
const MAP_LAYERS = {
  background: { "background-color": "#24303b" },
  water: { "fill-color": "#111820" },
  "boundary_country_z0-4": { "line-color": "#52657a" },
  "boundary_country_z5-": { "line-color": "#52657a" },
};

async function drawBackground() {
  try {
    // checked first: the Leaflet plugin keeps throwing on every redraw without WebGL
    if (!document.createElement("canvas").getContext("webgl2")) throw new Error("no WebGL");
    const response = await fetch(MAP_STYLE);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const style = await response.json();
    style.layers = style.layers
      .filter((layer) => layer.id in MAP_LAYERS)
      .map((layer) => ({
        ...layer,
        paint: { ...layer.paint, ...MAP_LAYERS[layer.id] },
        // country borders on land only, not the ones in the sea
        ...(layer.id.startsWith("boundary_country") && {
          filter: ["all", ["==", ["get", "admin_level"], 2], ["!=", ["get", "maritime"], 1]],
        }),
      }));
    L.maplibreGL({ style, interactive: false, attributionControl: false }).addTo(map);
  } catch (err) {
    console.warn("Background map not available:", err);
  }
}
drawBackground();
// The panel grows and shrinks with the text under it; the background must follow.
new ResizeObserver(() => map.invalidateSize()).observe(document.getElementById("map"));

// Country shapes are inside the image, so they need no internet and no tiles. The pane puts them
// above the background and below the lines and icons.
map.createPane("countries").style.zIndex = 350;
// padding: also draw what is outside the panel, so no country is cut off when the map moves
const countryRenderer = L.svg({ pane: "countries", padding: 1 });
const shapes = {}; // "shape" of a map point -> GeoJSON feature

async function loadShapes() {
  try {
    const response = await fetch("/static/vendor/natural-earth/countries.json");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    for (const f of (await response.json()).features) shapes[f.properties.shape] = f;
  } catch (err) {
    console.warn("Country shapes not available, drawing circles:", err);
  }
}

const areas = {}; // region -> its country shape, or a circle when it has none
const labels = {}; // region -> name and score, above its ring of services
let hubMarker = null;
const serviceLayer = new ServiceLayer(map, document.getElementById("legend"));
let fitted = false;

function scoreColor(score) {
  if (score === null || score === undefined) return NO_SCORE_COLOR;
  return SCORE_COLORS.find((step) => score < step.below).color;
}

function fmt(value, digits = 0) {
  return value === null || value === undefined ? "–" : Number(value).toFixed(digits);
}

function regionLabel(r) {
  return `<b>${r.name}</b> (${r.region})<br>${fmt(r.carbon_gco2_kwh)} g · ${fmt(
    r.price_eur_mwh,
  )} € · score ${fmt(r.score, 2)}`;
}

function addRegion(r) {
  const options = {
    pane: "countries",
    renderer: countryRenderer,
    interactive: false,
    className: "region-area",
  };
  areas[r.region] = shapes[r.shape]
    ? L.geoJSON(shapes[r.shape], options)
    : L.circleMarker([r.lat, r.lon], { ...options, radius: 34 });
  areas[r.region].addTo(map);
  labels[r.region] = L.tooltip([r.lat, r.lon], {
    permanent: true,
    direction: "top",
    offset: [0, -82],
    className: "region-label",
  }).addTo(map);
}

function drawMap(data) {
  for (const r of data.regions) {
    if (!areas[r.region]) addRegion(r);
    areas[r.region].setStyle({
      color: scoreColor(r.score),
      fillColor: scoreColor(r.score),
      fillOpacity: 0.4,
      weight: r.region === data.best_region ? 4 : 1.5,
    });
    labels[r.region].setContent(regionLabel(r));
  }

  drawHub(data.platform_hub);
  serviceLayer.update(data); // first: its legend takes height from the map
  if (!fitted && data.services.length) {
    // every region, also one without services now: they may move there later
    const points = [...data.regions, ...data.services].map((p) => [p.lat, p.lon]);
    const bounds = L.latLngBounds(points);
    for (const area of Object.values(areas)) if (area.getBounds) bounds.extend(area.getBounds());
    map.invalidateSize({ animate: false });
    map.fitBounds(bounds, { padding: [30, 16], animate: false });
    fitted = true;
  }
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
      offset: [0, -58],
      className: "region-label",
    })
    .addTo(map);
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
    const data = previewMoves(await response.json());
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

// Fetch fresh data (decision 056): carbon-service starts a poll round now; the 3 s polling
// shows each region turn live. No cooldown: press again once a round has finished.
async function fetchFreshData() {
  const status = document.getElementById("fetch-status");
  try {
    const response = await fetch("/api/refresh", { method: "POST" });
    const body = await response.json();
    if (!response.ok) throw new Error(body.detail || response.status);
    status.textContent =
      body.refresh === "running"
        ? "Already fetching — regions turn live one by one, about 40 s apart."
        : "Fetching… regions turn live one by one, about 40 s apart.";
    refresh();
  } catch (err) {
    status.textContent = "Could not fetch fresh data: " + err.message;
  }
}

document.getElementById("fetch-data").addEventListener("click", fetchFreshData);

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

loadShapes().then(() => {
  refresh();
  setInterval(refresh, REFRESH_MS);
});
