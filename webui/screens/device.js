/*
 * screens/device.js — màn "Thiết bị".
 *
 * Một module phủ cả spec 02 (iOS: USB/WiFi) lẫn 07 (Android: ADB): segmented
 * NỀN TẢNG chuyển giữa hai cụm panel, mỗi cụm giữ đủ section theo spec riêng.
 * Ràng buộc chính:
 *   - Chuỗi trạng thái sinh từ state, không chép nguyên văn ảnh chụp (§3, §10).
 *   - Checklist "SẴN SÀNG CHƯA?" = LỌC kết quả run_diagnostics() nhận qua
 *     sự kiện `diagnostics` — không có API readiness riêng (đính chính §8).
 *   - Ba đường bơm Android lấy từ android_modes(), id theo lõi:
 *     companion | emu | cmd (đính chính §5.1). Không có API ép mode → thẻ
 *     chỉ hiển thị, action "tự chọn" disabled.
 *   - Action bar là của shell; màn này không vẽ lại.
 */

export default {
  id: 'device',
  title: 'Thiết bị',
  subtitle: subtitleFor,
  mount: mount,
  refresh: refresh,
  unmount: unmount,
};

/* Mã lệnh minh hoạ cho từng đường bơm — chuỗi UI tĩnh, tra theo id của lõi. */
const MODE_CODES = {
  companion: 'co.bumpspoof.companion',
  emu: 'adb emu geo fix',
  cmd: 'Android 10+ · không cần APK',
};

/* Tên check phải khớp core/diagnostics.py từng ký tự — đây là bộ lọc của
   checklist. Ba hàng mức thiết bị trong bản vẽ (Tin cậy / Developer Mode /
   DDI mount) không có check tương ứng trong doctor nên không hiện được. */
const READY_CHECKS = [
  'Python',
  'pymobiledevice3 (iOS)',
  'iOS WiFi (TLS-PSK)',
  'Thư mục dữ liệu',
];

const CHECK_UI = {
  PASS: { cls: 'check-row--ok', glyph: 'check' },
  WARN: { cls: 'check-row--warn', glyph: 'alert-triangle' },
  FAIL: { cls: 'check-row--fail', glyph: 'x' },
};

/* Engine ngoài các trạng thái này là "đang bận" → khoá control đổi thiết bị,
   khớp bảng bật/tắt của đính chính §4 (đổi máy giữa chuyến không có đường). */
const IDLE_STATES = new Set(['idle', 'done', 'error']);

/** State của một lần mount. unmount đặt lại null nên mọi handler guard !S. */
let S = null;

/* Dấu thế hệ của lần mount. `!S` chỉ phân biệt được "đã rời màn", KHÔNG phân
   biệt "rời rồi vào lại" — lúc đó S đã là object MỚI và continuation của lần
   mount cũ lọt qua guard, ghi danh sách iOS vào cụm Android hoặc select_device
   một máy của tab khác. list_devices('ios','usb') gọi usbmux mất cả giây nên
   cửa sổ đua là thật. */
let MOUNT_GEN = 0;

/** S còn sống VÀ vẫn đúng thế hệ đã chụp trước await? */
function alive(gen) {
  return !!S && S.gen === gen;
}

/**
 * Lệnh dò còn hiệu lực? `S.probe` tăng ở MỖI lần dò mới và mỗi cú đổi
 * tab/cách nối (setPlatform/setLink), nên continuation của lần dò cũ — kể cả
 * trong cùng một lần mount — tự thấy mình hết hạn thay vì đổ danh sách iPhone
 * vào cụm Android hay ghi máy của tab kia vào settings.
 */
function probeAlive(gen, probe) {
  return alive(gen) && S.probe === probe;
}

/**
 * Ghi máy vừa chọn vào cả state màn lẫn snapshot settings của shell.
 *
 * `ctx.settings` chính là object `state.settings` trong app.js, chỉ được gán
 * một lần lúc boot. Không đồng bộ ngược thì rời màn rồi quay lại sẽ dựng theo
 * máy lúc boot — UI chỉ một máy trong khi start_route dùng máy khác.
 */
function rememberDevice(ctx, dev) {
  S.selected = dev;
  if (ctx.settings) ctx.settings.device = dev;
}

function subtitleFor(ctx) {
  const dev = ctx?.settings?.device;
  return dev && dev.platform === 'android'
    ? 'Android · ADB — tự cài Companion, tự cấp quyền'
    : 'iOS · USB hoặc WiFi trên mạng LAN';
}

/* ── mount ──────────────────────────────────────────────────────────────── */

