/*
 * screens/settings.js — màn "Cài đặt" (design/spec/09-cai-dat.md + 00-dinh-chinh.md).
 *
 * Sáu nhóm control theo đúng thứ tự bản vẽ, ghi ngay khi đổi qua set_settings
 * (bản vẽ không có nút Lưu). Control mà backend chưa có API hay khoá cài đặt
 * được dựng ở trạng thái disabled kèm ghi chú ngắn — không bịa tên method.
 * Min/max của ba Stepper lấy từ đính chính §9, thắng con số đề xuất trong spec.
 */

export default {
  id: 'settings',
  title: 'Cài đặt',
  subtitle: 'Mặc định đã hợp lý — chỉ đổi khi thật sự cần',
  mount,
  refresh,
  unmount,
};

/* Trạng thái của một phiên mount. Không đụng DOM ở cấp module: mọi element
   sinh trong mount() và mọi tham chiếu sống trong S, unmount() xoá sạch. */
let S = null;

/* Mặc định hiển thị khi chưa có snapshot — khớp DEFAULT_SETTINGS (ui_bridge.py).
   Chỉ để vẽ lần đầu; giá trị thật luôn được refresh() nạp đè. */
const DEF = {
  osrm_host: '',
  osrm_fallback: true,
  snap_profile: 'driving',
  leg_timeout_s: 12,
  leg_retries: 2,
  tile_source: 'osm',
  auto_reconnect_min: 0,
  reconnect_forever: true,
  prefer_wifi: true,
  deep_scan: true,
  remember_device: true,
  android_fallback_policy: 'warn',
  gps_env: 'city',
  stay_minutes: 5,
  stay_tick_s: 1.5,
};

/** Preset môi trường GPS → nhiễu mặc định (khớp core/noise resolve_sigma). */
const GPS_ENV = [
  ['city', 'Thành phố', 4.0],
  ['rural', 'Nông thôn', 2.0],
  ['indoor', 'Trong nhà', 8.0],
  ['off', 'Tắt nhiễu', 0.0],
];

/* Thang ba Stepper — đính chính §9: timeout 5–60 s · retry 0–5 · reconnect
   5–120 phút bước 5. */
const STEP_CFG = {
  leg_timeout_s: { min: 5, max: 60, step: 1, unit: 's' },
  leg_retries: { min: 0, max: 5, step: 1, unit: 'lần' },
  auto_reconnect_min: { min: 0, max: 1440, step: 30, unit: 'phút' },
  stay_minutes: { min: 0, max: 120, step: 1, unit: 'phút' },
  stay_tick_s: { min: 0.5, max: 10, step: 0.5, unit: 's' },
};

/* ── vòng đời ────────────────────────────────────────────────────────────── */

function mount(ctx) {
  S = {
    saved: { ...DEF, ...(ctx.settings || {}) },   // snapshot tốt gần nhất
    current: null,                                 // giá trị đang hiển thị
    renders: [],                                   // đồng bộ DOM ← S.current
    timers: new Set(),                             // ticker thuần UI (xác nhận)
  };
  S.current = { ...S.saved };

  ctx.panel.append(
    buildHead(ctx),
    buildSimulation(ctx),
    buildRouting(ctx),
    buildMap(ctx),
    buildElevation(ctx),
    buildConnection(ctx),
    buildData(ctx),
    buildAppearance(ctx),
  );
  populate();
}

/* ── 1b. MÔ PHỎNG (mặc định Stay + môi trường GPS) ───────────────────────── */

