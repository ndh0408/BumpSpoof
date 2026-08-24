/*
 * free.js — màn "Chế độ tự do" (05).
 *
 * Panel: phiên + vị trí hiện tại + tốc độ đi + nhảy tới + nhiễu GPS + phím tắt
 * + ghi chú, đúng thứ tự spec 05. Khối "phiên" ở đầu panel lặp lại nút vào chế
 * độ của action bar (`data-act="free-mode"` trong index.html) nhưng bật/tắt
 * theo đúng bảng đính chính §4 — nút của shell không ai quản lý trạng thái —
 * và giữ nút "Chuyển sang chạy tuyến" (đính chính §7: stop rồi go).
 * Joystick là floating card screen-owned trên #map, gỡ ở unmount.
 *
 * Ràng buộc chính:
 * - joystick(heading, magnitude) gửi ~4 Hz CHỈ khi có input và vector đổi;
 *   đứng yên gửi magnitude 0 đúng MỘT lần. Không setInterval gọi Api.
 * - Shift ×3: bridge chưa có boost, nên bàn phím đi ở 1/3 tầm kéo và Shift đẩy
 *   magnitude lên 1.0 — đúng tỉ lệ ×3 trong API hiện có.
 * - Breadcrumb "đường đã đi" bồi client-side từ sự kiện `fix`, vẽ bằng
 *   ctx.map.setProgress, giới hạn số điểm giữ lại; quãng đường "Đã đi …" cộng
 *   từ chính vệt đó vì `traveled_m` của engine chỉ đếm ở chế độ chạy tuyến.
 * - Trạng thái engine đọc từ CẢ `state` lẫn `progress.state`: bridge chỉ phát
 *   `state` lúc khởi động / lỗi / dừng, nên nghe mỗi sự kiện đó thì màn kẹt ở
 *   'starting' suốt phiên (joystick không bấm được, chuỗi trạng thái sai).
 * - "Tốc độ đi" dùng setting riêng `free_speed_kmh`, không ghi đè tốc độ
 *   chạy tuyến của màn Mô phỏng.
 * - "Gần: …" chưa có API tra ngược — tính điểm gần nhất trong 320 địa điểm
 *   (list_places) ngay trên client, không bịa method Python.
 */

export default {
  id: 'free',
  title: 'Chế độ tự do',
  subtitle: 'Đứng một chỗ rồi kéo joystick hoặc bấm phím mũi tên',
  mount,
  refresh,
  unmount,
};

/* Bốn profile điều khiển riêng tốc độ tự do; không đụng speed_kmh của tuyến. */
const PROFILES = [
  { label: 'Đi bộ', kmh: 5 },
  { label: 'Xe đạp', kmh: 15 },
  { label: 'Xe máy', kmh: 40 },
  { label: 'Ô tô', kmh: 60 },
];

const SHORTCUTS = [
  ['↑ / W', 'Đi tới'],
  ['↓ / S', 'Lùi lại'],
  ['← →', 'Rẽ trái · rẽ phải'],
  ['Shift', 'Giữ để chạy nhanh ×3'],
  ['Space', 'Đứng lại tại chỗ'],
  ['Ctrl K', 'Tìm địa điểm'],
];

const KEYMAP = {
  KeyW: 'up', ArrowUp: 'up',
  KeyS: 'down', ArrowDown: 'down',
  KeyA: 'left', ArrowLeft: 'left',
  KeyD: 'right', ArrowRight: 'right',
};

const MAX_PULL = 66;        // bán kính pad 95 − bán kính núm 29, theo bản vẽ
const SEND_MS = 250;        // ~4 Hz — nhịp spec yêu cầu khi có input
const ROT_DEG_S = 120;      // tốc độ xoay hướng khi giữ ← / →
const KB_WALK = 1 / 3;      // bàn phím thường = 1/3 profile; Shift = 1.0 (×3)
const TRAIL_MAX = 1200;     // trần số điểm breadcrumb giữ trên map
const TRAIL_MIN_M = 1.5;    // dưới mức này coi như đứng yên, không bồi vệt
const TRAIL_BREAK_M = 400;  // nhảy xa hơn = teleport, cắt vệt thay vì nối
const NEAR_RECHECK_M = 200; // dịch quá mức này mới tính lại "Gần: …"

/* Tên trạng thái hợp lệ (core/models.py EngineState, khớp RUN_UI của app.js).
   Lọc qua tập này trước khi tin `progress.state` — một tên lạ mà lọt vào
   applyRun sẽ khoá nút và in nhầm chuỗi trạng thái. */
const ENGINE_STATES = new Set([
  'idle', 'starting', 'running', 'paused',
  'reconnecting', 'stopping', 'done', 'error',
]);

/** Trạng thái sống của màn — tạo ở mount, huỷ ở unmount. */
let ui = null;

/* ── mount ──────────────────────────────────────────────────────────────── */

