/*
 * app.js — the shell.
 *
 * Phase 1 scope: build the frame, own navigation and local UI state, and
 * define the two seams the Python side will plug into later. There is no
 * pywebview call anywhere in this file yet, deliberately — the page has to be
 * openable in a plain browser for review, and a `pywebview.api.…` at module
 * scope would break that immediately.
 *
 * The seams:
 *
 *   bus   — engine → UI. Python will call
 *           `window.evaluate_js("window.bus.emit('fix', {...})")`, so `bus`
 *           is on `window` and takes plain JSON. Nothing else about the UI
 *           may reach into Python's side of the wire.
 *
 *   call  — UI → engine. Every backend action goes through this one function,
 *           so phase 2 wires ONE place instead of forty call sites. Until
 *           then it resolves against MOCK so the shell is explorable.
 */

import { installIcons, icon } from './icons.js';
import { makeContext } from './screens/_contract.js';
import createMap from './map.js';
import * as fmt from './format.js';

/* ── the two seams ───────────────────────────────────────────────────────── */

/** Minimal event bus. Python emits into it; screens subscribe to it. */
const bus = {
  _handlers: new Map(),
  on(event, fn) {
    if (!this._handlers.has(event)) this._handlers.set(event, new Set());
    this._handlers.get(event).add(fn);
    return () => this._handlers.get(event)?.delete(fn);
  },
  emit(event, payload) {
    for (const fn of this._handlers.get(event) ?? []) {
      // One bad subscriber must not stop the others — this is the same rule
      // the Python UiDispatcher follows, and for the same reason: a thrown
      // handler here would silently stop every later update.
      try {
        fn(payload);
      } catch (err) {
        console.error(`bus handler for "${event}" threw`, err);
      }
    }
  },
};
window.bus = bus;

/** True once Python has injected its API object. */
const hasBackend = () =>
  typeof window.pywebview === 'object' && Boolean(window.pywebview?.api);

/**
 * Wait until pywebview has injected `window.pywebview.api`.
 *
 * This is not optional and it is not cosmetic. pywebview injects the API
 * object *after* the document loads and signals it with a `pywebviewready`
 * event — so a boot() that runs on DOMContentLoaded finds no backend, falls
 * through to MOCK, and the app comes up fully rendered and completely inert.
 *
 * It failed silently in exactly the worst way: MOCK.get_version() returns the
 * same '2.0.0' the real bridge does, so the version in the titlebar looked
 * right and "the bridge works" looked proven. What actually gave it away was
 * the map never mounting, because get_boot_state has no mock and returned null.
 *
 * The timeout matters too: in a plain browser (opening webui/ for a design
 * review) the event never fires, and waiting forever would mean a blank window
 * rather than the mock shell that review needs.
 */
function waitForBackend(timeoutMs = 8000) {
  if (hasBackend()) return Promise.resolve(true);
  return new Promise((resolve) => {
    let settled = false;
    const done = (ok) => {
      if (settled) return;
      settled = true;
      clearInterval(poll);
      clearTimeout(giveUp);
      window.removeEventListener('pywebviewready', onReady);
      resolve(ok);
    };
    const onReady = () => done(hasBackend());
    window.addEventListener('pywebviewready', onReady, { once: true });
    // Belt and braces: the event can fire before this listener is attached if
    // the module graph took a moment to load, and then only polling sees it.
    const poll = setInterval(() => hasBackend() && done(true), 50);
    const giveUp = setTimeout(() => done(false), timeoutMs);
  });
}

/**
 * Every UI → backend action. Returns a Promise of whatever Python returns.
 *
 * Routing through one function is what makes the phase-2 wiring a single
 * edit, and it is also where the "backend is not there yet" answer lives, so
 * no screen needs its own fallback.
 */
async function call(method, ...args) {
  if (hasBackend()) {
    const fn = window.pywebview.api[method];
    if (typeof fn !== 'function') {
      throw new Error(`Api thiếu hàm ${method}()`);
    }
    return fn(...args);
  }
  if (Object.hasOwn(MOCK, method)) return MOCK[method](...args);
  console.warn(`call(${method}) — chưa nối Python, chưa có mock`);
  return null;
}

/**
 * Same as `call`, but unwraps the {ok, data} envelope the Api returns.
 *
 * Screens want the payload or an exception, not a discriminated union at every
 * call site — and the error string Python sends is already a sentence written
 * for the user, so it makes a good Error message.
 */
