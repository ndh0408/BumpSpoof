/*
 * sim.js — màn "Mô phỏng": tốc độ phát, nhiễu GPS, nghỉ ở waypoint, độ cao
 * theo địa hình, và biểu đồ nhịp gửi tới thiết bị.
 *
 * Mọi giá trị đọc/ghi qua settings của cầu nối (get_settings / set_settings /
 * reset_settings) — cầu nối tự áp speed/noise/rest vào engine đang chạy, nên
 * màn này không cần biết engine ở trạng thái nào. Không subscribe bus: panel
 * chỉ phản chiếu settings, và refresh() được shell gọi lại mỗi lần quay về màn.
 *
 * Đường cong nhịp gửi là MINH HOẠ TĨNH từ hằng số trong design/spec/04: cầu
 * nối chưa có API đọc đường cong thật (get_tick_curve / set_tick_mode).
 */

export default {
  id: 'sim',
  title: 'Mô phỏng',
  subtitle: 'Tốc độ · nhiễu GPS · độ cao · nghỉ chân',
  mount,
  refresh,
  unmount,
};

/* ── hằng số từ bản vẽ (design/spec/04-mo-phong.md) ──────────────────────── */

/** 4 preset tốc độ; nhãn cũng là giá trị `speed_mode` lưu trong settings
 *  (DEFAULT_SETTINGS của ui_bridge dùng đúng nhãn tiếng Việt: 'Xe máy'). */
const PRESETS = [
  ['Đi bộ', 5],
  ['Xe đạp', 15],
  ['Xe máy', 40],
  ['Ô tô', 60],
];
const CUSTOM = 'Tự nhập';

/** Trên ngưỡng này iPhone bắt đầu thấy nhảy cóc — nhãn tốc độ chuyển vàng.
 *  Bản vẽ tô cột 300 màu warn còn cột 200 màu thường, nên luật là `> 200`
 *  (không phải `>= 200` như bảng backend của spec ghi). */
const WARN_KMH = 200;

/** 8 cột km/h → gói/giây; chiều cao cột = hz × 8 + 4 px, đúng hình học bản vẽ.
 *  API get_tick_curve chưa có nên đây là bản sao tĩnh của spec. */
const TICK_CURVE = [
  { kmh: 5, hz: 1 },
  { kmh: 15, hz: 1 },
  { kmh: 40, hz: 2 },
  { kmh: 60, hz: 3 },
  { kmh: 80, hz: 4 },
  { kmh: 120, hz: 5 },
  { kmh: 200, hz: 8 },
  { kmh: 300, hz: 8 },
];

/** Trùng DEFAULT_SETTINGS của ui_bridge.py — chỉ phần màn này đụng tới.
 *  Dùng khi xem khung trong trình duyệt thường (chưa có cầu nối). */
const SIM_DEFAULTS = {
  speed_kmh: 40,
  speed_mode: 'Xe máy',
  noise_m: 4.0,
  rest_s: 0,        // đính chính §5: mặc định 0, bản vẽ 20 s chỉ là minh hoạ
  terrain: true,
  loop: false,
  pingpong: false,
};

/* ── trạng thái module (chỉ sống giữa mount…unmount) ─────────────────────── */

let ui = null;      // { refs, last } — refs DOM + snapshot settings gần nhất

/* ── vòng đời ────────────────────────────────────────────────────────────── */

