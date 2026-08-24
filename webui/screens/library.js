/*
 * library.js — màn "Thư viện": địa điểm Việt Nam, tuyến dựng sẵn, yêu thích.
 *
 * Nguồn: design/spec/03-thu-vien.md, đã áp bản đính chính 00-dinh-chinh.md.
 * Ràng buộc chính giữ trong file này:
 *   - Mọi con số (320/94/98/…) đọc từ region_counts()/list_tours() thật,
 *     không chép số của ảnh chụp (đính chính §5).
 *   - Bấm TourCard KHÔNG phá tuyến hiện tại: chỉ chọn thẻ; load_tour() chỉ
 *     chạy khi bấm nút "Nạp tuyến" rõ ràng, và chỉ khi engine đứng yên
 *     (idle/done/error — khớp bảng RUN_UI, đính chính §4).
 *   - Yêu thích theo TÊN (save_favourite/delete_favourite) — bridge chưa có
 *     toggle theo id; tên địa điểm là khoá duy nhất trong core.places.
 *   - Dữ liệu backend chỉ vào DOM qua textContent/dataset, không innerHTML.
 *
 * Lớp bản đồ của màn này (spec §Bản đồ):
 *   - CÓ: chấm địa điểm cyan mờ, đại diện cho danh sách đang hiển thị. Dựng
 *     bằng escape hatch `ctx.map.leaflet` và gỡ hẳn ở unmount — lớp của một
 *     màn không được sống sang màn khác.
 *   - KHÔNG: glow tuyến và marker số thứ tự (bản vẽ để `enabled: false`; chúng
 *     chỉ bật ở màn 01 khi tuyến đang chạy). Vì vậy loadSelectedTour() chỉ vẽ
 *     đường + fit khung, không gọi setWaypoints().
 *
 * Thiếu ở bridge (đã báo trong missingApi, không tự thêm method Python):
 *   1. `tour_summary` có cache → TourCard không vẽ được "3.412 km · ~85 giờ".
 *   2. Reverse geocoding → "Lưu vị trí hiện tại" phải để Python tự đặt tên.
 *   3. Đọc hình học tuyến read-only → không vẽ được bản xem trước MỜ của tuyến
 *      đang chọn: load_tour() mutate cả _waypoints lẫn _settings, mà chọn thẻ
 *      thì không được phép đụng vào tuyến hiện tại.
 *   4. Nội dung menu `ellipsis` (đính chính §10 — dựng nút, không dựng menu).
 *   5. Màn phụ "Xem cả N" chưa được vẽ → tạm chuyển sang tab Tuyến.
 */

export default {
  id: 'library',
  title: 'Thư viện',
  // Phụ đề sinh từ counts của get_boot_state — không hardcode "320 · 12".
  subtitle(ctx) {
    const c = ctx.state?.counts || {};
    if (c.places == null) return 'Địa điểm & tuyến dựng sẵn Việt Nam';
    return `${ctx.fmt.count(c.places, 'địa điểm')} · ${ctx.fmt.count(c.tours, 'tuyến dựng sẵn')}`;
  },
  mount: mountLibrary,
  refresh: refreshLibrary,
  unmount: unmountLibrary,
};

/*
 * Bảy chip vùng, đúng thứ tự bản vẽ (§3). Key '' = "Tất cả" (list_places bỏ
 * lọc). Tên vùng phải khớp core.places.REGIONS từng dấu — sai dấu là đếm về 0.
 */
const REGION_CHIPS = [
  ['', 'Tất cả'],
  ['Nam', 'Nam'],
  ['Trung', 'Trung'],
  ['Bắc', 'Bắc'],
  ['Đông Bắc', 'Đông Bắc'],
  ['Tây Nguyên', 'Tây Nguyên'],
  ['Tây Bắc', 'Tây Bắc'],
];

/* Trạng thái engine cho phép thay tuyến — cột "Chạy" của bảng đính chính §4. */
const CAN_LOAD = new Set(['idle', 'done', 'error']);

const SEARCH_DEBOUNCE_MS = 250;
const PLACE_LIST_LIMIT = 400;      // 320 điểm là tối đa của core, 400 dư an toàn
const GOTO_ZOOM = 13;              // đủ thấy phố xung quanh điểm đến
const MAP_DOTS = 135;              // bản vẽ vẽ đúng 135 chấm cho cả danh sách
const DOT_RADIUS = 2.5;            // ellipse 5×5 của bản vẽ

/** Trạng thái màn. Tạo ở mount, huỷ ở unmount; null nghĩa là màn đã rời. */
let ui = null;