function mount(ctx) {
  const remembered = ctx.settings?.device || null;
  S = {
    ctx,
    gen: ++MOUNT_GEN,
    platform: remembered?.platform === 'android' ? 'android' : 'ios',
    link: remembered?.link === 'wifi' ? 'wifi' : 'usb',
    devices: [],          // máy dò thấy ở nền tảng/cách nối hiện tại
    rows: [],             // devices + máy đã nhớ (nếu chưa dò thấy lại)
    cursor: 0,
    selected: remembered, // device dict đã ghi trong settings
    hint: '',
    scanning: false,      // quét WiFi đang chạy (kết quả về qua sự kiện)
    pairing: false,       // enable_wifi_pairing đang chạy
    testing: false,       // đang mở tunnel thử, chưa chạy tuyến
    loading: false,
    probe: 0,             // dấu thế hệ của lệnh dò — xem probeAlive()
    modes: [],
    diag: null,           // null = chưa có kết quả doctor
    diagError: '',
    diagPending: false,
    engine: ctx.state?.engine || 'idle',
    el: {},
  };

  const root = ctx.el(`
    <div class="device-root">

      <div class="row row--between">
        <span class="device-label">Nền tảng</span>
        <span class="row">
          <button class="icon-btn" type="button" data-act="refresh"
                  title="Làm mới danh sách thiết bị">${ctx.icon('refresh-cw')}</button>
          <button class="icon-btn" type="button" data-act="more"
                  title="Menu khác">${ctx.icon('ellipsis')}</button>
        </span>
      </div>

      <div class="segment segment--block" data-ref="platform" role="radiogroup">
        <button class="segment__option" type="button" data-platform="ios">iOS</button>
        <button class="segment__option" type="button" data-platform="android">Android</button>
      </div>

      <!-- ── cụm iOS (spec 02) ── -->
      <div class="device-root" data-ref="ios">
        <div class="section">
          <span class="device-label">Cách kết nối</span>
          <div class="segment segment--block" data-ref="link">
            <button class="segment__option" type="button" data-link="usb">
              ${ctx.icon('usb')}USB</button>
            <button class="segment__option" type="button" data-link="wifi">
              ${ctx.icon('wifi')}WiFi</button>
          </div>
        </div>

        <div class="section">
          <p class="section-label">Thiết bị tìm thấy
            <span class="section-label__action" data-ref="ios-count">—</span></p>
          <div class="select">
            <select class="select__control" data-ref="ios-select"
                    aria-label="Chọn iPhone"></select>
            ${ctx.icon('chevron-down', 'select__chevron')}
          </div>
          <div data-ref="ios-card"></div>
          <p class="device-caption hidden" data-ref="ios-hint"></p>
        </div>

        <div class="col">
          <button class="btn btn--primary btn--block" type="button" data-act="ios-refresh">
            ${ctx.icon('refresh-cw', 'btn__icon')}Làm mới thiết bị</button>
          <button class="btn btn--block" type="button" data-act="test-connection">
            ${ctx.icon('radio', 'btn__icon')}Kiểm tra kết nối thật</button>
          <button class="btn btn--block device-btn--wifi" type="button" data-act="wifi-enable">
            ${ctx.icon('wifi', 'btn__icon')}Bật WiFi cho iPhone này (cắm USB)</button>
          <button class="btn btn--block" type="button" data-act="deep-scan">
            ${ctx.icon('radar', 'btn__icon')}Quét lại kỹ (~35 s) — khi mDNS bị chặn</button>
        </div>

        <div class="section">
          <p class="section-label">Sẵn sàng chưa?
            <button class="section-label__action" type="button" data-act="doctor">
              🩺 Chẩn đoán</button></p>
          <div class="stack-list" data-ref="checks"></div>
        </div>

        <div class="note">
          ${ctx.icon('lightbulb', 'note__icon')}
          <span>iPhone chỉ quảng bá RemotePairing lên mạng sau khi bật cờ
            EnableWifiConnections. Cắm USB rồi bấm nút xanh một lần là xong.</span>
        </div>
        <div class="note note--warn">
          ${ctx.icon('moon', 'note__icon')}
          <span>Lần mở tunnel đầu cần iPhone đang mở khoá. Khi chạy qua đêm app
            giữ tiến độ và tự nối lại; USB vẫn là đường ổn định nhất.</span>
        </div>
      </div>

      <!-- ── cụm Android (spec 07) ── -->
      <div class="device-root hidden" data-ref="android">
        <div class="col">
          <button class="btn btn--primary btn--block" type="button" data-act="test-connection">
            ${ctx.icon('radio', 'btn__icon')}Kết nối thiết bị (tự thiết lập)</button>
          <p class="device-caption">Một nút là xong: app tự cài Companion, tự cấp
            quyền vị trí + mock qua adb, tự mở app trên máy. Chỉ khi ROM chặn
            quyền mock app mới hỏi bạn làm tay.</p>
        </div>

        <div class="section">
          <p class="section-label">Máy đang nối
            <span class="section-label__action" data-ref="android-count">—</span></p>
          <div class="select">
            <select class="select__control" data-ref="android-select"
                    aria-label="Chọn máy Android"></select>
            ${ctx.icon('chevron-down', 'select__chevron')}
          </div>
          <div data-ref="android-card"></div>
          <p class="device-caption hidden" data-ref="android-hint"></p>
        </div>

        <div class="section">
          <p class="section-label">Cách gửi vị trí
            <span class="section-label__action">tự động</span></p>
          <div class="stack-list" data-ref="modes"></div>
        </div>

        <div class="section">
          <span class="device-label">Provider đã đổi</span>
          <div class="row" data-ref="providers">
            <span class="chip" data-provider="gps"><span class="chip__dot"></span>gps</span>
            <span class="chip" data-provider="network"><span class="chip__dot"></span>network</span>
            <span class="chip" data-provider="fused"><span class="chip__dot"></span>fused</span>
          </div>
          <p class="device-caption" data-ref="provider-note"></p>
        </div>

        <div class="section">
          <p class="section-label">Trạng thái kết nối</p>
          <div class="device-card">
            <div class="col" data-ref="astat-rows"></div>
          </div>
          <div class="note note--warn hidden" data-ref="android-warn">
            ${ctx.icon('triangle-alert', 'note__icon')}
            <span data-ref="android-warn-text"></span>
          </div>
        </div>

        <div class="col">
          <button class="btn btn--primary btn--block" type="button" data-act="android-refresh">
            ${ctx.icon('refresh-cw', 'btn__icon')}Làm mới thiết bị</button>
          <button class="btn btn--block" type="button" data-act="companion-install"
                  title="Tự cài APK Companion đi kèm qua adb install -r">
            ${ctx.icon('download', 'btn__icon')}Cài Companion</button>
          <button class="btn btn--block" type="button" data-act="companion-check">
            ${ctx.icon('shield-check', 'btn__icon')}Kiểm tra Companion</button>
          <button class="btn btn--block" type="button" data-act="dev-options">
            ${ctx.icon('settings-2', 'btn__icon')}Mở Developer Options trên máy</button>
          <p class="device-caption">Thường không cần làm gì thêm — nút “Kết nối
            thiết bị” tự cấp quyền qua adb. Ba nút dưới chỉ để cài lại, kiểm
            tra, hoặc mở Developer Options khi ROM chặn quyền mock.</p>
        </div>

        <div class="note note--warn">
          ${ctx.icon('triangle-alert', 'note__icon')}
          <span>Một số giả lập nhận lệnh qua stdin mà không thực thi — app tự dò
            và chuyển sang gửi từng gói một (one-shot) nếu shell không “ăn”.</span>
        </div>
      </div>
    </div>`);

  ctx.panel.append(root);

  const q = (sel) => root.querySelector(sel);
  S.el = {
    root,
    platformSeg: q('[data-ref="platform"]'),
    linkSeg: q('[data-ref="link"]'),
    ios: q('[data-ref="ios"]'),
    android: q('[data-ref="android"]'),
    iosCount: q('[data-ref="ios-count"]'),
    androidCount: q('[data-ref="android-count"]'),
    iosSelect: q('[data-ref="ios-select"]'),
    androidSelect: q('[data-ref="android-select"]'),
    iosCard: q('[data-ref="ios-card"]'),
    androidCard: q('[data-ref="android-card"]'),
    iosHint: q('[data-ref="ios-hint"]'),
    androidHint: q('[data-ref="android-hint"]'),
    checks: q('[data-ref="checks"]'),
    modes: q('[data-ref="modes"]'),
    astatRows: q('[data-ref="astat-rows"]'),
    androidWarn: q('[data-ref="android-warn"]'),
    androidWarnText: q('[data-ref="android-warn-text"]'),
    providers: q('[data-ref="providers"]'),
    providerNote: q('[data-ref="provider-note"]'),
    wifiBtn: q('[data-act="wifi-enable"]'),
    deepBtn: q('[data-act="deep-scan"]'),
  };

  wire(ctx, root);

  // Mọi dữ liệu chậm về qua bus; ctx.on tự nhả khi unmount (R3).
  ctx.on('wifi', (p) => { void onWifi(ctx, p); });
  ctx.on('wifi-pairing', (p) => { void onWifiPairing(ctx, p); });
  ctx.on('device-test', (p) => onDeviceTest(p));
  ctx.on('diagnostics', (p) => onDiagnostics(p));
  ctx.on('state', (p) => onEngineState(p));

  syncTabs();
  renderDevices();
  renderModes();
  renderChecks();
  renderProviders();
  applyBusy();
}