function mount(ctx) {
  // Khung là template của mình, dữ liệu backend đổ vào sau bằng textContent.
  const root = ctx.el(`
    <div class="sim-root">
      <div class="sim-head-actions">
        <button class="icon-btn" type="button" data-ref="reset"
                title="Khôi phục cài đặt mặc định" aria-label="Khôi phục mặc định">
          ${ctx.icon('rotate-ccw')}
        </button>
        <button class="icon-btn" type="button" data-ref="menu"
                title="Menu" aria-label="Menu">
          ${ctx.icon('ellipsis')}
        </button>
      </div>

      <section class="sim-speed-card">
        <div class="row row--between">
          <div class="sim-speed-info">
            <span class="sim-cap">Tốc độ phát</span>
            <span class="sim-speed-value" data-ref="speed-value">—</span>
          </div>
          <span class="chip sim-chip-accent"><span class="chip__dot"></span><span
            data-ref="mode-chip">—</span></span>
        </div>
        <div class="segment segment--block" role="radiogroup"
             aria-label="Chế độ tốc độ" data-ref="modes"></div>
        <label class="input">
          ${ctx.icon('keyboard', 'input__icon')}
          <input class="input__field" data-ref="custom" inputmode="decimal"
                 placeholder="Nhập km/h rồi Enter…">
        </label>
        <p class="sim-hint">Đi bộ 5 · Xe đạp 15 · Xe máy 40 · Ô tô 60 km/h.
          Trên 200 km/h iPhone bắt đầu thấy nhảy cóc — nhãn sẽ chuyển vàng.</p>
      </section>

      <section class="slider">
        <div class="slider__head">
          <span class="slider__label sim-cap">Nhiễu GPS</span>
          <span class="slider__value" data-ref="noise-value">—</span>
        </div>
        <input class="slider__input" data-ref="noise" type="range"
               min="0" max="20" step="0.5" aria-label="Nhiễu GPS (mét)">
        <p class="sim-hint">0 m cho toạ độ hoàn hảo tới từng chữ số — thực tế
          không máy nào làm được, nên để 3–6 m.</p>
      </section>

      <section class="slider">
        <div class="slider__head">
          <span class="slider__label sim-cap">Nghỉ ở mỗi điểm</span>
          <span class="slider__value" data-ref="rest-value">—</span>
        </div>
        <input class="slider__input" data-ref="rest" type="range"
               min="0" max="180" step="1" aria-label="Nghỉ ở mỗi điểm (giây)">
        <p class="sim-hint">0–180 giây. Đi 1.900 km một mạch không nghỉ là
          chuyện không có thật.</p>
      </section>

      <section class="section">
        <p class="section-label">Độ cao</p>
        <label class="switch">
          <input class="switch__input" data-ref="terrain" type="checkbox">
          <span class="switch__track"><span class="switch__thumb"></span></span>
          <span class="switch__label">Độ cao thật theo địa hình</span>
        </label>
        <div class="select">
          <select class="select__control" data-ref="elev-source" disabled
                  title="Cầu nối chưa có API liệt kê / chọn nguồn độ cao">
            <option>OpenTopoData · SRTM 30 m</option>
          </select>
          ${ctx.icon('chevron-down', 'select__chevron')}
        </div>
        <p class="sim-hint">Dự phòng Open-Elevation. Tắt thì dùng 10 m cố định
          ở mọi nơi.</p>
        <p class="sim-hint dim">Chọn nguồn khác chưa đổi được — cầu nối chưa
          có API.</p>
      </section>

      <section class="section">
        <p class="section-label">Nhịp gửi tới thiết bị
          <button class="section-label__action sim-action-off" type="button"
                  disabled title="Cầu nối chưa có API đổi chế độ nhịp gửi">
            tự động</button>
        </p>
        <div class="sim-chart-card">
          <div class="sim-chart" data-ref="chart"
               role="img" aria-label="Biểu đồ nhịp gửi theo tốc độ"></div>
          <p class="sim-hint">Trục dưới: km/h · trục trên: gói/giây. App tự
            tăng nhịp để mỗi bước nhảy luôn dưới ~12 m — trên 80 m Core
            Location coi là teleport và ghim thẳng pin.</p>
          <p class="sim-hint dim">Biểu đồ minh hoạ tĩnh theo thiết kế — cầu
            nối chưa có API đọc đường cong nhịp thật.</p>
        </div>
      </section>

      <section class="section">
        <p class="section-label">Lặp tuyến</p>
        <label class="switch">
          <input class="switch__input" data-ref="loop" type="checkbox">
          <span class="switch__track"><span class="switch__thumb"></span></span>
          <span class="switch__label">Lặp lại tuyến
            <span class="switch__hint">về điểm đầu rồi chạy tiếp vòng mới</span></span>
        </label>
        <label class="switch">
          <input class="switch__input" data-ref="pingpong" type="checkbox">
          <span class="switch__track"><span class="switch__thumb"></span></span>
          <span class="switch__label">Đi – về (ping-pong)
            <span class="switch__hint">tới cuối tuyến thì quay ngược lại</span></span>
        </label>
      </section>
    </div>`);

  const q = (sel) => root.querySelector(sel);
  ui = {
    last: null,
    refs: {
      reset: q('[data-ref="reset"]'),
      menu: q('[data-ref="menu"]'),
      speedValue: q('[data-ref="speed-value"]'),
      modeChip: q('[data-ref="mode-chip"]'),
      modes: q('[data-ref="modes"]'),
      custom: q('[data-ref="custom"]'),
      customBox: q('[data-ref="custom"]').closest('.input'),
      noise: q('[data-ref="noise"]'),
      noiseValue: q('[data-ref="noise-value"]'),
      rest: q('[data-ref="rest"]'),
      restValue: q('[data-ref="rest-value"]'),
      terrain: q('[data-ref="terrain"]'),
      loop: q('[data-ref="loop"]'),
      pingpong: q('[data-ref="pingpong"]'),
      chart: q('[data-ref="chart"]'),
    },
  };

  buildSegments(ui.refs.modes);
  wire(ctx);
  ctx.panel.append(root);

  // Vẽ ngay từ snapshot boot cho khỏi nháy; refresh() sẽ đọc lại bản mới nhất.
  render(ctx, ctx.settings || {});
}

