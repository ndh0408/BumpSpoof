/*
 * wizard.js — màn "Thiết lập lần đầu" (design/spec/08-khoi-dong-lan-dau.md).
 *
 * Màn fullscreen: shell tự thêm body.is-fullscreen (chrome:'fullscreen'),
 * module này chỉ dựng nội dung trong panel-body — hai cột: rail tiến trình
 * bên trái, nội dung bước bên phải. Không có bản đồ, không đụng ctx.map.
 *
 * Tiến độ đọc/ghi qua settings wizard_step (1..4) + wizard_done. Nền tảng
 * chọn ở bước 1 CHỈ sống trong phiên (đính chính: không ghi settings.device
 * — thiết bị chọn thật ở màn Thiết bị).
 *
 * Ba chip điều kiện iOS lọc từ sự kiện 'diagnostics' sau run_diagnostics()
 * (đính chính §8) — không polling. Doctor hiện chưa có check nào tên
 * Developer Mode / DDI / Tin cậy, nên chip đứng ở "Chưa xác định" cho tới
 * khi core bổ sung; xem missing_api của vòng này.
 */

export default {
  id: 'wizard',
  title: 'Thiết lập lần đầu',
  subtitle: 'Bốn bước để máy của bạn sẵn sàng đi du lịch ảo.',
  mount,
  refresh,
  unmount,
};

/* Lệnh mẫu của thẻ 2 — copy nguyên văn qua copy_text. */
const CMD_MOUNT_DDI = 'pymobiledevice3 mounter auto-mount';

const PLATFORM_LABEL = { ios: 'iOS', android: 'Android' };

/* Luật bật/tắt nút Chạy/Dừng — bảng đính chính §4, khớp RUN_UI của shell. */
const CAN_START = new Set(['idle', 'done', 'error']);
const CAN_STOP = new Set(['starting', 'running', 'paused', 'reconnecting']);

/* Lọc kết quả doctor theo tên check — nguồn duy nhất cho các chip điều kiện.
   Mẫu bắt cả tên tiếng Anh lẫn tiếng Việt để không gãy khi core đổi nhãn. */
const PREREQ_PATTERNS = {
  dev_mode: /developer\s*mode|chế độ nhà phát triển/i,
  ddi: /disk\s*image|\bddi\b/i,
  trust: /tin cậy|trust|pair/i,
  adb: /\badb\b/i,
};

/*
 * Trạng thái màn, sống qua các lần mount trong một phiên app. Không có DOM
 * và không có lời gọi Api ở cấp module (file được import kiểm tra headless).
 */
const S = {
  step: 1,
  platform: 'ios',            // chỉ trong phiên — không ghi vào settings
  prereqs: { dev_mode: 'unknown', ddi: 'unknown', trust: 'unknown', adb: 'unknown' },
  checking: false,            // đang chạy checkPrereqs
  device: null,               // thiết bị USB đầu tiên list_devices thấy
  hint: '',                   // câu gợi ý backend trả khi không thấy máy
  deviceChosen: null,         // settings.device — điều kiện nút Chạy thử
  counts: null,               // get_boot_state().counts — không hardcode 320/12
  version: '',
  engine: 'idle',
  waypoints: 0,
  tours: [],
  tourName: '',
};

/* DOM đang mount; null khi rời màn để mọi render sau await tự bỏ qua. */
let ui = null;

/* ── vòng đời ────────────────────────────────────────────────────────────── */