async function callData(method, ...args) {
  const res = await call(method, ...args);
  if (res && typeof res === 'object' && 'ok' in res) {
    if (!res.ok) throw new Error(res.error || `${method}() thất bại`);
    return res.data ?? res;
  }
  return res;
}

/*
 * Stand-in data so the shell can be reviewed before the bridge exists.
 * Every value here is drawn from design/01-chay-tuyen.html so the layout is
 * exercised at realistic string lengths — Vietnamese place names and 320-item
 * counts break layouts that lorem ipsum would not. Phase 2 deletes it.
 */
const MOCK = {
  get_version: () => '2.0.0',
  list_devices: () => [],
  get_state: () => ({ engine: 'idle', device: null }),
};

/* ── navigation ──────────────────────────────────────────────────────────── */

/*
 * Six destinations, in the design's order. "Tự do" is not here on purpose:
 * the design enters it from the action bar as a mode of the route screen, so
 * making it a seventh tab would contradict the drawing.
 */
const SCREENS = [
  { id: 'device', label: 'Thiết bị', icon: 'smartphone',
    title: 'Thiết bị', subtitle: 'Chưa kết nối' },
  { id: 'route', label: 'Tuyến', icon: 'route',
    title: 'Tuyến', subtitle: 'Chưa có tuyến nào' },
  { id: 'sim', label: 'Mô phỏng', icon: 'gauge',
    title: 'Mô phỏng', subtitle: 'Tốc độ, nhiễu, độ cao' },
  { id: 'library', label: 'Thư viện', icon: 'library',
    title: 'Thư viện', subtitle: '320 địa điểm · 12 tuyến' },
  { id: 'support', label: 'Hỗ trợ', icon: 'stethoscope',
    title: 'Hỗ trợ', subtitle: 'Chẩn đoán, log, thiết lập' },
  { id: 'settings', label: 'Cài đặt', icon: 'settings',
    title: 'Cài đặt', subtitle: 'Định tuyến, bản đồ, dữ liệu' },
];

/*
 * Two screens exist that are NOT rail destinations, and the design is explicit
 * about both: "Tự do" is a MODE entered from the action bar, and the
 * first-launch wizard is a full-screen takeover. Listing them here rather than
 * in SCREENS keeps the rail at the six the design draws, while still letting
 * go() reach them.
 */
const EXTRA_SCREENS = [
  { id: 'free', label: 'Tự do', icon: 'gamepad-2',
    title: 'Chế độ tự do', subtitle: 'Đi bộ bằng joystick hoặc bàn phím',
    chrome: 'panel' },
  { id: 'wizard', label: 'Thiết lập', icon: 'lightbulb',
    title: 'Thiết lập lần đầu', subtitle: 'Bốn bước để chạy chuyến đầu tiên',
    chrome: 'fullscreen' },
];

const ALL_SCREENS = [...SCREENS, ...EXTRA_SCREENS];

const state = {
  screen: 'route',
  tool: 'draw',
  engine: 'idle',
  settings: {},
  map: null,
  counts: {},
  resume: null,
  measuring: false,
  measurePoints: [],
  measureLayer: null,
  lastFix: null,
};

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

function bind(name, value) {
  for (const el of $$(`[data-bind="${name}"]`)) el.textContent = value;
}

function buildRail() {
  const rail = $('#rail');
  rail.innerHTML = SCREENS.map(
    (s, i) => `
      <button class="rail-item" type="button" data-screen="${s.id}"
              ${s.id === state.screen ? 'aria-current="page"' : ''}>
        ${icon(s.icon)}
        <span>${s.label}</span>
      </button>
      ${i === 3 ? '<div class="rail__spacer"></div>' : ''}`,
  ).join('');

  rail.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-screen]');
    if (btn) go(btn.dataset.screen);
  });
}

/*
 * Screen modules are loaded on demand and cached.
 *
 * Dynamic import rather than nine static ones: the panel for a screen nobody
 * opens should not cost parse time at boot, and — more usefully during the
 * migration — a screen that fails to load leaves the rest of the app working
 * instead of taking the whole bundle down with it.
 */
const loaded = new Map();
let active = null;          // { module, ctx }

async function loadScreen(id) {
  if (loaded.has(id)) return loaded.get(id);
  const mod = await import(`./screens/${id}.js`);
  const screen = mod.default ?? mod;
  if (screen.id !== id) {
    console.warn(`screens/${id}.js khai báo id="${screen.id}"`);
  }
  loaded.set(id, screen);
  return screen;
}