async function refresh(ctx) {
  try {
    const snap = await ctx.call('get_settings');
    render(ctx, snap);
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
}

function unmount() {
  // Không timer, không subscription ngoài ctx.on — chỉ cần nhả tham chiếu DOM.
  ui = null;
}

/* ── dựng & nối sự kiện ──────────────────────────────────────────────────── */

function buildSegments(box) {
  for (const [label] of PRESETS) box.append(segmentButton(label));
  box.append(segmentButton(CUSTOM));
}

function segmentButton(label) {
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'segment__option';
  btn.dataset.mode = label;
  btn.textContent = label;
  return btn;
}

function wire(ctx) {
  const { refs } = ui;

  refs.reset.addEventListener('click', async () => {
    try {
      const snap = await ctx.call('reset_settings');
      if (!ui) return;
      render(ctx, snap);
      ctx.toast('Đã khôi phục toàn bộ cài đặt mặc định.', 'live');
    } catch (err) {
      ctx.toast(err.message, 'danger');
    }
  });

  // Đính chính §10: menu ellipsis không màn nào vẽ nội dung → chỉ báo rỗng.
  refs.menu.addEventListener('click', () => {
    ctx.toast('Chưa có mục nào.', 'info', 3000);
  });

  refs.modes.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-mode]');
    if (!btn) return;
    const mode = btn.dataset.mode;
    if (mode === CUSTOM) {
      // Chọn "Tự nhập" giữ nguyên tốc độ hiện tại; số mới đến khi Enter.
      save(ctx, { speed_mode: CUSTOM });
      refs.custom.focus();
      refs.custom.select();
      return;
    }
    const preset = PRESETS.find(([label]) => label === mode);
    save(ctx, { speed_mode: mode, speed_kmh: preset[1] });
  });

  refs.custom.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') commitCustomSpeed(ctx);
  });
  refs.custom.addEventListener('input', () => {
    refs.customBox.classList.remove('input--invalid');
  });

  // 'input' chỉ cập nhật nhãn + phần tô (thuần UI); 'change' mới ghi backend —
  // kéo slider không được bắn set_settings theo từng pixel.
  refs.noise.addEventListener('input', () => {
    paintSlider(refs.noise);
    refs.noiseValue.textContent = `${ctx.fmt.num(Number(refs.noise.value), 1)} m`;
  });
  refs.noise.addEventListener('change', () => {
    save(ctx, { noise_m: Number(refs.noise.value) });
  });

  refs.rest.addEventListener('input', () => {
    paintSlider(refs.rest);
    refs.restValue.textContent = restText(ctx.fmt, Number(refs.rest.value));
  });
  refs.rest.addEventListener('change', () => {
    save(ctx, { rest_s: Math.round(Number(refs.rest.value)) });
  });

  refs.terrain.addEventListener('change', () => {
    save(ctx, { terrain: refs.terrain.checked });
  });
  refs.loop.addEventListener('change', () => {
    save(ctx, { loop: refs.loop.checked });
  });
  refs.pingpong.addEventListener('change', () => {
    save(ctx, { pingpong: refs.pingpong.checked });
  });
}

/* ── ghi settings ────────────────────────────────────────────────────────── */

/**
 * Ghi một phần settings rồi vẽ lại từ snapshot backend trả về — backend là
 * nguồn sự thật, kể cả khi nó chỉnh lại giá trị. Đang chạy thì cầu nối tự áp
 * speed/noise/rest/loop/pingpong vào engine, màn này không phải làm gì thêm.
 */
async function save(ctx, patch) {
  try {
    const snap = await ctx.call('set_settings', patch);
    if (!ui) return;
    render(ctx, snap);
  } catch (err) {
    ctx.toast(err.message, 'danger');
    // Trả UI về trạng thái đã biết chắc, bỏ thay đổi lạc quan vừa rồi.
    if (ui) render(ctx, ui.last || {});
  }
}

function commitCustomSpeed(ctx) {
  const { custom, customBox } = ui.refs;
  const raw = custom.value.trim().replace(',', '.');
  const kmh = Number(raw);
  if (!raw || !Number.isFinite(kmh) || kmh <= 0) {
    customBox.classList.add('input--invalid');
    ctx.toast('Tốc độ không hợp lệ — nhập một số km/h lớn hơn 0.', 'warn');
    return;
  }
  customBox.classList.remove('input--invalid');
  if (kmh > WARN_KMH) {
    // Cảnh báo phía client theo spec; vẫn cho đặt — người dùng tự chịu nhảy cóc.
    ctx.toast('Trên 200 km/h iPhone bắt đầu thấy nhảy cóc.', 'warn');
  }
  save(ctx, { speed_mode: CUSTOM, speed_kmh: Math.round(kmh * 10) / 10 });
}

