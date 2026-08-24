/*
 * screens/route.js — màn "Tuyến" (01-chay-tuyen).
 *
 * Chủ sở hữu tuyến: mọi thao tác waypoint (thêm/xoá/kéo thứ tự/dán), tour
 * (tải/lưu/xoá), nhập/xuất file và bám đường OSRM đều đi qua đây.
 *
 * Ràng buộc chính:
 *  - Undo/redo nằm HOÀN TOÀN phía client (đính chính §9): chỉ thao tác
 *    waypoint, tối đa 50 bước, thực thi bằng set_waypoints(snapshot);
 *    nạp tour / xoá tuyến / nhập file xoá sạch lịch sử.
 *  - Danh sách điểm là CỬA SỔ 5 hàng quanh điểm hiện tại — không bao giờ đổ
 *    cả 320 hàng vào panel 368px (tổng hợp §1.5).
 *  - Sự kiện `progress` không mang chỉ số waypoint hiện tại, nên nó được suy
 *    từ traveled_m/length_m chiếu lên khoảng cách cộng dồn giữa các waypoint.
 *  - Mọi giá trị từ Python đổ vào DOM bằng textContent, không innerHTML.
 *  - Mỗi lần mount mang một DẤU THẾ HỆ (S.gen). Shell gán `active` rồi mới
 *    `await screen.refresh(ctx)`, nên người dùng bấm rail giữa chừng là chuyện
 *    thường: sau MỌI await phải kiểm `alive(gen)`, vì `!S` không phân biệt được
 *    "đã rời màn" với "đã rời rồi vào lại" (lần sau S là object mới).
 *
 * Thiếu API đã biết (đính chính §1):
 *  - `list_waypoints_all` (spec 01 §4 muốn "Xem tất cả 320" mở danh sách đầy
 *    đủ) không có trên ui_bridge.Api, nên nút đó được đặt lại đúng tên việc nó
 *    làm được — thu toàn tuyến vào khung bản đồ — chứ không hứa một danh sách.
 */

export default {
  id: 'route',
  title: 'Tuyến',
  subtitle: 'Chấm điểm, bám đường, lưu tour',
  mount,
  refresh,
  unmount,
};

/** Cửa sổ waypoint quanh điểm hiện tại (±2 quanh current = 5 hàng). */
const WINDOW = 5;
/** Trần lịch sử undo — đính chính §9. */
const HISTORY_MAX = 50;

/** Engine đã dừng hẳn → tiến độ chuyến phải được xoá (core/models.py is_terminal). */
const TERMINAL_STATES = new Set(['idle', 'done', 'error']);

/** Trạng thái của lần mount hiện tại. Dựng lại mỗi lần vào màn. */
let S = null;
/** Số thế hệ mount; mỗi lần vào màn tăng một, dùng để chặn đua refresh/unmount. */
let MOUNT_GEN = 0;

/**
 * Continuation của một await có còn thuộc về lần mount đã phát nó không?
 * Trả false cả khi đã rời màn lẫn khi đã rời rồi vào lại.
 */
function alive(gen) {
  return S !== null && S.gen === gen;
}

/* ── mount / unmount ──────────────────────────────────────────────────────── */