function panelMessage(iconName, title, detail) {
  const body = $('#panel-body');
  body.replaceChildren();
  const box = document.createElement('div');
  box.className = 'empty';
  box.innerHTML = icon(iconName);           // literal, from our own sprite
  const p = document.createElement('p');
  p.textContent = title;
  if (detail) {
    p.append(document.createElement('br'));
    const span = document.createElement('span');
    span.className = 'dim';
    span.textContent = detail;              // may carry an error message
    p.append(span);
  }
  box.append(p);
  body.append(box);
}

async function go(id) {
  const entry = ALL_SCREENS.find((s) => s.id === id);
  if (!entry || state.screen === id) return;

  // Let the outgoing screen release its subscriptions before the next one
  // subscribes, or two screens briefly redraw the same panel.
  if (active) {
    try {
      active.module.unmount?.(active.ctx);
    } catch (err) {
      console.error(`unmount ${active.module.id} threw`, err);
    }
    active.ctx.dispose();
    active = null;
  }

  state.screen = id;
  // A fullscreen screen (the wizard) takes over the whole window: the design
  // draws it with no rail, no panel column and no map.
  document.body.classList.toggle('is-fullscreen', entry.chrome === 'fullscreen');
  for (const btn of $$('[data-screen]')) {
    // aria-current takes a token, not a boolean: toggleAttribute would set it
    // to the empty string, which assistive tech reads as "not current".
    if (btn.dataset.screen === id) btn.setAttribute('aria-current', 'page');
    else btn.removeAttribute('aria-current');
  }

  bind('panel-title', entry.title);
  bind('panel-subtitle', entry.subtitle);
  panelMessage(entry.icon, `Đang mở ${entry.title}…`);

  let screen;
  try {
    screen = await loadScreen(id);
  } catch (err) {
    console.error(err);
    panelMessage('alert-triangle', `Không nạp được màn “${entry.title}”.`,
                 String(err?.message ?? err));
    return;
  }
  if (state.screen !== id) return;           // user moved on while it loaded

  const ctx = makeContext({
    panel: $('#panel-body'), call: callData, bus, toast, go, icon,
    state, settings: state.settings, map: state.map,
  });
  $('#panel-body').replaceChildren();
  try {
    screen.mount(ctx);
    bind('panel-title', screen.title ?? entry.title);
    const sub = typeof screen.subtitle === 'function'
      ? screen.subtitle(ctx) : screen.subtitle;
    bind('panel-subtitle', sub ?? entry.subtitle);
  } catch (err) {
    console.error(`mount ${id} threw`, err);
    ctx.dispose();
    panelMessage('alert-triangle', `Màn “${entry.title}” lỗi khi dựng.`,
                 String(err?.message ?? err));
    return;
  }
  active = { module: screen, ctx };
  bus.emit('screen', id);

  try {
    await screen.refresh?.(ctx);
  } catch (err) {
    console.error(`refresh ${id} threw`, err);
    toast(String(err?.message ?? err), 'danger');
  }
}

/* ── map ─────────────────────────────────────────────────────────────────── */

/**
 * Bring up Leaflet over the stage.
 *
 * Failure here must not take the app with it: a window with a working panel
 * and a message where the map should be is usable; a blank window is not. So
 * the placeholder stays and says what happened.
 */
async function mountMap(tileUrl) {
  const host = $('#map');
  try {
    state.map = await createMap(host, {
      tileUrl: tileUrl || undefined,
      onClick: (lat, lon) => onMapClick(lat, lon),
      onWaypointDragend: (idx, lat, lon) => onWaypointDrag(idx, lat, lon),
      onViewChange: ({ scale }) => {
        // Thước tỉ lệ thật theo zoom — "200 km" của bản vẽ chỉ đúng ở một mức.
        if (!scale) return;
        const bar = $('.legend__bar');
        const label = $('.legend__scale .mono');
        if (bar) bar.style.width = `${scale.px}px`;
        if (label) label.textContent = scale.label;
      },
    });
    $('#map-placeholder')?.remove();
  } catch (err) {
    console.error('map', err);
    const ph = $('#map-placeholder');
    if (ph) {
      const p = ph.querySelector('p');
      if (p) {
        p.replaceChildren();
        p.textContent = 'Không mở được bản đồ.';
        p.append(document.createElement('br'));
        const span = document.createElement('span');
        span.className = 'dim';
        span.textContent = String(err?.message ?? err);
        p.append(span);
      }
    }
  }
}