function mount(ctx) {
  ui = {
    ctx,
    fmt: ctx.fmt,
    els: {},
    places: [],                 // 320 địa điểm, nạp ở refresh
    trail: [],
    lastFix: ctx.state?.lastFix ? { ...ctx.state.lastFix } : null,
    nearAt: null,
    traveled: 0,
    lastFixTs: 0,   // mốc performance.now() của fix trước — tích phân quãng đường
    engine: ctx.state?.engine ?? 'idle',
    detail: '',
    // Đính chính §4: "Chạy" chỉ bật khi engine rảnh VÀ đã có thiết bị.
    hasDevice: Boolean(ctx.settings?.device),
    prevTool: null,
    profile: PROFILES[0],
    noise: Number(ctx.settings?.noise_m ?? 4),
    heading: 0,                 // 0° = Bắc, giữ giữa các lần bấm phím
    keys: { up: false, down: false, left: false, right: false, boost: false },
    drag: { active: false, heading: 0, mag: 0 },
    raf: 0,
    lastTs: 0,
    sent: { h: 0, m: 0, t: 0 },
    idleSent: true,             // magnitude 0 chỉ được gửi MỘT lần
    joyErrToasted: false,       // chống spam toast ở nhịp 4 Hz
    onKeyDown: null,
    onKeyUp: null,
    onBlur: null,
  };

  buildPanel(ctx);
  buildJoystick(ctx);
  wireKeys();
  takeMapTool(ctx);

  applySettings(ctx.settings || {});
  applyRun(ui.engine, '');

  ctx.on('fix', onFix);
  ctx.on('progress', onProgress);
  ctx.on('state', (s) => {
    if (ui) applyRun(s?.state ?? 'idle', s?.detail ?? '');
  });
  // Chọn máy ở màn Thiết bị trong lúc đang mở màn này thì nút vào phiên phải
  // sáng lên ngay — `ctx.settings` là ảnh chụp lúc boot, không tự cập nhật.
  ctx.on('device', (d) => {
    if (!ui) return;
    ui.hasDevice = Boolean(d);
    repaintRun();
  });
}

/* ── công cụ con trỏ bản đồ ─────────────────────────────────────────────────
 *
 * Tool là việc của UI, không có API (đính chính §1). Shell mặc định "Chấm
 * tuyến", nghĩa là mỗi cú bấm lên bản đồ trong lúc đi tự do lại chấm thêm một
 * waypoint vào tuyến của màn 02. Spec 05 vẽ tool "Tự do" đang chọn, nên màn
 * này mượn tool lúc mount và trả lại đúng tool cũ lúc unmount. Bấm chính nút
 * của shell để `state.tool`, `aria-checked` và sự kiện `tool` đi cùng một
 * đường thay vì đặt tay ba chỗ.
 */

function mapToolButton(id) {
  return document.querySelector(`.map-tools [data-tool="${id}"]`);
}

function takeMapTool(ctx) {
  const freeBtn = mapToolButton('free');
  if (!freeBtn) return;
  const current = document.querySelector('.map-tools [data-tool][aria-checked="true"]');
  ui.prevTool = current?.dataset.tool ?? ctx.state?.tool ?? null;
  if (ui.prevTool !== 'free') freeBtn.click();
  else ui.prevTool = null;
}

function releaseMapTool() {
  if (!ui?.prevTool) return;
  mapToolButton(ui.prevTool)?.click();
  ui.prevTool = null;
}

/* ── refresh: mọi lời gọi dữ liệu nằm đây, không nằm trong mount ────────── */