function mount(ctx) {
  S = {
    gen: ++MOUNT_GEN,
    ctx,
    fmt: ctx.fmt,
    refs: {},
    route: null,          // payload _route_payload gần nhất
    settings: ctx.settings || {},
    tourName: null,       // tên tour đã nạp, mất khi tuyến bị sửa
    undo: [],             // các snapshot waypoint (mảng [lat,lon])
    redo: [],
    currentIdx: -1,       // waypoint "đang tới"; -1 = chưa chạy
    cumWp: [0],           // khoảng cách cộng dồn giữa các waypoint
    cumDraw: [0],         // khoảng cách cộng dồn dọc geometry vẽ
    lastFrac: -1,
    snapping: false,
    autoSnapSig: '',      // chữ ký tuyến đã tự-bám-đường — chống lặp vô hạn
    armClear: false,      // xác nhận 2 bước cho "Xoá tuyến"
    clearTimer: 0,
    dragFrom: -1,
  };

  const root = ctx.el(`
    <div class="route-screen">

      <!-- Hàng đầu: dòng trạng thái + undo/redo/menu (bản vẽ đặt trong panel
           header, nhưng header thuộc shell nên chuyển vào đây). -->
      <div class="route-head">
        <span class="route-head__meta" data-ref="meta"></span>
        <button class="route-tool" type="button" data-act="undo"
                title="Hoàn tác sửa tuyến">${ctx.icon('undo-2')}</button>
        <button class="route-tool" type="button" data-act="redo"
                title="Làm lại">${ctx.icon('redo-2')}</button>
        <button class="route-tool" type="button" data-act="menu"
                title="Menu phụ của tuyến">${ctx.icon('ellipsis')}</button>
      </div>

      <!-- 1. Tóm tắt tuyến -->
      <div class="route-card">
        <div class="route-card__metrics">
          <div class="metric">
            <span class="metric__label">Quãng đường</span>
            <span class="metric__value" data-ref="m-dist">—</span>
          </div>
          <div class="metric">
            <span class="metric__label">Thời gian</span>
            <span class="metric__value" data-ref="m-time">—</span>
          </div>
          <div class="metric">
            <span class="metric__label">Chặng biển</span>
            <span class="metric__value" data-ref="m-sea">—</span>
          </div>
        </div>
        <div class="route-card__note" data-ref="note-row">
          ${ctx.icon('database')}<span data-ref="m-note"></span>
        </div>
      </div>

      <!-- 2. Tuyến dựng sẵn & đã lưu -->
      <div class="section">
        <p class="section-label">Tuyến dựng sẵn &amp; đã lưu
          <span class="section-label__action" data-ref="tour-count"></span></p>
        <div class="select">
          <select class="select__control" data-ref="tour-select"></select>
          ${ctx.icon('chevron-down', 'select__chevron')}
        </div>
        <div class="route-grid2">
          <button class="btn btn--primary" type="button" data-act="load-tour">
            ${ctx.icon('download', 'btn__icon')}Tải tuyến</button>
          <button class="btn" type="button" data-act="delete-tour"
                  title="Chỉ xoá được tour do bạn lưu">
            ${ctx.icon('trash-2', 'btn__icon')}Xoá tour</button>
        </div>
      </div>

      <!-- 3. Tuỳ chọn tuyến -->
      <div class="section">
        <p class="section-label">Tuỳ chọn tuyến</p>
        <label class="route-check">
          <input class="route-check__input" type="checkbox" data-key="snap">
          <span class="route-check__box">${ctx.icon('check')}</span>
          <span class="route-check__label">Bám đường thật (OSRM)</span>
        </label>
        <div class="select">
          <select class="select__control" data-ref="profile">
            <option value="driving">Đường ô tô</option>
            <option value="walking">Đi bộ</option>
            <option value="cycling">Xe đạp</option>
          </select>
          ${ctx.icon('chevron-down', 'select__chevron')}
        </div>
        <button class="btn" type="button" data-act="snap">
          ${ctx.icon('route', 'btn__icon')}<span data-ref="snap-label">Bám đường ngay</span>
        </button>
        <button class="btn" type="button" data-act="reverse"
                title="Đảo ngược hướng tuyến (có hoàn tác)">
          ${ctx.icon('move', 'btn__icon')}Đảo ngược tuyến</button>
        <div class="route-snap hidden" data-ref="snap-box">
          <div class="progress"><div class="progress__fill" data-ref="snap-fill"></div></div>
          <span class="route-snap__text" data-ref="snap-text"></span>
        </div>
        <label class="route-check">
          <input class="route-check__input" type="checkbox" data-key="loop">
          <span class="route-check__box">${ctx.icon('check')}</span>
          <span class="route-check__label">Lặp lại tuyến (nhảy về điểm đầu)</span>
        </label>
        <label class="route-check">
          <input class="route-check__input" type="checkbox" data-key="pingpong">
          <span class="route-check__box">${ctx.icon('check')}</span>
          <span class="route-check__label">Đi rồi quay lại (không teleport)</span>
        </label>
      </div>

      <!-- 4. Điểm trên tuyến -->
      <div class="section">
        <p class="section-label">Điểm trên tuyến
          <button class="section-label__action" type="button" data-act="show-all"
                  title="Thu toàn bộ tuyến vào khung bản đồ"
                  data-ref="wp-total"></button></p>
        <p class="route-gap hidden" data-ref="wp-before"></p>
        <div class="stack-list" data-ref="wp-list"></div>
        <p class="route-gap hidden" data-ref="wp-after"></p>
        <div class="empty hidden" data-ref="wp-empty">
          ${ctx.icon('route')}
          <p>Chưa có waypoint nào.<br>Bấm lên bản đồ để chấm điểm,
             hoặc tải một tuyến dựng sẵn.</p>
        </div>
      </div>

      <!-- 5. Nhập / Xuất / Dán / Xoá -->
      <div class="route-grid2">
        <button class="btn" type="button" data-act="import">
          ${ctx.icon('folder-open', 'btn__icon')}Nhập GPX/KML</button>
        <button class="btn" type="button" data-act="export">
          ${ctx.icon('upload', 'btn__icon')}Xuất GPX</button>
        <button class="btn" type="button" data-act="paste">
          ${ctx.icon('clipboard', 'btn__icon')}Dán toạ độ</button>
        <button class="btn btn--danger" type="button" data-act="clear">
          ${ctx.icon('trash-2', 'btn__icon')}<span data-ref="clear-label">Xoá tuyến</span></button>
      </div>
      <div class="col hidden" data-ref="paste-box">
        <label class="input input--textarea input--mono">
          <textarea class="input__field" data-ref="paste-text"
                    placeholder="Dán mỗi dòng: lat, lon"></textarea>
        </label>
        <button class="btn btn--primary" type="button" data-act="paste-add">
          ${ctx.icon('plus', 'btn__icon')}Thêm vào tuyến</button>
      </div>

      <!-- 6. Lưu tour -->
      <div class="row">
        <label class="input grow">
          ${ctx.icon('bookmark', 'input__icon')}
          <input class="input__field" data-ref="tour-name"
                 placeholder="Tên tour để lưu…" maxlength="80">
        </label>
        <button class="btn btn--primary" type="button" data-act="save-tour">
          ${ctx.icon('check', 'btn__icon')}Lưu</button>
      </div>

    </div>`);

  ctx.panel.append(root);
  S.root = root;
  for (const el of root.querySelectorAll('[data-ref]')) {
    S.refs[el.dataset.ref] = el;
  }

  wireEvents(root);

  // Sự kiện engine. ctx.on tự nhả khi unmount (R3).
  ctx.on('route', onRouteEvent);        // shell thêm điểm bằng click bản đồ
  ctx.on('progress', onProgress);
  ctx.on('state', onEngineState);       // chuyến dừng → xoá tiến độ
  ctx.on('snap', onSnapProgress);
  ctx.on('snapped', onSnapped);

  applySettingsToControls();
  renderAll();
}

function unmount() {
  if (S?.clearTimer) clearTimeout(S.clearTimer);
  S = null;
}

/* ── refresh: mọi round-trip dữ liệu nằm ở đây, không ở mount (R12) ───────── */

