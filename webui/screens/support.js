/*
 * support.js — màn "Hỗ trợ".
 *
 * Theo đính chính §9: "Hỗ trợ" là MÀN trên rail; bảng chẩn đoán của spec 06
 * là MODAL mở từ trong màn này. Panel gồm bốn nhóm: chẩn đoán hệ thống,
 * nhật ký & dữ liệu, thiết lập lần đầu (điểm vào wizard) và giới thiệu app.
 *
 * Nguồn dữ liệu duy nhất cho sức khoẻ hệ thống là run_diagnostics() → sự kiện
 * 'diagnostics' (đính chính §8). Mỗi dòng check hiển thị detail nguyên văn —
 * core chưa đo mili-giây từng dịch vụ mạng (net.probe), xem missing_api.
 */

export default {
  id: 'support',
  title: 'Hỗ trợ',
  subtitle: 'Chẩn đoán, log, thiết lập',
  mount: mount,
  refresh: refresh,
  unmount: unmount,
};

/* Trạng thái module — chỉ là tham chiếu, KHÔNG đụng DOM lúc import (luật R7).
   `last` sống qua các lần chuyển màn để quay lại vẫn thấy kết quả cũ. */
let els = null;
let last = null;          // payload 'diagnostics' gần nhất + thời điểm nhận
let running = false;
let onKey = null;

/* Badge ba màu của dòng check. Tra bảng rồi classList.add nguyên token —
   không nội suy một phần tên class trong template (luật R4). */
const BADGE_CLASS = {
  PASS: 'support-doctor-row__badge--pass',
  WARN: 'support-doctor-row__badge--warn',
  FAIL: 'support-doctor-row__badge--fail',
};

/** Giờ đồng hồ HH:MM:SS cho dòng "chạy lúc …" — thời gian, không phải số liệu. */
function wallClock(date) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}

/* ── mount ───────────────────────────────────────────────────────────────── */