function buildSimulation(ctx) {
  const el = ctx.el(`
    <section class="section">
      <p class="section-label">Mô phỏng &amp; GPS</p>
      <div class="select">
        <select class="select__control" data-ref="gps-env"
                aria-label="Môi trường GPS">
          ${GPS_ENV.map(([value, label]) =>
            `<option value="${value}">${label}</option>`).join('')}
          <option value="custom">Tùy chỉnh</option>
        </select>
        ${ctx.icon('chevron-down', 'select__chevron')}
      </div>
      <p class="settings-hint">Preset đặt mức nhiễu GPS mặc định: thành phố
        ~4 m, nông thôn ~2 m, trong nhà ~8 m. «Tùy chỉnh» giữ nguyên số hiện
        tại — chỉnh chi tiết ở màn Mô phỏng.</p>
      ${stepperTpl(ctx, 'stay_minutes', 'Giữ vị trí mặc định')}
      ${stepperTpl(ctx, 'stay_tick_s', 'Nhịp refresh khi giữ vị trí')}
      <p class="settings-hint">«Giữ vị trí mặc định» là thời gian Stay gợi ý
        khi bấm Giữ vị trí; 0 = không giới hạn.</p>
    </section>`);

  const sel = el.querySelector('[data-ref="gps-env"]');
  const render = () => {
    sel.value = String(S.current.gps_env ?? 'city');
  };
  sel.addEventListener('change', () => {
    if (!S) return;
    const env = sel.value;
    S.current.gps_env = env;
    const preset = GPS_ENV.find(([value]) => value === env);
    if (preset) {
      // Preset đặt luôn noise_m — một cú save cho cả hai khoá.
      S.current.noise_m = preset[2];
      save(ctx, { gps_env: env, noise_m: preset[2] });
    } else {
      save(ctx, { gps_env: env });           // custom: giữ số tay
    }
  });
  S.renders.push(render);
  wireStepper(ctx, el, 'stay_minutes');
  wireStepper(ctx, el, 'stay_tick_s');
  return el;
}