/* ── vẽ từ state ─────────────────────────────────────────────────────────── */

function render(ctx, snapshot) {
  if (!ui) return;
  const s = { ...SIM_DEFAULTS, ...(snapshot || {}) };
  ui.last = s;
  const { refs } = ui;
  const fmt = ctx.fmt;

  const speed = Number(s.speed_kmh) || SIM_DEFAULTS.speed_kmh;
  const mode = normMode(s.speed_mode, speed);

  refs.speedValue.textContent = speedText(fmt, speed);
  refs.speedValue.classList.toggle('sim-speed-value--warn', speed > WARN_KMH);
  refs.modeChip.textContent = mode;          // giá trị backend → textContent

  for (const btn of refs.modes.querySelectorAll('[data-mode]')) {
    btn.setAttribute('aria-selected', String(btn.dataset.mode === mode));
  }
  // Không giẫm lên ô đang gõ dở — render có thể chạy giữa hai lần Enter.
  if (document.activeElement !== refs.custom) {
    refs.custom.value = mode === CUSTOM ? String(speed) : '';
  }

  const noise = Number(s.noise_m);
  refs.noise.value = String(Number.isFinite(noise) ? noise : SIM_DEFAULTS.noise_m);
  paintSlider(refs.noise);
  refs.noiseValue.textContent = `${fmt.num(Number(refs.noise.value), 1)} m`;

  const rest = Math.round(Number(s.rest_s) || 0);
  refs.rest.value = String(rest);
  paintSlider(refs.rest);
  refs.restValue.textContent = restText(fmt, rest);

  refs.terrain.checked = Boolean(s.terrain);
  refs.loop.checked = Boolean(s.loop);
  refs.pingpong.checked = Boolean(s.pingpong);

  renderChart(refs.chart, speed);
}

/** Tô phần đã kéo của slider — cùng cơ chế --fill mà app.css khai báo. */
function paintSlider(input) {
  const min = Number(input.min);
  const max = Number(input.max);
  const pct = ((Number(input.value) - min) / (max - min || 1)) * 100;
  input.style.setProperty('--fill', `${pct}%`);
}

function speedText(fmt, kmh) {
  return `${fmt.num(kmh, Number.isInteger(kmh) ? 0 : 1)} km/h`;
}

function restText(fmt, seconds) {
  // 0 nghĩa là tắt (đính chính §5) — nói thẳng thay vì "0 giây" mơ hồ.
  return seconds > 0 ? `${fmt.num(seconds)} giây` : 'Tắt';
}

/**
 * speed_mode trong settings là nhãn tiếng Việt; file cũ / giá trị lạ thì suy
 * từ tốc độ: trùng preset → nhãn preset, không trùng → Tự nhập.
 */
function normMode(mode, speed) {
  if (mode === CUSTOM || PRESETS.some(([label]) => label === mode)) return mode;
  const hit = PRESETS.find(([, kmh]) => kmh === speed);
  return hit ? hit[0] : CUSTOM;
}

/**
 * 8 cột tĩnh từ TICK_CURVE. Cột trùng tốc độ đang chọn tô accent, cột trong
 * vùng nguy hiểm (> 200 km/h) tô warn — warn thắng accent, đúng bản vẽ
 * (cột 300 luôn vàng). Toàn bộ nội dung là hằng số của module, không có gì
 * từ backend nên dựng bằng DOM API là đủ an toàn.
 */
function renderChart(box, speed) {
  box.replaceChildren();
  for (const point of TICK_CURVE) {
    const col = document.createElement('div');
    col.className = 'sim-chart-col';

    const hz = document.createElement('span');
    hz.className = 'sim-chart-num';
    hz.textContent = String(point.hz);

    const bar = document.createElement('div');
    bar.className = 'sim-chart-bar';
    bar.style.height = `${point.hz * 8 + 4}px`;   // hình học từ bản vẽ
    if (point.kmh > WARN_KMH) bar.classList.add('sim-chart-bar--warn');
    else if (point.kmh === Math.round(speed)) bar.classList.add('sim-chart-bar--accent');

    const kmh = document.createElement('span');
    kmh.className = 'sim-chart-num';
    kmh.textContent = String(point.kmh);

    col.append(hz, bar, kmh);
    box.append(col);
  }
}
