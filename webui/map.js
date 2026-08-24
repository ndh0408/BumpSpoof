/*
 * map.js — the slippy map that lives *under* the design's floating cards.
 *
 * The .pen file draws the map as an illustration: hand-placed land shapes, a
 * hand-drawn coastline, fifteen numbered dots at pleasing intervals. None of
 * that geometry is reproducible from real data and none of it is copied here.
 * What is copied, exactly, is the palette and the layering — amber route under
 * a green travelled segment, numbered badges in `live`/`cyan`, a blue position
 * puck — because those are what make a real OSM raster read as the same app.
 *
 * ── How this is loaded ─────────────────────────────────────────────────────
 *
 * `vendor/leaflet.js` is a UMD bundle, not an ES module, so it cannot be
 * `import`ed. This module injects it as a plain <script> (plus leaflet.css as a
 * <link>) the first time `createMap` runs, and resolves the URLs from
 * `import.meta.url` so they work whatever path the page is served from. The
 * shell does NOT need to add a script tag to index.html:
 *
 *     import createMap from './map.js';
 *     const map = createMap(document.getElementById('map'), {
 *       tileUrl: '/tiles/{z}/{x}/{y}.png',        // tile_server.py
 *       onClick: (lat, lon) => ctx.call('add_waypoint', lat, lon),
 *     });
 *
 * `createMap` returns the controller synchronously even though Leaflet has not
 * loaded yet. Every method is safe to call immediately: setters record what
 * they were given and the state is drawn once the library lands. That is not
 * politeness — the shell builds the whole UI in one synchronous boot() and a
 * promise here would force `ctx.map` to be a promise in every screen module.
 * `controller.ready` is there for anyone who genuinely needs to await it.
 *
 * ── CSP note for whoever writes the meta tag ───────────────────────────────
 *
 * Leaflet positions every pane and tile by writing `style="transform: …"` onto
 * elements, so `style-src` MUST include 'unsafe-inline' (that is what
 * style-src-attr falls back to). There is no build-time way around it short of
 * patching Leaflet. Everything else can stay tight: script-src 'self',
 * img-src 'self' data:, connect-src 'self'.
 */

/* ── the design's palette, verbatim ──────────────────────────────────────── */

const C = {
  route: '#FFB454',      // planned line
  live: '#35D07F',       // travelled line, passed waypoints
  cyan: '#4FC3F7',       // waypoints still ahead
  accent: '#5B8CFF',     // the position puck
  water: '#0B1017',      // map-water, behind tiles that have not arrived
  faint: '#4C5563',      // the "Nguồn" attribution line
};

/*
 * OSM's tile usage policy requires visible credit; the design already reserves
 * a slot for it (the "Nguồn" text at the bottom right of the map). Plain text,
 * not a link: this runs inside a WebView with no browser behind it, so a click
 * would navigate the *app window* to osm.org with no way back.
 */
const ATTRIBUTION =
  'Ảnh bản đồ © OpenStreetMap  ·  Định tuyến OSRM / FOSSGIS  ·  Độ cao OpenTopoData';

/** Same origin as the page — tile_server.py serves webui/ and /tiles/ both. */
const DEFAULT_TILE_URL = '/tiles/{z}/{x}/{y}.png';

/** Whole of Vietnam, which is what every screen in the design is showing. */
const HOME = { lat: 16.05, lon: 107.6, zoom: 5 };

/*
 * Hard cap on numbered markers. core/geo already thins the *line* to something
 * a renderer can cope with, but markers are a different budget: each one is a
 * real DOM node that Leaflet repositions on every animation frame of a pan.
 * A 320-point tour drew 320 of them and turned a drag into a slideshow on the
 * Legion's iGPU-composited WebView; sixty is dense enough to read as "the
 * route is dotted with stops" and cheap enough to stay at 60 fps.
 */
const MAX_MARKERS = 60;
const MIN_MARKERS = 12;

/**
 * Keep country-level views readable, then reveal more stops as the user zooms.
 * A fixed 60-marker cap still covered most of Vietnam on a 320-point tour.
 */