async function refresh(ctx) {
  try {
    const snap = await ctx.call('get_settings');
    if (!S) return;
    S.saved = { ...DEF, ...snap };
    S.current = { ...S.saved };
    populate();
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
  await refreshCache(ctx);
}

function unmount() {
  if (!S) return;
  for (const t of S.timers) clearTimeout(t);
  S.timers.clear();
  S = null;
}

/* ── ghi cài đặt ─────────────────────────────────────────────────────────── */

/*
 * Ghi lạc quan: control đã hiển thị giá trị mới trước khi gọi; thành công thì
 * chỉ cập nhật snapshot, thất bại thì quay toàn bộ UI về snapshot tốt gần
 * nhất — người dùng thấy đúng cái đang nằm trên đĩa.
 */
async function save(ctx, patch) {
  try {
    const snap = await ctx.call('set_settings', patch);
    if (S && snap && typeof snap === 'object') S.saved = { ...DEF, ...snap };
  } catch (err) {
    ctx.toast(err.message, 'danger');
    if (!S) return;
    S.current = { ...S.saved };
    populate();
  }
}

function populate() {
  if (!S) return;
  for (const render of S.renders) render();
}

/** Giá trị số hiện hành của một khoá, có mặc định. */
function cur(key) {
  const v = S.current[key];
  return v == null ? Number(DEF[key]) : Number(v);
}

/* ── đầu panel: khôi phục mặc định + menu phụ ────────────────────────────── */

/*
 * Bản vẽ đặt hai icon này trong Panel Header, nhưng header thuộc shell —
 * màn chỉ sở hữu panel body, nên chúng đứng thành hàng đầu tiên của body.
 */
function buildHead(ctx) {
  const el = ctx.el(`
    <div class="settings-head">
      <button class="icon-btn" type="button" data-ref="reset"
              title="Khôi phục cài đặt mặc định">${ctx.icon('rotate-ccw')}</button>
      <button class="icon-btn" type="button" data-ref="more"
              title="Menu phụ">${ctx.icon('ellipsis')}</button>
    </div>`);
  const reset = el.querySelector('[data-ref="reset"]');
  reset.addEventListener('click', () => onReset(ctx, reset));
  // Không màn nào vẽ nội dung menu ellipsis (đính chính §10) — chỉ báo.
  el.querySelector('[data-ref="more"]').addEventListener('click', () => {
    ctx.toast('Chưa có mục nào trong menu này.', 'info');
  });
  return el;
}

/* Xác nhận hai bước phía client: bấm lần 1 gài (aria-pressed + toast), tự nhả
   sau 5 s; bấm lần 2 mới gọi reset_settings. */
async function onReset(ctx, btn) {
  if (btn.getAttribute('aria-pressed') !== 'true') {
    btn.setAttribute('aria-pressed', 'true');
    ctx.toast('Bấm lần nữa để khôi phục toàn bộ cài đặt mặc định.', 'warn');
    addTimer(() => btn.setAttribute('aria-pressed', 'false'), 5000);
    return;
  }
  btn.setAttribute('aria-pressed', 'false');
  try {
    const snap = await ctx.call('reset_settings');
    if (!S) return;
    S.saved = { ...DEF, ...snap };
    S.current = { ...S.saved };
    populate();
    ctx.toast('Đã khôi phục cài đặt mặc định.', 'live');
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
}

/* ── 1. ĐỊNH TUYẾN ───────────────────────────────────────────────────────── */

function buildRouting(ctx) {
  const el = ctx.el(`
    <section class="section">
      <p class="section-label">Định tuyến</p>
      <label class="input input--mono">
        <input class="input__field" data-ref="osrm-host" spellcheck="false"
               placeholder="router.project-osrm.org — mặc định">
      </label>
      <p class="settings-hint">Máy chủ OSRM — để trống dùng máy chủ công khai.
        Chưa có danh mục máy chủ để chọn, nhập địa chỉ trực tiếp.</p>
      ${switchTpl('osrm_fallback', 'Dự phòng FOSSGIS khi lỗi')}
      <div class="col">
        <span class="settings-row__label">Bám đường theo</span>
        <div class="segment segment--block" data-ref="snap-profile">
          <button class="segment__option" type="button" data-value="driving">Ô tô</button>
          <button class="segment__option" type="button" data-value="foot">Đi bộ</button>
          <button class="segment__option" type="button" data-value="bike">Xe đạp</button>
        </div>
        <p class="settings-hint">OSRM công khai không có hồ sơ xe máy — dùng «Ô tô».</p>
      </div>
      ${stepperTpl(ctx, 'leg_timeout_s', 'Chờ mỗi chặng')}
      ${stepperTpl(ctx, 'leg_retries', 'Số lần thử lại')}
    </section>`);
  wireOsrmHost(ctx, el);
  wireSwitch(ctx, el, 'osrm_fallback');
  wireSegment(ctx, el.querySelector('[data-ref="snap-profile"]'), 'snap_profile');
  wireStepper(ctx, el, 'leg_timeout_s');
  wireStepper(ctx, el, 'leg_retries');
  return el;
}

function wireOsrmHost(ctx, root) {
  const field = root.querySelector('[data-ref="osrm-host"]');
  const render = () => {
    field.value = String(S.current.osrm_host ?? '');
  };
  field.addEventListener('change', () => {
    if (!S) return;
    const v = field.value.trim();
    field.value = v;
    if (v === String(S.current.osrm_host ?? '')) return;
    S.current.osrm_host = v;
    save(ctx, { osrm_host: v });
  });
  S.renders.push(render);
}

/* ── 2. BẢN ĐỒ ───────────────────────────────────────────────────────────── */

function buildMap(ctx) {
  const el = ctx.el(`
    <section class="section">
      <p class="section-label">Bản đồ</p>
      <div class="select">
        <select class="select__control" data-ref="tile-source">
          <option value="osm">OpenStreetMap chuẩn</option>
        </select>
        ${ctx.icon('chevron-down', 'select__chevron')}
      </div>
      <div class="settings-row">
        <span class="settings-row__text">
          <span class="settings-row__label">Đệm ảnh trên đĩa</span>
          <span class="settings-hint mono" data-ref="tile-stats">đang đọc…</span>
        </span>
        <button class="btn btn--sm" type="button" data-ref="clear-tiles"><span>Xoá đệm</span></button>
      </div>
    </section>`);
  // Chưa có API liệt kê nguồn ảnh — select giữ một lựa chọn có thật (osm).
  const sel = el.querySelector('[data-ref="tile-source"]');
  const render = () => {
    sel.value = String(S.current.tile_source ?? DEF.tile_source);
  };
  sel.addEventListener('change', () => {
    if (!S) return;
    S.current.tile_source = sel.value;
    save(ctx, { tile_source: sel.value });
  });
  S.renders.push(render);
  wireConfirm(el.querySelector('[data-ref="clear-tiles"]'),
    () => doClear(ctx, 'tiles'));
  return el;
}

/* ── 3. ĐỘ CAO ───────────────────────────────────────────────────────────── */

/*
 * DEFAULT_SETTINGS chưa có khoá nguồn độ cao lẫn bật/tắt dự phòng
 * Open-Elevation (lõi luôn tự dự phòng) — cả hai control dựng disabled.
 */
function buildElevation(ctx) {
  return ctx.el(`
    <section class="section">
      <p class="section-label">Độ cao</p>
      <div class="select">
        <select class="select__control" disabled>
          <option>OpenTopoData · SRTM 30 m</option>
        </select>
        ${ctx.icon('chevron-down', 'select__chevron')}
      </div>
      <label class="switch">
        <input class="switch__input" type="checkbox" checked disabled>
        <span class="switch__track"><span class="switch__thumb"></span></span>
        <span class="switch__label">Dự phòng Open-Elevation
          <span class="switch__hint">Chưa có API chọn nguồn hay tắt dự phòng —
            lõi luôn tự dự phòng.</span></span>
      </label>
    </section>`);
}

/* ── 4. KẾT NỐI ──────────────────────────────────────────────────────────── */

function buildConnection(ctx) {
  const el = ctx.el(`
    <section class="section">
      <p class="section-label">Kết nối</p>
      ${switchTpl('reconnect_forever', 'Tự nối lại tới khi bấm Dừng')}
      ${switchTpl('prefer_wifi', 'Ưu tiên iPhone WiFi đã nhớ')}
      ${stepperTpl(ctx, 'auto_reconnect_min', 'Tự nối lại tối đa')}
      <p class="settings-hint">Khi công tắc trên bật, giới hạn phút được bỏ qua.
        Tắt công tắc nếu muốn app tự dừng sau thời gian đã chọn.</p>
      <div class="select">
        <select class="select__control" data-ref="fallback-policy"
                aria-label="Chính sách fallback Android">
          <option value="warn">Cảnh báo khi phải dùng backend hạn chế</option>
          <option value="auto">Tự chọn backend tốt nhất (im lặng)</option>
          <option value="strict">Không tự rơi vào cmd location</option>
        </select>
        ${ctx.icon('chevron-down', 'select__chevron')}
      </div>
      <p class="settings-hint">Chính sách fallback áp cho Android: backend cuối
        (cmd location) cho vị trí mang cờ mock. «Strict» chặn rơi tự động vào
        backend đó — chọn Companion/console thay thế.</p>
      ${switchTpl('deep_scan', 'Quét TCP dải /24 khi mDNS im')}
      ${switchTpl('remember_device', 'Nhớ thiết bị &amp; địa chỉ WiFi')}
    </section>`);
  wireSwitch(ctx, el, 'reconnect_forever');
  wireSwitch(ctx, el, 'prefer_wifi');
  wireStepper(ctx, el, 'auto_reconnect_min');
  const polSel = el.querySelector('[data-ref="fallback-policy"]');
  const renderPol = () => {
    polSel.value = String(S.current.android_fallback_policy ?? 'warn');
  };
  polSel.addEventListener('change', () => {
    if (!S) return;
    S.current.android_fallback_policy = polSel.value;
    save(ctx, { android_fallback_policy: polSel.value });
  });
  S.renders.push(renderPol);
  wireSwitch(ctx, el, 'deep_scan');
  wireSwitch(ctx, el, 'remember_device');
  return el;
}

/* ── 5. DỮ LIỆU ──────────────────────────────────────────────────────────── */

function buildData(ctx) {
  const el = ctx.el(`
    <section class="section">
      <p class="section-label">Dữ liệu</p>
      <div class="settings-row">
        <span class="settings-path grow" data-ref="data-dir">…</span>
        <button class="btn btn--sm" type="button" data-ref="open-dir">
          ${ctx.icon('folder-open', 'btn__icon')}<span>Mở</span></button>
      </div>
      <div class="row">
        <button class="btn grow" type="button" data-ref="clear-routes">
          ${ctx.icon('eraser', 'btn__icon')}<span>Xoá đệm tuyến</span></button>
        <button class="btn btn--danger grow" type="button" data-ref="clear-all">
          ${ctx.icon('trash-2', 'btn__icon')}<span>Xoá toàn bộ dữ liệu</span></button>
      </div>
      <p class="settings-hint">Xoá tour đã lưu, yêu thích, thiết bị đã nhớ,
        checkpoint và toàn bộ cache. Nút yêu cầu bấm xác nhận hai lần.</p>
    </section>`);
  el.querySelector('[data-ref="open-dir"]').addEventListener('click', async () => {
    try {
      const res = await ctx.call('open_data_dir');
      if (res && res.opened === false) {
        ctx.toast('Không mở được thư mục dữ liệu.', 'warn');
      }
    } catch (err) {
      ctx.toast(err.message, 'danger');
    }
  });
  wireConfirm(el.querySelector('[data-ref="clear-routes"]'),
    () => doClear(ctx, 'routes'));
  wireConfirm(el.querySelector('[data-ref="clear-all"]'),
    () => doClearAll(ctx));
  return el;
}

async function doClearAll(ctx) {
  try {
    const res = await ctx.call('clear_all_data');
    if (!S) return;
    S.saved = { ...DEF, ...(res?.settings || {}) };
    S.current = { ...S.saved };
    populate();
    ctx.toast(`Đã xoá toàn bộ dữ liệu BumpSpoof (${res?.removed ?? 0} mục).`, 'live');
  } catch (err) {
    ctx.toast(err.message, 'danger');
    return;
  }
  await refreshCache(ctx);
}

async function doClear(ctx, which) {
  try {
    await ctx.call('clear_cache', which);
    ctx.toast(which === 'tiles' ? 'Đã xoá đệm ảnh bản đồ.'
                                : 'Đã xoá đệm tuyến.', 'live');
  } catch (err) {
    ctx.toast(err.message, 'danger');
    return;
  }
  await refreshCache(ctx);
}

async function refreshCache(ctx) {
  let stats;
  try {
    stats = await ctx.call('cache_stats');
  } catch (err) {
    ctx.toast(err.message, 'danger');
    return;
  }
  if (!S) return;                          // người dùng đã rời màn
  const t = (stats && stats.tiles) || {};
  // Bản vẽ còn "đọc lại trong 0,039 s" — cache_stats chưa đo, chỉ hiện ô + MB.
  ctx.text('[data-ref="tile-stats"]',
    `${ctx.fmt.count(t.files ?? 0, 'ô')} · ${ctx.fmt.megabytes(t.mb)}`);
  ctx.text('[data-ref="data-dir"]', (stats && stats.dir) || '');
}

/* ── 6. GIAO DIỆN ────────────────────────────────────────────────────────── */

/*
 * Chỉ chủ đề "Tối" tồn tại (đính chính/tổng hợp §5.13) — hai lựa chọn kia
 * disabled. Ngôn ngữ: chưa có bảng chuỗi i18n, select giữ một lựa chọn.
 */
function buildAppearance(ctx) {
  return ctx.el(`
    <section class="section">
      <p class="section-label">Giao diện</p>
      <div class="segment segment--block">
        <button class="segment__option" type="button" aria-selected="true">Tối</button>
        <button class="segment__option" type="button" disabled
                title="Chưa có bảng màu sáng">Sáng</button>
        <button class="segment__option" type="button" disabled
                title="Chưa theo dõi được chủ đề Windows">Theo hệ thống</button>
      </div>
      <p class="settings-hint">Bản màu sáng chưa được vẽ — hiện chỉ có chủ đề «Tối».</p>
      <div class="select">
        <select class="select__control" data-ref="language">
          <option value="vi">Tiếng Việt</option>
        </select>
        ${ctx.icon('chevron-down', 'select__chevron')}
      </div>
    </section>`);
}

/* ── control dùng chung ──────────────────────────────────────────────────── */

/** Markup một hàng Switch — nhãn là chuỗi tĩnh của màn, không phải dữ liệu. */
function switchTpl(key, label) {
  return `
    <label class="switch">
      <input class="switch__input" type="checkbox" data-key="${key}">
      <span class="switch__track"><span class="switch__thumb"></span></span>
      <span class="switch__label">${label}</span>
    </label>`;
}

function wireSwitch(ctx, root, key) {
  const input = root.querySelector(`.switch__input[data-key="${key}"]`);
  const render = () => {
    input.checked = Boolean(S.current[key] ?? DEF[key]);
  };
  input.addEventListener('change', () => {
    if (!S) return;
    S.current[key] = input.checked;
    save(ctx, { [key]: input.checked });
  });
  S.renders.push(render);
}

/** Markup một hàng Stepper 116×26 (component mới của màn này, spec 09). */
function stepperTpl(ctx, key, label) {
  return `
    <div class="settings-row">
      <span class="settings-row__label">${label}</span>
      <div class="settings-stepper" data-key="${key}">
        <button class="settings-stepper__btn" type="button" data-dir="-1"
                aria-label="Giảm">${ctx.icon('minus')}</button>
        <span class="settings-stepper__value">—</span>
        <button class="settings-stepper__btn" type="button" data-dir="1"
                aria-label="Tăng">${ctx.icon('plus')}</button>
      </div>
    </div>`;
}

function wireStepper(ctx, root, key) {
  const cfg = STEP_CFG[key];
  const box = root.querySelector(`.settings-stepper[data-key="${key}"]`);
  const out = box.querySelector('.settings-stepper__value');
  const render = () => {
    out.textContent = `${ctx.fmt.num(cur(key))} ${cfg.unit}`;
  };
  box.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-dir]');
    if (!btn || !S) return;
    const next = Math.min(cfg.max,
      Math.max(cfg.min, cur(key) + Number(btn.dataset.dir) * cfg.step));
    if (next === cur(key)) return;
    S.current[key] = next;
    render();
    save(ctx, { [key]: next });
  });
  S.renders.push(render);
}