/** A click on the map means different things per tool — that is the point of
 *  the three-way selector the design puts in the top-left corner. */
async function onMapClick(lat, lon) {
  try {
    if (state.measuring) {
      measureClick(lat, lon);
    } else if (state.tool === 'jump') {
      await callData('teleport', lat, lon);
      toast(`Đã nhảy tới ${lat.toFixed(5)}, ${lon.toFixed(5)}`, 'info', 3000);
    } else if (state.tool === 'draw') {
      const route = await callData('add_waypoint', lat, lon);
      state.map?.setWaypoints(route.waypoints);
      state.map?.setRoute(route.draw);
      bus.emit('route', route);
    }
  } catch (err) {
    toast(String(err?.message ?? err), 'danger');
  }
}

/**
 * Kéo một badge waypoint tới chỗ mới. Chỉ chạy SAU dragend — trong lúc kéo
 * không gọi API nào, nên không có request OSRM theo từng pixel; màn Tuyến
 * tự bám đường lại sau đó (một request cho cả cú kéo, debounce theo chữ ký).
 */
async function onWaypointDrag(idx, lat, lon) {
  try {
    const route = await callData('move_waypoint_coord', idx, lat, lon);
    state.map?.setWaypoints(route.waypoints);
    state.map?.setRoute(route.draw);
    bus.emit('route', { ...route, source: 'map-drag' });
  } catch (err) {
    // Trả badge về vị trí đã biết chắc bằng cách vẽ lại từ backend.
    try {
      const route = await callData('get_route');
      state.map?.setWaypoints(route.waypoints ?? []);
      state.map?.setRoute(route.draw ?? []);
    } catch { /* bỏ qua */ }
    toast(String(err?.message ?? err), 'danger');
  }
}

/* ── map tools ───────────────────────────────────────────────────────────── */

function wireMapTools() {
  const group = $('.map-tools');
  group.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-tool]');
    if (!btn) return;
    state.tool = btn.dataset.tool;
    for (const b of $$('[data-tool]', group)) {
      b.setAttribute('aria-checked', String(b === btn));
    }
    bus.emit('tool', state.tool);
    // "Tự do" không phải con trỏ bản đồ mà là một CHẾ ĐỘ có màn riêng
    // (joystick + phím) — thiết kế vào nó từ đây và từ action bar.
    if (state.tool === 'free') go('free');
  });
}

/* ── toasts ──────────────────────────────────────────────────────────────── */

const TOAST_ICON = { warn: 'alert-triangle', danger: 'alert-triangle',
                     info: 'info', live: 'check' };

/**
 * Show a transient message above the action bar.
 *
 * `text` is inserted as a text node, never as markup: these carry device and
 * network strings that come from outside the app (an OSRM error body, an adb
 * line, a filename), and none of that is trusted enough to parse as HTML.
 */
function toast(text, kind = 'info', ms = 6000) {
  const el = document.createElement('div');
  el.className = `toast toast--${kind}`;
  el.innerHTML = `${icon(TOAST_ICON[kind] ?? 'info')}<span class="grow"></span>
    <button class="toast__close" type="button" aria-label="Đóng">
      ${icon('x')}</button>`;
  $('.grow', el).textContent = text;
  $('.toast__close', el).addEventListener('click', () => el.remove());
  $('#toast-rail').append(el);
  if (ms) setTimeout(() => el.remove(), ms);
  return el;
}

/* ── run state ───────────────────────────────────────────────────────────── */

/*
 * One function owns which controls are enabled, keyed off the engine state
 * name Python already uses (core/models.py EngineState). Scattering
 * `disabled = true` across handlers is how a UI ends up offering Stop on an
 * idle engine.
 */
// `maps` gates the "Mở Maps kiểm tra" button: it needs a fix to point at, so
// it stays off until the engine has actually pushed one, and survives a pause
// (the position is still being held) but not a stop.
const RUN_UI = {
  idle:         { start: true,  pause: false, stop: false, hud: false, maps: false },
  starting:     { start: false, pause: false, stop: true,  hud: false, maps: false },
  running:      { start: false, pause: true,  stop: true,  hud: true,  maps: true },
  paused:       { start: false, pause: true,  stop: true,  hud: true,  maps: true },
  reconnecting: { start: false, pause: false, stop: true,  hud: true,  maps: true },
  stopping:     { start: false, pause: false, stop: false, hud: true,  maps: false },
  done:         { start: true,  pause: false, stop: false, hud: false, maps: false },
  error:        { start: true,  pause: false, stop: false, hud: false, maps: false },
};