async function refresh(ctx) {
  if (!ui) return;
  // Danh tính, không phải truthiness: rời màn rồi quay lại trong lúc
  // list_places (320 mục) còn treo thì `ui` đã là object của lần mount MỚI, và
  // `if (ui)` vẫn lọt — promise cũ sẽ ghi đè state của lần mount mới.
  const mine = ui;
  try {
    const settings = await ctx.call('get_settings');
    if (ui !== mine) return;
    if (settings) applySettings(settings);
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
  if (ui === mine && !ui.places.length) {
    try {
      // Nạp trọn 320 địa điểm một lần để tính "Gần: …" ngay trên client —
      // bridge chưa có API tra ngược toạ độ.
      const data = await ctx.call('list_places', '', '', 400);
      if (ui !== mine) return;
      ui.places = (data?.places ?? [])
        .filter((p) => Number.isFinite(p.lat) && Number.isFinite(p.lon))
        .map((p) => ({ name: p.name, lat: p.lat, lon: p.lon }));
      updateNear(true);
    } catch (err) {
      ctx.toast(err.message, 'danger');
    }
  }
}

/* ── unmount: trả lại mọi thứ đã chiếm ──────────────────────────────────── */

function unmount(ctx) {
  if (!ui) return;
  document.removeEventListener('keydown', ui.onKeyDown);
  document.removeEventListener('keyup', ui.onKeyUp);
  window.removeEventListener('blur', ui.onBlur);
  if (ui.raf) cancelAnimationFrame(ui.raf);
  // Rời màn khi đang đi: chốt vector về 0 kẻo engine giữ hướng cũ đi mãi.
  if (!ui.idleSent) {
    ctx.call('joystick', ui.sent.h, 0).catch(() => {});
  }
  ui.els.joy?.remove();
  document.body.classList.remove('free-mode-on');   // trả lại chú giải bản đồ
  releaseMapTool();
  ctx.map?.setProgress([]);     // vệt tự do là của màn này, không để lại
  ui = null;
}

/* ── dựng panel ─────────────────────────────────────────────────────────── */

function buildPanel(ctx) {
  const els = ui.els;

  // Khối phiên — thêm ngoài spec: action bar thuộc shell nên nút vào phiên và
  // "Chuyển sang chạy tuyến" (đính chính §7: stop rồi go) phải sống trong panel.
  const session = ctx.el(`
    <div class="free-card">
      <p class="free-status" data-f="status">—</p>
      <p class="free-trip mono" data-f="trip" hidden></p>
      <button class="btn btn--go btn--block" type="button" data-f="start">
        ${ctx.icon('play', 'btn__icon')}Bắt đầu đi tự do
      </button>
      <button class="btn btn--block" type="button" data-f="to-route">
        ${ctx.icon('route', 'btn__icon')}Chuyển sang chạy tuyến
      </button>
      <button class="btn btn--primary btn--block" type="button" data-f="journey">
        ${ctx.icon('map-pin', 'btn__icon')}Du hành tự động xuyên Việt
      </button>
      <p class="free-hint">Bắt đầu từ tọa độ hiện tại, tự sinh lưới phủ bản đồ
        (không dùng danh sách địa chỉ), bám đường thật, nghỉ 15 phút mỗi 2 giờ
        và ngủ 8 giờ sau mỗi 8 giờ đi.</p>
    </div>`);

  // 1. VỊ TRÍ HIỆN TẠI
  const position = ctx.el(`
    <div class="free-card">
      <p class="free-card__label">Vị trí hiện tại</p>
      <p class="free-coord mono" data-f="coord">—</p>
      <p class="free-near">${ctx.icon('map-pin')}<span class="grow">Gần: <span data-f="near">—</span></span></p>
      <div class="row">
        <button class="btn grow" type="button" data-f="copy">
          ${ctx.icon('copy', 'btn__icon')}Sao chép
        </button>
        <button class="btn grow" type="button" data-f="fav">
          ${ctx.icon('star', 'btn__icon')}Lưu yêu thích
        </button>
      </div>
    </div>`);

  // 2. TỐC ĐỘ ĐI — segmented 4 profile, hiển thị mức đang lưu nhưng DISABLED:
  // chế độ tự do đi bằng engine.walk_speed (1,3 m/s cố định) và không có API
  // nào đổi nó, còn speed_kmh là cài đặt dùng chung với chạy tuyến. Đính chính
  // §1: thiếu API thì dựng nút disabled kèm ghi chú, không giả vờ có.
  const speed = ctx.el(`
    <section class="section">
      <p class="section-label">Tốc độ đi</p>
      <div class="segment segment--block" role="radiogroup" aria-label="Tốc độ đi" data-f="profiles">
        ${PROFILES.map((p) => `
          <button class="segment__option" type="button" role="radio"
                  aria-selected="false" data-kmh="${p.kmh}">${p.label}</button>`).join('')}
      </div>
      <p class="free-hint">Joystick kéo càng xa thì càng nhanh, tối đa bằng
        profile đã chọn. Bàn phím thường đi ⅓ tốc độ, giữ Shift để đạt 100%.</p>
    </section>`);

  // 3. NHẢY TỚI
  const jump = ctx.el(`
    <section class="section">
      <p class="section-label">Nhảy tới</p>
      <div class="row">
        <label class="input input--mono grow" data-f="jump-wrap">
          ${ctx.icon('crosshair', 'input__icon')}
          <input class="input__field" data-f="jump-input" type="text"
                 placeholder="16.06718, 108.22415" autocomplete="off" spellcheck="false">
        </label>
        <button class="btn btn--primary" type="button" data-f="jump">
          ${ctx.icon('zap', 'btn__icon')}Nhảy
        </button>
      </div>
      <p class="free-hint">Hoặc chọn công cụ “Nhảy tới” rồi bấm thẳng lên bản đồ.</p>
    </section>`);

  // 4. NHIỄU GPS — hàng tự dựng theo spec (không SectionLabel), 0–20 m bước
  // 0,5 theo đính chính §9; không hint, không nhãn min/max trên màn này.
  const noise = ctx.el(`
    <section class="slider">
      <div class="slider__head">
        <span class="free-noise-label">Nhiễu GPS</span>
        <span class="slider__value" data-f="noise-val">—</span>
      </div>
      <input class="slider__input" type="range" min="0" max="20" step="0.5"
             aria-label="Nhiễu GPS" data-f="noise">
    </section>`);

  // 5. PHÍM TẮT
  const keys = ctx.el(`
    <section class="section">
      <p class="section-label">Phím tắt</p>
      <div class="free-keys">
        ${SHORTCUTS.map(([key, desc]) => `
          <div class="free-key-row">
            <kbd class="kbd free-kbd">${key}</kbd>
            <span class="free-key-desc">${desc}</span>
          </div>`).join('')}
      </div>
    </section>`);

  // 6. Ghi chú
  const note = ctx.el(`
    <div class="note">
      ${ctx.icon('info', 'note__icon')}
      <span>Chế độ tự do không cần tuyến. Bấm Dừng để trả lại GPS thật cho máy.</span>
    </div>`);

  ctx.panel.append(session, position, speed, jump, noise, keys, note);

  els.status = session.querySelector('[data-f="status"]');
  els.trip = session.querySelector('[data-f="trip"]');
  els.start = session.querySelector('[data-f="start"]');
  els.toRoute = session.querySelector('[data-f="to-route"]');
  els.journey = session.querySelector('[data-f="journey"]');
  els.coord = position.querySelector('[data-f="coord"]');
  els.near = position.querySelector('[data-f="near"]');
  els.copy = position.querySelector('[data-f="copy"]');
  els.fav = position.querySelector('[data-f="fav"]');
  els.profiles = speed.querySelector('[data-f="profiles"]');
  els.jumpWrap = jump.querySelector('[data-f="jump-wrap"]');
  els.jumpInput = jump.querySelector('[data-f="jump-input"]');
  els.jumpBtn = jump.querySelector('[data-f="jump"]');
  els.noiseVal = noise.querySelector('[data-f="noise-val"]');
  els.noise = noise.querySelector('[data-f="noise"]');

  els.start.addEventListener('click', () => startFree(ctx));
  els.toRoute.addEventListener('click', () => switchToRoute(ctx));
  els.journey.addEventListener('click', () => startJourney(ctx));
  els.profiles.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-kmh]');
    if (btn) void pickProfile(ctx, Number(btn.dataset.kmh));
  });
  els.copy.addEventListener('click', () => copyCoord(ctx));
  els.fav.addEventListener('click', () => saveFavourite(ctx));
  els.jumpBtn.addEventListener('click', () => doJump(ctx));
  els.jumpInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') doJump(ctx);
  });

  els.noise.addEventListener('input', () => paintNoise(Number(els.noise.value)));
  els.noise.addEventListener('change', async () => {
    const value = Number(els.noise.value);
    try {
      await ctx.call('set_settings', { noise_m: value });
    } catch (err) {
      ctx.toast(err.message, 'danger');
    }
    if (ui && ui.engine === 'running') repaintRun();
  });
}