/*
 * Số thế hệ mount. `ui` là biến cấp module, nên một `if (!ui) return` sau await
 * không phân biệt được "đã rời màn" với "đã rời rồi quay lại": continuation của
 * lần mount trước sẽ ghi vào state của lần mount sau. So thêm thế hệ thì mọi
 * continuation lạc đều tự tắt.
 */
let generation = 0;

/** Còn đúng lần mount đã phát ra lời gọi này không? */
function alive(gen) {
  return ui !== null && ui.gen === gen;
}

/* ── mount / refresh / unmount ──────────────────────────────────────────── */

function mountLibrary(ctx) {
  // Khung tĩnh — chỉ cấu trúc do ta viết; giá trị backend đổ vào sau bằng
  // textContent. mount phải đồng bộ: dữ liệu nằm ở refresh().
  const root = ctx.el(`
    <div class="library-root">
      <div class="row row--between library-head">
        <span class="library-head__meta" data-ref="meta">Đang tải thư viện…</span>
        <span class="row">
          <button class="icon-btn library-favfilter" type="button" data-ref="favfilter"
                  aria-pressed="false" title="Chỉ hiện Yêu thích">${ctx.icon('star')}</button>
          <button class="icon-btn" type="button" data-ref="more"
                  title="Nhập / xuất, quản lý tuyến">${ctx.icon('ellipsis')}</button>
        </span>
      </div>

      <div class="row" data-sec="search">
        <label class="input grow">
          ${ctx.icon('search', 'input__icon')}
          <input class="input__field" data-ref="q" placeholder="Tìm địa điểm ở Việt Nam…">
        </label>
        <button class="btn btn--primary library-go" type="button" data-ref="go">
          ${ctx.icon('navigation', 'btn__icon')}Tới</button>
      </div>

      <div class="segment segment--block" data-ref="segment">
        <button class="segment__option" type="button" data-view="places" aria-selected="true">Địa điểm</button>
        <button class="segment__option" type="button" data-view="tours" aria-selected="false">Tuyến</button>
        <button class="segment__option" type="button" data-view="favs" aria-selected="false">Yêu thích</button>
      </div>

      <div class="library-chips" data-sec="chips" data-ref="chips"></div>

      <div class="section" data-sec="places">
        <p class="section-label"><span data-ref="places-label">Địa điểm</span>
          <span class="section-label__action" data-ref="places-count"></span></p>
        <div class="stack-list library-list" data-ref="places"></div>
      </div>

      <div class="section" data-sec="tours">
        <p class="section-label"><span data-ref="tours-label">Tuyến dựng sẵn</span>
          <button class="section-label__action" type="button" data-ref="tours-action"></button></p>
        <div class="stack-list library-tours" data-ref="tours"></div>
        <div class="library-tourbar hidden" data-ref="tourbar">
          <button class="btn btn--primary library-load" type="button" data-ref="load">
            ${ctx.icon('route', 'btn__icon')}Nạp tuyến</button>
          <span class="library-tourbar__hint" data-ref="tourhint"></span>
        </div>
      </div>

      <div class="section hidden" data-sec="favs">
        <p class="section-label"><span>Yêu thích</span>
          <span class="section-label__action" data-ref="favs-count"></span></p>
        <div class="stack-list library-list" data-ref="favs"></div>
      </div>

      <button class="btn btn--block library-save" type="button" data-sec="save" data-ref="save">
        ${ctx.icon('star', 'btn__icon')}Lưu vị trí hiện tại vào Yêu thích</button>
    </div>`);

  const refs = {};
  for (const el of root.querySelectorAll('[data-ref]')) refs[el.dataset.ref] = el;

  const gen = ++generation;
  ui = {
    ctx, root, refs, gen,
    view: 'places',            // places | tours | favs
    region: '',                // '' = tất cả vùng
    favOnly: false,            // nút star ở hàng đầu
    loaded: false,             // đã có dữ liệu thật chưa (chưa thì nói "đang tải")
    results: null,             // kết quả search_place, null = không tìm
    places: [], total: 0,      // list_places của vùng đang chọn
    counts: {},                // region_counts()
    favs: new Map(),           // name -> {lat, lon}
    tours: [],                 // list_tours(): builtin + saved, có cờ .builtin
    shownTours: new Set(),     // tên các thẻ tuyến đang thật sự vẽ ra màn
    selTour: null,             // tên tuyến đang chọn (chưa nạp)
    selPlace: null,            // {name, lat, lon} hàng đang chọn
    lastFix: null,             // fix mới nhất từ engine, cho nút "Lưu vị trí"
    loading: false,            // đang load_tour
    timer: 0,                  // debounce ô tìm — clear ở unmount (R13)
    dots: null,                // L.LayerGroup chấm địa điểm
    dotRenderer: null,         // renderer riêng: map.js chạy preferCanvas nên
                               // chấm phải nằm trên SVG mới nhận được CSS token
  };
  ctx.panel.append(root);

  // Menu tràn chưa được bản vẽ chốt nội dung — đính chính §10: không tự bịa.
  refs.more.addEventListener('click', () => {
    ctx.toast('Menu nhập / xuất chưa có mục nào — bản vẽ chưa chốt nội dung.', 'info');
  });

  refs.favfilter.addEventListener('click', () => {
    if (!ui) return;
    ui.favOnly = !ui.favOnly;
    refs.favfilter.setAttribute('aria-pressed', String(ui.favOnly));
    renderPlaces();
  });

  refs.go.addEventListener('click', () => goTo());

  refs.q.addEventListener('input', () => {
    if (!ui) return;
    const q = refs.q.value.trim();
    clearTimeout(ui.timer);
    if (!q) {
      ui.results = null;
      renderPlaces();
      return;
    }
    ui.timer = setTimeout(() => runSearch(q), SEARCH_DEBOUNCE_MS);
  });
  refs.q.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') goTo();
    else if (e.key === 'Escape') {
      refs.q.value = '';
      if (ui) { ui.results = null; renderPlaces(); }
    }
  });

  refs.segment.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-view]');
    if (btn && ui) setView(btn.dataset.view);
  });

  refs.chips.addEventListener('click', async (e) => {
    const chip = e.target.closest('.library-chip');
    if (!chip || !ui) return;
    ui.region = chip.dataset.region || '';
    ui.results = null;         // đổi vùng thì bỏ trạng thái tìm kiếm cho rõ
    refs.q.value = '';
    renderChips();
    const gen = ui.gen;         // closure sống qua await — kiểm danh tính lần mount
    await loadPlaces();
    if (alive(gen)) renderPlaces();
  });

  refs.places.addEventListener('click', onRowClick);
  refs.favs.addEventListener('click', onRowClick);
  // role="button" + tabindex mà không có phím là một cái bẫy: Tab tới được,
  // Enter/Space không làm gì.
  refs.places.addEventListener('keydown', onRowKey);
  refs.favs.addEventListener('keydown', onRowKey);

  refs.tours.addEventListener('click', (e) => {
    const card = e.target.closest('.tour-card');
    if (!card || !ui) return;
    // Bấm lại thẻ đang chọn để bỏ chọn. KHÔNG gọi load_tour ở đây (§5.2).
    ui.selTour = card.dataset.name === ui.selTour ? null : card.dataset.name;
    renderTours();
    renderTourbar();
  });

  refs['tours-action'].addEventListener('click', () => {
    // "Xem cả N" — màn phụ chưa được vẽ, nên chuyển sang tab Tuyến.
    if (ui && ui.view === 'places') setView('tours');
  });

  refs.load.addEventListener('click', () => loadSelectedTour());
  refs.save.addEventListener('click', () => saveCurrentFix());

  // Vị trí mô phỏng mới nhất — nguồn cho "Lưu vị trí hiện tại vào Yêu thích".
  ctx.on('fix', (fix) => {
    if (ui && fix) ui.lastFix = fix;
  });
  // Nút "Nạp tuyến" bật/tắt theo engine (shell đã cập nhật ctx.state.engine
  // trước khi handler này chạy, vì shell subscribe trước lúc boot).
  ctx.on('state', () => {
    if (ui) renderTourbar();
  });

  // Bản đồ có thể chưa lên khi màn mount (R14). Chấm địa điểm vẽ lại ngay khi
  // Leaflet sẵn sàng, không chờ người dùng bấm gì.
  ctx.map?.ready?.then(() => {
    if (alive(gen)) renderDots();
  }).catch(() => { /* map hỏng đã được shell báo, panel vẫn dùng được */ });

  renderAll();
}