async function refresh(ctx) {
  if (!S) return;
  const gen = S.gen;
  try {
    const settings = await ctx.call('get_settings');
    if (!alive(gen)) return;
    adoptSettings(settings);
    applySettingsToControls();
  } catch (err) {
    if (!alive(gen)) return;
    ctx.toast(err.message, 'danger');
  }
  try {
    await refreshTours();
    if (!alive(gen)) return;
  } catch (err) {
    if (!alive(gen)) return;
    ctx.toast(err.message, 'danger');
  }
  try {
    const route = await ctx.call('get_route');
    if (!alive(gen)) return;
    applyRoute(route);
    // Chỉ đóng khung tuyến khi chưa chạy — đang chạy thì người dùng đang nhìn
    // theo con trỏ vị trí, kéo khung đi nơi khác là phá.
    if (S.route?.waypoints?.length && S.currentIdx < 0) ctx.map?.fitRoute();
    maybeAutoSnap(route);
  } catch (err) {
    if (!alive(gen)) return;
    ctx.toast(err.message, 'danger');
  }
}

/**
 * Nhận snapshot settings mới và ghi ngược vào snapshot dùng chung của shell.
 *
 * `ctx.settings` CHÍNH LÀ object `state.settings` của app.js — mọi màn khác đọc
 * nó lúc mount. Ghi bằng Object.assign để giữ nguyên tham chiếu ấy, nếu không
 * màn Mô phỏng / Cài đặt sẽ mount với "Bám đường thật" của phiên trước.
 */
function adoptSettings(next) {
  if (!next || typeof next !== 'object') return;
  const shared = S.ctx.settings;
  if (shared && shared !== next) Object.assign(shared, next);
  S.settings = shared && shared !== next ? shared : next;
}

/* ── wiring ──────────────────────────────────────────────────────────────── */

function wireEvents(root) {
  root.addEventListener('click', (e) => {
    // Nút xoá một waypoint nằm trong row, xử lý trước data-act chung.
    const x = e.target.closest('.route-wp-x');
    if (x) {
      const row = x.closest('.waypoint-row');
      if (row) removeWaypoint(Number(row.dataset.idx));
      return;
    }
    // Nút chèn điểm giữa cũng nằm trong row (stopPropagation đã chặn, nhưng
    // guard này giữ an toàn nếu DOM thay đổi).
    if (e.target.closest('.route-wp-insert')) return;
    const row = e.target.closest('.waypoint-row');
    if (row && !e.target.closest('.waypoint-row__grip')) {
      centerOnWaypoint(Number(row.dataset.idx));
      return;
    }
    const btn = e.target.closest('[data-act]');
    if (btn && !btn.disabled) runAction(btn.dataset.act, btn);
  });

  // Checkbox tuỳ chọn → set_settings với đúng khoá trong DEFAULT_SETTINGS.
  root.addEventListener('change', (e) => {
    const box = e.target.closest('.route-check__input');
    if (box) {
      saveSetting(box.dataset.key, box.checked);
      return;
    }
    if (e.target === S.refs.profile) {
      saveSetting('snap_profile', S.refs.profile.value);
    }
  });

  // Enter trong ô tên tour = bấm Lưu.
  S.refs['tour-name'].addEventListener('keydown', (e) => {
    if (e.key === 'Enter') runAction('save-tour', null);
  });

  // Kéo-thả đổi thứ tự bằng grip (move_waypoint, có undo).
  const list = S.refs['wp-list'];
  list.addEventListener('dragstart', (e) => {
    const row = e.target.closest('.waypoint-row');
    if (!row) return;
    S.dragFrom = Number(row.dataset.idx);
    try {
      e.dataTransfer.effectAllowed = 'move';
      e.dataTransfer.setData('text/plain', row.dataset.idx);
    } catch {
      /* WebView cũ không cho setData — kéo trong cùng list vẫn chạy */
    }
  });
  list.addEventListener('dragover', (e) => {
    const row = e.target.closest('.waypoint-row');
    if (!row || S.dragFrom < 0) return;
    e.preventDefault();
    row.classList.add('route-drop');
  });
  list.addEventListener('dragleave', (e) => {
    e.target.closest('.waypoint-row')?.classList.remove('route-drop');
  });
  list.addEventListener('drop', (e) => {
    const row = e.target.closest('.waypoint-row');
    if (!row || S.dragFrom < 0) return;
    e.preventDefault();
    const to = Number(row.dataset.idx);
    const from = S.dragFrom;
    S.dragFrom = -1;
    clearDropMarks();
    if (from !== to) moveWaypoint(from, to);
  });
  list.addEventListener('dragend', () => {
    S.dragFrom = -1;
    clearDropMarks();
  });
}

function clearDropMarks() {
  for (const el of S.refs['wp-list'].querySelectorAll('.route-drop')) {
    el.classList.remove('route-drop');
  }
}

/* ── hành động ───────────────────────────────────────────────────────────── */

async function runAction(act, btn) {
  const { ctx } = S;
  const gen = S.gen;
  if (btn) btn.disabled = true;
  try {
    switch (act) {
      case 'undo': await doUndo(); break;
      case 'redo': await doRedo(); break;
      case 'menu':
        // Đính chính §10: bảy menu ellipsis chưa được vẽ nội dung.
        ctx.toast('Chưa có mục nào trong menu này.', 'info', 3000);
        break;
      case 'load-tour': await loadTour(); break;
      case 'delete-tour': await deleteTour(); break;
      case 'snap': await toggleSnap(); break;
      case 'reverse': await reverseRoute(); break;
      case 'import': await importRoute(); break;
      case 'export': await exportRoute(); break;
      case 'paste':
        S.refs['paste-box'].classList.toggle('hidden');
        if (!S.refs['paste-box'].classList.contains('hidden')) {
          S.refs['paste-text'].focus();
        }
        break;
      case 'paste-add': await pasteAdd(); break;
      case 'clear': await clearRoute(btn); break;
      case 'save-tour': await saveTour(); break;
      case 'show-all':
        if (!ctx.map) ctx.toast('Bản đồ chưa sẵn sàng.', 'info', 3000);
        else ctx.map.fitRoute();
        break;
      default: break;
    }
  } catch (err) {
    // Người dùng đã rời màn giữa chừng: câu lỗi thuộc về một màn không còn
    // trên bảng, đừng ném nó vào mặt màn đang mở.
    if (alive(gen)) ctx.toast(err.message, 'danger');
  } finally {
    if (alive(gen)) {
      if (btn) btn.disabled = false;
      updateControls();
    }
  }
}