/* ── joystick: floating card screen-owned trên map ──────────────────────── */

function buildJoystick(ctx) {
  const stage = document.getElementById('map');
  if (!stage) return;                         // fullscreen takeover: không có map

  const joy = ctx.el(`
    <div class="floater free-joy">
      <p class="free-joy__title">Đi bộ tự do</p>
      <div class="free-joy__pad" data-f="pad">
        <span class="free-joy__chev free-joy__chev--n">${ctx.icon('chevron-down')}</span>
        <span class="free-joy__chev free-joy__chev--e">${ctx.icon('chevron-down')}</span>
        <span class="free-joy__chev free-joy__chev--s">${ctx.icon('chevron-down')}</span>
        <span class="free-joy__chev free-joy__chev--w">${ctx.icon('chevron-down')}</span>
        <div class="free-joy__knob" data-f="knob">${ctx.icon('move')}</div>
      </div>
      <p class="free-joy__hint">← ↑ → ↓ · WASD · Shift để chạy</p>
    </div>`);
  stage.append(joy);
  // Joystick (240×270, cách đáy 40) đứng đúng chỗ .legend đang chiếm ở góc
  // dưới–phải; bản vẽ 05 không có chú giải nên nhường chỗ trong lúc ở màn này.
  document.body.classList.add('free-mode-on');

  const els = ui.els;
  els.joy = joy;
  els.pad = joy.querySelector('[data-f="pad"]');
  els.knob = joy.querySelector('[data-f="knob"]');

  els.pad.addEventListener('pointerdown', (e) => {
    if (!ui) return;
    e.preventDefault();
    els.pad.setPointerCapture(e.pointerId);
    ui.drag.active = true;
    els.knob.classList.add('free-joy__knob--live');   // kéo tay thì bỏ transition
    updateDrag(e);
    ensureLoop();
  });
  els.pad.addEventListener('pointermove', (e) => {
    if (ui?.drag.active) updateDrag(e);
  });
  const release = () => {
    if (!ui) return;
    ui.drag.active = false;
    ui.els.knob?.classList.remove('free-joy__knob--live');
  };
  els.pad.addEventListener('pointerup', release);
  els.pad.addEventListener('pointercancel', release);
}