function markerBudget(zoom) {
  const z = Number(zoom);
  if (!Number.isFinite(z)) return MAX_MARKERS;
  const scaled = Math.round(MIN_MARKERS * (2 ** ((z - HOME.zoom) / 2)));
  return Math.max(MIN_MARKERS, Math.min(MAX_MARKERS, scaled));
}

/** The design's scale bar is 114px wide; ours matches so the label is honest. */
const SCALE_PX = 114;

/*
 * How much of the viewport the floating cards cover, and therefore how much
 * fitRoute has to keep clear. Lopsided because the cards are: the tool bar and
 * quick search sit over the top, the 124px HUD and the legend over the bottom.
 * Symmetric padding tucks the start of the route under the HUD.
 */
const FIT_PAD_TL = [40, 80];
const FIT_PAD_BR = [80, 170];

const LEAFLET_JS = new URL('./vendor/leaflet.js', import.meta.url).href;
const LEAFLET_CSS = new URL('./vendor/leaflet.css', import.meta.url).href;

/* ── loading the vendored library ────────────────────────────────────────── */

let leafletPromise = null;

function loadLeaflet() {
  if (window.L) return Promise.resolve(window.L);
  if (leafletPromise) return leafletPromise;

  leafletPromise = new Promise((resolve, reject) => {
    if (!document.querySelector('link[data-bs-leaflet]')) {
      const link = document.createElement('link');
      link.rel = 'stylesheet';
      link.href = LEAFLET_CSS;
      link.dataset.bsLeaflet = '';
      document.head.append(link);
    }
    const script = document.createElement('script');
    script.src = LEAFLET_JS;
    script.async = false;
    script.dataset.bsLeaflet = '';
    script.addEventListener('load', () => {
      if (window.L) resolve(window.L);
      else reject(new Error('vendor/leaflet.js đã tải nhưng không tạo window.L'));
    });
    script.addEventListener('error', () =>
      reject(new Error('Không tải được vendor/leaflet.js — thiếu tệp bản đồ.')));
    document.head.append(script);
  });
  return leafletPromise;
}

/* ── styles this module owns ─────────────────────────────────────────────── */

/*
 * These live here rather than in app.css on purpose: they are all overrides of
 * Leaflet's own stylesheet plus the two div-icons this file builds, so they
 * belong next to the markup that needs them. app.css is the design system;
 * this is glue for a vendored library.
 */
const STYLE = `
.bs-map {
  position: absolute;
  inset: 0;
  /* z-index on a positioned element makes a stacking context, which is the
     whole point: Leaflet's own panes climb to z-index 800 for controls and 600
     for markers, and .floater in app.css sits at 400. Without this the map's
     attribution and every waypoint badge would paint *over* the HUD and the
     tool selector. Contained here, the entire map is one layer below them. */
  z-index: 0;
  background: ${C.water};
}
.bs-map .leaflet-container {
  width: 100%;
  height: 100%;
  background: ${C.water};
  font-family: inherit;
  outline: none;
}
.bs-map .leaflet-tile-container img { image-rendering: auto; }

/* The "Nguồn" line. Bottom-right, below the legend card, per the design. */
.bs-map .leaflet-control-attribution {
  margin: 0 6px 3px 0;
  padding: 0;
  background: none;
  box-shadow: none;
  color: ${C.faint};
  font-size: 9.5px;
  line-height: 1.4;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.85);
}
.bs-map .leaflet-control-attribution a { color: ${C.faint}; }

/* Numbered waypoint badge — 20x20, mono 10/600, per design/spec. */
.bs-wp {
  display: flex;
  align-items: center;
  justify-content: center;
  box-sizing: border-box;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  border: 1.6px solid;
  font-family: 'JetBrains Mono', ui-monospace, Consolas, monospace;
  font-size: 10px;
  font-weight: 600;
  line-height: 1;
  letter-spacing: -0.03em;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.7);
}
.bs-wp--passed   { background: #11291E; border-color: ${C.live}; color: ${C.live}; }
.bs-wp--upcoming { background: #0F2233; border-color: ${C.cyan}; color: ${C.cyan}; }
.bs-wp--current  { background: #3B2B12; border-color: ${C.route}; color: ${C.route}; }
.bs-wp--drag     { cursor: grab; }
.bs-wp--drag:active { cursor: grabbing; }

/* Position puck: heading cone, halo, dot. Sizes from design/spec/05-tu-do.md. */
.bs-pos { position: relative; width: 18px; height: 18px; }
.bs-pos__cone {
  position: absolute;
  left: 50%;
  bottom: 50%;
  width: 92px;
  height: 70px;
  translate: -50% 0;
  transform-origin: 50% 100%;
  clip-path: polygon(50% 100%, 0 0, 100% 0);
  background: linear-gradient(to top, rgba(91, 140, 255, 0.34), rgba(91, 140, 255, 0));
}
.bs-pos__halo {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 34px;
  height: 34px;
  translate: -50% -50%;
  border-radius: 50%;
  background: rgba(91, 140, 255, 0.14);
}
.bs-pos__dot {
  position: absolute;
  inset: 0;
  box-sizing: border-box;
  border-radius: 50%;
  background: ${C.accent};
  border: 2.5px solid #fff;
  box-shadow: 0 1px 5px rgba(0, 0, 0, 0.6);
}
`;