/* ── undo / redo (client-side, chỉ thao tác waypoint) ─────────────────────── */

function snapshotOf(waypoints) {
  return (waypoints || []).map((p) => [p[0], p[1]]);
}

function pushHistory(prevWaypoints) {
  S.redo = [];
  S.undo.push(snapshotOf(prevWaypoints));
  if (S.undo.length > HISTORY_MAX) S.undo.shift();
}

function resetHistory() {
  S.undo = [];
  S.redo = [];
}

async function doUndo() {
  if (!S.undo.length) return;
  const gen = S.gen;
  // Chỉ commit lịch sử SAU khi backend nhận: pop/push trước await nghĩa là một
  // lời gọi thất bại (runAction bắt và toast) vẫn nuốt mất một bước undo và
  // đẩy vào redo một snapshot trùng với tuyến hiện tại.
  const snap = S.undo[S.undo.length - 1];
  const prev = snapshotOf(S.route?.waypoints);
  const payload = await S.ctx.call('set_waypoints', snap);
  if (!alive(gen)) return;              // người dùng đã rời màn giữa chừng
  S.undo.pop();
  S.redo.push(prev);
  S.tourName = null;
  applyRoute(payload);
}

async function doRedo() {
  if (!S.redo.length) return;
  const gen = S.gen;
  const snap = S.redo[S.redo.length - 1];
  const prev = snapshotOf(S.route?.waypoints);
  const payload = await S.ctx.call('set_waypoints', snap);
  if (!alive(gen)) return;
  S.redo.pop();
  S.undo.push(prev);
  if (S.undo.length > HISTORY_MAX) S.undo.shift();
  S.tourName = null;
  applyRoute(payload);
}

/* ── waypoint: xoá / kéo thứ tự / dán ────────────────────────────────────── */

async function removeWaypoint(idx) {
  const { ctx } = S;
  const gen = S.gen;
  try {
    const prev = snapshotOf(S.route?.waypoints);
    const payload = await ctx.call('remove_waypoint', idx);
    if (!alive(gen)) return;
    pushHistory(prev);
    S.tourName = null;
    applyRoute(payload);
  } catch (err) {
    if (alive(gen)) ctx.toast(err.message, 'danger');
  }
}

async function moveWaypoint(from, to) {
  const { ctx } = S;
  const gen = S.gen;
  try {
    const prev = snapshotOf(S.route?.waypoints);
    const payload = await ctx.call('move_waypoint', from, to);
    if (!alive(gen)) return;
    pushHistory(prev);
    S.tourName = null;
    applyRoute(payload);
    maybeAutoSnap(payload);
  } catch (err) {
    if (alive(gen)) ctx.toast(err.message, 'danger');
  }
}