async function refreshLibrary(ctx) {
  if (!ui) return;
  const gen = ui.gen;
  try {
    const [counts, favs, tours] = await Promise.all([
      ctx.call('region_counts'),
      ctx.call('list_favourites'),
      ctx.call('list_tours'),
    ]);
    if (!alive(gen)) return;               // người dùng đã rời màn khi đang chờ
    ui.counts = counts || {};
    ui.favs = new Map((favs?.favourites || []).map((f) => [f.name, { lat: f.lat, lon: f.lon }]));
    ui.tours = [...(tours?.builtin || []), ...(tours?.saved || [])];
    if (ui.selTour && !ui.tours.some((t) => t.name === ui.selTour)) ui.selTour = null;
  } catch (err) {
    if (!alive(gen)) return;
    ctx.toast(err?.message || String(err), 'danger');
  }
  await loadPlaces();
  if (!alive(gen)) return;
  // Từ đây danh sách rỗng nghĩa là rỗng thật, không phải "chưa kịp tải".
  ui.loaded = true;
  renderAll();
}

function unmountLibrary() {
  if (!ui) return;
  clearTimeout(ui.timer);                  // ticker UI duy nhất của màn này
  clearDots();                             // lớp map của màn này chết theo màn
  ui = null;
}

/* ── gọi backend ────────────────────────────────────────────────────────── */