function mount(ctx) {
  running = false;
  els = {};

  /* 1 · Chẩn đoán hệ thống — nút chính mở modal và chạy doctor. */
  const diag = ctx.el(`
    <section class="section">
      <p class="section-label">Chẩn đoán hệ thống</p>
      <div class="support-card">
        <div class="row">
          <span class="support-glyph">${ctx.icon('stethoscope')}</span>
          <p class="support-card__text">Kiểm tra Python, thư viện đi kèm, adb và
            các dịch vụ mạng — chạy ngay trong app, không cần cắm thiết bị.</p>
        </div>
        <div class="row hidden" data-last>
          <span class="chip chip--live chip--mono" data-tally></span>
          <span class="support-card__hint" data-lastrun></span>
        </div>
        <button class="btn btn--primary btn--block" type="button" data-run>
          ${ctx.icon('stethoscope', 'btn__icon')}<span data-run-label>Chẩn đoán ngay</span>
        </button>
      </div>
    </section>`);

  /* 2 · Nhật ký & dữ liệu — số liệu đệm từ cache_stats(), đổ ở refresh. */
  const data = ctx.el(`
    <section class="section">
      <p class="section-label">Nhật ký &amp; dữ liệu</p>
      <div class="support-kv">
        <div class="support-kv__row">
          <span class="support-kv__key">Thư mục</span>
          <span class="support-kv__val mono" data-dir>—</span></div>
        <div class="support-kv__row">
          <span class="support-kv__key">Đệm bản đồ</span>
          <span class="support-kv__val" data-tiles>—</span></div>
        <div class="support-kv__row">
          <span class="support-kv__key">Đệm tuyến</span>
          <span class="support-kv__val" data-routes>—</span></div>
      </div>
      <div class="support-btn-grid">
        <button class="btn" type="button" data-open-data>
          ${ctx.icon('folder-open', 'btn__icon')}Thư mục dữ liệu</button>
        <button class="btn" type="button" data-open-logs>
          ${ctx.icon('terminal', 'btn__icon')}Thư mục log</button>
        <button class="btn" type="button" data-debug-bundle
                title="ZIP đã lọc: doctor, trạng thái transport, log đuôi">
          ${ctx.icon('download', 'btn__icon')}Xuất gói debug</button>
      </div>
    </section>`);

  /* 3 · Thiết lập lần đầu — điểm vào wizard nằm ở màn này (đính chính §9). */
  const wizard = ctx.el(`
    <section class="section">
      <p class="section-label">Thiết lập lần đầu</p>
      <div class="support-card">
        <div class="row">
          <span class="support-glyph">${ctx.icon('lightbulb')}</span>
          <p class="support-card__text">Bốn bước để chạy chuyến đầu tiên:
            thiết bị, tuyến, mô phỏng, chạy. Mở lại bất cứ lúc nào.</p>
        </div>
        <div class="support-btn-grid">
          <button class="btn btn--primary" type="button" data-wizard>
            ${ctx.icon('arrow-right', 'btn__icon')}Mở thiết lập</button>
          <button class="btn" type="button" data-wizard-reset
                  title="Xoá tiến độ hướng dẫn và mở lại từ đầu">
            ${ctx.icon('rotate-ccw', 'btn__icon')}Chạy lại hướng dẫn</button>
        </div>
      </div>
    </section>`);

  /* 3.5 · Doctor theo nền tảng — check mức THIẾT BỊ mà doctor hệ thống không
     đụng tới: adb/thiết bị/Companion/mock-location cho Android; pm3/tunnel/
     trust/WiFi cho iOS. Kết quả về qua sự kiện 'device-diagnostics'. */
  const devDoctor = ctx.el(`
    <section class="section">
      <p class="section-label">Chẩn đoán thiết bị</p>
      <div class="support-btn-grid">
        <button class="btn" type="button" data-devdoctor="android">
          ${ctx.icon('smartphone', 'btn__icon')}Doctor Android</button>
        <button class="btn" type="button" data-devdoctor="ios">
          ${ctx.icon('stethoscope', 'btn__icon')}Doctor iOS</button>
      </div>
      <div class="stack-list hidden" data-devchecks></div>
    </section>`);

  /* 4 · Giới thiệu — version + số liệu từ get_boot_state, hai khối văn bản
     riêng tư/pháp lý là nội dung tĩnh của bản vẽ (spec 06, mục 17). */
  const about = ctx.el(`
    <section class="section">
      <p class="section-label">Giới thiệu</p>
      <div class="support-about">
        <div class="support-about__brand">
          <span class="support-mark"></span>
          <div class="grow">
            <span class="support-about__name">BumpSpoof</span>
            <span class="support-about__meta mono" data-version>—</span>
          </div>
        </div>
        <div class="support-kv">
          <div class="support-kv__row">
            <span class="support-kv__key">Địa điểm</span>
            <span class="support-kv__val" data-places>—</span></div>
          <div class="support-kv__row">
            <span class="support-kv__key">Tuyến dựng sẵn</span>
            <span class="support-kv__val" data-tours>—</span></div>
        </div>
        <div class="note note--live">${ctx.icon('shield-check', 'note__icon')}
          <span>Toàn bộ dữ liệu ở máy bạn. Không máy chủ riêng, không telemetry.</span></div>
        <div class="note note--warn">${ctx.icon('triangle-alert', 'note__icon')}
          <span>Chỉ dùng trên thiết bị của chính bạn. Giả lập vị trí có thể vi
            phạm điều khoản của một số ứng dụng.</span></div>
      </div>
    </section>`);

  /* Modal Chẩn đoán (spec 06). Gắn vào ctx.panel dù position:fixed — shell
     replaceChildren() lúc rời màn sẽ tự dọn nó, không cần gỡ tay. */
  const modal = ctx.el(`
    <div class="support-modal hidden" data-modal>
      <div class="support-doctor" role="dialog" aria-modal="true"
           aria-label="Chẩn đoán hệ thống">
        <header class="support-doctor__head">
          <span class="support-glyph">${ctx.icon('stethoscope')}</span>
          <div class="grow">
            <h2 class="support-doctor__title">Chẩn đoán hệ thống</h2>
            <p class="support-doctor__sub mono" data-sub>chưa chạy lần nào</p>
          </div>
          <span class="chip chip--live chip--mono hidden" data-mtally></span>
          <button class="icon-btn" type="button" data-close aria-label="Đóng">
            ${ctx.icon('x')}</button>
        </header>
        <div class="support-doctor__body">
          <div class="support-doctor__checks" data-checks>
            <div class="empty">${ctx.icon('stethoscope')}
              <p>Chưa có kết quả.<br>Bấm “Chẩn đoán lại” để kiểm tra.</p></div>
          </div>
          <aside class="support-doctor__aside">
            <div class="support-about__brand">
              <span class="support-mark"></span>
              <div class="grow">
                <span class="support-about__name">BumpSpoof</span>
                <span class="support-about__meta mono" data-mversion>—</span>
              </div>
            </div>
            <div class="support-kv">
              <div class="support-kv__row">
                <span class="support-kv__key">Dữ liệu</span>
                <span class="support-kv__val mono" data-mdir>—</span></div>
              <div class="support-kv__row">
                <span class="support-kv__key">Python</span>
                <span class="support-kv__val mono" data-mpython>—</span></div>
              <div class="support-kv__row">
                <span class="support-kv__key">Hệ điều hành</span>
                <span class="support-kv__val" data-mos>—</span></div>
              <div class="support-kv__row">
                <span class="support-kv__key">Địa điểm</span>
                <span class="support-kv__val" data-mplaces>—</span></div>
            </div>
            <div class="note note--live">${ctx.icon('shield-check', 'note__icon')}
              <span>Toàn bộ dữ liệu ở máy bạn. Không máy chủ riêng, không telemetry.</span></div>
            <div class="note note--warn">${ctx.icon('triangle-alert', 'note__icon')}
              <span>Chỉ dùng trên thiết bị của chính bạn. Giả lập vị trí có thể
                vi phạm điều khoản của một số ứng dụng.</span></div>
          </aside>
        </div>
        <footer class="support-doctor__foot">
          <p class="support-doctor__summary grow" data-summary></p>
          <button class="btn" type="button" data-logs>
            ${ctx.icon('folder-open', 'btn__icon')}Mở thư mục log</button>
          <button class="btn" type="button" data-copy disabled>
            ${ctx.icon('copy', 'btn__icon')}Sao chép báo cáo</button>
          <button class="btn btn--primary" type="button" data-rerun>
            ${ctx.icon('refresh-cw', 'btn__icon')}Chẩn đoán lại</button>
        </footer>
      </div>
    </div>`);

  ctx.panel.append(diag, data, wizard, devDoctor, about, modal);

  const q = (sel) => ctx.panel.querySelector(sel);
  els = {
    tally: q('[data-tally]'),
    lastRow: q('[data-last]'),
    lastRun: q('[data-lastrun]'),
    runBtn: q('[data-run]'),
    runLabel: q('[data-run-label]'),
    modal,
    sub: q('[data-sub]'),
    mtally: q('[data-mtally]'),
    checks: q('[data-checks]'),
    summary: q('[data-summary]'),
    copyBtn: q('[data-copy]'),
    rerunBtn: q('[data-rerun]'),
  };

  /* Nút chính: mở modal rồi chạy một lượt mới (doctor rẻ, vài giây). */
  els.runBtn.addEventListener('click', () => {
    openModal();
    if (!running) startRun(ctx);
  });
  els.rerunBtn.addEventListener('click', () => {
    if (!running) startRun(ctx);
  });

  els.copyBtn.addEventListener('click', async () => {
    if (!last?.report) return;
    try {
      const res = await ctx.call('copy_text', last.report);
      if (res?.copied) ctx.toast('Đã sao chép báo cáo chẩn đoán.', 'live');
      else ctx.toast('Không sao chép được — thử lại sau.', 'warn');
    } catch (err) {
      ctx.toast(err.message, 'danger');
    }
  });

  const openLogs = async () => {
    try {
      const res = await ctx.call('open_logs');
      if (res && res.opened === false) {
        ctx.toast('Không mở được thư mục log.', 'warn');
      }
    } catch (err) {
      ctx.toast(err.message, 'danger');
    }
  };
  q('[data-logs]').addEventListener('click', openLogs);
  q('[data-open-logs]').addEventListener('click', openLogs);

  q('[data-open-data]').addEventListener('click', async () => {
    try {
      const res = await ctx.call('open_data_dir');
      if (res && res.opened === false) {
        ctx.toast('Không mở được thư mục dữ liệu.', 'warn');
      }
    } catch (err) {
      ctx.toast(err.message, 'danger');
    }
  });

  q('[data-wizard]').addEventListener('click', () => ctx.go('wizard'));

  // Chạy lại hướng dẫn: xoá tiến độ (cả hai nền tảng) rồi vào thẳng wizard.
  q('[data-wizard-reset]').addEventListener('click', async () => {
    try {
      await ctx.call('reset_wizard');
      ctx.go('wizard');
    } catch (err) {
      ctx.toast(err.message, 'danger');
    }
  });

  // Gói debug: worker Python dựng ZIP rồi toast kèm đường dẫn.
  q('[data-debug-bundle]').addEventListener('click', async () => {
    try {
      await ctx.call('export_debug_bundle');
    } catch (err) {
      ctx.toast(err.message, 'danger');
    }
  });

  // Doctor theo nền tảng: kết quả về qua sự kiện 'device-diagnostics'.
  for (const btn of [q('[data-devdoctor="android"]'), q('[data-devdoctor="ios"]')]) {
    btn.addEventListener('click', async () => {
      try {
        devDoctorPending = true;
        renderDevChecks(ctx, null);
        await ctx.call('run_device_diagnostics',
                       btn.getAttribute('data-devdoctor'));
      } catch (err) {
        devDoctorPending = false;
        renderDevChecks(ctx, { failed: true, error: err.message });
      }
    });
  }

  q('[data-close]').addEventListener('click', closeModal);
  modal.addEventListener('click', (e) => {
    if (e.target === modal) closeModal();       // bấm nền mờ = đóng
  });
  onKey = (e) => {
    if (e.key === 'Escape' && els && !els.modal.classList.contains('hidden')) {
      closeModal();
    }
  };
  document.addEventListener('keydown', onKey);

  /* Kết quả về qua sự kiện — không poll backend (luật R13). Cũng bắt được
     lượt doctor do màn khác kích hoạt (nguồn duy nhất, đính chính §8). */
  ctx.on('diagnostics', (payload) => onDiagnostics(ctx, payload));
  ctx.on('device-diagnostics', (payload) => {
    devDoctorPending = false;
    renderDevChecks(ctx, payload);
  });

  // Quay lại màn: dựng lại kết quả lần chạy trước thay vì bảng trống.
  if (last) renderResult(ctx, last);
}