function updateDrag(e) {
  const rect = ui.els.pad.getBoundingClientRect();
  const dx = e.clientX - (rect.left + rect.width / 2);
  const dy = e.clientY - (rect.top + rect.height / 2);
  const dist = Math.hypot(dx, dy);
  const mag = Math.min(1, dist / MAX_PULL);
  // 0° = Bắc, quay theo chiều kim đồng hồ — đúng hệ bearing của engine.
  ui.drag.heading = norm((Math.atan2(dx, -dy) * 180) / Math.PI);
  ui.drag.mag = mag < 0.04 ? 0 : mag;         // vùng chết nhỏ chống rung chuột
}

/* ── bàn phím toàn cửa sổ — gắn ở mount, PHẢI gỡ ở unmount ─────────────── */

function wireKeys() {
  ui.onKeyDown = (e) => {
    if (!ui || isTyping(e.target)) return;
    if (e.key === 'Shift') {
      ui.keys.boost = true;                   // đổi magnitude ở tick kế tiếp
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey) return;   // nhường Ctrl K cho shell
    if (e.code === 'Space') {
      e.preventDefault();
      ui.keys.up = ui.keys.down = ui.keys.left = ui.keys.right = false;
      pushVector(ui.heading, 0);              // đứng lại: gửi 0 đúng một lần
      paintKnob(ui.heading, 0);
      return;
    }
    const k = KEYMAP[e.code];
    if (!k) return;
    e.preventDefault();
    if (e.repeat) return;                     // trạng thái giữ phím đã đủ
    ui.keys[k] = true;
    ensureLoop();
  };
  ui.onKeyUp = (e) => {
    if (!ui) return;
    if (e.key === 'Shift') {
      ui.keys.boost = false;
      return;
    }
    const k = KEYMAP[e.code];
    if (k) ui.keys[k] = false;
  };
  // Mất focus cửa sổ = coi như nhả hết phím, kẻo "kẹt W" đi mãi không dừng.
  ui.onBlur = () => {
    if (!ui) return;
    ui.keys.up = ui.keys.down = ui.keys.left = ui.keys.right = false;
    ui.keys.boost = false;
    ui.drag.active = false;
    pushVector(ui.heading, 0);
    paintKnob(ui.heading, 0);
  };
  document.addEventListener('keydown', ui.onKeyDown);
  document.addEventListener('keyup', ui.onKeyUp);
  window.addEventListener('blur', ui.onBlur);
}

function isTyping(target) {
  if (!target) return false;
  const tag = target.tagName;
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT'
    || target.isContentEditable;
}

/* ── vòng rAF: chạy CHỈ khi có input, tự tắt khi đứng yên ───────────────── */

function anyKey() {
  const k = ui.keys;
  return k.up || k.down || k.left || k.right;
}

function ensureLoop() {
  if (ui && !ui.raf) ui.raf = requestAnimationFrame(tick);
}

function tick(ts) {
  if (!ui) return;
  ui.raf = 0;
  const dt = ui.lastTs ? Math.min(0.1, (ts - ui.lastTs) / 1000) : 0;
  ui.lastTs = ts;

  const rot = (ui.keys.right ? 1 : 0) - (ui.keys.left ? 1 : 0);
  if (rot && !ui.drag.active) ui.heading = norm(ui.heading + rot * ROT_DEG_S * dt);

  let heading = ui.heading;
  let mag = 0;
  if (ui.drag.active) {
    heading = ui.drag.heading;
    mag = ui.drag.mag;
    ui.heading = ui.drag.heading;             // bàn phím đi tiếp từ hướng núm
  } else if (ui.keys.up || ui.keys.down) {
    mag = ui.keys.boost ? 1 : KB_WALK;        // Shift ×3 qua magnitude (1/3 → 1)
    if (ui.keys.down && !ui.keys.up) heading = norm(ui.heading + 180);
  }

  pushVector(heading, mag);
  paintKnob(heading, mag);

  if (ui.drag.active || anyKey()) {
    ui.raf = requestAnimationFrame(tick);
  } else {
    ui.lastTs = 0;
    pushVector(ui.heading, 0);                // hết input: chốt đứng yên MỘT lần
    paintKnob(ui.heading, 0);
  }
}

/**
 * Gửi vector xuống engine, có tiết lưu:
 * - đang đi: chỉ gửi khi (heading, magnitude) đổi và cách lần trước ≥ 250 ms;
 * - đứng yên: gửi magnitude 0 đúng một lần rồi im cho tới khi đi lại.
 */