/**
 * Nạp danh sách địa điểm của vùng đang chọn. Lỗi → toast, danh sách rỗng.
 *
 * Kèm token vùng: bấm nhanh "Nam" rồi "Trung", phản hồi của "Nam" có thể về
 * sau và sẽ ghi đè danh sách Trung trong khi chip và nhãn section nói Trung.
 */
async function loadPlaces() {
  if (!ui) return;
  const { ctx } = ui;
  const gen = ui.gen;
  const asked = ui.region;
  try {
    const data = await ctx.call('list_places', asked, '', PLACE_LIST_LIMIT);
    if (!alive(gen) || ui.region !== asked) return;
    ui.places = data?.places || [];
    ui.total = data?.total ?? ui.places.length;
  } catch (err) {
    if (!alive(gen) || ui.region !== asked) return;
    ui.places = [];
    ui.total = 0;
    ctx.toast(err?.message || String(err), 'danger');
  }
}

/** Tìm sau debounce; chỉ nhận kết quả nếu ô tìm vẫn còn đúng câu đã gõ. */
async function runSearch(query) {
  if (!ui) return;
  const { ctx, refs } = ui;
  const gen = ui.gen;
  try {
    const res = await ctx.call('search_place', query);
    if (!alive(gen) || refs.q.value.trim() !== query) return;
    ui.results = res?.results || [];
    renderPlaces();
  } catch (err) {
    if (alive(gen)) ctx.toast(err?.message || String(err), 'danger');
  }
}

/** Nút "Tới": ưu tiên câu đang gõ, rồi tới hàng đang chọn. */
async function goTo() {
  if (!ui) return;
  const { ctx, refs } = ui;
  const gen = ui.gen;
  const query = refs.q.value.trim();
  try {
    if (query) {
      let rows = ui.results;
      if (!rows) {
        const res = await ctx.call('search_place', query);
        rows = res?.results || [];
      }
      if (!alive(gen)) return;
      if (!rows.length) {
        ctx.toast(`Không tìm thấy “${query}”.`, 'warn');
        return;
      }
      ui.results = rows;
      ui.selPlace = { name: rows[0].name, lat: rows[0].lat, lon: rows[0].lon };
      renderPlaces();
      centerOn(rows[0].lat, rows[0].lon);
    } else if (ui.selPlace) {
      centerOn(ui.selPlace.lat, ui.selPlace.lon);
    } else {
      ctx.toast('Nhập tên địa điểm hoặc chọn một dòng trong danh sách trước.', 'info');
    }
  } catch (err) {
    if (alive(gen)) ctx.toast(err?.message || String(err), 'danger');
  }
}

/**
 * Bật/tắt yêu thích cho một địa điểm — theo TÊN, vì bridge chỉ có
 * save_favourite(name, lat, lon) / delete_favourite(name).
 */
async function toggleFav(name, lat, lon) {
  if (!ui) return;
  const { ctx } = ui;
  const gen = ui.gen;
  try {
    if (ui.favs.has(name)) {
      await ctx.call('delete_favourite', name);
      if (!alive(gen)) return;
      ui.favs.delete(name);
    } else {
      const res = await ctx.call('save_favourite', name, lat, lon);
      if (!alive(gen)) return;
      ui.favs.set(res?.name || name, { lat, lon });
    }
    renderMeta();
    // Đổi một ngôi sao thì sửa tại chỗ, không dựng lại vài trăm hàng. Chỉ khi
    // bộ lọc "chỉ Yêu thích" đang bật thì tập hàng mới thật sự đổi.
    if (ui.favOnly) renderPlaces();
    else syncStars();
    renderFavs();
  } catch (err) {
    if (alive(gen)) ctx.toast(err?.message || String(err), 'danger');
  }
}

/**
 * "Lưu vị trí hiện tại vào Yêu thích". Cần một fix từ engine; chưa chạy thì
 * giải thích thay vì im lặng. Tên do Python tự sinh từ toạ độ — reverse
 * geocoding chưa có trong core (đã khai missing_api).
 */
async function saveCurrentFix() {
  if (!ui) return;
  const { ctx } = ui;
  const gen = ui.gen;
  if (!ui.lastFix) {
    ctx.toast('Chưa có vị trí mô phỏng — bắt đầu một chuyến rồi mới lưu được vị trí hiện tại.', 'warn');
    return;
  }
  const { lat, lon } = ui.lastFix;
  try {
    const res = await ctx.call('save_favourite', '', lat, lon);
    if (!alive(gen)) return;
    const name = res?.name || '';
    ui.favs.set(name, { lat, lon });
    ctx.toast(`Đã lưu “${name}” vào Yêu thích.`, 'live');
    renderMeta();
    syncStars();
    renderFavs();
  } catch (err) {
    if (alive(gen)) ctx.toast(err?.message || String(err), 'danger');
  }
}