/* ── device doctor (Android/iOS) ─────────────────────────────────────────── */

let devDoctorPending = false;

const DEV_BADGE_CLASS = {
  PASS: 'support-doctor-row__badge--pass',
  WARN: 'support-doctor-row__badge--warn',
  FAIL: 'support-doctor-row__badge--fail',
};

function renderDevChecks(ctx, payload) {
  if (!els) return;
  const box = ctx.panel.querySelector('[data-devchecks]');
  if (!box) return;
  box.classList.remove('hidden');
  box.replaceChildren();
  if (devDoctorPending && !payload) {
    const row = document.createElement('p');
    row.className = 'device-caption';
    row.textContent = 'Đang chạy chẩn đoán thiết bị…';
    box.append(row);
    return;
  }
  if (!payload || payload.failed) {
    const p = document.createElement('p');
    p.className = 'device-caption';
    p.textContent = payload?.error || 'Chẩn đoán thất bại.';
    box.append(p);
    return;
  }
  const head = document.createElement('p');
  head.className = 'device-caption';
  head.textContent = `${payload.platform === 'android' ? 'Android' : 'iOS'} — `
    + `${payload.summary || ''}`;
  box.append(head);
  for (const c of payload.checks ?? []) {
    const row = document.createElement('div');
    row.className = 'check-row';
    const badge = document.createElement('span');
    badge.className =
      `support-doctor-row__badge ${DEV_BADGE_CLASS[c.status] || ''}`;
    badge.textContent = c.status === 'UNKNOWN' ? '❔' : c.status;
    const text = document.createElement('span');
    text.className = 'check-row__text';
    const title = document.createElement('b');
    title.textContent = c.name;
    const detail = document.createElement('span');
    detail.textContent = c.detail || '';
    text.append(title, detail);
    row.append(badge, text);
    box.append(row);
  }
}