let hudChipsAt = 0;

/** Chip chân HUD (nhiễu / nghỉ / địa hình) — đọc settings thật, không hardcode
 *  số của bản vẽ; chip nghỉ ẩn khi rest_s = 0 (đính chính §5). */
async function refreshHudChips() {
  const box = $('[data-bind="hud-chips"]');
  if (!box || !hasBackend()) return;
  if (performance.now() - hudChipsAt < 3000) return;  // applyEngineState gọi dày
  hudChipsAt = performance.now();
  try {
    const s = await callData('get_settings');
    // Cùng một object mà mọi ctx.settings đang trỏ vào — bồi tại chỗ,
    // không thay tham chiếu.
    if (s) Object.assign(state.settings, s);
  } catch { /* dùng snapshot đang có */ }
  const s = state.settings;
  box.replaceChildren();
  const chip = (text) => {
    const el = document.createElement('span');
    el.className = 'chip';
    el.textContent = text;
    box.append(el);
  };
  chip(`Nhiễu ${fmt.num(s.noise_m ?? 0, 1)} m`);
  if (Number(s.rest_s) > 0) chip(`Nghỉ ${fmt.num(s.rest_s)} s/điểm`);
  if (s.terrain) chip('Địa hình thật');
}

function applyEngineState(name) {
  const ui = RUN_UI[name] ?? RUN_UI.idle;
  state.engine = name;
  $('[data-act="start-route"]').disabled = !ui.start;
  $('[data-act="pause"]').disabled = !ui.pause;
  $('[data-act="stop"]').disabled = !ui.stop;
  $('[data-act="hold-exit"]').disabled = !ui.stop;
  const maps = $('[data-act="check-maps"]');
  if (maps) maps.disabled = !ui.maps;
  const resume = $('[data-act="resume-run"]');
  if (resume) resume.disabled = ui.stop || !state.resume;
  $('#hud').classList.toggle('hidden', !ui.hud);
  $('#run-progress').classList.toggle('hidden', !ui.hud);
  if (ui.hud) void refreshHudChips();

  // The pause button doubles as resume, so its label follows the state. The
  // text lives in a dedicated span rather than a bare text node — walking to
  // `lastChild` breaks the moment anyone adds whitespace to the markup.
  const pauseLabel = $('[data-act="pause"] .btn__label');
  if (pauseLabel) {
    pauseLabel.textContent = name === 'paused' ? 'Tiếp tục' : 'Tạm dừng';
  }
}

function wireActions() {
  $('#actionbar').addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-act]');
    if (!btn) return;
    const act = btn.dataset.act;
    if (act === 'free-mode') {
      // Vào MÀN tự do rồi mới bắt đầu phiên ở đó (màn tự lo điều kiện thiết
      // bị) — gọi start_free từ đây là nổ engine sau lưng một panel khác.
      go('free');
      return;
    }
    if (!hasBackend()) {
      toast(`“${btn.textContent.trim()}” sẽ hoạt động sau giai đoạn 2 ` +
            '(cầu nối Python).', 'info', 4000);
      return;
    }
    try {
      const method = {
        'start-route': 'start_route', pause: 'pause_run', stop: 'stop_run',
        'hold-exit': 'hold_and_exit', 'resume-run': 'resume_run',
        'open-logs': 'open_logs', 'check-maps': 'open_maps_check',
      }[act];
      await call(method);
      if (act === 'start-route' || act === 'stop') {
        state.resume = null;
        $('[data-act="resume-run"]')?.classList.add('hidden');
      }
      if (act === 'resume-run') {
        state.resume = null;
        btn.classList.add('hidden');
        go('route');
      }
    } catch (err) {
      toast(String(err.message ?? err), 'danger');
    }
  });
}

/* ── window controls ─────────────────────────────────────────────────────── */

function wireMapControls() {
  for (const btn of $$('[data-map]')) {
    btn.addEventListener('click', () => {
      const map = state.map;
      if (!map) return;
      ({
        'zoom-in': () => map.zoomIn(),
        'zoom-out': () => map.zoomOut(),
        locate: () => map.locate(),
        layers: () => toast('Chưa có lớp bản đồ khác.', 'info', 3000),
        measure: () => beginMeasure(),
      })[btn.dataset.map]?.();
    });
  }
}