/**
 * Nạp tuyến đang chọn — hành động rõ ràng duy nhất được phép thay tuyến.
 * load_tour đổi cả waypoint lẫn settings phía Python, nên chỉ cho chạy khi
 * engine đứng yên (renderTourbar đã khoá nút, đây là chốt chặn thứ hai).
 */
async function loadSelectedTour() {
  if (!ui || !ui.selTour || ui.loading) return;
  const { ctx } = ui;
  const gen = ui.gen;
  if (!CAN_LOAD.has(ctx.state.engine)) return;
  const name = ui.selTour;
  ui.loading = true;
  renderTourbar();
  try {
    const route = await ctx.call('load_tour', name);
    if (!alive(gen)) return;
    const pts = route?.waypoints || [];
    ctx.toast(
      `Đã nạp “${splitTour(name).title}” — ${ctx.fmt.count(pts.length, 'điểm')}, `
        + `${ctx.fmt.distance(route?.length_m)}.`,
      'live');
    // Chỉ đường tuyến. Marker số thứ tự là lớp của màn 01 (bản vẽ màn này để
    // enabled:false) — vẽ ở đây là đưa lớp của màn khác lên bản đồ.
    if (ctx.map) {
      ctx.map.setRoute(route?.draw || pts);
      ctx.map.fitRoute();
    }
    // Nạp là bàn giao cho màn Tuyến: sang đó luôn để thấy số liệu, danh sách
    // waypoint và cú bám đường tự động — đứng lại đây chỉ thấy polyline câm.
    ctx.go('route');
  } catch (err) {
    if (alive(gen)) ctx.toast(err?.message || String(err), 'danger');
  } finally {
    if (alive(gen)) {
      ui.loading = false;
      renderTourbar();
    }
  }
}

/* ── xử lý click danh sách (uỷ quyền, một listener cho cả danh sách) ─────── */

function onRowClick(e) {
  if (!ui) return;
  const row = e.target.closest('.place-row');
  if (!row) return;
  if (e.target.closest('.library-star')) {
    toggleFav(row.dataset.name, Number(row.dataset.lat), Number(row.dataset.lon));
    return;
  }
  activateRow(row);
}

/** Enter/Space trên một hàng = bấm hàng đó. Nút sao tự lo phím của nó. */
function onRowKey(e) {
  if (!ui || (e.key !== 'Enter' && e.key !== ' ')) return;
  const row = e.target.closest?.('.place-row');
  if (!row || e.target.closest('.library-star')) return;
  e.preventDefault();                      // Space không được cuộn danh sách
  activateRow(row);
}

function activateRow(row) {
  if (!ui) return;
  ui.selPlace = {
    name: row.dataset.name,
    lat: Number(row.dataset.lat),
    lon: Number(row.dataset.lon),
  };
  // Đổi hàng đang chọn là đổi một thuộc tính, không phải dựng lại danh sách —
  // dựng lại còn cướp cả focus của người dùng bàn phím.
  syncSelection();
  centerOn(ui.selPlace.lat, ui.selPlace.lon);
}

function centerOn(lat, lon) {
  if (!ui) return;
  if (!ui.ctx.map) {                       // R14: map có thể null trước phase 3
    ui.ctx.toast('Bản đồ chưa sẵn sàng.', 'info');
    return;
  }
  ui.ctx.map.center(lat, lon, GOTO_ZOOM);
}

/* ── lớp chấm địa điểm trên bản đồ ──────────────────────────────────────── */

/** Leaflet của shell, hoặc null khi bản đồ chưa lên. */
function leafletOrNull() {
  const map = ui?.ctx.map;
  if (!map || typeof map.isReady !== 'function' || !map.isReady()) return null;
  const { L, map: instance } = map.leaflet;
  return L && instance ? { L, instance } : null;
}

/**
 * Bản vẽ có 135 chấm cho 320 điểm: lấy mẫu đều thay vì cắt 135 điểm đầu, để
 * chấm còn trải khắp hình chữ S chứ không dồn về một đầu danh sách.
 */
function thinTo(rows, max) {
  const pts = (rows || []).filter(
    (r) => Number.isFinite(Number(r?.lat)) && Number.isFinite(Number(r?.lon)));
  if (pts.length <= max) return pts;
  const step = pts.length / max;
  const out = [];
  for (let i = 0; i < max; i += 1) out.push(pts[Math.floor(i * step)]);
  return out;
}

