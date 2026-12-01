// Services on the map: one icon each, a fixed place around their region, and the flight to another
// region when the scheduler moves them. Used by showcase.js.
"use strict";

// 24x24 line icons, one per service. Moving services also have a colour of their own.
const SERVICE_ICONS = {
  "admin-ui": ["#e5534b", '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/>'],
  "anomaly-service": ["#e0823d", '<path d="M12 4 2.5 20h19z"/><path d="M12 10v5M12 17.5v.5"/>'],
  "attendance-service": [
    "#b8860b",
    '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 3h6v3H9zM8.5 13.5l2.5 2.5 4.5-5"/>',
  ],
  "auth-service": [
    "#6f9a37",
    '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3M12 15v2"/>',
  ],
  "curriculum-service": [
    "#1f9e8a",
    '<path d="M12 6C9.5 4.3 6 4 3 4.5v14c3-.5 6.5 0 9 1.5 2.5-1.5 6-2 9-1.5v-14C18 4 14.5 4.3 12 6zM12 6v14"/>',
  ],
  demo: [
    "#2f81f7",
    '<path d="m12 3 2.7 5.7 6.3.8-4.6 4.3 1.2 6.2-5.6-3.1L6.4 20l1.2-6.2L3 9.5l6.3-.8z"/>',
  ],
  "people-service": [
    "#8957e5",
    '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.8a3.5 3.5 0 0 1 0 6.4M18 14.5a6.5 6.5 0 0 1 3.5 5.5"/>',
  ],
  "schedule-service": [
    "#bf4b8a",
    '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4M8 14h2M14 14h2M8 17.5h2"/>',
  ],
  "student-ui": [
    "#0e8fb3",
    '<path d="m2 9 10-5 10 5-10 5zM6 11.5V17c3.5 2.7 8.5 2.7 12 0v-5.5M22 9v6"/>',
  ],
  "teacher-ui": [
    "#a0703c",
    '<rect x="3" y="4" width="18" height="12" rx="1"/><path d="M12 16v2M8 21l4-3 4 3M7 8h7M7 12h4"/>',
  ],
  "carbon-service": [
    "#2ea043",
    '<path d="M5 20c0-10 5-15 15-16 0 10-4 15-11 14M5 20c2-5 5-8 9-10"/>',
  ],
  "region-scheduler": [
    "#9a7b1f",
    '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>',
  ],
  prometheus: [
    "#c4532d",
    '<path d="M12 3c1 4 5 5.5 5 10a5 5 0 0 1-10 0c0-2 1-3 2-4 .5 1.5 1 2 2 2.5C12 9 11 6 12 3z"/>',
  ],
  grafana: ["#d0559b", '<path d="M3 3v18h18"/><path d="m7 15 4-4 3 3 5-6"/>'],
  postgres: [
    "#336791",
    '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  ],
  tempo: ["#7a5195", '<path d="M3 5h10M7 10h10M11 15h10M7 20h6"/>'],
  traefik: ["#18808f", '<path d="M13 3h7v18h-7M3 12h12M11 8l4 4-4 4"/>'],
  "energy-charts": ["#667582", '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>'],
};

// A service without an icon above still looks different: its first two letters.
function serviceBadge(name) {
  const [color, svg] = SERVICE_ICONS[name] || ["#57606a", null];
  const badge = document.createElement("div");
  badge.className = "badge-icon";
  badge.style.background = color;
  if (svg) {
    badge.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${svg}</svg>`;
  } else {
    badge.textContent = name.slice(0, 2).toUpperCase();
  }
  return badge;
}

const FLIGHT_MS = 2400;
const STAGGER_MS = 180; // services moved together take off one after the other
const REGION_RING = 64; // pixels, so the icons never overlap whatever the zoom
const HUB_RING = 40;
// Always drawn. Every other line only when its service is pointed at, or is being moved.
const MAIN_LINKS = new Set(["carbon-service energy-charts", "region-scheduler carbon-service"]);
const REDUCED_MOTION = window.matchMedia("(prefers-reduced-motion: reduce)");

class ServiceLayer {
  constructor(map, legend) {
    this.map = map;
    this.legend = legend;
    this.items = new Map(); // name -> {service, marker, flight}
    this.links = new Map(); // "from to" -> {link, line}
    this.centers = {}; // where -> [lat, lon]
    this.slots = {}; // "moving" / "platform" -> names in ring order
    this.bundles = new Map(); // region -> one line from the scheduler for all its services
    this.active = null; // the service pointed at, on the map or in the legend
    this.legendKey = "";
    legend.addEventListener("mouseover", (event) => {
      this.point(event.target.closest("li")?.dataset.name ?? null);
    });
    legend.addEventListener("mouseleave", () => this.point(null));
    map.on("zoomend", () => this.placeAll());
  }

  update(data) {
    for (const r of data.regions) this.centers[r.region] = [r.lat, r.lon];
    if (data.platform_hub) this.centers.platform = [data.platform_hub.lat, data.platform_hub.lon];
    const names = (test) =>
      data.services
        .filter(test)
        .map((s) => s.name)
        .sort();
    this.slots = {
      moving: names((s) => s.moves),
      platform: names((s) => s.where === "platform"),
    };

    const seen = new Set(data.services.map((s) => s.name));
    for (const [name, item] of this.items) {
      if (seen.has(name)) continue;
      this.land(item);
      item.marker.remove();
      this.items.delete(name);
    }

    let takeOffs = 0;
    for (const service of data.services) {
      const item = this.items.get(service.name);
      if (!item) {
        this.add(service);
      } else if (item.service.where !== service.where) {
        const from = item.marker.getLatLng();
        item.service = service;
        this.fly(item, from, takeOffs++ * STAGGER_MS);
      } else {
        item.service = service;
      }
    }
    this.updateLinks(data.links);
    this.placeAll();
    this.drawLegend();
  }

  add(service) {
    const icon = L.divIcon({ className: "", iconSize: [34, 34], html: serviceBadge(service.name) });
    const marker = L.marker([service.lat, service.lon], { icon, zIndexOffset: 1000 })
      .bindTooltip(service.name, { direction: "top", offset: [0, -16] })
      .addTo(this.map);
    this.items.set(service.name, { service, marker, flight: null });
    const element = marker.getElement();
    for (const on of ["mouseenter", "focus"]) {
      element.addEventListener(on, () => this.point(service.name));
    }
    for (const off of ["mouseleave", "blur"]) element.addEventListener(off, () => this.point(null));
  }

  point(name) {
    if (name === this.active) return;
    this.active = name;
    this.placeLinks();
  }

  // The same slot in every region, so the group keeps its shape when only some have moved.
  position(service) {
    const center = this.centers[service.where];
    const slots = this.slots[service.moves ? "moving" : service.where];
    if (!center || !slots) return this.outsideRings(service);
    const angle = (2 * Math.PI * slots.indexOf(service.name)) / slots.length - Math.PI / 2;
    const radius = service.moves ? REGION_RING : HUB_RING;
    const offset = L.point(Math.cos(angle), Math.sin(angle)).multiplyBy(radius);
    return this.map.unproject(this.map.project(center).add(offset));
  }

  // A fixed point (energy-charts) close to a region moves out of the ring of services around it.
  outsideRings(service) {
    let point = this.map.project([service.lat, service.lon]);
    for (const [where, latlng] of Object.entries(this.centers)) {
      if (where === "platform") continue;
      const center = this.map.project(latlng);
      const distance = center.distanceTo(point);
      const free = REGION_RING + 38;
      if (distance > 0 && distance < free) {
        point = center.add(point.subtract(center).multiplyBy(free / distance));
      }
    }
    return this.map.unproject(point);
  }

  placeAll() {
    for (const item of this.items.values()) {
      if (!item.flight) item.marker.setLatLng(this.position(item.service));
    }
    this.placeLinks();
  }

  fly(item, from, delay) {
    this.land(item);
    if (REDUCED_MOTION.matches) return;
    const badge = item.marker.getElement().firstElementChild;
    const color = badge.style.background;
    const trail = L.polyline([from], { color, weight: 4, opacity: 0.8, interactive: false });
    const start = performance.now() + delay;
    const points = [];
    item.flight = { trail, frame: 0 };
    badge.classList.add("flying");
    trail.addTo(this.map);
    item.marker.setZIndexOffset(2000);

    const step = (now) => {
      const t = Math.min(1, Math.max(0, (now - start) / FLIGHT_MS));
      const eased = t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2;
      // A curve in map pixels; the target is read every frame, so zooming does not break it.
      const a = this.map.project(from);
      const b = this.map.project(this.position(item.service));
      const lift = L.point(0, -0.3 * a.distanceTo(b));
      const mid = a.add(b).divideBy(2).add(lift);
      const ab = a.add(mid.subtract(a).multiplyBy(eased));
      const bc = mid.add(b.subtract(mid).multiplyBy(eased));
      const here = this.map.unproject(ab.add(bc.subtract(ab).multiplyBy(eased)));
      points.push(here);
      if (points.length > 30) points.shift();
      item.marker.setLatLng(here);
      trail.setLatLngs(points);
      this.placeLinks(item.service.name);
      if (t < 1) {
        item.flight.frame = requestAnimationFrame(step);
      } else {
        this.land(item);
        badge.classList.add("landed");
        setTimeout(() => badge.classList.remove("landed"), 1200);
        this.placeAll();
        this.drawLegend();
      }
    };
    item.flight.frame = requestAnimationFrame(step);
  }

  land(item) {
    if (!item.flight) return;
    cancelAnimationFrame(item.flight.frame);
    item.flight.trail.remove();
    item.flight = null;
    item.marker.getElement().firstElementChild.classList.remove("flying");
    item.marker.setZIndexOffset(1000);
  }

  // Lines are kept between refreshes, so their dashes run smoothly and they follow a flying icon.
  updateLinks(links) {
    const seen = new Set();
    for (const link of links) {
      if (!this.items.has(link.from) || !this.items.has(link.to)) continue;
      const key = `${link.from} ${link.to}`;
      seen.add(key);
      if (this.links.has(key)) continue;
      const line = L.polyline([], {
        className: link.faint ? "flow faint" : "flow",
        weight: link.faint ? 1 : 2,
      }).bindTooltip(`${link.from} → ${link.to}: ${link.label}`, { sticky: true });
      this.links.set(key, { link, line });
    }
    for (const [key, { line }] of this.links) {
      if (seen.has(key)) continue;
      line.remove();
      this.links.delete(key);
    }
  }

  visible(key, link) {
    if (MAIN_LINKS.has(key) || link.from === this.active || link.to === this.active) return true;
    return link.from === "region-scheduler" && Boolean(this.items.get(link.to)?.flight);
  }

  // From the scheduler to the edge of each region where services it moves are now.
  placeBundles() {
    const scheduler = this.items.get("region-scheduler")?.marker.getLatLng();
    const counts = {};
    for (const { service, flight } of this.items.values()) {
      if (service.moves && !flight) counts[service.where] = (counts[service.where] || 0) + 1;
    }
    for (const [region, line] of this.bundles) {
      if (scheduler && counts[region]) continue;
      line.remove();
      this.bundles.delete(region);
    }
    if (!scheduler) return;
    for (const [region, count] of Object.entries(counts)) {
      const center = this.map.project(this.centers[region]);
      const start = this.map.project(scheduler);
      const part = Math.min(1, (REGION_RING + 20) / center.distanceTo(start));
      const edge = center.add(start.subtract(center).multiplyBy(part));
      if (!this.bundles.has(region)) {
        const line = L.polyline([], { className: "flow", weight: 3 });
        this.bundles.set(region, line.bindTooltip("", { sticky: true }).addTo(this.map));
      }
      const line = this.bundles.get(region);
      line.setLatLngs([scheduler, this.map.unproject(edge)]);
      line.setTooltipContent(`region-scheduler moves ${count} service(s) in ${region}`);
    }
  }

  placeLinks(only) {
    if (!only) this.placeBundles();
    for (const [key, { link, line }] of this.links) {
      if (only && link.from !== only && link.to !== only) continue;
      const ends = [link.from, link.to].map((name) => this.items.get(name)?.marker.getLatLng());
      if (!ends.every(Boolean)) continue;
      line.setLatLngs(ends);
      if (this.visible(key, link)) line.addTo(this.map);
      else line.remove();
    }
  }

  placeText(service) {
    if (service.moves) return service.where;
    if (service.where === "entry") return "entry point";
    return "stays";
  }

  // Icon -> name under the map, with the region of each moving service.
  drawLegend() {
    const rows = [...this.items.values()].map(({ service, flight }) => ({
      name: service.name,
      place: this.placeText(service),
      flying: Boolean(flight),
    }));
    const key = JSON.stringify(rows);
    if (key === this.legendKey) return;
    this.legendKey = key;
    this.legend.replaceChildren(
      ...rows.map((row) => {
        const li = document.createElement("li");
        li.dataset.name = row.name;
        if (row.flying) li.className = "flying";
        const name = document.createElement("span");
        name.textContent = row.name;
        const place = document.createElement("small");
        place.textContent = row.flying ? `→ ${row.place}` : row.place;
        li.append(serviceBadge(row.name), name, place);
        return li;
      }),
    );
  }
}

// http://…/?preview=moves : plays the waves in the browser only, to look at the animation. The
// cluster is not touched and a banner says the moves are not real.
const PREVIEW = new URLSearchParams(location.search).get("preview") === "moves";
const previewStart = Date.now();

function previewMoves(data) {
  if (!PREVIEW) return data;
  const regions = data.regions.map((r) => r.region);
  const moving = data.services.filter((s) => s.moves);
  const groups = 3;
  const tick = Math.floor((Date.now() - previewStart) / 4000);
  moving.forEach((s, i) => {
    const group = Math.floor((i * groups) / moving.length);
    const hops = Math.floor((tick + groups - 1 - group) / groups);
    s.where = regions[(Math.max(0, regions.indexOf(s.where)) + hops) % regions.length];
  });
  return data;
}

if (PREVIEW) {
  const banner = document.createElement("p");
  banner.className = "preview-banner";
  banner.textContent = "Preview of the animation: these moves are not real.";
  document.querySelector("header").append(banner);
}