function pushVector(heading, magnitude) {
  if (!ui) return;
  const now = performance.now();
  const h = norm(Math.round(heading));
  const m = Math.round(magnitude * 100) / 100;
  if (m > 0) {
    const changed = h !== ui.sent.h || m !== ui.sent.m;
    if (ui.idleSent) {
      // vừa rời trạng thái đứng yên — gửi ngay, đừng đợi hết nhịp 250 ms
    } else if (!changed || now - ui.sent.t < SEND_MS) {
      return;
    }
    ui.idleSent = false;
    ui.sent = { h, m, t: now };
    sendJoystick(h, m);
  } else if (!ui.idleSent) {
    ui.idleSent = true;
    ui.sent = { h, m: 0, t: now };
    sendJoystick(h, 0);
  }
}

async function sendJoystick(heading, magnitude) {
  const ctx = ui?.ctx;
  if (!ctx) return;
  try {
    await ctx.call('joystick', heading, magnitude);
    if (ui) ui.joyErrToasted = false;
  } catch (err) {
    // 4 Hz mà toast mỗi lần thì ngập màn hình — báo một lần cho tới khi gửi
    // lại thành công.
    if (ui && !ui.joyErrToasted) {
      ui.joyErrToasted = true;
      ctx.toast(err.message, 'danger');
    }
  }
}

function paintKnob(heading, magnitude) {
  const knob = ui?.els.knob;
  if (!knob) return;
  const rad = (heading * Math.PI) / 180;
  const r = MAX_PULL * Math.min(1, Math.max(0, magnitude));
  knob.style.translate = `${Math.sin(rad) * r}px ${-Math.cos(rad) * r}px`;
}

function norm(deg) {
  return ((deg % 360) + 360) % 360;
}

/* ── sự kiện engine ─────────────────────────────────────────────────────── */

function onFix(fix) {
  if (!ui || !fix) return;
  ui.lastFix = fix;
  ui.els.coord.textContent = ui.fmt.coord(fix.lat, fix.lon);

  // Quãng đường tự do phải tự cộng (`traveled_m` của engine chỉ tăng trong
  // _advance_route), nhưng KHÔNG đo giữa hai toạ độ liên tiếp: toạ độ trong
  // fix đã qua nhiễu OU (~2,9 m dịch chuyển giả mỗi tick ở σ=4 m) nên đứng yên
  // cũng "đi" 300 m/phút. Tích phân từ fix.speed thì sạch: chế độ tự do speed
  // = walk_speed × magnitude (core/engine.py), bằng 0 thật sự khi đứng yên.
  const now = performance.now();
  if (ui.lastFixTs) {
    const dt = Math.min(1, (now - ui.lastFixTs) / 1000); // kẹp: tab ngủ, tick trễ
    ui.traveled += (Number(fix.speed) || 0) * dt;
    paintTrip();
  }
  ui.lastFixTs = now;

  // Breadcrumb: bồi khi dịch đủ xa, cắt vệt khi teleport, giữ trần số điểm.
  const last = ui.trail[ui.trail.length - 1];
  if (!last) {
    ui.trail.push([fix.lat, fix.lon]);
    ui.ctx.map?.setProgress(ui.trail);
  } else {
    const d = approxDist(last[0], last[1], fix.lat, fix.lon);
    if (d > TRAIL_BREAK_M) {
      ui.trail = [[fix.lat, fix.lon]];
      ui.ctx.map?.setProgress(ui.trail);
    } else if (d >= TRAIL_MIN_M) {
      ui.trail.push([fix.lat, fix.lon]);
      if (ui.trail.length > TRAIL_MAX) {
        ui.trail.splice(0, ui.trail.length - TRAIL_MAX);
      }
      ui.ctx.map?.setProgress(ui.trail);
    }
  }
  updateNear(false);
}

function onProgress(p) {
  if (!ui || !p) return;
  // Nguồn bù cho trạng thái engine: bridge chỉ gọi bus.state lúc khởi động,
  // lỗi và dừng — RUNNING/PAUSED không phát sự kiện nào — nên nghe mỗi `state`
  // thì màn kẹt ở 'starting' cả phiên. Mỗi fix kèm một progress mang
  // `meta['state']` là tên trạng thái thật (core/engine.py _meta).
  const name = p.state;
  if (typeof name === 'string' && ENGINE_STATES.has(name) && name !== ui.engine) {
    applyRun(name, '');
  }
}

/** "Gần: …" — điểm gần nhất trong 320 địa điểm, tính lại khi dịch > 200 m. */
function updateNear(force) {
  if (!ui || !ui.places.length || !ui.lastFix) return;
  const { lat, lon } = ui.lastFix;
  if (!force && ui.nearAt
      && approxDist(ui.nearAt.lat, ui.nearAt.lon, lat, lon) < NEAR_RECHECK_M) {
    return;
  }
  ui.nearAt = { lat, lon };
  let best = null;
  let bestD = Infinity;
  for (const p of ui.places) {
    const d = approxDist(p.lat, p.lon, lat, lon);
    if (d < bestD) {
      bestD = d;
      best = p;
    }
  }
  // Tên địa điểm đến từ Python — chỉ đi qua textContent, không bao giờ innerHTML.
  ui.els.near.textContent = best
    ? `${best.name} · ${ui.fmt.distance(bestD)}` : '—';
}