/** Vẽ lại lớp chấm cho danh sách đang hiển thị. Im lặng khi chưa có bản đồ. */
function renderDots(rows) {
  const lf = leafletOrNull();
  if (!lf) return;
  const list = rows || visibleRows();
  if (!ui.dots) {
    // map.js chạy preferCanvas: canvas không đọc được var(--cyan), nên lớp này
    // có renderer SVG riêng và màu nằm trong app.css như mọi thứ khác.
    ui.dotRenderer = lf.L.svg({ padding: 0.4 });
    ui.dots = lf.L.layerGroup().addTo(lf.instance);
  }
  ui.dots.clearLayers();
  for (const p of thinTo(list, MAP_DOTS)) {
    ui.dots.addLayer(lf.L.circleMarker([Number(p.lat), Number(p.lon)], {
      renderer: ui.dotRenderer,
      radius: DOT_RADIUS,
      className: 'library-dot',
      interactive: false,
    }));
  }
}

function clearDots() {
  const lf = leafletOrNull();
  if (lf) {
    if (ui.dots) lf.instance.removeLayer(ui.dots);
    if (ui.dotRenderer) lf.instance.removeLayer(ui.dotRenderer);
  }
  ui.dots = null;
  ui.dotRenderer = null;
}

/* ── render ─────────────────────────────────────────────────────────────── */

function renderAll() {
  applyView();
  renderMeta();
  renderChips();
  renderPlaces();
  renderTours();
  renderTourbar();
  renderFavs();
}

function setView(view) {
  if (!ui || !['places', 'tours', 'favs'].includes(view)) return;
  ui.view = view;
  renderAll();
}

/** Bật/tắt các section theo tab đang chọn. Bản vẽ chỉ vẽ tab "Địa điểm". */
function applyView() {
  const v = ui.view;
  const show = {
    search: v === 'places',
    chips: v === 'places',
    places: v === 'places',
    tours: v === 'places' || v === 'tours',
    favs: v === 'favs',
    save: v !== 'tours',
  };
  for (const el of ui.root.querySelectorAll('[data-sec]')) {
    el.classList.toggle('hidden', !show[el.dataset.sec]);
  }
  for (const btn of ui.refs.segment.querySelectorAll('[data-view]')) {
    btn.setAttribute('aria-selected', String(btn.dataset.view === v));
  }
  // Bộ lọc "chỉ Yêu thích" chỉ tác động lên danh sách địa điểm; ở hai tab kia
  // nó sẽ đổi màu mà không đổi gì trên màn hình.
  ui.refs.favfilter.disabled = v !== 'places';
}

/** Dòng tóm tắt đầu panel — thay cho phụ đề header (vùng đó thuộc shell). */
function renderMeta() {
  const { fmt } = ui.ctx;
  if (!ui.loaded) {
    ui.refs.meta.textContent = 'Đang tải thư viện…';
    return;
  }
  ui.refs.meta.textContent =
    `${fmt.num(ui.counts.all)} địa điểm · ${fmt.num(ui.tours.length)} tuyến · `
    + `${fmt.num(ui.favs.size)} yêu thích`;
}

/** 7 chip vùng với số đếm thật từ region_counts() — không chép số bản vẽ. */
function renderChips() {
  const { ctx } = ui;
  const chips = REGION_CHIPS.map(([key, label]) => {
    const el = ctx.el(`
      <button class="library-chip" type="button" aria-pressed="false">
        <span class="library-chip__label"></span>
        <span class="library-chip__count"></span>
      </button>`);
    el.dataset.region = key;
    el.querySelector('.library-chip__label').textContent = label;
    el.querySelector('.library-chip__count').textContent =
      ctx.fmt.num(key ? ui.counts[key] : ui.counts.all);
    el.setAttribute('aria-pressed', String(key === ui.region));
    return el;
  });
  ui.refs.chips.replaceChildren(...chips);
}

/** Một hàng địa điểm. `meta` là chuỗi phụ đã dựng sẵn từ dữ liệu backend. */
function placeRowEl(item, meta, { mono = false } = {}) {
  const { ctx } = ui;
  const row = ctx.el(`
    <div class="place-row" role="button" tabindex="0">
      <span class="place-row__glyph"></span>
      <span class="place-row__body">
        <span class="place-row__name"></span>
        <span class="place-row__meta"></span>
      </span>
      <button class="library-star" type="button" aria-pressed="false"
              title="Yêu thích">${ctx.icon('star')}</button>
    </div>`);
  const { glyph, title } = splitGlyph(item.name);
  row.querySelector('.place-row__glyph').textContent = glyph;
  row.querySelector('.place-row__name').textContent = title;
  const metaEl = row.querySelector('.place-row__meta');
  metaEl.textContent = meta;
  if (mono) metaEl.classList.add('mono');
  row.dataset.name = item.name;
  row.dataset.lat = String(item.lat);
  row.dataset.lon = String(item.lon);
  row.querySelector('.library-star')
    .setAttribute('aria-pressed', String(ui.favs.has(item.name)));
  if (ui.selPlace?.name === item.name) row.setAttribute('aria-selected', 'true');
  return row;
}