/* ── refresh: dữ liệu tĩnh cho panel + aside ─────────────────────────────── */

async function refresh(ctx) {
  try {
    const boot = await ctx.call('get_boot_state');
    const counts = boot?.counts ?? {};
    if (boot?.version) {
      ctx.text('[data-version]', boot.version);
      // Sau lượt doctor đầu, dòng này được thay bằng "version · HĐH".
      ctx.text('[data-mversion]', boot.version);
    }
    ctx.text('[data-places]', counts.places == null
      ? '—' : ctx.fmt.count(counts.places, 'địa điểm Việt Nam'));
    ctx.text('[data-tours]', counts.tours == null
      ? '—' : ctx.fmt.count(counts.tours, 'tuyến dựng sẵn'));
    ctx.text('[data-mplaces]', counts.places == null ? '—'
      : `${ctx.fmt.count(counts.places, 'địa điểm')} · ${ctx.fmt.count(counts.tours ?? 0, 'tuyến')}`);
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }

  try {
    const cache = await ctx.call('cache_stats');
    ctx.text('[data-dir]', cache?.dir ?? '—');
    ctx.text('[data-mdir]', cache?.dir ?? '—');
    const tiles = cache?.tiles;
    ctx.text('[data-tiles]', tiles == null ? '—'
      : `${ctx.fmt.count(tiles.files, 'file')} · ${ctx.fmt.megabytes(tiles.mb)}`);
    const routes = cache?.routes;
    ctx.text('[data-routes]', routes == null ? '—'
      : ctx.fmt.count(routes.files, 'file')
        + (routes.mb == null ? '' : ` · ${ctx.fmt.megabytes(routes.mb)}`));
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
}

/* ── unmount ─────────────────────────────────────────────────────────────── */

function unmount() {
  if (onKey) {
    document.removeEventListener('keydown', onKey);
    onKey = null;
  }
  running = false;
  els = null;         // DOM của màn do shell dọn; `last` giữ lại làm cache
}

/* ── doctor ──────────────────────────────────────────────────────────────── */

async function startRun(ctx) {
  if (running) return;
  setRunning(true);
  showRunning(ctx);
  try {
    // Chạy trên worker Python; kết quả về bằng sự kiện 'diagnostics'.
    await ctx.call('run_diagnostics', true);
  } catch (err) {
    setRunning(false);
    ctx.toast(err.message, 'danger');
  }
}

function setRunning(on) {
  running = on;
  if (!els) return;
  els.runBtn.disabled = on;
  els.rerunBtn.disabled = on;
  els.runLabel.textContent = on ? 'Đang kiểm tra…' : 'Chẩn đoán ngay';
}

function showRunning(ctx) {
  if (!els) return;
  els.sub.textContent = 'đang chạy…';
  els.summary.textContent = '';
  els.checks.replaceChildren(ctx.el(`
    <div class="empty">${ctx.icon('activity')}
      <p>Đang kiểm tra hệ thống…<br>
        <span class="dim">Kiểm mạng có thể mất vài giây.</span></p>
    </div>`));
}

function onDiagnostics(ctx, payload) {
  setRunning(false);
  if (!payload || payload.failed) {
    const msg = payload?.error || 'Chẩn đoán thất bại.';
    if (els) {
      const note = ctx.el(`
        <div class="note note--danger">
          ${ctx.icon('alert-triangle', 'note__icon')}<span></span>
        </div>`);
      note.querySelector('span').textContent = msg;   // câu lỗi từ Python
      els.checks.replaceChildren(note);
      els.sub.textContent = 'lần chạy gần nhất thất bại';
    }
    ctx.toast(msg, 'danger');
    return;
  }
  last = { ...payload, at: new Date() };
  renderResult(ctx, last);
}

/** Đổ một payload 'diagnostics' vào cả panel lẫn modal. */
function renderResult(ctx, res) {
  if (!els) return;
  const t = res.tally ?? {};
  // Chuỗi tổng kết sinh từ tally thật, không chép số của ảnh chụp (luật R10).
  const tallyText = `${ctx.fmt.num(t.pass ?? 0)} PASS · `
    + `${ctx.fmt.num(t.warn ?? 0)} WARN · ${ctx.fmt.num(t.fail ?? 0)} FAIL`;
  for (const chip of [els.tally, els.mtally]) {
    chip.textContent = tallyText;
    chip.classList.remove('chip--live', 'chip--danger', 'hidden');
    // Bản vẽ giữ màu live kể cả khi có WARN; chỉ FAIL mới chuyển đỏ.
    chip.classList.add((t.fail ?? 0) > 0 ? 'chip--danger' : 'chip--live');
  }
  els.lastRow.classList.remove('hidden');

  const stamp = `chạy lúc ${wallClock(res.at)} · mất ${ctx.fmt.seconds(res.took_s)}`;
  els.lastRun.textContent = stamp;
  els.sub.textContent = stamp;
  els.summary.textContent = res.summary ?? '';

  const about = res.about ?? {};
  if (about.version || about.os) {
    ctx.text('[data-mversion]',
             [about.version, about.os].filter(Boolean).join(' · '));
  }
  if (about.python) ctx.text('[data-mpython]', about.python);
  if (about.os) ctx.text('[data-mos]', about.os);

  els.copyBtn.disabled = !res.report;
  renderChecks(ctx, res.checks ?? []);
}

/** Dựng các dòng check. name/detail là dữ liệu Python → textContent (luật R8). */
function renderChecks(ctx, checks) {
  if (!els) return;
  els.checks.replaceChildren();
  for (const check of checks) {
    const row = ctx.el(`
      <div class="support-doctor-row">
        <span class="support-doctor-row__badge"></span>
        <b class="support-doctor-row__name"></b>
        <span class="support-doctor-row__detail"></span>
      </div>`);
    const badge = row.querySelector('.support-doctor-row__badge');
    badge.textContent = check.status ?? '';
    badge.classList.add(BADGE_CLASS[check.status]
                        ?? 'support-doctor-row__badge--warn');
    row.querySelector('.support-doctor-row__name').textContent = check.name ?? '';
    // Detail nguyên văn — core chưa trả mili-giây riêng cho check mạng.
    row.querySelector('.support-doctor-row__detail').textContent = check.detail ?? '';
    els.checks.append(row);
  }
}

/* ── modal helpers ───────────────────────────────────────────────────────── */

function openModal() {
  els?.modal.classList.remove('hidden');
}

function closeModal() {
  els?.modal.classList.add('hidden');
}