async function refresh(ctx) {
  if (!S) return;
  const jobs = [refreshDevices(ctx)];
  if (S.platform === 'android') jobs.push(loadModes(ctx), loadAndroidStatus());
  if (S.platform === 'ios') jobs.push(startDiagnostics(ctx));
  await Promise.all(jobs);
}

function unmount() {
  S = null; // subscriptions do ctx.on quản, tự nhả; không có timer nào để dọn
}

/* ── wiring ─────────────────────────────────────────────────────────────── */

function wire(ctx, root) {
  root.addEventListener('click', (e) => {
    const plat = e.target.closest('[data-platform]');
    if (plat) { setPlatform(ctx, plat.dataset.platform); return; }
    const lnk = e.target.closest('[data-link]');
    if (lnk) { setLink(ctx, lnk.dataset.link); return; }
    const act = e.target.closest('[data-act]');
    if (!act || act.disabled) return;
    switch (act.dataset.act) {
      case 'refresh':
      case 'ios-refresh':
      case 'android-refresh':
        refreshDevices(ctx);
        if (S?.platform === 'android') loadModes(ctx);
        break;
      case 'more':
        // Đính chính §10: menu ellipsis chưa được vẽ nội dung ở màn nào.
        ctx.toast('Chưa có mục nào trong menu này.', 'info');
        break;
      case 'wifi-enable': enableWifi(ctx); break;
      case 'test-connection': testConnection(ctx); break;
      case 'deep-scan': deepScan(ctx); break;
      case 'doctor': ctx.go('support'); break;
      case 'companion-install': companionInstall(ctx); break;
      case 'companion-check': companionCheck(ctx); break;
      case 'dev-options':
        ctx.call('open_developer_options').catch((err) => ctx.toast(err.message, 'danger'));
        break;
    }
  });
  S.el.iosSelect.addEventListener('change', () => pick(ctx, S.el.iosSelect));
  S.el.androidSelect.addEventListener('change', () => pick(ctx, S.el.androidSelect));
}