/** Cập nhật ngôi sao tại chỗ sau khi ui.favs đổi. */
function syncStars() {
  for (const row of ui.root.querySelectorAll('.place-row')) {
    const star = row.querySelector('.library-star');
    if (star) star.setAttribute('aria-pressed', String(ui.favs.has(row.dataset.name)));
  }
}

/** Cập nhật hàng đang chọn tại chỗ — giữ nguyên DOM và focus. */
function syncSelection() {
  for (const row of ui.root.querySelectorAll('.place-row')) {
    if (ui.selPlace?.name === row.dataset.name) row.setAttribute('aria-selected', 'true');
    else row.removeAttribute('aria-selected');
  }
}

function emptyEl(iconName, text) {
  const el = ui.ctx.el(`<div class="empty">${ui.ctx.icon(iconName)}<p></p></div>`);
  el.querySelector('p').textContent = text;
  return el;
}

/** Tập hàng đang hiển thị ở danh sách địa điểm — nguồn cho cả list lẫn chấm. */
function visibleRows() {
  if (!ui.loaded) return [];
  const rows = ui.results != null ? ui.results : ui.places;
  return ui.favOnly ? rows.filter((r) => ui.favs.has(r.name)) : rows;
}

/**
 * Danh sách địa điểm. Nhãn section bám theo chip vùng đang chọn (spec §4
 * ghi chú); khi đang tìm thì thành "Kết quả tìm kiếm". Bản vẽ chỉ minh hoạ
 * 5 hàng — danh sách thật cuộn trong .library-list.
 */
function renderPlaces() {
  const { fmt } = ui.ctx;
  const searching = ui.results != null;
  const rows = visibleRows();

  ui.refs['places-label'].textContent = searching
    ? 'Kết quả tìm kiếm'
    : `Địa điểm · ${ui.region ? `vùng ${ui.region}` : 'tất cả vùng'}`;

  if (!ui.loaded) {
    // Trước khi refresh về, "không có địa điểm nào" là một câu khẳng định sai.
    ui.refs['places-count'].textContent = '';
    ui.refs.places.replaceChildren(emptyEl('search', 'Đang tải danh sách địa điểm…'));
    renderDots(rows);
    return;
  }

  ui.refs['places-count'].textContent = searching || ui.favOnly
    ? fmt.count(rows.length, searching ? 'kết quả' : 'điểm')
    : fmt.count(ui.total, 'điểm');

  if (!rows.length) {
    const why = searching
      ? 'Không tìm thấy địa điểm nào khớp.'
      : ui.favOnly
        ? 'Chưa có mục yêu thích nào trong danh sách này.'
        : 'Không có địa điểm nào trong vùng này.';
    ui.refs.places.replaceChildren(emptyEl('map-pin', why));
    renderDots(rows);
    return;
  }
  ui.refs.places.replaceChildren(...rows.map((item) => placeRowEl(
    item,
    searching ? (item.meta || '') : `${item.province} · ${item.region}`,
  )));
  renderDots(rows);
}

/**
 * Thẻ tuyến. Bridge chỉ trả tên + số điểm — km/giờ của bản vẽ cần cache
 * tour_summary chưa có (đã khai missing_api), nên không vẽ chip "—" chết.
 */
function tourCardEl(tour) {
  const { ctx } = ui;
  const card = ctx.el(`
    <button class="tour-card" type="button">
      <div class="tour-card__head">
        <span class="tour-card__glyph"></span>
        <span class="tour-card__title"></span>
        <span class="library-tour__chev">${ctx.icon('chevron-right')}</span>
      </div>
      <div class="tour-card__meta">
        <span class="chip chip--mono"></span>
      </div>
      <div class="tour-card__foot"></div>
    </button>`);
  const { glyph, title, subtitle } = splitTour(tour.name);
  card.querySelector('.tour-card__glyph').textContent = glyph;
  card.querySelector('.tour-card__title').textContent = title;
  card.querySelector('.chip').textContent = ctx.fmt.count(tour.points, 'điểm');
  const foot = card.querySelector('.tour-card__foot');
  const first = ctx.el('<span></span>');
  first.textContent = subtitle || (tour.builtin ? 'Tuyến dựng sẵn' : 'Tuyến đã lưu');
  foot.append(first);
  if (subtitle) {
    const type = ctx.el('<span></span>');
    type.textContent = tour.builtin ? 'dựng sẵn' : 'đã lưu';
    foot.append(ctx.el('<span class="tour-card__sep"></span>'), type);
  }
  card.dataset.name = tour.name;
  if (tour.name === ui.selTour) card.setAttribute('aria-selected', 'true');
  return card;
}