/** Segment ghi thẳng một khoá cài đặt (hồ sơ bám đường). */
function wireSegment(ctx, root, key) {
  const render = () => {
    const val = String(S.current[key] ?? DEF[key]);
    for (const b of root.querySelectorAll('[data-value]')) {
      b.setAttribute('aria-selected', String(b.dataset.value === val));
    }
  };
  root.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-value]');
    if (!btn || btn.disabled || !S) return;
    if (String(S.current[key] ?? DEF[key]) === btn.dataset.value) return;
    S.current[key] = btn.dataset.value;
    render();
    save(ctx, { [key]: btn.dataset.value });
  });
  S.renders.push(render);
}

/*
 * Xác nhận hai bước cho nút xoá: bấm lần 1 chuyển nút sang trạng thái đỏ với
 * nhãn "Bấm lần nữa để xoá", tự nhả sau 4 s; bấm lần 2 mới thực thi. Không có
 * component modal trong bộ 15 nên xác nhận nằm ngay trên nút.
 */
function wireConfirm(btn, doIt) {
  const label = btn.querySelector('span');
  const original = label.textContent;
  let timer = null;
  const disarm = () => {
    if (timer != null) {
      clearTimeout(timer);
      if (S) S.timers.delete(timer);
      timer = null;
    }
    delete btn.dataset.armed;
    btn.classList.remove('btn--danger');
    label.textContent = original;
  };
  btn.addEventListener('click', () => {
    if (btn.dataset.armed === '1') {
      disarm();
      doIt();
      return;
    }
    btn.dataset.armed = '1';
    btn.classList.add('btn--danger');
    label.textContent = 'Bấm lần nữa để xoá';
    timer = setTimeout(() => { timer = null; disarm(); }, 4000);
    if (S) S.timers.add(timer);
  });
}

/** setTimeout có đăng ký để unmount() dọn được (luật R13). */
function addTimer(fn, ms) {
  if (!S) return;
  const t = setTimeout(() => {
    if (S) S.timers.delete(t);
    fn();
  }, ms);
  S.timers.add(t);
}