/** Chèn điểm giữa hai điểm: đặt tại trung điểm, index = idx+1 (có undo). */
async function insertWaypointAfter(idx) {
  const { ctx } = S;
  const gen = S.gen;
  const wps = S.route?.waypoints ?? [];
  const a = wps[idx];
  const b = wps[idx + 1];
  if (!a || !b) return;
  try {
    const prev = snapshotOf(wps);
    const payload = await ctx.call(
      'add_waypoint', (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, idx + 1);
    if (!alive(gen)) return;
    pushHistory(prev);
    S.tourName = null;
    applyRoute(payload);
    maybeAutoSnap(payload);
  } catch (err) {
    if (alive(gen)) ctx.toast(err.message, 'danger');
  }
}

/** Đảo ngược hướng tuyến (REVERSE — có undo; redo tự xoá như mọi edit mới). */
async function reverseRoute() {
  const { ctx } = S;
  const gen = S.gen;
  const wps = S.route?.waypoints ?? [];
  if (wps.length < 2) {
    ctx.toast('Cần ít nhất 2 điểm để đảo ngược.', 'info', 3000);
    return;
  }
  try {
    const prev = snapshotOf(wps);
    const payload = await ctx.call('set_waypoints',
      [...wps].map((p) => [p[0], p[1]]).reverse());
    if (!alive(gen)) return;
    pushHistory(prev);
    S.tourName = null;
    applyRoute(payload);
    maybeAutoSnap(payload);
    ctx.toast('Đã đảo ngược hướng tuyến.', 'live', 3000);
  } catch (err) {
    if (alive(gen)) ctx.toast(err.message, 'danger');
  }
}

async function pasteAdd() {
  const { ctx, fmt } = S;
  const gen = S.gen;
  const text = S.refs['paste-text'].value;
  if (!text.trim()) {
    ctx.toast('Dán toạ độ vào ô trước đã.', 'info', 3000);
    return;
  }
  const parsed = await ctx.call('parse_coords', text);
  if (!alive(gen)) return;
  if (!parsed || !parsed.count) {
    ctx.toast('Không tìm thấy toạ độ hợp lệ nào trong đoạn vừa dán.', 'warn');
    return;
  }
  const prev = snapshotOf(S.route?.waypoints);
  const payload = await ctx.call('set_waypoints', prev.concat(parsed.points));
  if (!alive(gen)) return;
  pushHistory(prev);
  S.tourName = null;
  applyRoute(payload);
  S.refs['paste-text'].value = '';
  S.refs['paste-box'].classList.add('hidden');
  ctx.toast(`Đã thêm ${fmt.count(parsed.count, 'điểm')} vào tuyến.`, 'live');
  maybeAutoSnap(payload);
}

function centerOnWaypoint(idx) {
  const wp = S.route?.waypoints?.[idx];
  if (wp) S.ctx.map?.center(wp[0], wp[1], 13);
}

/* ── tour ────────────────────────────────────────────────────────────────── */

async function refreshTours() {
  const { ctx, fmt } = S;
  const gen = S.gen;
  const data = await ctx.call('list_tours');
  if (!alive(gen)) return;
  const select = S.refs['tour-select'];
  const before = select.value;

  const placeholder = new Option('— Tuyến dựng sẵn —', '');
  const frag = [placeholder];
  const addGroup = (label, tours, builtin) => {
    if (!tours?.length) return;
    const group = document.createElement('optgroup');
    group.label = label;
    for (const t of tours) {
      // new Option đặt .text như văn bản thuần — tên tour là dữ liệu Python,
      // không bao giờ được nối vào innerHTML (R8).
      const opt = new Option(t.name, t.name);
      opt.dataset.builtin = builtin ? '1' : '';
      opt.dataset.points = String(t.points ?? 0);
      group.append(opt);
    }
    frag.push(group);
  };
  addGroup('Dựng sẵn', data?.builtin, true);
  addGroup('Đã lưu của tôi', data?.saved, false);
  select.replaceChildren(...frag);
  select.value = before;
  if (select.value !== before) select.value = '';

  const total = (data?.builtin?.length ?? 0) + (data?.saved?.length ?? 0);
  S.refs['tour-count'].textContent = `${fmt.num(total)} tuyến`;
  updateControls();
}

async function loadTour() {
  const { ctx, fmt } = S;
  const gen = S.gen;
  const name = S.refs['tour-select'].value;
  if (!name) {
    ctx.toast('Chọn một tuyến trong danh sách trước đã.', 'info', 3000);
    return;
  }
  const payload = await ctx.call('load_tour', name);
  if (!alive(gen)) return;
  // Nạp tour xoá sạch lịch sử undo (đính chính §9).
  resetHistory();
  S.tourName = payload?.name ?? name;
  S.currentIdx = -1;
  if (payload?.settings) adoptSettings(payload.settings);
  applySettingsToControls();
  applyRoute(payload);
  ctx.map?.fitRoute();
  const n = payload?.waypoints?.length ?? 0;
  ctx.toast(`Đã tải “${S.tourName}” — ${fmt.count(n, 'điểm')}.`, 'live');
  maybeAutoSnap(payload);
}

async function deleteTour() {
  const { ctx } = S;
  const gen = S.gen;
  const select = S.refs['tour-select'];
  const name = select.value;
  if (!name) {
    ctx.toast('Chọn tour muốn xoá trước đã.', 'info', 3000);
    return;
  }
  await ctx.call('delete_tour', name);      // tuyến dựng sẵn bị Python từ chối
  if (!alive(gen)) return;
  ctx.toast(`Đã xoá tour “${name}”.`, 'info');
  await refreshTours();
}

async function saveTour() {
  const { ctx, fmt } = S;
  const gen = S.gen;
  const input = S.refs['tour-name'];
  const name = input.value.trim();
  const res = await ctx.call('save_tour', name);   // tên rỗng → lỗi tiếng Việt
  if (!alive(gen)) return;
  S.tourName = res?.name ?? name;
  input.value = '';
  ctx.toast(`Đã lưu tour “${S.tourName}” (${fmt.count(res?.points, 'điểm')}).`, 'live');
  await refreshTours();
  if (!alive(gen)) return;
  renderHead();
}

/* ── nhập / xuất / xoá tuyến ─────────────────────────────────────────────── */

async function importRoute() {
  const { ctx, fmt } = S;
  const gen = S.gen;
  const res = await ctx.call('import_route');
  if (!alive(gen)) return;
  if (!res || res.cancelled) return;
  // Nhập file không nằm trong phạm vi undo (đính chính §9) → xoá lịch sử để
  // không còn snapshot cũ trỏ vào một tuyến đã khác hẳn.
  resetHistory();
  S.tourName = null;
  applyRoute(res);
  ctx.map?.fitRoute();
  ctx.toast(`Đã nhập ${fmt.count(res.imported, 'điểm')} từ ${res.file}.`, 'live');
  maybeAutoSnap(res);
}

async function exportRoute() {
  const { ctx, fmt } = S;
  const gen = S.gen;
  const res = await ctx.call('export_route', 'gpx');
  if (!alive(gen)) return;
  if (!res || res.cancelled) return;
  ctx.toast(`Đã xuất ${fmt.count(res.points, 'điểm')} → ${res.file}`, 'live');
}

async function clearRoute(btn) {
  const { ctx } = S;
  const gen = S.gen;
  // Xác nhận 2 bước thay cho hộp thoại: bấm lần 1 đổi nhãn, 3 giây không bấm
  // tiếp thì tự trở lại.
  if (!S.armClear) {
    S.armClear = true;
    S.refs['clear-label'].textContent = 'Chắc chắn xoá?';
    S.clearTimer = setTimeout(() => {
      if (!alive(gen)) return;
      S.armClear = false;
      S.refs['clear-label'].textContent = 'Xoá tuyến';
    }, 3000);
    return;
  }
  clearTimeout(S.clearTimer);
  S.armClear = false;
  S.refs['clear-label'].textContent = 'Xoá tuyến';
  const payload = await ctx.call('clear_route');
  if (!alive(gen)) return;
  resetHistory();                            // đính chính §9
  S.tourName = null;
  S.currentIdx = -1;
  S.lastFrac = -1;
  applyRoute(payload);
  ctx.map?.setProgress([]);
  ctx.toast('Đã xoá tuyến.', 'info');
  void btn;
}

/* ── bám đường (snap_route chạy nền, nghe "snap"/"snapped") ──────────────── */

async function startSnap() {
  const { ctx } = S;
  const gen = S.gen;
  const profile = S.refs.profile.value || 'driving';
  await ctx.call('snap_route', profile);
  if (!alive(gen)) return;
  S.snapping = true;
  S.refs['snap-box'].classList.remove('hidden');
  S.refs['snap-fill'].style.width = '0%';
  S.refs['snap-text'].textContent = 'Đang tìm đường…';
  syncSnapUi();
}

async function toggleSnap() {
  if (S.snapping) {
    await S.ctx.call('cancel_snap');
    return;                                  // chờ sự kiện snap{cancelled}
  }
  await startSnap();
}

/**
 * Tuyến vừa đổi lớn (nạp tour, nhập file, dán toạ độ, mở lại màn) mà cài đặt
 * bảo bám đường → tự bám luôn, không bắt người dùng đi tìm nút. Không có bước
 * này thì tour 320 điểm hiện lên là một chùm đường chim bay xuyên núi.
 *
 * Chữ ký (số điểm + điểm đầu + điểm cuối) chống lặp: một tuyến snap hỏng
 * (OSRM sập, mất mạng) không bị thử lại vô hạn mỗi lần quay lại màn — muốn
 * thử lại thì bấm nút, hoặc đổi tuyến.
 */
function maybeAutoSnap(payload) {
  if (!S || !payload || payload.snapped) return;
  const pts = payload.waypoints || [];
  if (pts.length < 2 || S.snapping || !S.settings?.snap) return;
  const sig = `${pts.length}:${pts[0]}:${pts[pts.length - 1]}`;
  if (S.autoSnapSig === sig) return;
  S.autoSnapSig = sig;
  startSnap().catch((err) => S.ctx.toast(err.message, 'danger'));
}

function onSnapProgress(p) {
  if (!S || !p) return;
  if (p.cancelled) {
    S.snapping = false;
    S.refs['snap-box'].classList.add('hidden');
    syncSnapUi();
    S.ctx.toast('Đã huỷ bám đường.', 'info', 3000);
    return;
  }
  if (p.failed) {
    // Python đã toast câu lỗi; ở đây chỉ thu dọn UI.
    S.snapping = false;
    S.refs['snap-box'].classList.add('hidden');
    syncSnapUi();
    return;
  }
  S.snapping = true;
  S.refs['snap-box'].classList.remove('hidden');
  S.refs['snap-fill'].style.width = `${p.pct ?? 0}%`;
  S.refs['snap-text'].textContent =
    `Đang tìm đường ${S.fmt.num(p.done)}/${S.fmt.num(p.total)} chặng`;
  syncSnapUi();
}

function onSnapped(payload) {
  if (!S || !payload) return;
  S.snapping = false;
  S.refs['snap-box'].classList.add('hidden');
  // Snap không đổi danh sách waypoint nên lịch sử undo vẫn hợp lệ.
  applyRoute(payload);
  syncSnapUi();
  S.ctx.map?.fitRoute();
  S.ctx.toast(`Đã bám đường thật: ${S.fmt.distance(payload.length_m)}.`, 'live');
}

function syncSnapUi() {
  const label = S.refs['snap-label'];
  label.textContent = S.snapping ? 'Huỷ bám đường' : 'Bám đường ngay';
  updateControls();
}

/* ── sự kiện tuyến & tiến độ từ bus ──────────────────────────────────────── */

/** Shell chấm điểm trên bản đồ (add_waypoint) rồi phát 'route' với payload.
 *  Kéo badge waypoint (move_waypoint_coord) cũng về qua đây — history ghi cả
 *  thay đổi toạ độ, không chỉ đổi SỐ điểm; sau đó tự bám đường lại (sig chống
 *  lặp chính là debounce: mỗi hình dạng tuyến chỉ snap đúng một lần). */
function onRouteEvent(payload) {
  if (!S || !payload || !Array.isArray(payload.waypoints)) return;
  const prev = S.route?.waypoints ?? [];
  const next = payload.waypoints;
  const countChanged = next.length !== prev.length;
  let coordsChanged = false;
  if (!countChanged) {
    for (let i = 0; i < next.length; i += 1) {
      if (next[i][0] !== prev[i][0] || next[i][1] !== prev[i][1]) {
        coordsChanged = true;
        break;
      }
    }
  }
  if (countChanged || coordsChanged) {
    pushHistory(prev);
    S.tourName = null;
  }
  applyRoute(payload);
  maybeAutoSnap(payload);
}

/**
 * Chuyến kết thúc (dừng tay, chạy hết, hoặc lỗi) → tiến độ phải biến mất.
 *
 * Không có sự kiện này thì "đang tới điểm 169", nhãn 'đã đi qua'/'đang tới' và
 * vệt xanh trên bản đồ đứng lại vĩnh viễn sau khi bấm "Dừng & khôi phục GPS
 * thật" — chữ không còn sinh từ trạng thái thật (đính chính §3).
 */
function onEngineState(p) {
  if (!S || !p || !TERMINAL_STATES.has(p.state)) return;
  if (S.currentIdx < 0 && S.lastFrac < 0) return;
  S.currentIdx = -1;
  S.lastFrac = -1;
  S.ctx.map?.setProgress([]);
  renderWaypoints();
  drawMapWaypoints();
  renderHead();
}

function onProgress(p) {
  if (!S || !p || !S.route?.waypoints?.length) return;
  if (p.mode && p.mode !== 'route') return;  // chế độ tự do không có waypoint
  const frac = p.length_m > 0
    ? Math.min(1, Math.max(0, p.traveled_m / p.length_m)) : 0;
  if (Math.abs(frac - S.lastFrac) < 0.001 && S.currentIdx >= 0) return;
  S.lastFrac = frac;

  // Suy waypoint "đang tới" từ phần đường đã đi: chiếu tỉ lệ quãng đường lên
  // khoảng cách cộng dồn giữa các waypoint. Payload progress chưa có leg_idx.
  const totalWp = S.cumWp[S.cumWp.length - 1] || 0;
  const cur = totalWp > 0
    ? firstAbove(S.cumWp, frac * totalWp)
    : Math.min(1, S.route.waypoints.length - 1);
  if (cur !== S.currentIdx) {
    S.currentIdx = cur;
    renderWaypoints();
    drawMapWaypoints();
    renderHead();
  }

  // Đoạn đã đi: cắt tiền tố của geometry vẽ theo cùng tỉ lệ.
  const map = S.ctx.map;
  if (map && S.route.draw?.length > 1) {
    const totalDraw = S.cumDraw[S.cumDraw.length - 1] || 0;
    const k = lastAtOrBelow(S.cumDraw, frac * totalDraw);
    map.setProgress(k >= 1 ? S.route.draw.slice(0, k + 1) : []);
  }
}

/* ── áp dụng payload tuyến ───────────────────────────────────────────────── */

function applyRoute(payload) {
  if (!payload || !Array.isArray(payload.waypoints)) return;
  S.route = payload;
  S.cumWp = cumulative(payload.waypoints);
  S.cumDraw = cumulative(payload.draw || []);
  if (S.currentIdx >= payload.waypoints.length) S.currentIdx = -1;
  renderAll();
  drawMap();
}

function renderAll() {
  renderHead();
  renderSummary();
  renderWaypoints();
  updateControls();
}

/* ── render: dòng trạng thái đầu panel ───────────────────────────────────── */

function renderHead() {
  const { fmt } = S;
  const n = S.route?.waypoints?.length ?? 0;
  let text;
  if (!n) {
    text = 'Chưa có tuyến — bấm lên bản đồ để chấm điểm';
  } else {
    const bits = [];
    if (S.tourName) bits.push(S.tourName);
    bits.push(fmt.count(n, 'điểm'));
    bits.push(S.route.snapped ? 'đã bám đường thật' : 'chưa bám đường');
    if (S.currentIdx >= 0) bits.push(`đang tới điểm ${fmt.num(S.currentIdx + 1)}`);
    text = bits.join(' · ');
  }
  S.refs.meta.textContent = text;
  S.refs.meta.title = text;
}

/* ── render: card tóm tắt ────────────────────────────────────────────────── */

function renderSummary() {
  const { fmt } = S;
  const r = S.route;
  const n = r?.waypoints?.length ?? 0;
  const length = n >= 2 ? r.length_m : null;
  S.refs['m-dist'].textContent = fmt.distance(length);

  // Ước tính thời gian từ state thật: quãng đường / tốc độ cài đặt, cộng thời
  // gian nghỉ mỗi điểm nếu có — không chép số của ảnh chụp (đính chính §5).
  let eta = null;
  const speed = Number(S.settings?.speed_kmh) || 0;
  if (length != null && speed > 0) {
    eta = (length * 3.6) / speed;
    const rest = Number(S.settings?.rest_s) || 0;
    if (rest > 0 && n > 2) eta += rest * (n - 2);
  }
  S.refs['m-time'].textContent = fmt.duration(eta);

  // Chặng biển chỉ biết sau khi snap; trước đó là chưa xác định.
  S.refs['m-sea'].textContent = r?.snapped ? fmt.num(r.sea_legs) : '—';

  let note;
  let live = false;
  if (S.snapping) {
    note = 'Đang tìm đường trên OSRM…';
  } else if (r?.snapped) {
    live = true;
    note = `Đã bám đường thật — ${fmt.count(r.legs, 'chặng')}`;
    if (r.failed_legs > 0) note += `, ${fmt.count(r.failed_legs, 'chặng')} lỗi nối thẳng`;
    if (r.sea_legs > 0) note += `, ${fmt.count(r.sea_legs, 'chặng')} vượt biển`;
  } else if (n >= 2 && S.settings?.snap) {
    note = 'Chưa bám đường — bấm “Bám đường ngay” trước khi chạy.';
  } else if (n >= 2) {
    note = 'Không bám đường: các điểm sẽ được nối thẳng.';
  } else {
    note = 'Chấm ít nhất 2 điểm để dựng tuyến.';
  }
  S.refs['m-note'].textContent = note;
  S.refs['note-row'].classList.toggle('route-card__note--live', live);
}

/* ── render: cửa sổ waypoint ─────────────────────────────────────────────── */

function renderWaypoints() {
  const { fmt } = S;
  const wps = S.route?.waypoints ?? [];
  const n = wps.length;
  const list = S.refs['wp-list'];
  const empty = S.refs['wp-empty'];
  const before = S.refs['wp-before'];
  const after = S.refs['wp-after'];

  // Spec §4 vẽ "Xem tất cả 320" mở danh sách đầy đủ, nhưng Api không có
  // `list_waypoints_all` — nhãn phải nói đúng việc nút làm được, không hứa một
  // danh sách sẽ không mở (đính chính §1). Không có điểm thì nút tắt hẳn.
  S.refs['wp-total'].textContent = n ? 'Thu toàn tuyến' : '';
  S.refs['wp-total'].disabled = n === 0;
  empty.classList.toggle('hidden', n > 0);
  if (!n) {
    list.replaceChildren();
    before.classList.add('hidden');
    after.classList.add('hidden');
    return;
  }

  const cur = S.currentIdx;
  let start = 0;
  if (cur >= 0) start = Math.min(Math.max(cur - 2, 0), Math.max(n - WINDOW, 0));
  const end = Math.min(start + WINDOW, n);

  before.classList.toggle('hidden', start === 0);
  if (start > 0) {
    before.textContent = `⋯ ${fmt.count(start, 'điểm')} đã đi qua`;
  }
  after.classList.toggle('hidden', end >= n);
  if (end < n) {
    after.textContent = `⋯ còn ${fmt.count(n - end, 'điểm')} phía sau`;
  }

  const rows = [];
  for (let i = start; i < end; i += 1) {
    const state = cur < 0 ? 'pending'
      : i < cur ? 'passed' : i === cur ? 'current' : 'upcoming';
    rows.push(buildWpRow(i, wps[i], state));
  }
  list.replaceChildren(...rows);
}

function buildWpRow(idx, wp, state) {
  const { ctx, fmt } = S;
  const wps = S.route?.waypoints ?? [];
  const isLast = idx >= wps.length - 1;
  const row = ctx.el(`
    <div class="waypoint-row" draggable="true">
      <span class="waypoint-row__grip" title="Kéo để đổi thứ tự">${ctx.icon('grip-vertical')}</span>
      <span class="waypoint-row__index"></span>
      <span class="waypoint-row__body">
        <span class="waypoint-row__coord"></span>
        <span class="waypoint-row__note"></span>
      </span>
      <button class="route-wp-insert" type="button" ${isLast ? 'disabled' : ''}
              title="Chèn điểm giữa điểm này và điểm kế tiếp"
              aria-label="Chèn điểm sau vị trí ${idx + 2}">${ctx.icon('plus')}</button>
      <button class="route-wp-x" type="button" title="Xoá điểm này">${ctx.icon('x')}</button>
    </div>`);
  row.dataset.idx = String(idx);
  row.querySelector('.waypoint-row__index').textContent = fmt.num(idx + 1);
  row.querySelector('.waypoint-row__coord').textContent = fmt.coord(wp[0], wp[1]);
  // Chuỗi trạng thái sinh từ state, không hardcode câu của bản vẽ (R10).
  row.querySelector('.waypoint-row__note').textContent =
    state === 'passed' ? 'đã đi qua'
      : state === 'current' ? 'đang tới'
        : state === 'upcoming' ? 'sắp tới' : '';
  if (state === 'passed') row.classList.add('waypoint-row--passed');
  if (state === 'current') row.classList.add('route-wp--current');
  const ins = row.querySelector('.route-wp-insert');
  if (!isLast) {
    ins.addEventListener('click', (e) => {
      e.stopPropagation();
      insertWaypointAfter(idx);
    });
  }
  return row;
}

/* ── vẽ bản đồ (ctx.map có thể null — R14) ───────────────────────────────── */

function drawMap() {
  const map = S.ctx.map;
  if (!map) return;
  map.setRoute(S.route?.draw ?? []);
  drawMapWaypoints();
  if (!S.route?.waypoints?.length || S.currentIdx < 0) map.setProgress([]);
}

function drawMapWaypoints() {
  const map = S.ctx.map;
  if (!map) return;
  const cur = S.currentIdx;
  map.setWaypoints((S.route?.waypoints ?? []).map((wp, i) => ({
    lat: wp[0],
    lon: wp[1],
    idx: i + 1,
    state: cur < 0 ? 'upcoming'
      : i < cur ? 'passed' : i === cur ? 'current' : 'upcoming',
  })));
}

/* ── cài đặt & trạng thái control ────────────────────────────────────────── */

async function saveSetting(key, value) {
  const { ctx } = S;
  const gen = S.gen;
  try {
    const next = await ctx.call('set_settings', { [key]: value });
    if (!alive(gen)) return;
    adoptSettings(next);
  } catch (err) {
    if (!alive(gen)) return;
    ctx.toast(err.message, 'danger');
  }
  applySettingsToControls();
  renderSummary();
}

function applySettingsToControls() {
  const s = S.settings || {};
  for (const box of S.root.querySelectorAll('.route-check__input')) {
    box.checked = Boolean(s[box.dataset.key]);
  }
  const profile = String(s.snap_profile || 'driving');
  S.refs.profile.value = profile;
  if (S.refs.profile.value !== profile) S.refs.profile.value = 'driving';
  updateControls();
}

function updateControls() {
  if (!S) return;
  const q = (act) => S.root.querySelector(`[data-act="${act}"]`);
  const n = S.route?.waypoints?.length ?? 0;
  const snapOn = Boolean(S.settings?.snap);

  q('undo').disabled = !S.undo.length;
  q('redo').disabled = !S.redo.length;

  const select = S.refs['tour-select'];
  const opt = select.selectedOptions?.[0];
  q('load-tour').disabled = !select.value;
  q('delete-tour').disabled = !select.value || opt?.dataset.builtin === '1';

  // Đang snap thì nút trở thành "Huỷ" nên phải bấm được; ngoài ra cần bật
  // tuỳ chọn bám đường và có ít nhất 2 điểm.
  q('snap').disabled = S.snapping ? false : (!snapOn || n < 2);
  S.refs.profile.disabled = !snapOn || S.snapping;

  q('export').disabled = n === 0;
  q('clear').disabled = n === 0;
  q('save-tour').disabled = n < 2;
}

/* ── hình học nhỏ, thuần UI ──────────────────────────────────────────────── */

/** Haversine mét — chỉ để chia cửa sổ/tiến độ, engine mới là nguồn chuẩn. */
function havM(a, b) {
  const rad = Math.PI / 180;
  const dLat = (b[0] - a[0]) * rad;
  const dLon = (b[1] - a[1]) * rad;
  const s = Math.sin(dLat / 2) ** 2
    + Math.cos(a[0] * rad) * Math.cos(b[0] * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * 6371000 * Math.asin(Math.sqrt(s));
}

function cumulative(pts) {
  const out = [0];
  for (let i = 1; i < (pts?.length ?? 0); i += 1) {
    out.push(out[i - 1] + havM(pts[i - 1], pts[i]));
  }
  return out;
}

/** Chỉ số đầu tiên có cum[i] > target (waypoint "đang tới"). */
function firstAbove(cum, target) {
  let lo = 0;
  let hi = cum.length - 1;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (cum[mid] > target) hi = mid;
    else lo = mid + 1;
  }
  return lo;
}

/** Chỉ số lớn nhất có cum[i] <= target (đỉnh cuối của đoạn đã đi). */
function lastAtOrBelow(cum, target) {
  let lo = 0;
  let hi = cum.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (cum[mid] <= target) lo = mid;
    else hi = mid - 1;
  }
  return lo;
}