function beginMeasure() {
  const leaf = state.map?.leaflet;
  if (!leaf?.map || !leaf?.L) return;
  if (state.measureLayer) leaf.map.removeLayer(state.measureLayer);
  state.measureLayer = leaf.L.layerGroup().addTo(leaf.map);
  state.measurePoints = [];
  state.measuring = true;
  toast('Bấm điểm đầu rồi bấm điểm cuối để đo khoảng cách.', 'info', 4500);
}

function measureClick(lat, lon) {
  const leaf = state.map?.leaflet;
  if (!leaf?.map || !leaf?.L || !state.measureLayer) return;
  const point = [lat, lon];
  state.measurePoints.push(point);
  leaf.L.circleMarker(point, {
    radius: 5, color: '#4FC3F7', weight: 2,
    fillColor: '#0A0C0F', fillOpacity: 1, interactive: false,
  }).addTo(state.measureLayer);
  if (state.measurePoints.length === 1) {
    toast('Đã chấm điểm đầu — bấm điểm cuối.', 'info', 3000);
    return;
  }
  const [a, b] = state.measurePoints;
  leaf.L.polyline([a, b], {
    color: '#4FC3F7', weight: 2, dashArray: '7 7', interactive: false,
  }).addTo(state.measureLayer);
  const meters = mapDistance(a, b);
  leaf.L.tooltip({
    permanent: true, direction: 'center', className: 'bs-measure-label',
  }).setLatLng([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2])
    .setContent(fmt.distance(meters)).addTo(state.measureLayer);
  state.measuring = false;
  toast(`Khoảng cách thẳng: ${fmt.distance(meters)}.`, 'live', 4500);
}

function mapDistance(a, b) {
  const rad = Math.PI / 180;
  const p1 = a[0] * rad;
  const p2 = b[0] * rad;
  const dp = (b[0] - a[0]) * rad;
  const dl = (b[1] - a[1]) * rad;
  const h = Math.sin(dp / 2) ** 2
    + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2;
  return 6371000 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(1 - h));
}

function wireWindow() {
  for (const btn of $$('[data-window]')) {
    btn.addEventListener('click', () => {
      if (!hasBackend()) return;
      call({ minimize: 'window_minimize', maximize: 'window_toggle_max',
             close: 'window_close' }[btn.dataset.window]);
    });
  }
  // Pill thiết bị là lối tắt hiển thị từ mọi màn — bấm là về màn Thiết bị.
  $('#device-pill').addEventListener('click', () => go('device'));
}

/* ── tìm nhanh (Ctrl K) ──────────────────────────────────────────────────── */

function wireSearch() {
  const field = $('#quick-search-field');
  const list = $('#quick-search-list');
  let seq = 0;          // đánh số lượt hỏi: kết quả cũ về muộn thì vứt
  let timer = 0;

  const close = () => {
    list.classList.add('hidden');
    list.replaceChildren();
  };

  const show = (results) => {
    list.replaceChildren();
    if (!results.length) {
      const empty = document.createElement('div');
      empty.className = 'quick-search__empty';
      empty.textContent = 'Không thấy địa điểm nào.';
      list.append(empty);
    }
    for (const r of results.slice(0, 8)) {
      const row = document.createElement('button');
      row.type = 'button';
      row.className = 'quick-search__item';
      const name = document.createElement('span');
      name.className = 'quick-search__name';
      name.textContent = r.name;               // dữ liệu ngoài → textContent
      const meta = document.createElement('span');
      meta.className = 'quick-search__meta';
      meta.textContent = r.meta || '';
      row.append(name, meta);
      row.addEventListener('click', () => {
        state.map?.center(r.lat, r.lon, 13);
        close();
        field.blur();
        toast(`Đã tới ${r.name}.`, 'info', 2500);
      });
      list.append(row);
    }
    list.classList.remove('hidden');
  };

  const search = async () => {
    const q = field.value.trim();
    if (q.length < 2) { close(); return; }
    const mine = ++seq;
    try {
      const data = await callData('search_place', q);
      // Người dùng đã gõ tiếp hoặc rời ô — kết quả này hết giá trị.
      if (mine !== seq || document.activeElement !== field) return;
      show(data?.results ?? []);
    } catch (err) {
      if (mine === seq) close();
      console.error('search_place', err);
    }
  };

  field.addEventListener('input', () => {
    clearTimeout(timer);
    // Gõ xong hãy hỏi: nguồn dự phòng là Nominatim, nơi có rate limit thật.
    timer = setTimeout(search, 250);
  });
  field.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { clearTimeout(timer); search(); }
    if (e.key === 'Escape') close();
  });
  // Trễ một nhịp để cú click vào dòng kết quả kịp chạy trước khi danh sách đóng.
  field.addEventListener('blur', () => setTimeout(close, 150));
}