async function setPlatform(ctx, platform) {
  if (!S || S.platform === platform) return;
  S.probe += 1;           // vô hiệu hoá mọi lệnh dò đang bay của tab cũ
  S.platform = platform;
  S.devices = [];
  S.rows = [];
  S.hint = '';
  // Không có API lưu nền tảng riêng — lựa chọn chỉ bền qua device đã chọn.
  const dev = ctx.settings?.device;
  S.selected = dev && dev.platform === platform ? dev : null;
  syncTabs();
  renderDevices();
  await refresh(ctx);
}

async function setLink(ctx, link) {
  if (!S || S.platform !== 'ios' || S.link === link) return;
  S.probe += 1;           // kết quả của cách nối cũ không được đổ vào cách mới
  S.link = link;
  S.devices = [];
  S.rows = [];
  S.hint = '';
  const dev = ctx.settings?.device;
  S.selected = dev && dev.platform === 'ios' && dev.link === link ? dev : null;
  syncTabs();
  renderDevices();
  await refreshDevices(ctx);
}

/* ── data ───────────────────────────────────────────────────────────────── */

async function refreshDevices(ctx) {
  if (!S) return;
  // Dò mới vô hiệu hoá dò cũ ngay tại đây. KHÔNG chặn bằng S.loading: chặn là
  // nuốt im lặng lần nạp đầu tiên của tab vừa mở khi lệnh dò của tab cũ còn
  // treo — tab Android sẽ không bao giờ có danh sách cho tới cú Làm mới sau.
  S.probe += 1;
  const gen = S.gen;
  const probe = S.probe;
  if (S.platform === 'ios' && S.link === 'wifi') {
    // WiFi là đường chậm: scan_wifi chạy worker, thiết bị về qua sự kiện 'wifi'.
    if (S.scanning) return;
    S.scanning = true;
    renderDevices();
    try {
      await ctx.call('scan_wifi', false);
    } catch (err) {
      if (probeAlive(gen, probe)) { S.scanning = false; renderDevices(); }
      ctx.toast(err.message, 'danger');
    }
    return;
  }
  S.loading = true;
  renderDevices();
  try {
    const data = S.platform === 'android'
      ? await ctx.call('list_devices', 'android')
      : await ctx.call('list_devices', 'ios', 'usb');
    if (!probeAlive(gen, probe)) return;
    S.devices = data?.devices || [];
    S.hint = data?.hint || '';
    await autoSelect(ctx);
  } catch (err) {
    if (probeAlive(gen, probe)) { S.devices = []; S.hint = ''; }
    ctx.toast(err.message, 'danger');
  } finally {
    if (probeAlive(gen, probe)) {
      S.loading = false;
      renderDevices();
    }
  }
}

/**
 * Đúng một máy dò thấy + chưa chọn máy nào → chọn luôn, đỡ một cú bấm.
 * Backend đã ghép bản ghi WiFi với UDID lưu từ lần cắm USB đầu tiên, nên thiết
 * bị đã nhớ có thể được chọn lại mà không cần cắm cáp.
 */