/** Xấp xỉ equirectangular — đủ cho vệt đi bộ và "gần đây", rẻ hơn haversine. */
function approxDist(aLat, aLon, bLat, bLon) {
  const kx = Math.cos((aLat * Math.PI) / 180) * 111320;
  const dx = (bLon - aLon) * kx;
  const dy = (bLat - aLat) * 111320;
  return Math.hypot(dx, dy);
}

/* ── trạng thái phiên: chuỗi sinh từ state, nút theo bảng đính chính §4 ─── */

function applyRun(name, detail) {
  if (!ui) return;
  const starting = name === 'starting';
  if (starting && ui.engine !== 'starting') {
    ui.trail = [];                            // phiên mới: vệt cũ không còn nghĩa
    ui.traveled = 0;
    ui.lastFixTs = 0;
    ui.ctx.map?.setProgress([]);
  }
  ui.engine = name;
  ui.detail = detail || '';
  const spare = name === 'idle' || name === 'done' || name === 'error';
  // Đính chính §4: hàng idle/done/error bật "Chạy" *nếu có thiết bị*. Chế độ
  // tự do không cần waypoint, nhưng vẫn cần một máy để phát toạ độ.
  ui.els.start.disabled = !(spare && ui.hasDevice);
  ui.els.journey.disabled = !(spare && ui.hasDevice);
  ui.els.toRoute.disabled = starting || name === 'stopping';
  ui.els.status.textContent = statusLine(name, ui.detail);
  const live = name === 'running' || name === 'paused';
  ui.els.joy?.classList.toggle('free-joy--off', !live);
  paintTrip();
}

/** Vẽ lại theo trạng thái đang giữ — giữ nguyên câu `detail` đã nhận. */
function repaintRun() {
  if (ui) applyRun(ui.engine, ui.detail);
}

function statusLine(name, detail) {
  switch (name) {
    case 'starting':
      return detail || 'Đang chuẩn bị phiên tự do…';
    case 'running':
      return `Đang đi tự do · tối đa ${ui.fmt.num(ui.profile.kmh)} km/h`
        + ` · nhiễu ${ui.fmt.num(ui.noise, 1)} m`;
    case 'paused':
      return 'Đang tạm dừng — bấm “Tiếp tục” ở thanh dưới để đi tiếp.';
    case 'reconnecting':
      return 'Mất kết nối thiết bị — đang kết nối lại…';
    case 'stopping':
      return 'Đang dừng và khôi phục GPS thật…';
    case 'error':
      return detail || 'Khởi động thất bại — xem thông báo bên dưới.';
    default:
      return ui.hasDevice
        ? 'Chưa phát vị trí ảo. Bấm “Bắt đầu đi tự do” để vào phiên.'
        : 'Chưa chọn thiết bị — sang màn Thiết bị chọn máy rồi quay lại đây.';
  }
}

function paintTrip() {
  const on = (ui.engine === 'running' || ui.engine === 'paused') && ui.traveled > 0;
  ui.els.trip.hidden = !on;
  if (on) ui.els.trip.textContent = `Đã đi ${ui.fmt.distance(ui.traveled)}`;
}

/* ── settings: profile + nhiễu ──────────────────────────────────────────── */

function applySettings(s) {
  const freeKmh = Number(s.free_speed_kmh ?? 5);
  let p = PROFILES.find((x) => x.kmh === freeKmh);
  if (!p) {
    // Giá trị chỉnh tay — đánh dấu profile gần nhất.
    const kmh = Number.isFinite(freeKmh) ? freeKmh : PROFILES[0].kmh;
    p = PROFILES.reduce(
      (a, b) => (Math.abs(b.kmh - kmh) < Math.abs(a.kmh - kmh) ? b : a));
  }
  paintProfile(p);
  const sigma = Number(s.noise_m);
  paintNoise(Number.isFinite(sigma) ? sigma : 4);
}

function paintProfile(p) {
  ui.profile = p;
  const title = ui.els.joy?.querySelector('.free-joy__title');
  if (title) title.textContent = `${p.label} tự do`;
  for (const btn of ui.els.profiles.querySelectorAll('[data-kmh]')) {
    btn.setAttribute('aria-selected', String(btn.dataset.kmh === String(p.kmh)));
  }
}