/* ── keyboard ────────────────────────────────────────────────────────────── */

function wireKeys() {
  // A desktop app, not a browser tab: WebView2's own chrome must stay out of
  // reach. Reload is the dangerous one — F5 mid-trip drops every bus
  // subscription while the engine keeps running, leaving a fresh UI that
  // believes nothing is happening. The context menu goes too, except over
  // text fields where "Dán" is genuinely useful.
  document.addEventListener('contextmenu', (e) => {
    const t = e.target;
    const editable = t instanceof HTMLInputElement
      || t instanceof HTMLTextAreaElement
      || (t instanceof HTMLElement && t.isContentEditable);
    if (!editable) e.preventDefault();
  });

  document.addEventListener('keydown', (e) => {
    const key = e.key.toLowerCase();
    // F5 / Ctrl-R / Ctrl-Shift-R reload; Ctrl-P opens WebView2's print dialog.
    if (e.key === 'F5' || ((e.ctrlKey || e.metaKey) && (key === 'r' || key === 'p'))) {
      e.preventDefault();
      return;
    }
    // Ctrl/Cmd-K focuses quick search, as the design's kbd chip promises.
    if ((e.ctrlKey || e.metaKey) && key === 'k') {
      e.preventDefault();
      $('#quick-search-field').focus();
      $('#quick-search-field').select();
      return;
    }
    if (e.key === 'Escape' && state.measuring) {
      const leaf = state.map?.leaflet;
      if (leaf?.map && state.measureLayer) leaf.map.removeLayer(state.measureLayer);
      state.measureLayer = null;
      state.measurePoints = [];
      state.measuring = false;
      toast('Đã hủy đo khoảng cách.', 'info', 2500);
      return;
    }
    if (e.key === 'Escape' && document.activeElement === $('#quick-search-field')) {
      $('#quick-search-field').blur();
    }
  });
}

/* ── engine events from Python ───────────────────────────────────────────── */

function wireBus() {
  bus.on('state', (payload) => applyEngineState(payload?.state ?? 'idle'));

  const fixTimes = [];
  bus.on('fix', (fix) => {
    if (!fix) return;
    state.lastFix = { ...fix };
    state.map?.setPosition(fix.lat, fix.lon, fix.bearing, fix.accuracy);
    bind('hud-coord', fmt.coord(fix.lat, fix.lon));
    bind('hud-speed', fmt.speed(fix.speed));
    bind('hud-alt', fmt.altitude(fix.altitude));
    bind('hud-bearing', fmt.bearing(fix.bearing));
    // Nhịp gửi đo ở phía nhận: số fix trong 2 giây gần nhất chia đôi. Không có
    // API đếm gói, nhưng mỗi fix LÀ một gói đã bơm — con số này là thật.
    const now = performance.now();
    fixTimes.push(now);
    while (fixTimes.length && now - fixTimes[0] > 2000) fixTimes.shift();
    bind('hud-rate', `${Math.max(1, Math.round(fixTimes.length / 2))} gói/giây`);
  });

  bus.on('progress', (p) => {
    if (!p) return;
    // Nguồn bù cho trạng thái engine: bước STARTING→RUNNING đi qua _set_state
    // im lặng phía Python (không có sự kiện 'state' nào), nhưng mỗi fix kèm
    // một progress mang meta['state'] — thiếu nhánh này thì action bar kẹt ở
    // cấu hình 'starting' suốt chuyến: Tạm dừng disabled, HUD ẩn.
    if (p.state && RUN_UI[p.state] && p.state !== state.engine) {
      applyEngineState(p.state);
    }
    bind('progress-pct', `${Math.round(p.pct ?? 0)}%`);
    bind('progress-eta', p.eta_s ? fmt.duration(p.eta_s) : '—');
    // "1.808 / 3.412 km" — sinh từ số liệu, không có trường detail nào từ Python.
    const restLabel = p.rest_reason === 'sleep' ? 'đang ngủ'
      : p.rest_reason === 'break' ? 'đang nghỉ dọc đường'
        : p.resting ? 'đang nghỉ tại điểm dừng' : '';
    const restDetail = restLabel
      ? `${restLabel}${p.rest_left_s ? ` ${fmt.duration(p.rest_left_s)}` : ''}` : '';
    const restTail = restDetail ? ` · ${restDetail}` : '';
    const detail = p.length_m
      ? `${fmt.distance(p.traveled_m)} / ${fmt.distance(p.length_m)}${restTail}`
      : (restDetail || '—');
    bind('progress-detail', detail);
    const fill = $('[data-bind="progress-fill"]');
    if (fill) fill.style.width = `${p.pct ?? 0}%`;
  });

  bus.on('toast', (t) => t && toast(t.text, t.kind ?? 'info'));

  bus.on('device', paintDevice);
}