function renderTours() {
  const { fmt } = ui.ctx;
  const preview = ui.view === 'places';
  // Bản vẽ: tab Địa điểm chỉ hé 2 thẻ dựng sẵn; "Xem cả N" mở tab Tuyến.
  const list = preview ? ui.tours.filter((t) => t.builtin).slice(0, 2) : ui.tours;
  ui.shownTours = new Set(list.map((t) => t.name));

  ui.refs['tours-label'].textContent = preview ? 'Tuyến dựng sẵn' : 'Tất cả tuyến';
  ui.refs['tours-action'].textContent = preview
    ? (ui.tours.length ? `Xem cả ${fmt.num(ui.tours.length)}` : '')
    : fmt.count(ui.tours.length, 'tuyến');

  if (!list.length) {
    ui.refs.tours.replaceChildren(emptyEl('route', 'Chưa có tuyến nào.'));
    return;
  }
  ui.refs.tours.replaceChildren(...list.map(tourCardEl));
}

/**
 * Thanh "Nạp tuyến" — chỉ hiện khi thẻ đang chọn CÓ trên màn; chọn tuyến thứ 7
 * ở tab Tuyến rồi quay về tab Địa điểm (chỉ hé 2 thẻ) thì thanh nói về một thẻ
 * không ai nhìn thấy. Chữ sinh từ trạng thái và luôn gọi tên tuyến.
 */
function renderTourbar() {
  const { refs, ctx } = ui;
  const sel = ui.selTour && ui.shownTours.has(ui.selTour)
    ? ui.tours.find((t) => t.name === ui.selTour)
    : null;
  refs.tourbar.classList.toggle('hidden', !sel);
  if (!sel) return;
  const canLoad = CAN_LOAD.has(ctx.state.engine);
  const name = splitTour(sel.name).title;
  refs.load.disabled = !canLoad || ui.loading;
  refs.tourhint.textContent = ui.loading
    ? `Đang nạp “${name}”…`
    : canLoad
      ? `Thay tuyến hiện tại bằng ${ctx.fmt.count(sel.points, 'điểm')} của “${name}”.`
      : 'Đang có chuyến chạy — dừng trước khi nạp tuyến khác.';
}

function renderFavs() {
  const { fmt } = ui.ctx;
  const rows = [...ui.favs.entries()].map(([name, c]) => placeRowEl(
    { name, lat: c.lat, lon: c.lon },
    fmt.coord(c.lat, c.lon),
    { mono: true },
  ));
  ui.refs['favs-count'].textContent = fmt.count(ui.favs.size, 'mục');
  ui.refs.favs.replaceChildren(...(rows.length ? rows : [
    emptyEl('star', 'Chưa có mục yêu thích nào. Bấm ngôi sao trên một địa điểm để lưu.'),
  ]));
}

/* ── tiện ích ───────────────────────────────────────────────────────────── */

/**
 * Tách emoji đầu tên ("💧 An Giang — Hồ Tà Pạ" → glyph + phần chữ).
 * Dải \u{1F1E6}-\u{1F1FF} bắt cờ quốc gia (🇻🇳) vì regional indicator không
 * thuộc Extended_Pictographic.
 */
function splitGlyph(name) {
  const m = /^([\u{1F1E6}-\u{1F1FF}\p{Extended_Pictographic}️‍]+)\s+(.+)$/u
    .exec(name || '');
  return m ? { glyph: m[1], title: m[2] } : { glyph: '📍', title: name || '' };
}

/**
 * Tên tuyến của core gói ba thứ vào một chuỗi:
 *   "🇻🇳 Xuyên Việt đầy đủ — 320 điểm (Cà Mau → Lũng Cú)"
 * Bản vẽ §5 muốn tiêu đề là "Xuyên Việt đầy đủ", phụ đề riêng, và số điểm chỉ
 * xuất hiện MỘT lần (ở chip) — nên cắt cả phần ngoặc lẫn hậu tố đếm.
 */
function splitTour(name) {
  const { glyph, title } = splitGlyph(name);
  const paren = /^(.*?)\s*\(([^)]+)\)\s*$/.exec(title);
  const head = (paren ? paren[1] : title)
    .replace(/\s*[—–-]\s*[\d.\s]+\s*điểm\s*$/u, '')
    .trim();
  return { glyph, title: head || title, subtitle: paren ? paren[2] : '' };
}