function mount(ctx) {
  S.step = clampStep(ctx.settings?.wizard_step);
  S.engine = ctx.state?.engine || 'idle';

  // Path bóng Việt Nam + gradient rail lấy verbatim từ bản export 08.
  const root = ctx.el(`
    <div class="wizard-shell">
      <aside class="wizard-rail">
        <svg class="wizard-vn" viewBox="0 0 330 700" preserveAspectRatio="none"
             aria-hidden="true">
          <path d="M 2 44 L 36 30 L 67 28 L 107 2 L 143 16 L 174 23 L 205 25 L 236 83 L 218 110 L 207 122 L 196 145 L 174 161 L 169 184 L 165 207 L 161 232 L 196 267 L 223 295 L 245 318 L 274 339 L 303 369 L 316 424 L 328 479 L 316 516 L 308 548 L 268 576 L 223 599 L 201 622 L 183 640 L 152 663 L 125 682 L 122 692 L 116 655 L 112 612 L 106 600 L 140 588 L 167 574 L 194 541 L 227 527 L 243 506 L 245 456 L 234 406 L 241 369 L 214 332 L 192 299 L 169 258 L 138 226 L 103 193 L 85 166 L 94 138 L 58 115 L 36 92 Z"/>
        </svg>
        <div class="wizard-brand">
          <span class="wizard-logo">${ctx.icon('navigation')}</span>
          <span class="wizard-brand-text">
            <b class="wizard-brand-name">BumpSpoof</b>
            <span class="wizard-brand-ver mono" data-ref="ver"></span>
          </span>
        </div>
        <div class="wizard-rail-head">
          <h1 class="wizard-rail-title">Thiết lập lần đầu</h1>
          <p class="wizard-rail-sub">Bốn bước để máy của bạn sẵn sàng đi du lịch ảo.</p>
        </div>
        <ol class="wizard-steps" data-ref="steps"></ol>
        <span class="grow"></span>
        <p class="wizard-rail-foot">Mở lại bất cứ lúc nào ở Hỗ trợ → Thiết lập lần đầu.</p>
      </aside>
      <section class="wizard-main">
        <div class="wizard-content" data-ref="content"></div>
        <footer class="wizard-foot">
          <button class="btn" type="button" data-act="back" data-ref="back">
            ${ctx.icon('arrow-left', 'btn__icon')}Quay lại</button>
          <span class="grow"></span>
          <button class="wizard-skip" type="button" data-act="skip">Bỏ qua thiết lập</button>
          <button class="btn btn--primary" type="button" data-act="next" data-ref="next"></button>
        </footer>
      </section>
    </div>`);
  ctx.panel.append(root);

  ui = {
    root,
    steps: root.querySelector('[data-ref="steps"]'),
    content: root.querySelector('[data-ref="content"]'),
    back: root.querySelector('[data-ref="back"]'),
    next: root.querySelector('[data-ref="next"]'),
    ver: root.querySelector('[data-ref="ver"]'),
  };

  // Một chỗ nghe click cho cả màn — nút sinh lại mỗi render không cần rewire.
  root.addEventListener('click', (e) => { onClick(ctx, e); });

  // Kết quả doctor về qua bus; chỉ vẽ lại khi đang đứng ở bước liên quan.
  ctx.on('diagnostics', (p) => {
    if (!p || !Array.isArray(p.checks)) return;
    applyChecks(p.checks);
    if (ui && S.step === 2) renderPane(ctx);
  });
  ctx.on('state', (p) => {
    S.engine = p?.state || 'idle';
    if (ui && S.step === 4) renderPane(ctx);
  });

  renderAll(ctx);
}