async function autoSelect(ctx) {
  if (!S || !IDLE_STATES.has(S.engine)) return;
  if (S.selected || S.devices.length !== 1) return;
  const gen = S.gen;
  const probe = S.probe;
  const dev = S.devices[0]; // chốt trước await: sau await danh sách có thể khác
  try {
    await ctx.call('select_device', dev);
    if (!alive(gen)) return;
    // Backend ĐÃ nhận máy này — snapshot settings phải theo cho mọi màn khác,
    // kể cả khi người dùng vừa đổi tab (đổi tab không rút lại được lời gọi đã
    // gửi). Riêng S.selected chỉ ghi khi tab còn khớp, để cụm đang mở không
    // vẽ máy của nền tảng kia.
    if (ctx.settings) ctx.settings.device = dev;
    if (probeAlive(gen, probe)) rememberDevice(ctx, dev);
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
}

async function pick(ctx, sel) {
  if (!S) return;
  const gen = S.gen;
  const row = S.rows[Number(sel.value)];
  if (!row) return;
  try {
    await ctx.call('select_device', row.dev);
    // pill titlebar tự cập nhật qua sự kiện 'device'
    if (alive(gen)) rememberDevice(ctx, row.dev);
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
  if (alive(gen)) renderDevices();
}

async function enableWifi(ctx) {
  if (!S || S.pairing) return;
  const gen = S.gen;
  S.pairing = true;
  S.el.wifiBtn.disabled = true;
  try {
    await ctx.call('enable_wifi_pairing');
    // Kết quả thật về qua sự kiện 'wifi-pairing'; bridge tự toast hai chiều.
  } catch (err) {
    if (alive(gen)) { S.pairing = false; applyBusy(); }
    ctx.toast(err.message, 'danger');
  }
}

async function deepScan(ctx) {
  if (!S || S.scanning || S.link !== 'wifi') return;
  const gen = S.gen;
  S.scanning = true;
  renderDevices();
  try {
    await ctx.call('scan_wifi', true); // deep=true: quét cả dải /24 bằng TCP
  } catch (err) {
    if (alive(gen)) { S.scanning = false; renderDevices(); }
    ctx.toast(err.message, 'danger');
  }
}

async function testConnection(ctx) {
  if (!S || S.testing) return;
  S.testing = true;
  applyBusy();
  try {
    await ctx.call('test_device_connection');
  } catch (err) {
    if (S) {
      S.testing = false;
      applyBusy();
    }
    ctx.toast(err.message, 'danger');
  }
}

async function loadModes(ctx) {
  if (!S) return;
  const gen = S.gen;
  // Không dùng probe ở đây: refresh() chạy loadModes SONG SONG với
  // refreshDevices (bên kia vừa bump probe). Điều kiện đúng của modes là
  // "vẫn lần mount này và vẫn đang ở tab Android".
  const androidStill = () => alive(gen) && S.platform === 'android';
  try {
    const data = await ctx.call('android_modes');
    if (!androidStill()) return;
    S.modes = data?.modes || [];
  } catch (err) {
    if (androidStill()) S.modes = [];
    ctx.toast(err.message, 'danger');
  }
  if (!androidStill()) return;
  renderModes();
}

async function startDiagnostics(ctx) {
  if (!S || S.diagPending) return;
  const gen = S.gen;
  S.diagPending = true;
  renderChecks();
  try {
    // check_network=false: checklist chỉ cần môi trường máy, khỏi chờ probe mạng.
    await ctx.call('run_diagnostics', false);
  } catch (err) {
    if (alive(gen)) {
      S.diagPending = false;
      S.diagError = err.message;
      renderChecks();
    }
  }
}

/* ── bus handlers ───────────────────────────────────────────────────────── */

async function onWifi(ctx, p) {
  if (!S) return;
  if (p?.scanning) {
    S.scanning = true;
    if (S.platform === 'ios' && S.link === 'wifi' && p.devices?.length) {
      S.devices = p.devices;
      await autoSelect(ctx);
    }
    renderDevices();
    return;
  }
  S.scanning = false;
  if (S.platform === 'ios' && S.link === 'wifi') {
    S.devices = p?.devices || [];
    S.hint = p?.note || '';
    const current = S.selected;
    const found = current && S.devices.find((d) => d.reachable === true
      && (d.id === current.id || (d.ip && d.ip === current.ip)));
    if (found) {
      try {
        await ctx.call('select_device', found);
        if (S) rememberDevice(ctx, found);
      } catch (err) {
        ctx.toast(err.message, 'danger');
      }
    }
    await autoSelect(ctx);
  }
  renderDevices();
}

async function onWifiPairing(ctx, res) {
  if (!S) return;
  S.pairing = false;
  applyBusy();
  // Bật cờ xong thì chuyển thẳng sang WiFi và dò; từ lần sau thiết bị/địa chỉ
  // đã nhớ sẽ hiện ngay, không cần cắm USB lại.
  if (res?.ok && S.platform === 'ios') {
    if (S.link === 'wifi') await refreshDevices(ctx);
    else await setLink(ctx, 'wifi');
  }
}

function onDiagnostics(p) {
  if (!S) return;
  S.diagPending = false;
  if (p?.failed) {
    S.diag = [];
    S.diagError = p.error || 'Chẩn đoán thất bại.';
  } else {
    S.diag = p?.checks || [];
    S.diagError = '';
  }
  renderChecks();
}

function onDeviceTest(p) {
  if (!S) return;
  S.testing = false;
  S.hint = p?.ok ? (p.status || 'Kết nối dùng được.')
    : (p?.error || 'Kết nối thất bại.');
  renderDevices();
  applyBusy();
}

function onEngineState(p) {
  if (!S) return;
  S.engine = p?.state || 'idle';
  applyBusy();
  renderProviders();
}

/* ── render ─────────────────────────────────────────────────────────────── */

function syncTabs() {
  if (!S) return;
  const el = S.el;
  for (const b of el.platformSeg.querySelectorAll('[data-platform]')) {
    b.setAttribute('aria-selected', String(b.dataset.platform === S.platform));
  }
  for (const b of el.linkSeg.querySelectorAll('[data-link]')) {
    b.setAttribute('aria-selected', String(b.dataset.link === S.link));
  }
  el.ios.classList.toggle('hidden', S.platform !== 'ios');
  el.android.classList.toggle('hidden', S.platform !== 'android');
  // Quét sâu chỉ có nghĩa khi đang dò trên LAN.
  el.deepBtn.classList.toggle('hidden', S.link !== 'wifi');
  // Bật EnableWifiConnections chỉ làm được khi đang cắm USB; ở tab WiFi chỉ
  // hiện thiết bị đã nhớ và các nút dò/kết nối lại.
  el.wifiBtn.classList.toggle('hidden', S.platform !== 'ios' || S.link !== 'usb');
}

function renderDevices() {
  if (!S) return;
  const ios = S.platform === 'ios';
  const el = S.el;
  const countEl = ios ? el.iosCount : el.androidCount;
  const sel = ios ? el.iosSelect : el.androidSelect;
  const cardBox = ios ? el.iosCard : el.androidCard;
  const hintEl = ios ? el.iosHint : el.androidHint;

  const rows = S.devices.map((d) => ({
    dev: d,
    remembered: Boolean(d.remembered && d.reachable !== true),
  }));
  // Máy đã nhớ trong settings mà đợt dò này chưa thấy lại: vẫn liệt kê, gắn cờ.
  const selectedMatchesView = S.selected && S.selected.platform === S.platform
    && (S.platform !== 'ios' || S.selected.link === S.link);
  if (selectedMatchesView
      && !rows.some((r) => r.dev.id === S.selected.id && r.dev.link === S.selected.link)) {
    rows.push({ dev: S.selected, remembered: true });
  }
  S.rows = rows;
  S.cursor = Math.max(0,
    rows.findIndex((r) => S.selected && r.dev.id === S.selected.id));

  countEl.textContent = S.scanning ? 'đang dò trên LAN…'
    : S.loading ? 'đang dò…'
      : S.ctx.fmt.count(rows.length, 'máy');

  sel.replaceChildren();
  if (!rows.length) {
    const opt = document.createElement('option');
    opt.textContent = S.scanning || S.loading
      ? 'Đang dò thiết bị…' : 'Chưa thấy máy nào';
    sel.append(opt);
    sel.disabled = true;
  } else {
    rows.forEach((r, i) => {
      const opt = document.createElement('option');
      opt.value = String(i);
      opt.textContent = deviceLabel(r); // dữ liệu backend → textContent (R8)
      sel.append(opt);
    });
    sel.disabled = !IDLE_STATES.has(S.engine);
    sel.value = String(S.cursor);
  }

  cardBox.replaceChildren();
  cardBox.append(rows.length ? buildCard(rows[S.cursor]) : buildEmpty());

  hintEl.textContent = S.hint || '';
  hintEl.classList.toggle('hidden', !S.hint);
}

function deviceLabel(row) {
  const d = row.dev;
  const bits = [d.name || d.id || 'thiết bị'];
  if (d.os) bits.push(`iOS ${d.os}`);
  if (d.ip) bits.push(d.ip);
  return bits.join(' · ') + (row.remembered ? ' (đã nhớ)' : '');
}

/** Che UDID ngay ở UI: bridge hiện trả UDID thô, spec cấm hiện đầy đủ. */
function maskId(id) {
  const raw = String(id || '');
  if (raw.length < 13) return raw || '—';
  return `${raw.slice(0, 8)}-••••-${raw.slice(-4)}`;
}

function buildCard(row) {
  const ctx = S.ctx;
  const d = row.dev;
  const ios = d.platform !== 'android';
  const card = ctx.el(`
    <div class="device-card">
      <div class="device-card__head">
        <span class="device-card__glyph">${ctx.icon(ios ? 'smartphone' : 'tablet-smartphone')}</span>
        <span class="device-card__id">
          <span class="device-card__name"></span>
          <span class="device-card__sub"></span>
        </span>
        <span class="chip"><span class="chip__dot"></span><span data-ref="chip-label"></span></span>
      </div>
      <div class="device-card__sep"></div>
      <div class="col" data-ref="kv"></div>
    </div>`);

  card.querySelector('.device-card__name').textContent = d.name || d.id || 'Thiết bị';
  const sub = [];
  if (ios) {
    if (d.os) sub.push(`iOS ${d.os}`);
    sub.push(d.link === 'wifi' ? 'WiFi' : 'USB');
    if (d.ip) sub.push(d.ip);
  } else {
    sub.push('Android · ADB');
  }
  card.querySelector('.device-card__sub').textContent = sub.join(' · ');

  const chip = card.querySelector('.chip');
  const chipLabel = card.querySelector('[data-ref="chip-label"]');
  if (row.remembered) {
    chipLabel.textContent = 'Đã nhớ — chưa dò thấy';
  } else if (!ios) {
    card.querySelector('.device-card__glyph').classList.add('device-card__glyph--live');
    chip.classList.add('chip--live');
    chipLabel.textContent = 'device';
  } else if (d.link === 'wifi') {
    chip.classList.add('chip--info');
    chipLabel.textContent = 'Thấy trên LAN';
  } else {
    chip.classList.add('chip--live');
    chipLabel.textContent = 'Đã thấy qua USB';
  }

  const kv = card.querySelector('[data-ref="kv"]');
  if (ios) {
    kv.append(kvRow('UDID', maskId(d.id)));
    if (d.link === 'wifi') {
      kv.append(kvRow('Địa chỉ', d.ip ? `${d.ip}${d.port ? `:${d.port}` : ''}` : '—'));
      kv.append(kvRow('Phát hiện qua', d.method || 'LAN'));
    }
  } else {
    kv.append(kvRow('Serial', d.id || '—'));
    // 'device' là chuỗi thật của adb, nhưng chỉ đúng cho máy đợt dò này thấy:
    // AndroidTransport.list_devices() đã lọc sẵn '\tdevice'. Hàng "đã nhớ" thì
    // không có bằng chứng nào cho trạng thái đó (§3 cấm chuỗi trạng thái chết).
    kv.append(row.remembered
      ? kvRow('Trạng thái adb', 'chưa dò thấy')
      : kvRow('Trạng thái adb', 'device', true));
  }
  return card;
}

function kvRow(key, val, live = false) {
  const row = S.ctx.el(`
    <div class="device-card__kv">
      <span></span>
      <span class="device-card__val"></span>
    </div>`);
  row.firstElementChild.textContent = key;
  const v = row.querySelector('.device-card__val');
  v.textContent = val == null || val === '' ? '—' : String(val);
  if (live) v.classList.add('device-card__val--live');
  return row;
}

function buildEmpty() {
  const ctx = S.ctx;
  const box = ctx.el(`
    <div class="empty">${ctx.icon(S.platform === 'ios' ? 'smartphone' : 'tablet-smartphone')}
      <p></p>
    </div>`);
  const msg = S.platform === 'android'
    ? 'Chưa thấy máy Android nào. Bật USB debugging rồi bấm “Làm mới thiết bị”.'
    : S.link === 'wifi'
      ? (S.scanning
        ? 'Đang dò iPhone trên mạng LAN…'
        : 'Chưa thấy iPhone trên LAN. Cắm USB một lần và bấm nút xanh để bật WiFi.')
      : 'Chưa thấy iPhone qua USB. Cắm cáp, mở khoá màn hình và bấm “Tin cậy”.';
  box.querySelector('p').textContent = msg;
  return box;
}

function renderChecks() {
  if (!S) return;
  const box = S.el.checks;
  box.replaceChildren();
  if (S.diagError) {
    box.append(checkRow({ name: 'Chẩn đoán', status: 'FAIL', detail: S.diagError }));
    return;
  }
  if (!S.diag) {
    box.append(pendingRow(S.diagPending
      ? 'Đang chạy chẩn đoán…' : 'Chưa chạy chẩn đoán.'));
    return;
  }
  const byName = new Map(S.diag.map((c) => [c.name, c]));
  let shown = 0;
  for (const name of READY_CHECKS) {
    const c = byName.get(name);
    if (!c) continue;
    box.append(checkRow(c));
    shown += 1;
  }
  if (!shown) {
    box.append(pendingRow('Không đọc được kết quả chẩn đoán.'));
    return;
  }
  // Bản vẽ có 5 hàng; doctor không có check nào cho ba mục mức thiết bị, nên
  // nói ra thay vì để danh sách ngắn đi không lời giải thích (đính chính §1).
  const note = S.ctx.el('<p class="device-caption"></p>');
  note.textContent = 'Ba mục mức thiết bị (Tin cậy · Developer Mode · DDI mount) '
    + 'chưa có trong chẩn đoán — tự kiểm trên máy.';
  box.append(note);
}

function checkRow(c) {
  const ctx = S.ctx;
  const row = ctx.el(`
    <div class="check-row">
      <span class="check-row__mark"></span>
      <span class="check-row__text"><b class="check-row__title"></b>
        <span class="check-row__detail"></span></span>
    </div>`);
  const ui = CHECK_UI[c.status];
  if (ui) {
    row.classList.add(ui.cls);
    // Markup icon là của sprite nội bộ, không phải dữ liệu Python (R8 ổn).
    row.querySelector('.check-row__mark').innerHTML = ctx.icon(ui.glyph);
  }
  row.querySelector('.check-row__title').textContent = c.name;
  row.querySelector('.check-row__detail').textContent = c.detail || '';
  return row;
}

function pendingRow(text) {
  const row = S.ctx.el(`
    <div class="check-row">
      <span class="check-row__mark"></span>
      <span class="check-row__text"></span>
    </div>`);
  row.querySelector('.check-row__text').textContent = text;
  return row;
}

function renderModes() {
  if (!S) return;
  const box = S.el.modes;
  box.replaceChildren();
  if (!S.modes.length) {
    const p = S.ctx.el('<p class="device-caption"></p>');
    p.textContent = 'Chưa dò được đường bơm — bấm “Làm mới thiết bị”.';
    box.append(p);
    return;
  }
  // Lõi connect() thử đúng thứ tự companion → emu → cmd
  // (core/transport/android_adb.py), nên thẻ "sẽ dùng" = thẻ khả dụng đầu tiên.
  const first = S.modes.find((m) => m.available) || null;
  for (const m of S.modes) {
    const card = S.ctx.el(`
      <div class="device-mode">
        <span class="device-mode__radio"></span>
        <span class="device-mode__body">
          <span class="device-mode__head">
            <span class="device-mode__name"></span>
            <span class="device-mode__cmd"></span>
          </span>
          <span class="device-mode__status"></span>
        </span>
      </div>`);
    if (m === first) card.classList.add('device-mode--on');
    else if (!m.available) card.classList.add('device-mode--off');
    card.querySelector('.device-mode__name').textContent = m.name || m.id || '';
    card.querySelector('.device-mode__cmd').textContent = MODE_CODES[m.id] || '';
    card.querySelector('.device-mode__status').textContent =
      m === first ? `Sẽ dùng — ${m.note || 'khả dụng'}` : (m.note || '');
    box.append(card);
  }
}

async function companionInstall(ctx) {
  if (!S) return;
  try {
    const res = await ctx.call('companion_install');
    // Backend đã toast kết quả; làm mới trạng thái để thấy bản cài mới.
    await Promise.all([loadModes(ctx), loadAndroidStatus()]);
    if (res?.version) ctx.toast(`Companion ${res.version} sẵn sàng.`, 'live');
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
}

async function companionCheck(ctx) {
  if (!S) return;
  try {
    const res = await ctx.call('companion_check');
    ctx.toast(res?.note || 'Không đọc được trạng thái Companion.', res?.installed ? 'live' : 'warn');
  } catch (err) {
    ctx.toast(err.message, 'danger');
  }
}

/* ── trạng thái Android có cấu trúc (backend_id / mock / kết nối) ────────── */

const BACKEND_LABEL = {
  companion: 'Companion',
  emu: 'Console giả lập (geo fix)',
  cmd: 'cmd location (test provider)',
};

const MOCK_LABEL = {
  true: 'Có thể được Android nhận diện (mock)',
  false: 'Như GPS thật ở lớp giả lập',
  unknown: 'Không xác định',
  not_applicable: 'Nền tảng không có khái niệm mock',
};

function astatRow(box, key) {
  let row = box.querySelector(`[data-astat="${key}"]`);
  if (!row) {
    row = S.ctx.el(`<div class="device-card__kv"><span></span>
      <span class="device-card__val"></span></div>`);
    row.dataset.astat = key;
    box.append(row);
  }
  return row.querySelector('.device-card__val');
}

/**
 * Vẽ snapshot từ Api.transport_status(). KHÔNG tự suy gì từ chuỗi trạng thái:
 * mọi giá trị đều là trường có cấu trúc do backend trả.
 */
async function loadAndroidStatus() {
  if (!S || S.platform !== 'android') return;
  try {
    const data = await S.ctx.call('transport_status');
    if (!S) return;
    paintAndroidStatus(data?.backend || null, data?.telemetry || {});
  } catch {
    /* im lặng: chưa chọn máy hoặc adb chưa có — các nút khác vẫn dùng được */
  }
}

function paintAndroidStatus(backend, telemetry) {
  if (!S) return;
  const box = S.el.astatRows;
  const set = (key, value) => { astatRow(box, key).textContent = value; };
  const connected = Boolean(backend?.connected);
  set('device', backend?.device_label
    || S.selected?.name || S.selected?.id || 'chưa chọn máy');
  set('backend', backend?.backend_id
    ? (BACKEND_LABEL[backend.backend_id] || backend.backend_id)
    : 'chưa chạy phiên nào');
  set('mock', backend?.backend_id ? MOCK_LABEL[backend.mock_state] : '—');
  set('link', connected
    ? (backend.connection_type || 'đã nối') + ' · ổn định'
    : 'chưa kết nối');
  if (telemetry.reconnecting) {
    set('link', `đang nối lại (lần thử ${telemetry.reconnect_attempts ?? '?'})`);
  }

  // Cảnh báo nổi bật khi backend giới hạn (cmd/companion) hoặc policy warn.
  // Note auto-install (nếu có) đi kèm ở đây — KHÔNG toast khi connect.
  const warn = backend?.detail?.fallback_warning
    || (backend?.mock_state === 'true'
      ? `Backend hiện tại là ${BACKEND_LABEL[backend.backend_id] || backend.backend_id} `
        + '— Android có thể đánh dấu vị trí là Mock Location; một số ứng dụng '
        + '(ví dụ app chia sẻ vị trí) có thể từ chối.'
      : '');
  const autoNote = backend?.detail?.auto_install_note || '';
  const setupNotes = (backend?.detail?.setup_notes || []).join(' ');
  S.el.androidWarnText.textContent =
    [warn, autoNote, setupNotes].filter(Boolean).join(' ');
  S.el.androidWarn.classList.toggle('hidden',
    !(warn || autoNote || setupNotes));
}

/**
 * Không có API đọc lại LocationManager, nên 3 chip suy từ trạng thái engine:
 * đang phát trên Android → provider đã nhận toạ độ giả. Ghi rõ ở caption.
 */
function renderProviders() {
  if (!S) return;
  // Nền tảng của MÁY đang chạy, không phải tab đang mở: engine chạy bằng iPhone
  // mà bấm sang tab Android thì ba chip Android vẫn phải tắt.
  const running = S.ctx.settings?.device;
  const live = running?.platform === 'android'
    && (S.engine === 'running' || S.engine === 'paused');
  for (const chip of S.el.providers.querySelectorAll('[data-provider]')) {
    chip.classList.toggle('chip--live', live);
  }
  S.el.providerNote.textContent = live
    ? 'Engine đang phát — ba provider nhận toạ độ giả.'
    : 'Chưa bơm vị trí — provider giữ nguyên GPS thật.';
}

function applyBusy() {
  if (!S) return;
  const busy = !IDLE_STATES.has(S.engine) || S.testing;
  for (const act of ['refresh', 'ios-refresh', 'android-refresh']) {
    const btn = S.el.root.querySelector(`[data-act="${act}"]`);
    if (btn) btn.disabled = busy;
  }
  // Nút Kết nối (cả cụm iOS lẫn Android) khoá khi bận/đang thử nối.
  for (const btn of S.el.root.querySelectorAll('[data-act="test-connection"]')) {
    btn.disabled = busy;
  }
  S.el.deepBtn.disabled = busy;
  S.el.wifiBtn.disabled = busy || S.pairing;
  S.el.iosSelect.disabled = busy || !S.rows.length;
  S.el.androidSelect.disabled = busy || !S.rows.length;
}
