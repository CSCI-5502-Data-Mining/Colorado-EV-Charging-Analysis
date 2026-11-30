/* Preliminary H3 Screening Rank: interactive county map + ranked table.
 * Data: site-selection/data/<county>_r9.json written by src/site_selection_study_areas.py.
 * Only the selected county's file is fetched (cached after first load).
 * Hexagon boundaries are rebuilt client-side from H3 IDs with h3-js.
 * Deep link: site-selection.html?county=denver&cell=<h3>&theme=km
 */
(function () {
  "use strict";
  const RES = 9;
  const DATA_URL = (slug) => `site-selection/data/${slug}_r${RES}.json`;
  const cache = {};
  const state = { slug: null, data: null, rows: [], byH3: new Map(), theme: "group", selected: null,
                  sortKey: "group", sortDir: 1, filter: "", page: 0, pageSize: 25 };
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (v, d = 3) => (v == null || Number.isNaN(v) ? "n/a" : Number(v).toFixed(d));
  const pct = (v) => (v == null ? "n/a" : `${(100 * v).toFixed(1)}%`);
  const money = (v) => (v == null ? "n/a" : `$${Math.round(v).toLocaleString()}`);
  const int = (v) => (v == null ? "n/a" : Math.round(v).toLocaleString());
  const distM = ([la1, lo1], [la2, lo2]) => {   // great-circle distance in metres between [lat, lng] points
    const k = Math.PI / 180, a = Math.sin(((la2 - la1) * k) / 2) ** 2 +
      Math.cos(la1 * k) * Math.cos(la2 * k) * Math.sin(((lo2 - lo1) * k) / 2) ** 2;
    return 2 * 6371008.8 * Math.asin(Math.sqrt(a));
  };
  const REASONS = { low_residential_catchment: "fewer than the minimum occupied units in the 800 m catchment",
                    mostly_water: "more than half of the hexagon is water",
                    mostly_outside_county: "less than half of the hexagon lies inside the county" };

  // ---- Colour themes ---------------------------------------------------------
  const RANK_COLORS = ["#7a0177", "#c51b8a", "#f768a1", "#fbb4b9", "#feebe2"];
  const binned = (bins, colors, labels) => ({ bins, colors, labels,
    color(v) { if (v == null) return null; for (let i = 0; i < bins.length; i++) if (v < bins[i]) return colors[i];
               return colors[colors.length - 1]; } });
  const SENS_COLORS = ["#ece2f0", "#a6bddb", "#1c9099", "#016c59"];
  const nSets = () => state.data.meta.weight_sets_tested;
  // Priority groups are equal-size bands (quintiles) of the within-county rank, computed in
  // src/site_selection_rank.py (priority_group) with the same classes as the county map figures.
  const groupShare = (g) => { const k = RANK_COLORS.length;
    return g === 1 ? `top ${100 / k}%` : g === k ? `bottom ${100 / k}%` : `${(g - 1) * 100 / k}–${g * 100 / k}%`; };
  const THEMES = {
    group: { title: "Screening priority group (quintiles of the within-county rank)", value: (r) => r.group,
             scale() { return { colors: RANK_COLORS, labels: RANK_COLORS.map((_, i) => `Group ${i + 1} · ${groupShare(i + 1)}`),
                                color: (v) => RANK_COLORS[Math.min(RANK_COLORS.length, Math.max(1, v)) - 1] }; } },
    t10: { title: "Weight sensitivity: tested weight sets keeping the hexagon in the county top 10%",
           note: "Sensitivity result, not a probability of correctness.", value: (r) => r.t10,
           scale() { const w = nSets();
             return binned([1, 5, w], SENS_COLORS, [`0 of ${w}`, `1–4 of ${w}`, `5–${w - 1} of ${w}`, `${w} of ${w} (every set)`]); } },
    km: { title: "Distance to nearest public station", value: (r) => r.km,
          scale: () => binned([0.5, 1, 2, 3, 5], ["#eff3ff", "#c6dbef", "#9ecae1", "#6baed6", "#3182bd", "#08519c"],
                              ["< 0.5 km", "0.5–1 km", "1–2 km", "2–3 km", "3–5 km", "> 5 km"]) },
    dcfc_km: { title: "Distance to nearest DC fast station", value: (r) => r.dcfc_km,
               scale: () => binned([1, 2, 3, 5, 8], ["#eff3ff", "#c6dbef", "#9ecae1", "#6baed6", "#3182bd", "#08519c"],
                                   ["< 1 km", "1–2 km", "2–3 km", "3–5 km", "5–8 km", "> 8 km"]) },
    units: { title: "2020 occupied units within 800 m (catchment, not in-cell households)", value: (r) => r.units,
             scale: () => binned([250, 500, 1000, 2000, 4000], ["#d9f0d3", "#a6dba0", "#5aae61", "#1b7837", "#00441b", "#002910"],
                                 ["100–250", "250–500", "500–1,000", "1,000–2,000", "2,000–4,000", "4,000+"]) },
    equity: { title: "Equity context score (within-county percentile of ZCTA-level ACS values)", value: (r) => r.equity,
              scale: () => binned([0.2, 0.4, 0.6, 0.8], ["#fef0d9", "#fdcc8a", "#fc8d59", "#e34a33", "#b30000"],
                                  ["0.0–0.2", "0.2–0.4", "0.4–0.6", "0.6–0.8", "0.8–1.0"]) },
    income: { title: "Median household income, assigned ZCTA (ACS 2020–2024)", value: (r) => r.income,
              scale: () => binned([60000, 80000, 100000, 125000], ["#b30000", "#e34a33", "#fc8d59", "#fdcc8a", "#fef0d9"],
                                  ["< $60k", "$60–80k", "$80–100k", "$100–125k", "≥ $125k"]) },
    renter: { title: "Renter share, assigned ZCTA (ACS 2020–2024)", value: (r) => r.renter,
              scale: () => binned([0.2, 0.35, 0.5, 0.65], ["#fef0d9", "#fdcc8a", "#fc8d59", "#e34a33", "#b30000"],
                                  ["< 20%", "20–35%", "35–50%", "50–65%", "≥ 65%"]) },
    burden: { title: "Renters paying ≥30% of income on rent, assigned ZCTA", value: (r) => r.burden,
              scale: () => binned([0.35, 0.45, 0.5, 0.55], ["#fef0d9", "#fdcc8a", "#fc8d59", "#e34a33", "#b30000"],
                                  ["< 35%", "35–45%", "45–50%", "50–55%", "≥ 55%"]) },
  };
  const NODATA = "#bdbdbd";

  // ---- Map --------------------------------------------------------------------
  const map = L.map("ss-map", { preferCanvas: true, zoomControl: true });
  // OpenStreetMap standard tiles (no API key; light use under the OSMF tile policy), faded so the
  // hexagon colours stay readable.
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19, opacity: 0.55,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' }).addTo(map);
  map.attributionControl.addAttribution("Boundaries &amp; blocks: U.S. Census TIGER/Line 2020, 2020 PL 94-171 · " +
    "ACS 2020–2024 · Stations: U.S. DOE AFDC 2026-10-15 · Hexagons: H3");
  map.setView([39.85, -105.1], 10);
  const renderer = L.canvas({ padding: 0.3 });
  const layers = { cells: L.featureGroup(), ineligible: L.featureGroup(), stations: L.featureGroup(),
                   boundary: L.featureGroup(), catchment: L.featureGroup() };
  Object.values(layers).forEach((g) => g.addTo(map));
  const cellLayer = new Map();
  let highlight = null;

  const legend = L.control({ position: "bottomright" });
  legend.onAdd = () => { const d = L.DomUtil.create("div", "ss-legend"); L.DomEvent.disableClickPropagation(d); return d; };
  legend.addTo(map);

  // Narrow screens stack the details panel under the map. This control (shown by CSS only at that width, and only
  // once something is selected) jumps to the panel; the panel has a matching "Back to map" button.
  const jump = L.control({ position: "topright" });
  jump.onAdd = () => {
    const b = L.DomUtil.create("button", "ss-jump");
    b.type = "button";
    b.textContent = "Details ↓";
    b.setAttribute("aria-label", "Jump to the details of the selected hexagon");
    L.DomEvent.disableClickPropagation(b);
    L.DomEvent.on(b, "click", () => goToPanel());
    return b;
  };
  jump.addTo(map);
  const markDetails = (on) => $("ss-map").classList.toggle("ss-has-details", on);
  // scroll-padding-top on <html> (CSS) keeps both targets below the sticky header.
  function goToPanel() { const p = $("ss-panel"); p.scrollIntoView({ behavior: "smooth", block: "start" }); p.focus({ preventScroll: true }); }
  function goToMap() { $("ss-map").scrollIntoView({ behavior: "smooth", block: "start" }); }
  const BACK_BTN = '<button type="button" class="ss-backmap" data-action="back-to-map">↑ Back to map</button>';

  // Station markers shrink at county-wide zoom so they do not bury the small hexagons (a res-9 hexagon is ~350 m
  // across) and grow back as the user zooms in. Sizing only; every station stays on the map and clickable.
  let stationMarkers = [];
  function stationStyle(z, dc, inside) {
    const k = z <= 9 ? 0 : z === 10 ? 1 : z === 11 ? 2 : z === 12 ? 3 : 4;   // 0 = smallest
    const radius = (dc ? [2.2, 2.8, 3.6, 4.6, 5.5] : [1.8, 2.3, 3, 3.6, 4])[k];
    return { radius, weight: (inside ? 1 : 1.6) * (k <= 1 ? 0.6 : k === 2 ? 0.8 : 1), color: inside ? "#222" : "#555",
             dashArray: inside || k <= 1 ? null : "2 2", fillOpacity: k <= 1 ? 0.85 : 0.95 };
  }
  function restyleStations() {
    const z = map.getZoom();
    stationMarkers.forEach(({ m, dc, inside }) => m.setStyle(stationStyle(z, dc, inside)));   // setStyle also applies radius
  }
  map.on("zoomend", restyleStations);

  function boundaryLatLng(h) { return h3.cellToBoundary(h); } // [[lat, lng], ...]

  function styleFor(r) {
    const t = THEMES[state.theme];
    const v = t.value(r);
    const c = v == null ? NODATA : t.scale().color(v);
    return { renderer, stroke: true, color: "#ffffff", weight: 0.4, fillColor: c || NODATA, fillOpacity: 0.78 };
  }

  function drawLegend() {
    const t = THEMES[state.theme];
    const s = t.scale();
    const el = document.querySelector(".ss-legend");
    let html = `<h4>${esc(t.title)}</h4>`;
    s.colors.forEach((c, i) => { html += `<div><i style="background:${c}"></i>${esc(s.labels[i])}</div>`; });
    if (t.note) html += `<p class="ss-legend-note">${esc(t.note)}</p>`;
    if (["income", "renter", "burden"].includes(state.theme)) html += `<div><i style="background:${NODATA}"></i>no data (ACS estimate missing)</div>`;
    html += `<div><i style="background:#d9d9d9;opacity:.8"></i>ineligible hexagon</div>`;
    html += `<div><i class="ss-dot" style="background:#d95f02"></i>station with DC fast</div>`;
    html += `<div><i class="ss-dot" style="background:#1b9e77"></i>Level 2 / other station</div>`;
    html += `<div><i class="ss-dot" style="background:#fff;border:2px dashed #555"></i>station outside county</div>`;
    el.innerHTML = html;
  }

  function restyle() {
    state.rows.forEach((r) => { const lyr = cellLayer.get(r.h3); if (lyr && lyr !== highlight) lyr.setStyle(styleFor(r)); });
    if (highlight) highlight.setStyle({ ...styleFor(state.byH3.get(state.selected)), color: "#000", weight: 3 });
    drawLegend();
  }

  // ---- Data loading -----------------------------------------------------------
  async function loadCounty(slug) {
    document.body.dataset.status = "loading";
    $("ss-county").disabled = true;
    try {
      if (!cache[slug]) {
        const resp = await fetch(DATA_URL(slug));
        if (!resp.ok) throw new Error(`HTTP ${resp.status} for ${DATA_URL(slug)}`);
        cache[slug] = await resp.json();
      }
      state.slug = slug;
      state.data = cache[slug];
      buildRows();
      drawCounty();
      renderSummary();
      renderSensitivity();
      state.page = 0;
      renderTable();
      document.body.dataset.status = "ready";
    } catch (err) {
      document.body.dataset.status = "error";
      $("ss-summary").innerHTML = `<div class="ss-stat ss-warn">Could not load county data: ${esc(err.message)}. ` +
        "If you opened the file directly, serve the site over HTTP (e.g. <code>python -m http.server</code>).</div>";
    } finally {
      $("ss-county").disabled = false;
    }
  }

  function buildRows() {
    const c = state.data.cells;
    const z = state.data.zctas;
    state.rows = c.h3.map((h, i) => {
      const zc = c.zcta[i];
      const zi = (zc && z[zc]) || {};
      return { h3: h, rank: c.rank[i], score: c.score[i], demand: c.demand[i], access: c.access[i], equity: c.equity[i],
               units: c.units[i], km: c.km[i], station: c.station[i], outside: c.outside[i], dcfc_km: c.dcfc_km[i],
               zcta: zc, tier: zi.tier == null ? null : zi.tier, m3rank: zi.m3_rank, income: zi.income, renter: zi.renter,
               burden: zi.burden, hh: zi.hh, muni: c.muni[i], eq_n: c.eq_n[i], rmin: c.rmin[i], rmax: c.rmax[i],
               group: c.group[i], t10: c.t10[i] };
    });
    state.byH3 = new Map(state.rows.map((r) => [r.h3, r]));
    // Ranked hexagons per assigned ZCTA: they all share that ZCTA's equity score.
    state.zctaCount = new Map();
    state.rows.forEach((r) => { if (r.zcta) state.zctaCount.set(r.zcta, (state.zctaCount.get(r.zcta) || 0) + 1); });
    // Centres of the county top 10% (base weights), for the catchment-overlap note.
    state.topCentres = state.rows.filter((r) => r.rank <= state.data.meta.top10pct_size)
      .map((r) => ({ h3: r.h3, ll: h3.cellToLatLng(r.h3) }));
    state.stationById = new Map(state.data.stations.id.map((id, i) => [id, i]));
  }

  function drawCounty() {
    Object.values(layers).forEach((g) => g.clearLayers());
    cellLayer.clear();
    highlight = null;
    state.selected = null;
    const d = state.data;
    const bnd = L.geoJSON(d.boundary, { style: { color: "#000", weight: 2, fill: false }, interactive: false });
    layers.boundary.addLayer(bnd);
    d.ineligible.forEach((grp) => grp.cells.forEach((h) => {
      const p = L.polygon(boundaryLatLng(h), { renderer, color: "#ffffff", weight: 0.2, fillColor: "#d9d9d9",
                                              fillOpacity: 0.55 });
      p.on("click", () => showIneligible(h, grp.reason));
      layers.ineligible.addLayer(p);
    }));
    state.rows.forEach((r) => {
      const p = L.polygon(boundaryLatLng(r.h3), styleFor(r));
      p.on("click", () => selectCell(r.h3, { zoom: false, fromMap: true }));
      cellLayer.set(r.h3, p);
      layers.cells.addLayer(p);
    });
    const s = d.stations;
    stationMarkers = [];
    // DC fast stations are added last so they draw on top of Level 2 markers where they coincide.
    const order = s.id.map((_, i) => i).sort((a, b) => ((s.dcfc[a] || 0) > 0) - ((s.dcfc[b] || 0) > 0) || a - b);
    order.forEach((i) => {
      const id = s.id[i];
      const dc = (s.dcfc[i] || 0) > 0;
      const m = L.circleMarker([s.lat[i], s.lon[i]], { renderer, ...stationStyle(map.getZoom(), dc, s.inside[i]),
        fillColor: dc ? "#d95f02" : "#1b9e77" });
      stationMarkers.push({ m, dc, inside: s.inside[i] });
      m.bindPopup(`<b>${esc(s.name[i]) || "Public station"}</b><br>AFDC ID ${esc(id)} · ${esc(s.type[i])}<br>` +
        `Level 2 ports ${s.l2[i] == null ? "n/a" : s.l2[i]} · DC fast ports ${s.dcfc[i] == null ? "n/a" : s.dcfc[i]}<br>` +
        `${esc(s.network[i])}<br>${s.inside[i] ? "Inside the county" : `Outside the county (${fmt(s.km_out[i], 2)} km from the boundary)`}`);
      layers.stations.addLayer(m);
    });
    applyToggles();
    map.fitBounds(bnd.getBounds(), { padding: [12, 12] });
    drawLegend();
    $("ss-table-title").textContent = `Ranked hexagons: ${d.meta.county} (${d.meta.n_ranked.toLocaleString()} eligible)`;
  }

  function applyToggles() {
    const on = (id, g) => { if ($(id).checked) { if (!map.hasLayer(g)) g.addTo(map); } else map.removeLayer(g); };
    on("ss-show-stations", layers.stations);
    on("ss-show-ineligible", layers.ineligible);
    on("ss-show-boundary", layers.boundary);
    on("ss-show-catchment", layers.catchment);
    if (map.hasLayer(layers.stations)) layers.stations.bringToFront();
  }

  // ---- Selection & panel -----------------------------------------------------------
  function selectCell(h, opts = {}) {
    const r = state.byH3.get(h);
    const lyr = cellLayer.get(h);
    if (!r || !lyr) return;
    if (highlight && state.selected) highlight.setStyle(styleFor(state.byH3.get(state.selected)));
    state.selected = h;
    highlight = lyr;
    lyr.setStyle({ ...styleFor(r), color: "#000", weight: 3 });
    lyr.bringToFront();
    layers.catchment.clearLayers();
    const [lat, lng] = h3.cellToLatLng(h);
    layers.catchment.addLayer(L.circle([lat, lng], { radius: state.data.meta.catchment_radius_m, color: "#1b7837",
      weight: 1.5, dashArray: "5 4", fill: false, interactive: false }));
    if (opts.zoom) map.fitBounds(lyr.getBounds(), { maxZoom: 15, padding: [80, 80] });
    if (opts.scroll) map.getContainer().scrollIntoView({ behavior: "smooth", block: "start" });
    renderPanel(r);
    if (opts.fromMap) gotoRowPage(h);
    else renderTable();
    const url = new URL(window.location.href);
    url.searchParams.set("county", state.slug);
    url.searchParams.set("cell", h);
    window.history.replaceState(null, "", url);
  }

  function renderPanel(r) {
    const m = state.data.meta;
    const w = m.weights;
    const si = state.stationById.get(r.station);
    const s = state.data.stations;
    const st = si == null ? null : { name: s.name[si], type: s.type[si], inside: s.inside[si] };
    const contrib = (k) => fmt(w[k] * r[k], 3);
    const eqNote = r.eq_n === 0 ? '<p class="ss-warn">No ACS equity indicator is available for this ZCTA (fewer than 100 ' +
      "households or a missing estimate), so the equity score is the neutral 0.5.</p>" : "";
    const band = m.priority_groups.find((g) => g.group === r.group) || {};
    const nSet = m.weight_sets_tested;
    const sensText = r.t10 === nSet ? `in the top 10% under all ${nSet} tested weight sets`
      : r.t10 === 0 ? `not in the top 10% under any of the ${nSet} tested weight sets`
      : `in the top 10% under ${r.t10} of the ${nSet} tested weight sets`;
    const ll = h3.cellToLatLng(r.h3);
    const reach = 2 * m.catchment_radius_m;   // two catchment circles overlap when centres are closer than this
    const overlapTop = state.topCentres.filter((c) => c.h3 !== r.h3 && distM(ll, c.ll) < reach).length;
    const zShare = r.zcta ? state.zctaCount.get(r.zcta) || 0 : 0;
    markDetails(true);
    $("ss-panel").innerHTML = `${BACK_BTN}
      <h2 class="ss-panel-title">Screening priority group <span class="ss-badge">${r.group} of ${RANK_COLORS.length}</span>
        <span class="ss-swatch" style="background:${RANK_COLORS[r.group - 1]}"></span></h2>
      <p class="ss-muted">${esc(m.county)} · H3 res ${m.h3_resolution} · <code>${esc(r.h3)}</code><br>
      Group ${r.group} covers ranks ${int(band.rank_min)}–${int(band.rank_max)} of ${m.n_ranked.toLocaleString()} ranked
      hexagons (${r.group === 1 || r.group === RANK_COLORS.length ? "the " : ""}${groupShare(r.group)}${r.group === 1 ||
      r.group === RANK_COLORS.length ? "" : " band"}). A within-county screening group, not a confirmed or buildable site.</p>
      <p class="ss-exact">Exact Preliminary H3 Screening Rank: <b>${r.rank.toLocaleString()}</b> of ${m.n_ranked.toLocaleString()}</p>
      <table>
        <tr><th>Component</th><th>Score</th><th>Weight</th><th>Contribution</th></tr>
        <tr><td>Residential demand proxy</td><td>${fmt(r.demand)}</td><td>${w.demand}</td><td>${contrib("demand")}</td></tr>
        <tr><td>Charging-access gap</td><td>${fmt(r.access)}</td><td>${w.access}</td><td>${contrib("access")}</td></tr>
        <tr><td>Equity context (ZCTA-level)</td><td>${fmt(r.equity)}</td><td>${w.equity}</td><td>${contrib("equity")}</td></tr>
        <tr><th>Final score</th><th>${fmt(r.score, 4)}</th><th>1.00</th><th></th></tr>
      </table>
      <p class="ss-muted">Scores are within-county percentiles over eligible hexagons (0 to 1). Weights are proposed,
      not validated.</p>
      <h3>Weight sensitivity</h3>
      <p class="ss-sensline"><span class="ss-sensbadge" style="background:${THEMES.t10.scale().color(r.t10)}"></span>
      <b>${r.t10} of ${nSet}</b>: ${sensText} (the 40/35/25 base and ${nSet - 1} alternatives). The county top 10% is
      ranks 1–${m.top10pct_size.toLocaleString()}. Exact rank across these weight sets: ${r.rmin.toLocaleString()}–${r.rmax.toLocaleString()}.</p>
      <p class="ss-note"><b>This is a sensitivity result, not a probability of correctness.</b> It counts how many fixed,
      hand-picked weight sets keep this hexagon in the top 10%. It does not measure how likely the hexagon is to be a good
      or correct location, and the ${nSet} sets are not a random sample of plausible weights.</p>
      <h3>Reading the equity and demand components</h3>
      <ul>
        <li><b>Equity is ZCTA-level, not hexagon-level.</b> It comes from ACS 2020–2024 estimates for the assigned ZCTA
          (${esc(r.zcta || "none")}) and is not measured separately for each hexagon. ${zShare > 1 ? `All ${zShare.toLocaleString()} ranked
          hexagons assigned to ZCTA ${esc(r.zcta)} share the same equity score.` : ""} ACS estimates carry margins of error.</li>
        <li><b>Catchments overlap.</b> Neighbouring hexagons' ${m.catchment_radius_m}-m residential catchments overlap and count
          many of the same housing units. This hexagon's catchment overlaps those of <b>${overlapTop.toLocaleString()}</b> other
          top-10% hexagons (centres within ${(reach / 1000).toFixed(1)} km). Several top-ranked hexagons next to each other may
          represent the same geographic opportunity, not separate ones.</li>
      </ul>
      <h3>Indicators</h3>
      <ul>
        <li><b>${int(r.units)}</b> occupied housing units (2020) in blocks within ${m.catchment_radius_m} m: a catchment
          measure, not households inside this hexagon.</li>
        <li>Nearest public station: <b>${fmt(r.km, 2)} km</b>${st ? ` (${esc(st.name)}, AFDC ${esc(r.station)}, ${esc(st.type)}, ` +
          `${st.inside ? "inside" : "outside"} the county)` : ""}. Nearest DC fast: ${fmt(r.dcfc_km, 2)} km. Straight line.</li>
        <li>Assigned ZCTA (centre): <b>${esc(r.zcta || "none")}</b>; frozen Milestone 3 tier
          ${r.tier == null ? "not ranked" : r.tier}${r.m3rank == null ? "" : ` (rank ${r.m3rank} of 418)`}, shown as context only and not used in this score.</li>
        <li>ZCTA ${esc(r.zcta || "")} ACS 2020–2024 values (the whole ZCTA, not this hexagon): median income ${money(r.income)},
          renter share ${pct(r.renter)}, renter cost burden ${pct(r.burden)}, households ${int(r.hh)}.</li>
        <li>Municipality at centre (DOLA, context): ${esc(r.muni)}.</li>
      </ul>${eqNote}
      <h3>Source vintages</h3>
      <ul>${Object.entries(m.vintages).map(([k, v]) => `<li>${esc(k)}: ${esc(v)}</li>`).join("")}</ul>
      <h3>Limitations</h3>
      <ul>${m.limitations.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>`;
  }

  function showIneligible(h, reason) {
    const m = state.data.meta;
    layers.catchment.clearLayers();
    markDetails(true);
    $("ss-panel").innerHTML = `${BACK_BTN}<h2 class="ss-panel-title">Not ranked</h2>
      <p><code>${esc(h)}</code> (H3 res ${h3.getResolution(h)}${h3.getResolution(h) < m.h3_resolution ? ", merged block of res-9 cells" : ""})</p>
      <p>Excluded from the ${esc(m.county)} ranking: ${esc(REASONS[reason] || reason)}
      (rules: at least ${Math.round(100 * m.min_share_in_county)}% of the hexagon inside the county, water share at most
      ${Math.round(100 * m.max_water_share)}%, at least ${m.min_catchment_units} occupied units within ${m.catchment_radius_m} m).
      Ineligible hexagons are not in the rank denominator, so remote or unpopulated areas cannot rank highly just
      because they are far from chargers.</p>`;
  }

  // ---- Summary & sensitivity ------------------------------------------------------
  function renderSummary() {
    const m = state.data.meta;
    const ct = m.county_totals;
    const inel = Object.entries(m.ineligible_by_reason).map(([k, v]) => `${v.toLocaleString()} ${k.replace(/_/g, " ")}`).join(", ");
    const stat = (v, l) => `<div class="ss-stat"><b>${v}</b>${l}</div>`;
    $("ss-summary").innerHTML =
      stat(m.n_ranked.toLocaleString(), `eligible hexagons, shown in ${m.priority_groups.length} priority groups`) +
      stat(`${m.top10pct_stable_under_all_weights} of ${m.top10pct_size}`,
           `top-10% hexagons stay in the top 10% under all ${m.weight_sets_tested} weight sets (sensitivity, not probability)`) +
      stat(m.n_cells.toLocaleString(), `county hexagons (${esc(inel)} not ranked)`) +
      stat(`${m.stations.inside_county} + ${m.stations.station_layer_outside_county}`, "public stations inside + near the county (all used)") +
      stat(ct.occupied_units_in_county_2020.toLocaleString(), "occupied units in county, 2020 (each block once)") +
      stat(pct(ct.eligible_catchment_union.share_of_county_occupied_units), "of county units within an eligible hexagon's catchment") +
      stat(`${m.boundary.polygon_parts} part(s), ${m.boundary.interior_rings} hole(s)`, `${esc(m.boundary.name)} · TIGER/Line 2020`);
  }

  function renderSensitivity() {
    const m = state.data.meta;
    const rows = m.weight_sensitivity.map((s) => `<tr><td>${esc(s.scenario.replace(/_/g, " "))}</td><td>${s.w_demand}</td>` +
      `<td>${s.w_access}</td><td>${s.w_equity}</td><td>${s.spearman_vs_base}</td><td>${s.top25_overlap} / 25</td>` +
      `<td>${pct(s.top10pct_overlap_share)}</td><td>${s.median_abs_rank_change}</td></tr>`).join("");
    $("ss-sens").innerHTML = `<h2>Weight sensitivity: ${esc(m.county)}</h2>
      <p class="ss-muted">Base weights: demand ${m.weights.demand}, access gap ${m.weights.access}, equity ${m.weights.equity}
      (${esc(m.weights_status)}) The eligible set is fixed and only the weights change.</p>
      <p class="ss-muted">Per hexagon, the map option "Weight sensitivity" and the table column "Top 10% under weight sets"
      count how many of the ${m.weight_sets_tested} weight sets (the base plus the ${m.weight_sensitivity.length} below) place the
      hexagon in the county top 10% (ranks 1–${m.top10pct_size.toLocaleString()}).
      ${m.top10pct_stable_under_all_weights} of the ${m.top10pct_size} base top-10% hexagons do so under every set. These are
      sensitivity results for fixed test weights, not probabilities that a hexagon is a correct location.</p>
      <table><thead><tr><th>Scenario</th><th>Demand</th><th>Access</th><th>Equity</th><th>Spearman vs base</th>
      <th>Top-25 overlap</th><th>Top-10% overlap</th><th>Median |rank change|</th></tr></thead><tbody>${rows}</tbody></table>`;
  }

  // ---- Table ------------------------------------------------------------------------
  function filteredSorted() {
    const q = state.filter.trim().toLowerCase();
    let rows = state.rows;
    if (q) rows = rows.filter((r) => r.h3.includes(q) || (r.zcta || "").includes(q) || (r.muni || "").toLowerCase().includes(q));
    const k = state.sortKey, d = state.sortDir;
    return rows.slice().sort((a, b) => {
      const x = a[k], y = b[k];
      if (x == null && y == null) return a.rank - b.rank;
      if (x == null) return 1;
      if (y == null) return -1;
      if (x < y) return -d;
      if (x > y) return d;
      return a.rank - b.rank;
    });
  }

  function renderTable() {
    const rows = filteredSorted();
    const pages = Math.max(1, Math.ceil(rows.length / state.pageSize));
    state.page = Math.min(state.page, pages - 1);
    const slice = rows.slice(state.page * state.pageSize, (state.page + 1) * state.pageSize);
    $("ss-tbody").innerHTML = slice.length ? slice.map((r) => `<tr tabindex="0" data-h3="${r.h3}"${r.h3 === state.selected ? ' class="ss-selected"' : ""}>
      <td><span class="ss-swatch" style="background:${RANK_COLORS[r.group - 1]}"></span>${r.group}</td><td><code>${r.h3}</code></td>
      <td>${fmt(r.score, 4)}</td><td>${fmt(r.demand)}</td><td>${fmt(r.access)}</td>
      <td>${fmt(r.equity)}</td><td>${int(r.units)}</td><td>${fmt(r.km, 2)}</td><td>${esc(r.zcta || "")}</td>
      <td>${r.tier == null ? "NR" : r.tier}</td><td>${esc(r.muni)}</td><td>${r.t10} / ${state.data.meta.weight_sets_tested}</td></tr>`).join("")
      : '<tr><td colspan="12" class="ss-muted">No hexagons match the search.</td></tr>';
    $("ss-pageinfo").textContent = `Page ${state.page + 1} of ${pages} · ${rows.length.toLocaleString()} hexagons`;
    $("ss-prev").disabled = state.page === 0;
    $("ss-next").disabled = state.page >= pages - 1;
    document.querySelectorAll("#ss-table th").forEach((th) => {
      th.setAttribute("aria-sort", th.dataset.key === state.sortKey ? (state.sortDir === 1 ? "ascending" : "descending") : "none");
    });
  }

  function gotoRowPage(h) {
    const rows = filteredSorted();
    const i = rows.findIndex((r) => r.h3 === h);
    if (i >= 0) state.page = Math.floor(i / state.pageSize);
    renderTable();
  }

  // ---- Events -------------------------------------------------------------------------
  $("ss-county").addEventListener("change", (e) => {
    const url = new URL(window.location.href);
    url.searchParams.set("county", e.target.value);
    url.searchParams.delete("cell");
    window.history.replaceState(null, "", url);
    layers.catchment.clearLayers();
    markDetails(false);
    $("ss-panel").innerHTML = '<h2 class="ss-panel-title">Hexagon details</h2><p class="ss-muted">Click a hexagon or a table row.</p>';
    // A search or sort from the previous county would hide or reorder the new county's rows.
    $("ss-search").value = "";
    Object.assign(state, { filter: "", sortKey: "group", sortDir: 1, page: 0 });
    loadCounty(e.target.value);
  });
  $("ss-theme").addEventListener("change", (e) => { state.theme = e.target.value; if (state.data) restyle(); });
  ["ss-show-stations", "ss-show-ineligible", "ss-show-boundary", "ss-show-catchment"].forEach((id) =>
    $(id).addEventListener("change", applyToggles));
  $("ss-search").addEventListener("input", (e) => { state.filter = e.target.value; state.page = 0; renderTable(); });
  $("ss-pagesize").addEventListener("change", (e) => { state.pageSize = Number(e.target.value); state.page = 0; renderTable(); });
  $("ss-prev").addEventListener("click", () => { state.page -= 1; renderTable(); });
  $("ss-next").addEventListener("click", () => { state.page += 1; renderTable(); });
  document.querySelectorAll("#ss-table th button").forEach((b) => b.addEventListener("click", () => {
    const k = b.parentElement.dataset.key;
    if (state.sortKey === k) state.sortDir *= -1; else { state.sortKey = k; state.sortDir = k === "score" || k === "demand" ||
      k === "access" || k === "equity" || k === "units" || k === "t10" ? -1 : 1; }
    state.page = 0;
    renderTable();
  }));
  const pick = (e) => { const tr = e.target.closest("tr[data-h3]"); if (tr) selectCell(tr.dataset.h3, { zoom: true, scroll: true }); };
  $("ss-panel").addEventListener("click", (e) => { if (e.target.closest('[data-action="back-to-map"]')) goToMap(); });
  $("ss-tbody").addEventListener("click", pick);
  $("ss-tbody").addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(e); } });

  // ---- Start ----------------------------------------------------------------------------
  const params = new URLSearchParams(window.location.search);
  const startSlug = ["boulder", "denver"].includes(params.get("county")) ? params.get("county") : "boulder";
  const themeParam = params.get("theme") === "rank" ? "group" : params.get("theme");   // old links used theme=rank
  if (themeParam && THEMES[themeParam]) { state.theme = themeParam; $("ss-theme").value = state.theme; }
  $("ss-county").value = startSlug;
  loadCounty(startSlug).then(() => {
    const c = params.get("cell");
    if (c && state.byH3.has(c)) selectCell(c, { zoom: true });
  });
})();