async function pickProfile(ctx, kmh) {
  const profile = PROFILES.find((p) => p.kmh === kmh);
  if (!profile) return;
  paintProfile(profile);
  try {
    await ctx.call('set_settings', { free_speed_kmh: profile.kmh });
    repaintRun();
    ctx.toast(`Tốc độ tự do tối đa: ${profile.kmh} km/h.`, 'info', 2500);
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
}

function paintNoise(value) {
  ui.noise = value;
  ui.els.noiseVal.textContent = `${ui.fmt.num(value, 1)} m`;
  ui.els.noise.value = String(value);
  ui.els.noise.style.setProperty('--fill', `${(value / 20) * 100}%`);
}

/* ── hành động ──────────────────────────────────────────────────────────── */

async function startFree(ctx) {
  ui.els.start.disabled = true;               // sự kiện `state` sẽ chỉnh lại
  try {
    if (ui.lastFix) {
      await ctx.call('start_free', ui.lastFix.lat, ui.lastFix.lon);
    } else {
      // Không truyền toạ độ: Python tự lùi về waypoint cuối / trung tâm VN.
      await ctx.call('start_free');
    }
    if (!ui) return;                          // rời màn trong lúc chờ
    ui.trail = [];
    ui.traveled = 0;
    ui.lastFixTs = 0;
    ctx.map?.setProgress([]);
    paintTrip();
  } catch (err) {
    ctx.toast(err.message, 'danger');
    repaintRun();
  }
}

async function startJourney(ctx) {
  ui.els.journey.disabled = true;
  try {
    if (ui.lastFix) {
      await ctx.call('start_auto_journey', ui.lastFix.lat, ui.lastFix.lon);
    } else {
      const center = ctx.map?.getView?.()?.center;
      if (center) await ctx.call('start_auto_journey', center.lat, center.lon);
      else await ctx.call('start_auto_journey');
    }
    if (!ui) return;
    ctx.toast('Đã tạo hành trình xuyên Việt và bắt đầu bám đường.', 'live', 5000);
    ctx.go('route');
  } catch (err) {
    ctx.toast(err.message, 'danger');
    repaintRun();
  }
}

/** Đính chính §7: chưa có chuyển chế độ nóng — dừng phiên rồi sang màn Tuyến. */
async function switchToRoute(ctx) {
  const busy = ['starting', 'running', 'paused', 'reconnecting'].includes(ui.engine);
  if (busy) {
    try {
      await ctx.call('stop_run');
    } catch (err) {
      ctx.toast(err.message, 'danger');
      return;
    }
  }
  ctx.go('route');
}

async function copyCoord(ctx) {
  if (!ui.lastFix) {
    ctx.toast('Chưa có vị trí để sao chép — vào phiên trước đã.', 'warn');
    return;
  }
  const text = ui.fmt.coord(ui.lastFix.lat, ui.lastFix.lon);
  try {
    const res = await ctx.call('copy_text', text);
    ctx.toast(res?.copied === false
      ? 'Không sao chép được vào clipboard.'
      : `Đã sao chép ${text}.`, res?.copied === false ? 'warn' : 'info', 3000);
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
}

async function saveFavourite(ctx) {
  if (!ui.lastFix) {
    ctx.toast('Chưa có vị trí để lưu — vào phiên trước đã.', 'warn');
    return;
  }
  try {
    // Tên rỗng: bridge tự đặt theo toạ độ.
    const res = await ctx.call('save_favourite', '', ui.lastFix.lat, ui.lastFix.lon);
    ctx.toast(`Đã lưu “${res?.name ?? ''}” vào yêu thích.`, 'live', 3000);
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
}

async function doJump(ctx) {
  const pt = parseLatLon(ui.els.jumpInput.value);
  ui.els.jumpWrap.classList.toggle('input--invalid', !pt);
  if (!pt) {
    ctx.toast('Toạ độ không hợp lệ — nhập dạng “16.06718, 108.22415”.', 'warn');
    return;
  }
  try {
    await ctx.call('teleport', pt.lat, pt.lon);
    if (!ui) return;                          // rời màn trong lúc chờ
    ui.trail = [];                            // nhảy thì cắt vệt, không nối
    ui.traveled = 0;                          // và quãng đường đếm lại từ đây
    ui.lastFixTs = 0;
    paintTrip();
    ctx.map?.setProgress([]);
    ctx.map?.center(pt.lat, pt.lon, 15);
    ctx.toast(`Đã nhảy tới ${ui.fmt.coord(pt.lat, pt.lon)}.`, 'live', 3000);
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
}

/** Đọc "lat, lon" người dùng gõ; chấp nhận phẩy thập phân kiểu Việt. */
function parseLatLon(text) {
  const m = /^\s*(-?\d+(?:[.,]\d+)?)[\s,;]+(-?\d+(?:[.,]\d+)?)\s*$/.exec(text || '');
  if (!m) return null;
  const lat = Number(m[1].replace(',', '.'));
  const lon = Number(m[2].replace(',', '.'));
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null;
  if (Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
  return { lat, lon };
}