function paintDevice(d) {
  bind('device-name', d?.name ?? 'Chưa có thiết bị');
  bind('device-meta', d?.meta ?? 'Bấm để chọn');
  const dot = $('[data-bind="device-state"]');
  if (dot) dot.dataset.state = d?.state ?? '';
}

/* ── boot ────────────────────────────────────────────────────────────────── */

/*
 * Dựng phần dữ liệu của trang từ backend. Tách khỏi boot() và có retry vì
 * get_boot_state là MÓNG của cả trang (settings, bản đồ, engine state) — một
 * lần trượt lúc bridge còn ấm máy từng giết bản đồ cả phiên mà không một chữ
 * lỗi nào: `if (boot)` lặng lẽ bỏ qua và placeholder "giai đoạn 3" ở lại mãi.
 */
let booted = false;

async function initFromBackend() {
  if (booted || !hasBackend()) return;
  let boot = null;
  for (let attempt = 0; attempt < 3 && !boot; attempt += 1) {
    try {
      boot = await callData('get_boot_state');
    } catch (err) {
      console.error('get_boot_state', err);
    }
    if (!boot) await new Promise((r) => setTimeout(r, 700));
  }
  if (!boot) {
    toast('Không lấy được trạng thái khởi động — bản đồ không mở được. '
          + 'Đóng app mở lại giúp mình.', 'danger', 10000);
    return;
  }
  booted = true;
  state.settings = boot.settings ?? {};
  state.counts = boot.counts ?? {};
  state.resume = boot.resume ?? null;
  state.lastFix = boot.resume?.last_fix ?? state.lastFix;
  paintDevice(boot.device ?? null);
  const resume = $('[data-act="resume-run"]');
  if (resume) resume.classList.toggle('hidden', !state.resume);
  bind('version', boot.version ?? '');
  applyEngineState(boot.engine ?? 'idle');
  await mountMap(boot.tile_url);
}

async function boot() {
  installIcons();
  buildRail();
  wireMapTools();
  wireActions();
  wireMapControls();
  wireWindow();
  wireSearch();
  wireKeys();
  wireBus();
  applyEngineState('idle');

  // Nothing below may run before the bridge exists — see waitForBackend.
  // 15 giây thay vì 8: WebView2 khởi động lạnh (hoặc kèm debugger) inject api
  // muộn hơn hẳn, và giá của chờ thêm chỉ là vài giây ở đúng cái máy chậm đó.
  const online = await waitForBackend(15000);
  if (online) await initFromBackend();
  // Bridge vẫn có thể tới MUỘN hơn cả thời hạn chờ. Khi nó tới, dựng nốt phần
  // dữ liệu thay vì để cả phiên chạy như bản xem trước không backend.
  window.addEventListener('pywebviewready', () => { void initFromBackend(); });

  // A first run opens the wizard instead of the route screen — the design
  // makes it a full-screen step-by-step, not something to discover later.
  const first = state.settings.wizard_done === false;
  const start = first ? 'wizard' : state.screen;
  state.screen = null;              // force go() past its no-op guard
  await go(start);

  if (!online) {
    toast('Đang xem khung giao diện — không có cầu nối Python. '
          + 'Mọi thao tác sẽ không có tác dụng.', 'warn', 8000);
  }
}

document.addEventListener('DOMContentLoaded', boot);

export { bus, call, callData, toast, SCREENS, EXTRA_SCREENS, ALL_SCREENS };