async function refresh(ctx) {
  try {
    const settings = await ctx.call('get_settings');
    if (settings) {
      S.step = clampStep(settings.wizard_step);
      S.deviceChosen = settings.device || null;
    }
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
  try {
    const boot = await ctx.call('get_boot_state');
    if (boot) {
      S.version = boot.version || '';
      S.engine = boot.engine || S.engine;
      S.counts = boot.counts || null;
      if (Array.isArray(boot.waypoints)) S.waypoints = boot.waypoints.length;
    }
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
  try {
    const t = await ctx.call('list_tours');
    if (t) S.tours = [...(t.builtin || []), ...(t.saved || [])];
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
  if (!ui) return;                      // rời màn trong lúc chờ mạng
  renderAll(ctx);
  if (S.step === 2) checkPrereqs(ctx);
}

function unmount() {
  ui = null;                            // ctx.on tự nhả; không có timer nào
}

/* ── điều khiển ──────────────────────────────────────────────────────────── */

async function onClick(ctx, e) {
  const plat = e.target.closest('[data-plat]');
  if (plat) {
    S.platform = plat.dataset.plat === 'android' ? 'android' : 'ios';
    S.device = null;                    // máy thấy được thuộc nền tảng cũ
    S.hint = '';
    renderAll(ctx);
    return;
  }

  const tour = e.target.closest('[data-tour]');
  if (tour) {
    try {
      const data = await ctx.call('load_tour', tour.dataset.tour);
      S.tourName = tour.dataset.tour;
      S.waypoints = Array.isArray(data?.waypoints) ? data.waypoints.length : 0;
      ctx.toast(`Đã nạp “${S.tourName}” — ${ctx.fmt.count(S.waypoints, 'điểm')}.`, 'live');
      if (ui) renderAll(ctx);
    } catch (err) {
      ctx.toast(err.message, 'danger');
    }
    return;
  }

  const btn = e.target.closest('[data-act]');
  if (!btn || btn.disabled) return;
  switch (btn.dataset.act) {
    case 'back':
      setStep(ctx, S.step - 1);
      break;
    case 'next':
      if (S.step < 4) setStep(ctx, S.step + 1);
      else finish(ctx);
      break;
    case 'skip':
      finish(ctx);
      break;
    case 'recheck':
      checkPrereqs(ctx);
      break;
    case 'open-device':
      ctx.go('device');
      break;
    case 'open-library':
      ctx.go('library');
      break;
    case 'copy':
      try {
        await ctx.call('copy_text', CMD_MOUNT_DDI);
        ctx.toast('Đã sao chép lệnh.', 'live');
      } catch (err) {
        ctx.toast(err.message, 'danger');
      }
      break;
    case 'run':
      try {
        await ctx.call('start_route');  // trạng thái nút đổi theo sự kiện 'state'
      } catch (err) {
        ctx.toast(err.message, 'danger');
      }
      break;
    case 'stop':
      try {
        await ctx.call('stop_run');
      } catch (err) {
        ctx.toast(err.message, 'danger');
      }
      break;
  }
}

async function setStep(ctx, n) {
  const step = Math.min(4, Math.max(1, n));
  if (step === S.step) return;
  S.step = step;
  renderAll(ctx);
  if (step === 2) checkPrereqs(ctx);
  if (step === 4) refreshRoute(ctx);    // tuyến có thể vừa được nạp ở bước 3
  try {
    await ctx.call('set_settings', { wizard_step: step });
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
}

/* Hoàn tất hoặc Bỏ qua: ghi cờ rồi về màn Tuyến. Ghi hỏng thì Ở LẠI —
   một wizard tự đóng mà không nhớ gì sẽ hiện lại mỗi lần mở app.
   v2: hoàn thành theo NỀN TẢNG vừa thiết lập (wizard.json schema 2), không
   còn một boolean chung cho cả iOS lẫn Android. */
async function finish(ctx) {
  try {
    await ctx.call('complete_wizard', S.platform);
  } catch (err) {
    ctx.toast(err.message, 'danger');
    return;
  }
  ctx.go('route');
}

/*
 * Kích một vòng kiểm tra điều kiện: doctor (kết quả về qua sự kiện
 * 'diagnostics') + quét thiết bị USB. Đây là hành động một lần do người dùng
 * hoặc việc vào bước 2 kích — không phải polling.
 */
async function checkPrereqs(ctx) {
  if (S.checking) return;
  S.checking = true;
  if (ui && S.step === 2) renderPane(ctx);
  try {
    await ctx.call('run_diagnostics', false);   // bỏ probe mạng: chip không cần
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
  try {
    const res = await ctx.call('list_devices', S.platform, 'usb');
    S.device = res?.devices?.[0] || null;
    S.hint = res?.hint || '';
  } catch (err) {
    S.device = null;
    ctx.toast(err.message, 'danger');
  }
  S.checking = false;
  if (ui && S.step === 2) renderPane(ctx);
}

async function refreshRoute(ctx) {
  try {
    const r = await ctx.call('get_route');
    if (r) S.waypoints = Array.isArray(r.waypoints) ? r.waypoints.length : 0;
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
  if (ui && S.step === 4) renderPane(ctx);
}

function applyChecks(checks) {
  for (const [key, pat] of Object.entries(PREREQ_PATTERNS)) {
    const hit = checks.find((c) => pat.test(String(c?.name || '')));
    // Không thấy check tương ứng thì GIỮ 'unknown' — không đoán bừa "xong".
    if (hit) S.prereqs[key] = hit.status === 'PASS' ? 'done' : 'pending';
  }
}

function clampStep(v) {
  const n = Math.round(Number(v));
  return Number.isFinite(n) ? Math.min(4, Math.max(1, n)) : 1;
}

function canStart() {
  return CAN_START.has(S.engine) && Boolean(S.deviceChosen) && S.waypoints >= 2;
}

/* ── vẽ ──────────────────────────────────────────────────────────────────── */

function renderAll(ctx) {
  if (!ui) return;
  renderRail(ctx);
  renderPane(ctx);
  renderFoot(ctx);
}

/* Bốn hàng của rail trái — phụ đề SINH TỪ STATE, không chép ảnh chụp. */
function stepRows(ctx) {
  const plat = PLATFORM_LABEL[S.platform];
  return [
    {
      title: 'Chọn nền tảng',
      sub: S.step > 1 ? `${plat} · đã chọn` : 'iOS hoặc Android',
    },
    {
      title: 'Chuẩn bị thiết bị',
      sub: S.platform === 'ios'
        ? 'Developer Mode · DDI · Tin cậy'
        : 'adb · Gỡ lỗi USB · Cho phép',
    },
    {
      title: 'Chọn tuyến đầu tiên',
      sub: S.counts
        ? `${ctx.fmt.count(S.counts.places, 'địa điểm')} · `
          + ctx.fmt.count(S.counts.tours, 'tuyến dựng sẵn')
        : 'tuyến dựng sẵn trong Thư viện',
    },
    {
      title: 'Chạy thử 30 giây',
      sub: 'kiểm tra vị trí đã đổi chưa',
    },
  ];
}

function renderRail(ctx) {
  ui.ver.textContent = S.version;
  ui.steps.replaceChildren();
  stepRows(ctx).forEach((row, i) => {
    const n = i + 1;
    const li = ctx.el(`
      <li class="wizard-step">
        <span class="wizard-step-track">
          <span class="wizard-step-dot"></span>
          <span class="wizard-step-line"></span>
        </span>
        <span class="wizard-step-text">
          <span class="wizard-step-title"></span>
          <span class="wizard-step-sub"></span>
        </span>
      </li>`);
    if (n < S.step) li.classList.add('wizard-step--done');
    else if (n === S.step) li.classList.add('wizard-step--current');
    const dot = li.querySelector('.wizard-step-dot');
    if (n < S.step) dot.innerHTML = ctx.icon('check');   // sprite của mình, literal
    else dot.textContent = String(n);
    li.querySelector('.wizard-step-title').textContent = row.title;
    li.querySelector('.wizard-step-sub').textContent = row.sub;
    ui.steps.append(li);
  });
}

function renderFoot(ctx) {
  ui.back.disabled = S.step <= 1;
  ui.next.replaceChildren();
  // Icon đứng trước nhãn theo cấu trúc Button của design, kể cả arrow-right.
  ui.next.insertAdjacentHTML(
    'afterbegin', ctx.icon(S.step < 4 ? 'arrow-right' : 'check', 'btn__icon'));
  ui.next.append(S.step < 4 ? 'Tiếp tục' : 'Hoàn tất');
}

function renderPane(ctx) {
  if (!ui) return;
  const build = [buildStep1, buildStep2, buildStep3, buildStep4][S.step - 1];
  ui.content.replaceChildren(build(ctx));
}

/* Khung chung của một bước: eyebrow + tiêu đề + mô tả + thân. */
function pane(ctx, title, desc) {
  const box = ctx.el(`
    <div class="wizard-pane">
      <span class="wizard-eyebrow"></span>
      <div class="wizard-head">
        <h2 class="wizard-title"></h2>
        <p class="wizard-desc"></p>
      </div>
      <div class="wizard-pane-body"></div>
    </div>`);
  box.querySelector('.wizard-eyebrow').textContent = `BƯỚC ${S.step} / 4`;
  box.querySelector('.wizard-title').textContent = title;
  box.querySelector('.wizard-desc').textContent = desc;
  return box;
}

/* ── bước 1: chọn nền tảng ───────────────────────────────────────────────── */

function buildStep1(ctx) {
  const box = pane(ctx, 'Chọn nền tảng',
    'Máy bạn muốn đổi vị trí là iPhone hay Android? Chọn xong vẫn đổi lại '
    + 'được bất cứ lúc nào.');
  box.querySelector('.wizard-pane-body').append(ctx.el(`
    <div class="wizard-plats">
      <button class="wizard-plat" type="button" data-plat="ios">
        ${ctx.icon('smartphone')}
        <span class="wizard-plat-name">iPhone (iOS)</span>
        <span class="wizard-plat-sub">USB hoặc WiFi · iOS 17+ cần mount DDI một lần</span>
      </button>
      <button class="wizard-plat" type="button" data-plat="android">
        ${ctx.icon('tablet-smartphone')}
        <span class="wizard-plat-name">Android</span>
        <span class="wizard-plat-sub">adb qua USB · máy thật hoặc giả lập</span>
      </button>
    </div>`));
  for (const b of box.querySelectorAll('[data-plat]')) {
    b.setAttribute('aria-selected', String(b.dataset.plat === S.platform));
  }
  return box;
}

/* ── bước 2: chuẩn bị thiết bị ───────────────────────────────────────────── */

function buildStep2(ctx) {
  const ios = S.platform === 'ios';
  const box = pane(ctx,
    ios ? 'Chuẩn bị iPhone' : 'Chuẩn bị máy Android',
    'Ba việc làm một lần duy nhất. Xong rồi thì những lần sau chỉ cần cắm cáp '
    + 'là chạy.');
  const body = box.querySelector('.wizard-pane-body');

  const tasks = ios
    ? [
        ['Bật Developer Mode',
         'Cài đặt → Quyền riêng tư & Bảo mật → Chế độ nhà phát triển, rồi '
         + 'khởi động lại máy.',
         S.prereqs.dev_mode, false],
        ['Mount Developer Disk Image',
         'iOS 17+ bắt buộc có DDI thì DVT mới set được vị trí. Cắm vào Xcode '
         + 'một lần là xong — app cố tình không tự mount vì upload ảnh dễ làm '
         + 'rớt tunnel.',
         S.prereqs.ddi, true],
        ['Mở khoá máy và bấm Tin cậy',
         'Cắm cáp USB, mở khoá màn hình, chọn Tin cậy trên hộp thoại của iPhone.',
         S.prereqs.trust, false],
      ]
    : [
        ['Cài adb (platform-tools)',
         'Tải Android platform-tools rồi thêm adb vào PATH. Giả lập '
         + 'LDPlayer/MuMu thường kèm sẵn adb.',
         S.prereqs.adb, false],
        ['Bật Gỡ lỗi USB',
         'Cài đặt → Giới thiệu điện thoại → chạm 7 lần vào Số bản dựng, rồi '
         + 'bật Gỡ lỗi USB trong Tuỳ chọn nhà phát triển.',
         S.device ? 'done' : 'pending', false],
        ['Cắm cáp và cho phép máy tính',
         'Cắm USB, chọn Cho phép trên hộp thoại gỡ lỗi USB của điện thoại.',
         S.device ? 'done' : 'pending', false],
      ];

  const wrap = document.createElement('div');
  wrap.className = 'wizard-tasks';
  tasks.forEach(([title, desc, state, withCmd], i) => {
    wrap.append(taskCard(ctx, i + 1, title, desc, state,
                         withCmd ? cmdRow(ctx) : null));
  });

  body.append(wrap, seenBanner(ctx), ctx.el(`
    <div class="row">
      <button class="btn btn--ghost" type="button" data-act="open-device">
        ${ctx.icon('smartphone', 'btn__icon')}Mở màn Thiết bị</button>
    </div>`));
  return box;
}

function taskCard(ctx, num, title, desc, state, extra) {
  const card = ctx.el(`
    <div class="wizard-task">
      <span class="wizard-task-num"></span>
      <span class="wizard-task-body">
        <b class="wizard-task-title"></b>
        <span class="wizard-task-desc"></span>
      </span>
      <span class="wizard-task-chip"></span>
    </div>`);
  if (state === 'done') card.classList.add('wizard-task--done');
  card.querySelector('.wizard-task-num').textContent = String(num);
  card.querySelector('.wizard-task-title').textContent = title;
  card.querySelector('.wizard-task-desc').textContent = desc;
  card.querySelector('.wizard-task-chip').append(prereqChip(state));
  if (extra) card.querySelector('.wizard-task-body').append(extra);
  return card;
}

/* Chip 3 giá trị của spec: done → "Đã xong", pending → "Đang chờ",
   unknown → "Chưa xác định" (hoặc "Đang kiểm tra…" khi vòng check đang chạy). */
function prereqChip(state) {
  const chip = document.createElement('span');
  chip.className = 'chip';
  if (state === 'done') chip.classList.add('chip--live');
  chip.innerHTML = '<span class="chip__dot"></span>';   // literal của mình
  chip.append(state === 'done' ? 'Đã xong'
    : state === 'pending' ? 'Đang chờ'
      : S.checking ? 'Đang kiểm tra…' : 'Chưa xác định');
  return chip;
}

function cmdRow(ctx) {
  const row = ctx.el(`
    <span class="wizard-cmd">
      ${ctx.icon('terminal')}
      <code class="wizard-cmd-text"></code>
      <button class="wizard-cmd-copy" type="button" data-act="copy"
              title="Sao chép lệnh">${ctx.icon('copy')}</button>
    </span>`);
  row.querySelector('.wizard-cmd-text').textContent = CMD_MOUNT_DDI;
  return row;
}

/* Banner "Đang thấy" — câu SINH TỪ STATE (thiết bị + DDI), không chép ảnh. */
function seenBanner(ctx) {
  const banner = ctx.el(`
    <div class="wizard-seen">
      <span class="wizard-seen-dot"></span>
      <span class="wizard-seen-text"></span>
      <button class="wizard-seen-link" type="button" data-act="recheck">
        Kiểm tra lại</button>
    </div>`);
  if (S.device) banner.classList.add('wizard-seen--live');
  banner.querySelector('.wizard-seen-text').textContent = seenText();
  return banner;
}

function seenText() {
  if (S.device) {
    const bits = [S.device.name || 'Thiết bị'];
    if (S.device.os) bits.push(`${PLATFORM_LABEL[S.platform]} ${S.device.os}`);
    bits.push(S.platform === 'ios' ? 'USB' : 'adb USB');
    let tail = ' — sẵn sàng cho bước tiếp theo.';
    if (S.platform === 'ios') {
      tail = S.prereqs.ddi === 'done'
        ? ' — DDI đã mount, sẵn sàng cho bước tiếp theo.'
        : S.prereqs.ddi === 'pending'
          ? ' — DDI chưa mount, chạy lệnh ở thẻ 2.'
          : ' — chưa xác nhận được DDI.';
    }
    return `Đang thấy: ${bits.join(' · ')}${tail}`;
  }
  if (S.checking) return 'Đang tìm thiết bị qua USB…';
  return S.hint
    || `Chưa thấy ${S.platform === 'ios' ? 'iPhone' : 'máy Android'} nào qua `
       + 'USB — cắm cáp, mở khoá máy rồi bấm Kiểm tra lại.';
}

/* ── bước 3: chọn tuyến đầu tiên ─────────────────────────────────────────── */

function buildStep3(ctx) {
  const box = pane(ctx, 'Chọn tuyến đầu tiên', S.counts
    ? `Nạp thử một tuyến dựng sẵn — thư viện có ${ctx.fmt.count(S.counts.places, 'địa điểm')} `
      + `và ${ctx.fmt.count(S.counts.tours, 'tuyến')}.`
    : 'Nạp thử một tuyến dựng sẵn từ thư viện.');
  const body = box.querySelector('.wizard-pane-body');

  if (S.tours.length) {
    const grid = document.createElement('div');
    grid.className = 'wizard-tours';
    for (const t of S.tours.slice(0, 6)) {
      const card = ctx.el(`
        <button class="tour-card" type="button">
          <span class="tour-card__head"><span class="tour-card__title"></span></span>
          <span class="tour-card__meta"><span class="chip chip--mono"></span></span>
          <span class="tour-card__foot"><span></span></span>
        </button>`);
      card.dataset.tour = t.name;               // dataset: gán an toàn, không parse
      card.setAttribute('aria-selected', String(S.tourName === t.name));
      card.querySelector('.tour-card__title').textContent = t.name;
      card.querySelector('.chip').textContent = ctx.fmt.count(t.points, 'điểm');
      card.querySelector('.tour-card__foot span').textContent =
        t.builtin ? 'Tuyến dựng sẵn' : 'Tuyến đã lưu';
      grid.append(card);
    }
    body.append(grid);
  } else {
    body.append(ctx.el(`
      <div class="empty">${ctx.icon('route')}
        <p>Chưa đọc được danh sách tuyến dựng sẵn.</p></div>`));
  }

  body.append(ctx.el(`
    <div class="row">
      <button class="btn btn--ghost" type="button" data-act="open-library">
        ${ctx.icon('library', 'btn__icon')}Mở Thư viện xem tất cả</button>
    </div>`));
  return box;
}

/* ── bước 4: chạy thử ────────────────────────────────────────────────────── */

function buildStep4(ctx) {
  const box = pane(ctx, 'Chạy thử 30 giây',
    'Bấm Chạy thử rồi mở Bản đồ trên máy — vị trí phải nhảy tới điểm đầu '
    + 'tuyến. Bấm Dừng là vị trí thật được khôi phục ngay.');
  const body = box.querySelector('.wizard-pane-body');

  const checks = document.createElement('div');
  checks.className = 'wizard-checks';
  checks.append(
    checkRow(ctx, Boolean(S.deviceChosen),
      S.deviceChosen ? `Thiết bị: ${S.deviceChosen.name || 'đã chọn'}`
                     : 'Chưa chọn thiết bị',
      S.deviceChosen ? 'đã chọn ở màn Thiết bị'
                     : 'mở màn Thiết bị để chọn máy'),
    checkRow(ctx, S.waypoints >= 2,
      S.waypoints >= 2 ? `Tuyến: ${ctx.fmt.count(S.waypoints, 'điểm')}`
                       : 'Tuyến chưa đủ điểm',
      S.waypoints >= 2 ? (S.tourName || 'tuyến hiện tại')
                       : 'quay lại bước 3 để nạp một tuyến'),
  );

  const acts = ctx.el(`
    <div class="row">
      <button class="btn btn--go" type="button" data-act="run">
        ${ctx.icon('play', 'btn__icon')}Chạy thử</button>
      <button class="btn btn--danger" type="button" data-act="stop">
        ${ctx.icon('square', 'btn__icon')}Dừng</button>
    </div>`);
  // Luật đính chính §4: Chạy cần engine nghỉ + thiết bị + đủ điểm;
  // Dừng bật ở starting/running/paused/reconnecting, tắt ở stopping.
  acts.querySelector('[data-act="run"]').disabled = !canStart();
  acts.querySelector('[data-act="stop"]').disabled = !CAN_STOP.has(S.engine);

  const note = document.createElement('p');
  note.className = 'wizard-run-note';
  note.textContent = runNote();

  body.append(checks, acts, note);
  return box;
}

function checkRow(ctx, ok, title, detail) {
  const row = ctx.el(`
    <div class="check-row">
      <span class="check-row__mark"></span>
      <span class="check-row__text"><b class="check-row__title"></b>
        <span class="check-row__detail"></span></span>
    </div>`);
  row.classList.add(ok ? 'check-row--ok' : 'check-row--fail');
  row.querySelector('.check-row__mark').innerHTML = ctx.icon(ok ? 'check' : 'x');
  row.querySelector('.check-row__title').textContent = title;
  row.querySelector('.check-row__detail').textContent = detail;
  return row;
}

/* Dòng trạng thái dưới hai nút — sinh từ trạng thái engine thật. */
function runNote() {
  const byState = {
    starting: 'Đang kết nối thiết bị…',
    running: 'Đang chạy — mở Bản đồ trên máy để kiểm tra vị trí.',
    paused: 'Đang tạm dừng.',
    reconnecting: 'Mất kết nối, đang thử nối lại…',
    stopping: 'Đang dừng và khôi phục vị trí thật…',
    done: 'Chuyến thử đã xong — vị trí thật đã được khôi phục.',
    error: 'Khởi động thất bại — xem thông báo lỗi phía trên.',
  };
  if (byState[S.engine]) return byState[S.engine];
  if (canStart()) return 'Sẵn sàng — bấm Chạy thử.';
  const why = [];
  if (!S.deviceChosen) why.push('chưa chọn thiết bị');
  if (S.waypoints < 2) why.push('tuyến cần ít nhất 2 điểm');
  return `Chưa chạy được: ${why.join(' · ')}.`;
}