function injectStyle() {
  if (document.getElementById('bs-map-style')) return;
  const style = document.createElement('style');
  style.id = 'bs-map-style';
  style.textContent = STYLE;
  document.head.append(style);
}

/* ── coercing whatever Python sent into latlngs ──────────────────────────── */

/**
 * One point, or null.
 *
 * Accepts `[lat, lon]` (what core hands back — its coordinates are tuples) and
 * `{lat, lon}` / `{lat, lng}` (what a screen is more likely to build by hand).
 *
 * The range check is not defensive programming for its own sake: a single NaN
 * inside a polyline makes Leaflet's projection produce NaN pixel coordinates,
 * and the exception comes out of a requestAnimationFrame callback deep in
 * Leaflet with no hint of which layer caused it — the map simply stops
 * redrawing. Dropping the bad point costs one vertex; letting it through costs
 * the map.
 */
function toPoint(raw) {
  let lat;
  let lon;
  if (Array.isArray(raw)) {
    [lat, lon] = raw;
  } else if (raw && typeof raw === 'object') {
    lat = raw.lat;
    lon = raw.lon ?? raw.lng;
  } else {
    return null;
  }
  lat = Number(lat);
  lon = Number(lon);
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null;
  if (Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
  return [lat, lon];
}

function toPoints(list) {
  if (!Array.isArray(list)) return [];
  const out = [];
  for (const raw of list) {
    const point = toPoint(raw);
    if (point) out.push(point);
  }
  return out;
}

const WP_STATES = new Set(['passed', 'current', 'upcoming']);

/**
 * Waypoints, keeping the label and state each one carries.
 *
 * The label is whatever `idx`/`index` the backend supplied, so a windowed list
 * showing points 169–173 of 320 numbers them 169–173 rather than 1–5. Only if
 * nothing is supplied do we fall back to position, one-based, matching the
 * design's badges ("1, 18, 46 … 320").
 */
function toWaypoints(list) {
  if (!Array.isArray(list)) return [];
  const out = [];
  list.forEach((raw, i) => {
    const point = toPoint(raw);
    if (!point) return;
    const src = Array.isArray(raw) ? {} : raw;
    const rawLabel = Number(src.idx ?? src.index);
    const state = WP_STATES.has(src.state) ? src.state : 'upcoming';
    out.push({
      lat: point[0],
      lon: point[1],
      label: Number.isFinite(rawLabel) ? String(Math.trunc(rawLabel)) : String(i + 1),
      state,
      name: typeof src.name === 'string' ? src.name : '',
    });
  });
  return out;
}

/**
 * The fit padding, shrunk to fit the viewport it is being applied to.
 *
 * Leaflet subtracts padding from the container before working out a zoom, and
 * does not check the result: ask it to keep 250px clear vertically in a 200px
 * box and `getBoundsZoom` returns maxZoom, so "frame the whole route" lands on
 * a street corner somewhere in the middle of it. Seen for real with the window
 * dragged short, and it is the same arithmetic during the first layout pass
 * when the container is still 0px tall. Cap the total at 60% of the axis and
 * the fit degrades to "a bit tight" instead of "wrong continent".
 */
function fitPadding(size) {
  const axis = (near, far, extent) => {
    const total = near + far;
    const cap = extent * 0.6;
    if (total <= cap) return [near, far];
    const k = cap / total;
    return [Math.floor(near * k), Math.floor(far * k)];
  };
  const [left, right] = axis(FIT_PAD_TL[0], FIT_PAD_BR[0], size.x);
  const [top, bottom] = axis(FIT_PAD_TL[1], FIT_PAD_BR[1], size.y);
  return { paddingTopLeft: [left, top], paddingBottomRight: [right, bottom] };
}

/**
 * Evenly thin a list to at most `max` entries, always keeping the ends.
 *
 * `Math.round(i * step)` lands exactly on 0 for i=0 and on length-1 for
 * i=max-1, so first and last survive by construction rather than by being
 * pushed back on afterwards and duplicated.
 */
function thin(list, max) {
  if (list.length <= max) return list.slice();
  const step = (list.length - 1) / (max - 1);
  const out = [];
  for (let i = 0; i < max; i += 1) out.push(list[Math.round(i * step)]);
  return out;
}

/**
 * Thin, then make sure the point the user is actually looking at survived.
 *
 * Losing the `current` badge to the sampling grid is the one case where
 * thinning is visible as a bug: the panel's waypoint list says "đang tới 171"
 * and the map has no 171 on it.
 */
function thinWaypoints(list, max = MAX_MARKERS) {
  const kept = thin(list, max);
  if (kept.length === list.length) return kept;
  const current = list.find((w) => w.state === 'current');
  if (!current || kept.includes(current)) return kept;
  let nearest = 0;
  let best = Infinity;
  kept.forEach((w, i) => {
    const d = Math.abs(w.lat - current.lat) + Math.abs(w.lon - current.lon);
    if (d < best) {
      best = d;
      nearest = i;
    }
  });
  kept[nearest] = current;
  return kept;
}

/* ── the factory ─────────────────────────────────────────────────────────── */

/**
 * Mount a map into `el`.
 *
 * @param {HTMLElement} el       the stage's map box (#map in index.html)
 * @param {object}      options
 * @param {string}      options.tileUrl  Leaflet template; defaults to the
 *                                       local tile server on this origin
 * @param {function}    options.onClick  (lat, lon, event) for a click on the
 *                                       map itself — the "Chấm tuyến" and
 *                                       "Nhảy tới" tools both live off this
 * @param {function}    options.onViewChange ({zoom, center, scale}) after a
 *                                       pan or zoom settles; `scale` is
 *                                       {meters, px, label} for the design's
 *                                       scale bar, which is otherwise a static
 *                                       "200 km" that is wrong at every zoom
 *                                       but one
 * @returns {object} the controller
 */
export function createMap(el, options = {}) {
  if (!(el instanceof HTMLElement)) {
    throw new TypeError('createMap(el, …): el phải là một phần tử DOM');
  }
  const { tileUrl = DEFAULT_TILE_URL, onClick, onViewChange,
          onWaypointDragend } = options;

  injectStyle();

  /*
   * Leaflet gets its own child rather than #map itself. #map already holds the
   * floating cards (tools, search, HUD, legend) and Leaflet's init clears and
   * takes ownership of the container it is handed — which would delete every
   * overlay the shell just built.
   */
  const container = document.createElement('div');
  container.className = 'bs-map';
  el.prepend(container);

  // The shell paints a grid placeholder until real tiles exist. Hide rather
  // than remove: destroy() puts it back, so a map that failed to load does not
  // leave a black rectangle with nothing in it.
  const placeholder = el.querySelector('.map-placeholder');
  const placeholderDisplay = placeholder ? placeholder.style.display : null;
  if (placeholder) placeholder.style.display = 'none';

  let L = null;
  let map = null;
  let destroyed = false;
  let tileLayer = null;
  let glowLine = null;
  let routeLine = null;
  let progressLine = null;
  let markers = [];
  let posMarker = null;
  let posCone = null;
  let accuracyRing = null;
  let resizeObserver = null;
  let resizeFrame = 0;
  let wantFit = false;

  /** What we have been told to draw. Survives the wait for Leaflet. */
  const st = {
    draw: [],
    passed: [],
    waypoints: [],
    pos: null,       // {lat, lon, bearing, accuracy}
    view: null,      // a center() asked for before the map existed
  };

  /*
   * Work that arrived before Leaflet did. A Set, not an array, because the
   * render functions are stable references: a screen that calls setRoute five
   * times during boot queues one redraw, not five.
   */
  const pending = new Set();

  function defer(fn) {
    if (map) fn();
    else pending.add(fn);
  }

  /* ── drawing ─────────────────────────────────────────────────────────── */

  function renderRoute() {
    if (!map) return;
    const pts = st.draw;
    for (const layer of [glowLine, routeLine]) {
      if (layer) map.removeLayer(layer);
    }
    glowLine = routeLine = null;
    if (pts.length < 2) return;
    // Two passes: a wide translucent under-stroke and the line itself. That is
    // how the design gets the route to glow against dark water without the
    // line itself looking fat. Both are non-interactive so a click on the
    // route still reaches the map underneath — otherwise "Chấm tuyến" would
    // silently do nothing wherever the new point is near the existing line.
    glowLine = L.polyline(pts, {
      pane: 'bs-glow', color: C.route, weight: 9, opacity: 0.24,
      lineCap: 'round', lineJoin: 'round', interactive: false,
    }).addTo(map);
    routeLine = L.polyline(pts, {
      pane: 'bs-route', color: C.route, weight: 2.6, opacity: 1,
      lineCap: 'round', lineJoin: 'round', interactive: false,
    }).addTo(map);
  }

  function renderProgress() {
    if (!map) return;
    const pts = st.passed;
    if (progressLine) {
      map.removeLayer(progressLine);
      progressLine = null;
    }
    if (pts.length < 2) return;
    progressLine = L.polyline(pts, {
      pane: 'bs-progress', color: C.live, weight: 2.6, opacity: 1,
      lineCap: 'round', lineJoin: 'round', interactive: false,
    }).addTo(map);
  }

  function renderWaypoints() {
    if (!map) return;
    for (const marker of markers) map.removeLayer(marker);
    markers = [];
    const budget = markerBudget(map.getZoom());
    // Drag chỉ bật khi badge hiển thị 1:1 với waypoint thật (không bị thin):
    // khi đã rút gọn thì index hiển thị không còn là index thật, và kéo một
    // "đại diện" sẽ sửa nhầm điểm khác.
    const draggable = st.waypoints.length <= budget
      && typeof onWaypointDragend === 'function';
    st.waypoints.forEach((wp, idx) => {
      // The label is a String() of a number and the state comes from a fixed
      // vocabulary, so this template holds nothing that came from outside.
      // Place names do NOT go in the markup — they go on `title`, which
      // Leaflet assigns as a property, never parsed as HTML.
      const icon = L.divIcon({
        className: '',
        html: `<span class="bs-wp bs-wp--${wp.state}${draggable
          ? ' bs-wp--drag' : ''}">${wp.label}</span>`,
        iconSize: [20, 20],
        iconAnchor: [10, 10],
      });
      const marker = L.marker([wp.lat, wp.lon], {
        icon,
        title: wp.name,
        keyboard: false,
        // Non-interactive: pointer-events pass through to the map, so dropping
        // a new waypoint on top of an existing badge works. (Draggable badges
        // below are the exception — they must catch their own pointer.)
        interactive: !draggable,
        draggable,
        autoPan: true,
      }).addTo(map);
      if (draggable) {
        marker.on('dragend', () => {
          const ll = marker.getLatLng();
          try {
            onWaypointDragend(idx, ll.lat, ll.lng);
          } catch (err) {
            console.error('onWaypointDragend threw', err);
          }
        });
      }
      markers.push(marker);
    });
  }

  function renderPosition() {
    if (!map) return;
    if (!st.pos) {
      if (posMarker) map.removeLayer(posMarker);
      if (accuracyRing) map.removeLayer(accuracyRing);
      posMarker = posCone = accuracyRing = null;
      return;
    }
    const { lat, lon, bearing, accuracy } = st.pos;

    /*
     * The accuracy ring is drawn in METRES, not in the fixed pixels the design
     * uses. The design is right for the screen it was drawn at — a city-zoom
     * free-roam view where 50 m happens to be about 100 px — but a fixed ring
     * would claim the same accuracy at country zoom, where it would be covering
     * half of central Vietnam. Below ~z12 it collapses to nothing, which is
     * honest: at that scale GPS accuracy is genuinely invisible. The puck's own
     * halo, which IS fixed-size, is what keeps the position readable there.
     */
    if (accuracy > 0) {
      if (!accuracyRing) {
        accuracyRing = L.circle([lat, lon], {
          radius: accuracy, color: C.accent, weight: 1, opacity: 0.27,
          fillColor: C.accent, fillOpacity: 0.12, interactive: false,
        }).addTo(map);
      } else {
        accuracyRing.setLatLng([lat, lon]);
        accuracyRing.setRadius(accuracy);
      }
    } else if (accuracyRing) {
      map.removeLayer(accuracyRing);
      accuracyRing = null;
    }

    if (!posMarker) {
      posMarker = L.marker([lat, lon], {
        icon: L.divIcon({
          className: '',
          html: '<span class="bs-pos">'
              + '<i class="bs-pos__cone"></i>'
              + '<i class="bs-pos__halo"></i>'
              + '<i class="bs-pos__dot"></i></span>',
          iconSize: [18, 18],
          iconAnchor: [9, 9],
        }),
        keyboard: false,
        interactive: false,
        zIndexOffset: 1000,
      }).addTo(map);
      posCone = posMarker.getElement()?.querySelector('.bs-pos__cone') ?? null;
    } else {
      posMarker.setLatLng([lat, lon]);
    }
    // Rotate the existing node instead of rebuilding the icon. Fixes arrive at
    // 2–8 Hz; swapping the divIcon each time throws away and recreates three
    // DOM nodes per fix, which showed up as a visible flicker of the puck.
    if (posCone) posCone.style.rotate = `${bearing}deg`;
  }

  function renderView() {
    if (!map || !st.view) return;
    const { lat, lon, zoom } = st.view;
    map.setView([lat, lon], zoom ?? map.getZoom(), { animate: false });
    st.view = null;
  }

  /* ── the scale bar's numbers ─────────────────────────────────────────── */

  function scaleReading() {
    if (!map) return null;
    const y = Math.round(map.getSize().y / 2);
    const span = map.distance(map.containerPointToLatLng([0, y]),
                              map.containerPointToLatLng([SCALE_PX, y]));
    if (!Number.isFinite(span) || span <= 0) return null;
    // Round down onto the 1/2/3/5/10 ladder, the same one Leaflet's own scale
    // control uses, so the bar always ends on a number worth printing.
    const pow10 = 10 ** Math.floor(Math.log10(span));
    const head = span / pow10;
    const step = head >= 10 ? 10 : head >= 5 ? 5 : head >= 3 ? 3 : head >= 2 ? 2 : 1;
    const meters = pow10 * step;
    return {
      meters,
      px: Math.round(SCALE_PX * (meters / span)),
      label: meters >= 1000 ? `${Math.round(meters / 1000)} km` : `${Math.round(meters)} m`,
    };
  }

  function announceView() {
    if (!map || typeof onViewChange !== 'function') return;
    const center = map.getCenter();
    try {
      onViewChange({
        zoom: map.getZoom(),
        center: { lat: center.lat, lon: center.lng },
        scale: scaleReading(),
      });
    } catch (err) {
      // A bad listener must not take the map down with it — same rule the
      // shell's bus follows.
      console.error('onViewChange threw', err);
    }
  }

  /* ── init, once Leaflet is here ──────────────────────────────────────── */

  function boundsOfRoute() {
    if (!L) return null;
    const pts = st.draw.length ? st.draw : st.waypoints.map((w) => [w.lat, w.lon]);
    if (!pts.length) return null;
    return L.latLngBounds(pts);
  }

  /** True while the route is a single point, where fitBounds is meaningless. */
  function singlePoint() {
    if (st.draw.length === 1) return st.draw[0];
    if (!st.draw.length && st.waypoints.length === 1) {
      return [st.waypoints[0].lat, st.waypoints[0].lon];
    }
    return null;
  }

  function init(lib) {
    if (destroyed) return;
    L = lib;
    map = L.map(container, {
      center: [HOME.lat, HOME.lon],
      zoom: HOME.zoom,
      minZoom: 2,
      maxZoom: 19,
      // The design draws its own control stack and its own attribution slot.
      zoomControl: false,
      attributionControl: true,
      // Canvas for the vector layers: a snapped cross-country route is still
      // thousands of vertices after core/geo thins it, and one canvas redraw
      // beats thousands of SVG path nodes on every pan.
      preferCanvas: true,
      worldCopyJump: false,
    });
    map.attributionControl.setPrefix(false);

    // Explicit panes so the stack order is a property of the map, not of the
    // order in which the shell happened to call the setters. Redrawing the
    // route after progress must not bury the green segment under the amber one.
    map.createPane('bs-glow').style.zIndex = 401;
    map.createPane('bs-route').style.zIndex = 402;
    map.createPane('bs-progress').style.zIndex = 403;

    tileLayer = L.tileLayer(tileUrl, {
      minZoom: 2,
      maxZoom: 19,
      // Everything is same-origin through tile_server.py, so no crossOrigin
      // attribute and no CORS preflight.
      attribution: ATTRIBUTION,
      keepBuffer: 2,
      updateWhenZooming: false,
    }).addTo(map);

    if (typeof onClick === 'function') {
      map.on('click', (e) => {
        try {
          onClick(e.latlng.lat, e.latlng.lng, e);
        } catch (err) {
          console.error('onClick threw', err);
        }
      });
    }
    map.on('moveend zoomend', announceView);
    map.on('zoomend', renderWaypoints);

    // The panel can change width without the window resizing, and Leaflet only
    // watches the window. Miss it and the map keeps its old pixel size: grey
    // bands down the side where tiles were never requested.
    if (typeof ResizeObserver === 'function') {
      resizeObserver = new ResizeObserver(() => {
        if (resizeFrame) return;
        resizeFrame = requestAnimationFrame(() => {
          resizeFrame = 0;
          if (!map) return;
          map.invalidateSize({ animate: false });
          if (wantFit) {
            wantFit = false;
            controller.fitRoute();
          }
        });
      });
      resizeObserver.observe(el);
    }

    renderRoute();
    renderProgress();
    renderWaypoints();
    renderPosition();
    renderView();
    for (const fn of pending) fn();
    pending.clear();
    announceView();
  }

  const ready = loadLeaflet().then(init).catch((err) => {
    // Put the placeholder back so the stage explains itself instead of showing
    // an empty black box, then let the caller decide whether to toast.
    if (placeholder) placeholder.style.display = placeholderDisplay ?? '';
    console.error(err);
    throw err;
  });

  /* ── the controller ──────────────────────────────────────────────────── */

  const controller = {
    /** Resolves when Leaflet is up; rejects if the vendored bundle is missing. */
    ready,

    isReady: () => map !== null,

    getView() {
      if (!map) return null;
      const center = map.getCenter();
      return { center: { lat: center.lat, lon: center.lng }, zoom: map.getZoom() };
    },

    /** Escape hatch for screens that need to add their own layers. */
    get leaflet() {
      return { L, map };
    },

    /** The amber planned line. `points` are [lat, lon] pairs or {lat, lon}. */
    setRoute(points) {
      st.draw = toPoints(points);
      defer(renderRoute);
    },

    /** The green line over the part already travelled. */
    setProgress(points) {
      st.passed = toPoints(points);
      defer(renderProgress);
    },

    /** Numbered badges. Thinned to MAX_MARKERS, ends always kept. */
    setWaypoints(points) {
      st.waypoints = toWaypoints(points);
      defer(renderWaypoints);
    },

    /**
     * Move the position puck. `bearing` is degrees clockwise from north, which
     * is what core's fixes carry and what a north-up map wants unchanged.
     */
    setPosition(lat, lon, bearing = 0, accuracy = 0) {
      const point = toPoint([lat, lon]);
      if (!point) return;
      const heading = Number(bearing);
      st.pos = {
        lat: point[0],
        lon: point[1],
        bearing: Number.isFinite(heading) ? heading : 0,
        accuracy: Number(accuracy) || 0,
      };
      defer(renderPosition);
    },

    /** Drop the puck entirely (engine stopped, no simulated position). */
    clearPosition() {
      st.pos = null;
      defer(renderPosition);
    },

    center(lat, lon, zoom) {
      const point = toPoint([lat, lon]);
      if (!point) return;
      st.view = { lat: point[0], lon: point[1], zoom };
      defer(renderView);
    },

    zoomIn() {
      defer(() => map.zoomIn());
    },

    zoomOut() {
      defer(() => map.zoomOut());
    },

    /**
     * "Về vị trí hiện tại" — the *simulated* position, not the browser's.
     *
     * Deliberately not `L.Map.locate()`: that calls navigator.geolocation,
     * which in a WebView means a permission prompt for a location service that
     * would report where the laptop really is. The whole app exists to not do
     * that. Falls back to the route, then to Vietnam.
     */
    locate() {
      defer(() => {
        if (st.pos) {
          map.setView([st.pos.lat, st.pos.lon], Math.max(map.getZoom(), 14));
          return;
        }
        if (!controller.fitRoute()) {
          map.setView([HOME.lat, HOME.lon], HOME.zoom);
        }
      });
    },

    /** Frame the whole route. Returns false when there is nothing to frame. */
    fitRoute() {
      if (!map) {
        defer(() => controller.fitRoute());
        return Boolean(st.draw.length || st.waypoints.length);
      }
      const only = singlePoint();
      if (only) {
        // fitBounds on a zero-area box snaps to maxZoom — a single dropped pin
        // would slam the map to street level. Pick a zoom that shows context.
        map.setView(only, Math.max(map.getZoom(), 13), { animate: false });
        return true;
      }
      const bounds = boundsOfRoute();
      if (!bounds || !bounds.isValid()) return false;
      const size = map.getSize();
      if (size.x < 2 || size.y < 2) {
        // Called before the shell's grid has laid out — every zoom Leaflet
        // could compute from a 0px box is wrong. Remember the intent and let
        // the ResizeObserver below run it once there is something to fit into.
        wantFit = true;
        return true;
      }
      map.fitBounds(bounds, { ...fitPadding(size), animate: false });
      return true;
    },

    /** Tell Leaflet the container changed size (after a layout change). */
    invalidateSize() {
      defer(() => map.invalidateSize({ animate: false }));
    },

    /**
     * Swap the raster source — the `layers` button in the design's control
     * stack, and the "Nguồn ảnh" select in Cài đặt.
     *
     * The URL must still point at tile_server.py: an outside template would
     * put the WebView back on the open internet with no cache, no User-Agent
     * and a CSP that (correctly) refuses to load it.
     */
    setTileUrl(url, attribution = ATTRIBUTION) {
      if (typeof url !== 'string' || !url) return;
      defer(() => {
        if (tileLayer) map.removeLayer(tileLayer);
        tileLayer = L.tileLayer(url, {
          minZoom: 2, maxZoom: 19, attribution,
          keepBuffer: 2, updateWhenZooming: false,
        }).addTo(map);
      });
    },

    destroy() {
      destroyed = true;
      pending.clear();
      if (resizeFrame) cancelAnimationFrame(resizeFrame);
      resizeFrame = 0;
      if (resizeObserver) resizeObserver.disconnect();
      resizeObserver = null;
      if (map) {
        map.off();
        map.remove();          // detaches every layer and listener Leaflet made
      }
      map = null;
      tileLayer = glowLine = routeLine = progressLine = null;
      posMarker = posCone = accuracyRing = null;
      markers = [];
      container.remove();
      if (placeholder) placeholder.style.display = placeholderDisplay ?? '';
    },
  };

  return controller;
}

export default createMap;
export { ATTRIBUTION, MAX_MARKERS, C as MAP_COLORS, DEFAULT_TILE_URL };
