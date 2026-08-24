# AUDIT_REPORT — BumpSpoof

Audit toàn diện + refactor. Mọi con số trong tài liệu này là **số chạy thật**,
lệnh chạy được ghi kèm để kiểm chứng lại.

| | Trước | Sau |
|---|---|---|
| Test | 177 pass | **446 pass, 0 skip** |
| Coverage tổng | 60 % | **68 %** |
| Coverage `core/engine.py` | 89 % | **94 %** |
| Coverage `core/geo.py` | 99 % | **100 %** |
| Coverage `core/route.py` | 76 % | **93 %** |
| Coverage `core/noise.py` | 100 % (28 dòng) | **100 %** (75 dòng) |
| Lint (`ruff check .`) | ❌ **đỏ** (F841) | ✅ sạch |
| Type check | không có | mypy trên `core/` |
| LICENSE | **không có** (repo public) | MIT |
| `pip install .` | ❌ lỗi | ✅ |
| Tài liệu bắt buộc | thiếu cả 6 | đủ 6 |

---

## 1. Kiến trúc hiện tại (trước refactor)

```
main.py
 └─ ui/app.py  (BumpSpoofApp — 942 dòng, vừa view vừa controller)
     ├─ ui/control_panel.py   mọi widget, nối thẳng vào method của app
     ├─ ui/map_panel.py       bọc tkintermapview
     ├─ ui/joystick.py        canvas tự vẽ
     └─ core/engine.py        SpoofEngine — luồng riêng, đẩy fix
         ├─ core/route.py     Polyline + snap OSRM
         ├─ core/elevation.py độ cao OpenTopoData
         ├─ core/noise.py     nhiễu GPS
         ├─ core/geo.py       haversine, bearing, Douglas-Peucker
         ├─ core/storage.py   JSON ở ~/.bumpspoof
         └─ core/transport/
             ├─ base.py         interface
             ├─ ios.py          689 dòng — asyncio trên luồng riêng
             ├─ ios_wifi.py     mDNS + quét /24
             └─ android_adb.py  3 backend qua adb
```

**Điểm tốt — thật sự tốt, không phải xã giao:**

- **Tách lớp đã đúng ngay từ đầu.** `core/` không import `ui/`; transport
  interface hẹp và đúng chỗ (4 method). Đây là phần khó nhất và nó đã có sẵn.
- **`tick_for()` là thiết kế đúng.** Nhịp gửi co theo tốc độ để mỗi fix cách
  nhau ≤ 12 m, thay vì một interval cố định. Đúng chính xác thứ mà mục 6 của
  yêu cầu mô tả — đã có sẵn từ trước.
- **Ngân sách reconnect tính bằng *thời gian*, không phải số lần thử.** 30 phút
  với backoff. Đây là cách nghĩ đúng cho một app chạy qua đêm.
- **Comment giải thích *tại sao*, thường kể lại một bug thật.** Hiếm. Nó là lý
  do audit này đọc code nhanh hơn nhiều so với bình thường.
- **`route_cache` đã ghi atomic** (tmp + `os.replace`) từ trước.
- **`snap_road` báo trung thực khi một chặng không tìm được đường** thay vì
  lặng lẽ trả đường thẳng.
- **`_companion_installed()` hỏi thẳng thiết bị** thay vì suy từ
  `adb forward` — một bài học đã được rút và đã được sửa đúng.
- **Không có secret thật nào trong repo.** Đã grep hex-40, UUID, `PairRecord`,
  `PSK`, private key, token: chỉ có fixture giả trong test.

---

## 2. Lỗi tìm thấy

Mức độ: **P0** hỏng dữ liệu / thiết bị · **P1** ảnh hưởng người dùng thật ·
**P2** đáng sửa · **P3** dọn dẹp.

### P0-1 · Hai worker cùng đẩy GPS vào một thiết bị

**File:** `core/engine.py:167-172` (bản cũ)

**Nguyên nhân.** `stop()` join có timeout 3 giây rồi **vô điều kiện** gán
`self._thread = None`. Một worker đang kẹt trong lời gọi transport chậm (tunnel
iOS có `SET_TIMEOUT = 6.0`, `disconnect()` join 12 giây) sống lâu hơn timeout
đó. `start()` kế tiếp thấy `_thread is None` và `_running is False` nên sinh
worker thứ hai — **trong khi worker thứ nhất vẫn đang chạy vòng lặp và vẫn gọi
`send_location()`**.

**Tái hiện được:**

```
stop(): _running = False  _thread = None
distinct engine threads that sent fixes = 2
VERDICT: DUPLICATE WORKERS AFTER STOP TIMEOUT
```

**Cách sửa.** Máy trạng thái `EngineState` + **generation stamp**. `stop()` tăng
`_generation`; mỗi worker giữ generation của mình và kiểm tra ngay trước mỗi
`send_location()`. Worker cũ tỉnh dậy thấy mình đã cũ thì thoát, không gửi gì
thêm. Join chỉ còn là phép lịch sự, không còn là điều kiện đúng đắn.

**Rủi ro hồi quy.** Chữ ký `start()` đổi (`None` → `bool`), `stop()` thêm tham
số `timeout`. `_reconnect()` nay nhận `generation`. 4 test cũ chọc vào nội bộ
đã được cập nhật (và làm mạnh hơn, xem §5).

**Test:** `tests/test_engine_concurrency.py` — 20 test.

---

### P1-1 · Mất toàn bộ tour khi crash giữa lúc ghi

**File:** `core/storage.py:28-31` (bản cũ)

`_save` mở thẳng file thật và ghi JSON vào. `_load` trả `{}` cho **mọi** lỗi.
Hai điều đó cộng lại: file ghi dở → parse lỗi → "không có tour nào" → lần lưu
kế tiếp ghi đè nốt phần còn sót.

**Đã chứng minh:**

```
saved ok, tours = ['a']
after simulated crash mid-write:
  list_tours() = []  <-- ALL TOURS SILENTLY GONE
  backup file exists? ['tours.json']
```

**Sửa.** Ghi ra file tạm **cùng thư mục** → `fsync` → `os.replace` (atomic trên
cả Windows lẫn POSIX). File hỏng được đổi tên thành `*.corrupt-N` chứ không bị
vứt. Thêm `schema_version`, có đường đọc file v1 không có wrapper.

Cùng thư mục là bắt buộc: `os.replace` chỉ atomic trong một filesystem, mà thư
mục temp hệ thống thường ở ổ khác.

---

### P1-2 · `last_device()` trả về nhầm iPhone

**File:** `core/storage.py:102-108` (bản cũ)

Lấy `list(data.keys())[-1]` — tức thứ tự chèn của dict. Nhưng **chèn lại một
khoá đã tồn tại thì vị trí không đổi**. Cắm máy A → B → A lại, hàm vẫn trả B.

Ghép đôi WiFi dùng đúng UDID này (`ui/app.py:_configure_ios_link`), nên hậu quả
là RemotePairing cố kết nối tới một máy không có trên mạng, và lỗi hiện ra
không chỉ về phía nguyên nhân.

```
remember_device(A); remember_device(B); remember_device(A)
last_device() = UDID-BBB   (đáng lẽ phải là A)
```

**Sửa.** Lưu số thứ tự tường minh (`seq`), lấy max.

---

### P1-3 · Nội suy đi ngược vòng Trái Đất qua kinh tuyến 180°

**File:** `core/geo.py:52-54` (bản cũ)

`lerp` nội suy kinh độ trực tiếp. Với 179°Đ → 179°T, hiệu là −358° nên nó đi
đường dài:

```
true dist m = 22239.0
lerp midpoint = (0.0, 0.0)  ->  dist from a = 20003967.3
```

**20.000 km lệch trên một chặng 22 km.** Nguy hiểm ở chỗ `haversine` đo **đúng**
(222 km), nên `Polyline.length` đúng trong khi `sample()` trả điểm sai bán cầu
— không có gì báo mâu thuẫn.

Tuyến Việt Nam không đi qua đó, nhưng file GPX nhập vào thì có thể.

**Sửa.** `lon_delta()` lấy hiệu ngắn nhất, `wrap_lon()` gấp về `[-180, 180)`.
`simplify()` cũng unwrap kinh độ trước khi chiếu phẳng — nếu không, chặng cắt
qua 180° đọc thành cú nhảy 40.000 km và không đỉnh nào quanh đó rút gọn được.

**Tìm ra bằng** property test (`hypothesis`), không phải bằng đọc code.

---

### P1-4 · Worker đọc widget Tk từ luồng nền

**File:** `ui/app.py:723-780` (bản cũ)

`_begin_worker` chạy trên luồng riêng nhưng gọi `.get()` trên 8 biến Tk khác
nhau (`self.cp.snap`, `snap_profile`, `terrain`, `noise`, `loop`, `pingpong`,
`rest`, và `_base_speed()` đọc `custom_speed`). Mỗi lời gọi là một lần tái nhập
trình thông dịch Tcl từ sai luồng.

Ngoài ra 17 chỗ gọi `self.after(0, ...)` từ luồng worker — cùng vấn đề.

Kiểu hỏng này là loại tệ nhất để chẩn đoán: thường thì chạy được (GIL che phần
lớn), thỉnh thoảng thì giết tiến trình **không để lại traceback Python**, nên
người dùng đọc thành lỗi phần cứng.

Còn một hệ quả nữa ít ai để ý: kéo thanh trượt trong lúc app đang snap một
tuyến 1.900 km sẽ **âm thầm đổi thông số của chuyến đang được dựng**.

**Sửa.** `ui/dispatcher.py` — `UiDispatcher`: worker `post()` vào `queue.Queue`,
một vòng `after` duy nhất trên luồng Tk rút mỗi 40 ms. Thiết lập được chụp
(`_snapshot_settings`) **trên luồng Tk** trước khi worker chạy.

Có test tĩnh chặn hồi quy: đọc source của `_begin_worker`, fail nếu thấy
`self.cp.`.

---

### P1-4b · Livelock: liên kết chết nhưng app báo "đang chạy" mãi mãi

**File:** `core/engine.py:_reconnect` — **tìm ra bằng test end-to-end viết ở
vòng này**, không phải bằng đọc code.

Ngân sách reconnect được cấp `time.monotonic() + RECONNECT_BUDGET` **mỗi lần
gọi**. Một transport có `connect()` thành công nhưng `send_location()` luôn hỏng
sẽ chạy vòng: đẩy → hỏng → reconnect (thành công) → đẩy → hỏng → reconnect…
**mỗi vòng lại được cấp nửa tiếng mới**, nên ngân sách không bao giờ cạn.

Đây không phải tình huống giả tưởng: đó chính là hình dạng của cú **stall** iOS
— tunnel dựng lại được nhưng fix không tới máy. `IOSTransport.send_location`
trả `False` khi stall, còn `connect()` thì vẫn thành công.

**Đã chứng minh:**

```
after 4s of a permanently dead link:
  state          = EngineState.RUNNING
  connect() calls = 8
  VERDICT: LIVELOCK — never gives up
```

Chuyến đi đã chết, app vẫn báo "Đang chạy", vô thời hạn.

**Sửa.** Neo hạn chót vào **lần đẩy thành công cuối cùng** (`_last_progress`)
thay vì vào thời điểm bắt đầu mỗi lần reconnect. Các vòng nay dùng chung một
ngân sách, và "30 phút" có đúng nghĩa nó nói: *bao lâu không có fix nào tới nơi
thì bỏ cuộc*.

**Test:** `tests/test_end_to_end.py::test_a_link_that_reconnects_but_never_delivers_gives_up`

---

### P1-5 · Rò rỉ transport khi khởi động thất bại

**File:** `ui/app.py:892-903` (bản cũ)

```python
def _fail_start(self, message):
    ...
    if self.transport:          # <-- luôn None ở đây
        self.transport.disconnect()
```

`self.transport` chỉ được gán ở dòng 772, **sau** mọi điểm có thể lỗi. Nên mọi
lần khởi động hỏng sau khi `connect()` đã thành công đều bỏ rơi một transport
đang mở — với iOS đó là một luồng asyncio sống + một tunnel RSD mở.

**Sửa.** Truyền transport vào `_fail_start` một cách tường minh, và đóng nó trên
luồng nền (đóng iOS join tới 12 giây, không được chặn luồng Tk).

---

### P1-6 · Dừng hai lần khi tuyến kết thúc đúng lúc bấm Dừng

**File:** `ui/app.py:914-933, 986-992` (bản cũ)

Cả nút Dừng lẫn callback `_on_state(kind="done"/"error")` đều tự sinh một luồng
`_stop_worker`. Hai luồng cùng gọi `transport.disconnect()` trên một đối tượng.

**Sửa.** `_request_stop()` giữ cờ `_stopping` dưới `_run_lock`; chỉ một stop
được khởi động, ai đến sau thì đứng im.

---

### P1-7 · Đóng app đơ cửa sổ tới 15 giây

**File:** `ui/app.py:1046-1054` (bản cũ)

`_on_close` chạy `engine.stop()` (join 3 s) và `transport.disconnect()` (join
12 s) **thẳng trên luồng Tk**. Bấm X là cửa sổ ngừng vẽ tới 15 giây — Windows
sẽ dán nhãn "Not Responding".

**Sửa.** Trình tự tắt có thời hạn: cắt luồng fix tức thì bằng
`engine.stop(timeout=0)` (generation làm việc đó không cần join), ngắt transport
trên luồng nền, poll bằng `after(100)` nên cửa sổ vẫn vẽ, hết 6 giây thì thoát
dù sao.

---

### P1-8 · Test chống shell-injection không kiểm gì cả

**File:** `tests/test_transport_android.py:92, 95-96` (bản cũ)

```python
assert k_shell_false(fake_run) or True     # shell defaults to False

def k_shell_false(_):
    return True
```

Vế `or True` làm assertion luôn đúng; helper trả `True` vô điều kiện. Tên test
là `test_no_shell_injection_in_serial` nhưng **thuộc tính an toàn quan trọng
nhất của nó chưa từng được kiểm**.

Code thực tế thì đúng (không nơi nào dùng `shell=True`) — nhưng test không
chứng minh được điều đó, nên nếu ai đó thêm `shell=True` thì không gì cản.

**Sửa.** Quét **mọi** đường gọi subprocess của transport và kiểm cả `shell` lẫn
`timeout`; thêm một luật kiến trúc quét toàn cây (`tests/test_architecture.py`).

---

### P1-9 · CI đang đỏ trên `main`

`.github/workflows/ci.yml:25` chạy `ruff check core ui main.py tests` →
`F841 Local variable 'joined' is assigned to but never used` ở
`tests/test_transport_android.py:271` → exit 1.

Ngoài ra `addopts = "-q"` trong `pyproject.toml` cộng với `-q` trên dòng lệnh
thành `-qq`, **nuốt luôn dòng tổng kết** — log CI chỉ có dấu chấm, không có con
số nào.

---

### P1-10 · Clone mới không build được `.exe`

`.gitignore:8` có `*.spec`, nuốt luôn `packaging/bumpspoof.spec` — chính file mà
`packaging/BUILD.md:11` bảo dùng để build.

```
git check-ignore -v packaging/bumpspoof.spec
→ .gitignore:8:*.spec    packaging/bumpspoof.spec
```

File có trên đĩa nhưng **không được track**.

---

### P1-11 · Repo public không có LICENSE

`git ls-files | grep -i licen` → rỗng. Mặc định là all-rights-reserved: không
ai được fork, phân phối lại, hay phát hành `BumpSpoof-Setup.exe` một cách hợp
pháp. `pyproject.toml` cũng không có khoá `license`, và Inno Setup không có gì
để trỏ `LicenseFile`.

**Đã xử lý:** chủ repo chọn **MIT**; đã thêm `LICENSE`.

---

### P1-12 · `pip install .` không chạy được

```
error: Multiple top-level packages discovered in a flat-layout:
  ['ui', 'core', 'legacy', 'packaging', 'android_companion'].
```

Thiếu hẳn `[build-system]`. Hệ quả: `[project.scripts] bumpspoof = "main:main"`
là một entry point khai báo mà **không bao giờ cài được**.

---

### P2 · Còn lại

| # | Vấn đề | File |
|---|---|---|
| P2-1 | Marker waypoint nhân đôi: `add_waypoints_bulk` nối thêm trong khi mọi caller truyền cả danh sách | `ui/map_panel.py:40` |
| P2-2 | Khoá cache ô bản đồ `f"{zoom}{x}{y}"` va chạm: (1,23,4) và (12,3,4) cùng ra `"1234"` | `core/tiles.py:56` |
| P2-3 | Phím WASD được UI quảng cáo nhưng chưa bao giờ bind; mũi tên bấm trong ô nhập cũng làm nhân vật đi bộ | `ui/app.py:_bind_keys` |
| P2-4 | `_ui_pending` ghi từ luồng engine, xoá từ luồng Tk — thua race là kẹt `True`, màn hình đứng hết chuyến | `ui/app.py:951-962` |
| P2-5 | `_meta()` đọc `_traveled`/`_poly` **ngoài lock** — `set_route` đồng thời cho ra pct > 100 | `core/engine.py:309` |
| P2-6 | Độ cao ở chế độ tự do lấy `elevation.at(0.0)` — độ cao điểm đầu tuyến bất kể đã đi đâu | `core/engine.py:298-302` |
| P2-7 | Nghỉ chân lưu bằng hạn chót tuyệt đối nên vẫn trôi khi đang tạm dừng | `core/engine.py:233` |
| P2-8 | `route.to_gpx` trùng `routefile.to_gpx`, bản của route.py **không escape XML** tên | `core/route.py:227` |
| P2-9 | `_fetch_leg` timeout đơn (không tách connect/read), không retry, nuốt mọi exception không log, không validate JSON | `core/route.py:120` |
| P2-10 | `snap_road` không huỷ được: 20 chặng × 20 s × 2 engine = 800 s chặn cứng | `core/route.py:160` |
| P2-11 | `route_cache` không TTL, không giới hạn dung lượng | `core/route_cache.py` |
| P2-12 | Cache ảnh bản đồ không giới hạn — `cache_size_mb()` có nhưng không ai gọi | `core/tiles.py` |
| P2-13 | `from_csv` bỏ qua hoàn toàn tên cột; thiếu cột thì trả `[]` không nói lý do | `core/routefile.py:117` |
| P2-14 | Che secret trong log chỉ theo **mẫu giá trị** (hex/UUID), không theo **tên khoá** (`PSK`, `PairRecord`, `EscrowBag`, `HostPrivateKey`…) | `core/logging_setup.py:29` |
| P2-15 | `GpsNoise` dùng `random` toàn cục nên test không tất định được; `accuracy` báo ~6 m bất kể `sigma_m` | `core/noise.py` |
| P2-16 | Dependency không chặn trên — `customtkinter` đã trôi từ 5.2.2 lên **6.0.0** trên máy này | `pyproject.toml:8-11` |
| P2-17 | `Polyline([])` → `IndexError` ở `sample()` | `core/route.py:49` |
| P2-18 | `installer.iss` mặc định đòi Administrator dù app không cần; `AppId` không phải GUID hợp lệ (chứa U, M, P, S); `[Languages]` gắn nhãn `vi` nhưng trỏ file tiếng Anh | `packaging/installer.iss` |
| P2-19 | `android_companion/` không có `build.gradle` — README bảo "build từ đây" nhưng không build được | `android_companion/` |
| P2-20 | `test_on_dinh.py` ở gốc repo: tên bắt đầu bằng `test_` nên `pytest` ở rootdir khác sẽ import nó, kéo theo `core.transport.ios` | gốc repo |

### P3 · Dọn dẹp

- `mypy` baseline: **22 lỗi / 4 file** đo bằng `mypy core/ --ignore-missing-imports`
  (con số phụ thuộc cấu hình — với cấu hình đã thêm vào `pyproject.toml` thì
  còn 19). Phần lớn là None-deref tiềm ẩn (`self._sock`, `self._poly`,
  `self._queue`) và mẫu `try: import X / except: X = None` gán None cho một
  type. Đã dựng cổng mypy **xanh** bằng override per-module chỉ tắt đúng các
  error code đang fail, kèm ghi chú số lượng — nợ kỹ thuật được ghi nhận chứ
  không bị xoá dấu vết.
- `core/places.py:16` comment nói "271-item dropdown" trong khi có 320 mục.
- `ui/joystick.py:24` `self._active` gán nhưng không dùng.
- `tests/conftest.py:27-57` `DummyTransport` + fixture **không test nào dùng** —
  trớ trêu là nó có sẵn `fail_after`/`connect_ok`, đúng thứ cần cho test
  reconnect, mà `test_engine.py` lại tự viết lại `Recorder` riêng.
- `tests/test_route.py:45` helper `_fake_leg` định nghĩa rồi không gọi.
- 103 `except Exception` trần, 41 `try/except/pass`, 80 import trong hàm.

---

## 3. Tài liệu nói sai về code

Đây là nhóm được ưu tiên cao nhất, vì nó khiến người đọc tin vào thứ không có.

| # | Chỗ | Vấn đề | Xử lý |
|---|---|---|---|
| D-1 | `README.md:273-291` | Mở đầu bằng "Đo thật, không suy đoán" kèm số liệu iPhone rất cụ thể, trong khi `PRODUCTION_AUDIT.md:39,212-213` ghi iOS = **BLOCKED, không có thiết bị**. Hai câu không thể cùng đúng. | **Chủ repo xác nhận số đo là thật**, đo trên iPhone cá nhân ngoài phiên audit. Giữ số liệu, **thêm xuất xứ** (ai đo, bằng công cụ nào), thêm cảnh báo số đo có **trước** bản vá IOS-001 nên "0 lần rớt" chưa từng chạm đường phục hồi. Sửa `PRODUCTION_AUDIT.md` cho khớp. |
| D-2 | `README.md:75-85, 251` | Toàn bộ phần Android sai sau commit `8aaa9c8`: README nói LDPlayer/MuMu dùng `cmd location`, code nay định tuyến chúng sang `emu geo fix`. Nhãn **VERIFIED** đang gắn cho một nhánh code không còn chọn. | Viết lại. Ghi rõ nhánh nào đã đo, nhánh nào chưa. |
| D-3 | `README.md:73` | "build từ `android_companion/`" — thư mục không có `build.gradle`, gradle wrapper, hay `res/`. | Ghi đúng là **mã tham khảo, chưa build được**. |
| D-4 | `packaging/BUILD.md:11` | Lệnh build trỏ tới `packaging/bumpspoof.spec` — file bị `.gitignore` nuốt. | Sửa `.gitignore`. |
| D-5 | `README.md:177-180` | "Douglas-Peucker lệch còn 6 m" cho tuyến 503k điểm; thực tế `geo.py:126` bắt đầu ở **25 m** cho `n ≥ 50.000` rồi ×2,5 tới 500 m. | Sửa con số. |
| D-6 | `README.md:332` | "~165 test"; `PRODUCTION_AUDIT.md` nói "165" ở chỗ này và "142" ở chỗ khác **trong cùng file**. Thật ra là 177. | Bỏ số cứng khỏi README. |
| D-7 | `README.md:253` | "LDPlayer 9 / Android 14 (Honor OXF-AN00)" — đọc như máy Honor thật, thực chất là chuỗi model do giả lập báo. | Ghi rõ đó là giả lập. |
| D-8 | `ui/control_panel.py:288` | Nhãn "phím ← ↑ → ↓ hoặc **WASD**" — WASD chưa bao giờ được bind. | Đã bind thật. |

---

## 4. Đã sửa những gì

**Thêm mới**

| File | Vai trò |
|---|---|
| `core/models.py` | `Coordinate` (validate, tương thích tuple), `EngineState` + bảng chuyển, `TransportState`, `Device`, `Capabilities` |
| `core/errors.py` | Cây ngoại lệ; mỗi lỗi mang câu tiếng Việt cho người dùng, tách khỏi chi tiết cho log |
| `ui/dispatcher.py` | `UiDispatcher` — cầu nối luồng worker → Tk, có `post_latest` gộp cập nhật |
| `LICENSE` | MIT |
| `ARCHITECTURE.md` `KNOWN_LIMITATIONS.md` `HARDWARE_TEST_PLAN.md` `CONTRIBUTING.md` `CHANGELOG.md` `AUDIT_REPORT.md` | |
| `tools/stability_probe.py` | Chuyển từ `test_on_dinh.py` ở gốc repo |

**Đóng gói / phát hành**

- `pyproject.toml` — thêm `[build-system]` và `[tool.setuptools]` khai báo
  package tường minh (loại `legacy`, `packaging`, `android_companion` khỏi
  wheel); version đọc động từ `core.__version__` nên chỉ còn **một** nguồn;
  chặn trên cho mọi dependency; thêm cấu hình `mypy`, marker pytest,
  `timeout = 120`.
- Bỏ `-q` khỏi `addopts` — cộng với `-q` trên dòng lệnh thành `-qq` khiến CI
  **không in ra con số nào**.
- Bỏ `filterwarnings` toàn cục nuốt `PytestUnhandledThreadExceptionWarning`;
  thu hẹp về đúng module UI smoke, nên crash luồng nền ở nơi khác lại báo được.
- `.gitignore` — `!packaging/bumpspoof.spec` (clone mới nay build được);
  thêm mẫu credential `.env`, `*.pem`, `*.key`, `*.pfx`, `*.p12`, `*.crt`.
- `packaging/installer.iss` — `PrivilegesRequired=lowest`; `AppId` đổi sang
  GUID hợp lệ; `AppMutex` + `CloseApplications` cho nâng cấp (kèm mutex thật
  trong `main.py` — `AppMutex` không có tác dụng nếu app không tạo nó);
  `[Languages]` ghi đúng là tiếng Anh.
- `.github/workflows/ci.yml` — viết lại: matrix 3.12/3.13, `cache: pip`, chạy
  dry-run install → ruff → mypy → pytest + coverage → smoke `--version`. Job
  `pip-audit` tách riêng, chỉ chạy thủ công, nên một advisory mới không làm đỏ
  PR không liên quan.
- `tests/test_release_metadata.py` — chặn version drift giữa `core/__init__.py`
  và `installer.iss`; đã kiểm chứng guard bắt được drift thật.

**Viết lại**

- `core/engine.py` — máy trạng thái + generation stamp; nhịp gửi theo hạn chót
  tuyệt đối (chống trôi đồng hồ trong chuyến dài); mọi lần chờ đi qua `Event`
  nên `stop()` cắt được backoff 60 giây; `_meta()` vào lock; callback UI ném
  exception không còn giết chuyến đi.
- `core/storage.py` — ghi atomic, cách ly file hỏng, validate toạ độ,
  `schema_version` + migration, `last_device()` đúng.
- `ui/app.py` — snapshot thiết lập, dispatcher, một-stop-duy-nhất, tắt app có
  thời hạn, bắt exception toàn cục, WASD.

---

## 5. Test đã thêm

| File | Số test | Bao trùm |
|---|---|---|
| `tests/test_end_to_end.py` | 14 | chuyến đi trọn vẹn: không teleport, tốc độ báo khớp quãng đường thật đi được, độ cao bám địa hình, rớt-nối-lại, **livelock** |
| `tests/test_engine_concurrency.py` | 20 | worker trùng, khởi động lại, dừng khi đang backoff, tắt giữa chừng, đổi tuyến khi đang chạy, `stop()` gọi từ chính callback |
| `tests/test_geo_properties.py` | 39 | property test bằng `hypothesis` — đối xứng, bất đẳng thức tam giác, kinh tuyến 180, cực, NaN/inf |
| `tests/test_storage_durability.py` | 24 | atomic, cách ly file hỏng, validate, migration, `last_device` |
| `tests/test_ui_threading.py` | 13 | hợp đồng dispatcher, gộp cập nhật, callback ném exception, 8 luồng post đồng thời |
| `tests/test_architecture.py` | 16 | `core` không import `ui`, không `shell=True`, không `except:` trần, không `eval`/`pickle`, engine không `time.sleep` |

**Test cũ được làm mạnh, không nới lỏng:**

- `test_reconnect_retries_until_it_succeeds` (tên cũ: `test_reconnect_succeeds_second_try`)
  trước đây cho `connect_seq=[True]` nên
  **thành công ngay lần 1** — vòng retry và backoff chưa từng chạy dù tên test
  nói thế. Nay thất bại 2 lần rồi mới thành công, và kiểm số lần thử.
- `test_no_shell_injection_in_serial` — thay `or True` bằng kiểm thật.
- `test_diagnostics_worker_builds_report` — `assert "info" in shown or "err" in
  shown` pass dù chạy đúng hay hỏng; nay kiểm nội dung báo cáo.
- Sửa nhiễm trạng thái giữa các test UI dùng chung một cửa sổ (fixture
  `scope="module"` khiến stub của test này còn nguyên ở test sau).
- `test_ui_threading` từng **skip cả file** khi chạy full suite (không tạo được
  Tk root thứ hai) — 9 test báo xanh mà chưa từng chạy. Đã sửa.

---

## 6. Kết quả chạy thật

```
$ py -3.13 -m ruff check .
All checks passed!

$ py -3.13 -m mypy core/
Success: no issues found in 21 source files

$ py -3.13 -m pytest tests/ --timeout=300
446 passed in 97.94s

$ py -3.13 -m pytest tests/ --cov=core --cov=ui
446 passed in 114.52s          # 0 skip, kể cả dưới coverage

$ py -3.13 main.py --version
BumpSpoof 2.0.0

$ py -3.13 main.py --doctor
… 12/12 ✅   Mọi thứ sẵn sàng ✅   (exit 0)

$ py -3.13 -m pip install --no-deps --dry-run .
Would install bumpspoof-2.0.0
```

Coverage (`--cov=core --cov=ui`): **68 %** tổng (từ 60 %).

| Module | Trước | Sau | Ghi chú |
|---|---|---|---|
| `core/geo.py` | 99 % | **100 %** | |
| `core/noise.py` | 100 % | **100 %** | (28 → 75 dòng) |
| `core/tours.py` · `core/places.py` | 100 % | 100 % | |
| `core/storage.py` | 100 % | 96 % | (67 → 150 dòng) |
| `core/engine.py` | 89 % | **94 %** | |
| `core/errors.py` | — | 94 % | mới |
| `core/route.py` | 76 % | **93 %** | |
| `core/routefile.py` | 88 % | **92 %** | |
| `core/models.py` | — | 88 % | mới |
| `core/route_cache.py` | 77 % | **85 %** | |
| `core/diagnostics.py` | 81 % | 81 % | |
| `core/elevation.py` | 79 % | 79 % | |
| `ui/dispatcher.py` | — | 78 % | mới |
| `core/logging_setup.py` | 73 % | 74 % | |
| `core/tiles.py` | 53 % | **64 %** | |
| `core/transport/android_adb.py` | 64 % | 64 % | |
| `ui/map_panel.py` | 63 % | 64 % | |
| `ui/joystick.py` | 46 % | 46 % | |
| `ui/app.py` | 38 % | **44 %** | phần lớn còn lại là dựng widget |
| `core/transport/ios_wifi.py` | 38 % | 38 % | cần LAN thật |
| `core/transport/ios.py` | 25 % | **25 %** | **cần iPhone thật** |

`core/transport/ios.py` ở 25 % là giới hạn thật, không phải lười: phần lớn logic
chỉ chạy khi có tunnel thật. Đó là lý do `HARDWARE_TEST_PLAN.md` tồn tại.

---

## 7. Bảo mật

Quét theo hướng ứng dụng desktop. **Không tìm thấy lỗ hổng nghiêm trọng.**

| Hạng mục | Kết quả |
|---|---|
| Command injection | ✅ Không có `shell=True`; serial luôn là phần tử argv. **Có test quét toàn cây.** |
| Path traversal | ✅ Đường dẫn file do người dùng chọn qua hộp thoại hệ điều hành |
| XML attack | ✅ Dùng `defusedxml` khi có; không có thì **từ chối mọi tài liệu mang DTD** |
| File không tin cậy | ✅ Giới hạn 32 MB, validate toạ độ, không tin đuôi file |
| Deserialize không an toàn | ✅ Chỉ JSON, không `pickle` — có test kiến trúc chặn |
| Secret trong repo | ✅ Đã grep hex-40/UUID/`PairRecord`/`PSK`/private key/token — chỉ có fixture giả |
| Secret trong log | ⚠️ Che theo **mẫu giá trị**, chưa theo **tên khoá** — P2-14 |
| Subprocess timeout | ✅ Mọi lời gọi đều có timeout — **có test kiểm** |
| Telemetry | ✅ Không có |
| Quyền Administrator | ⚠️ Installer mặc định đòi admin dù app không cần — P2-18 |

Quét cổng ở `ios_wifi._scan_subnet` (16.384 cổng/host) là hành vi có chủ đích và
chỉ chạy khi người dùng bấm "Quét sâu", trên mạng của chính họ. Đã ghi vào
`KNOWN_LIMITATIONS.md`.

---

## 8. Phần chưa thể kiểm chứng

| Hạng mục | Trạng thái |
|---|---|
| iOS 16 / 17.x / 18.x | **untested** — không có thiết bị |
| iOS 26/27 USB + WiFi | **hardware-tested** bởi chủ repo, nhưng **trước** bản vá IOS-001 → cần đo lại |
| Android nhánh `emu geo fix` | **untested** — số đo LDPlayer có trước, trên nhánh `cmd location` |
| Android máy thật (Pixel/Samsung/Xiaomi) | **untested** |
| Chạy dài (1 h → 12 h) | **untested** |
| Executable trên máy sạch | **untested** |
| Installer: cài / gỡ / nâng cấp | **untested** |
| macOS / Linux | **untested** — không tuyên bố hỗ trợ |

Toàn bộ nằm trong `HARDWARE_TEST_PLAN.md` kèm bài test và phiếu ghi kết quả.

---

## 8b. Vòng audit lần hai — tìm hồi quy sau refactor

Sau khi refactor xong, chạy một vòng audit thứ hai chỉ để tìm **cái mà chính
vòng một làm hỏng hoặc bỏ dở**. Nó tìm ra 4 nhóm, và cả 4 đều thật.

### R-1 · Bug thật: đóng cửa sổ đúng lúc đang dừng thì giết worker giữa chừng

`_request_stop()` xoá `self.engine`/`self.transport` **trước khi** trao chúng
cho worker. `_on_close` chỉ đọc hai trường đó, thấy `None` → kết luận "không có
gì để giải phóng" → thoát ngay → **daemon thread `bumpspoof-stop` bị giết giữa
`transport.disconnect()`**. Tunnel không đóng, vị trí giả còn nguyên trên máy —
đúng thứ mà 6 giây grace period sinh ra để tránh.

Bấm **■ Dừng** rồi bấm **X** là đủ để trúng. Tuyến chạy hết cũng tự gọi
`_request_stop()`, nên không cần bấm gì cả.

**Sửa.** `_on_close` đọc thêm `_stopping` và chờ worker đó xong.
**Test:** `test_closing_while_a_stop_is_in_flight_waits_for_the_disconnect`
— đã kiểm chứng bằng cách tạm bỏ bản vá: **test fail; khôi phục vá: test pass.**

### R-2 · Ba tính năng làm xong nhưng không ai gọi

Tệ hơn không làm, vì tài liệu tuyên bố là đã có:

| Tính năng | Tình trạng | Xử lý |
|---|---|---|
| `snap_road(should_cancel=…)` | tham số tồn tại, **UI không bao giờ truyền** — `KNOWN_LIMITATIONS.md` lại ghi "có thể huỷ (đã thêm)" | Nối vào `_start_cancelled()`, poll `_closing`/`_stopping` |
| `tiles.prune_cache()` | **không có caller nào** — `CHANGELOG` ghi "dọn cache theo LRU" | Gọi một lần lúc khởi động trong `main.py` |
| `routefile.load_route_checked()` | caller duy nhất là chính `load_route` — UI vẫn hiện câu lỗi mơ hồ mà hàm này sinh ra để thay thế | UI gọi thẳng, hiện đúng nguyên nhân |

### R-3 · Comment nói sai so với code ngay dưới nó

- `core/models.py` — "asking for it **raises InvalidStateError**"; thực tế
  `can_transition()` trả `bool` và `InvalidStateError` **không được raise ở đâu
  cả**. Đã viết lại cho đúng: từ chối chứ không ném, và nói rõ vì sao.
- `core/storage.py` — "file từ bản mới hơn **được để nguyên**"; thực tế lần lưu
  kế tiếp ghi đè `schema_version` của ta → **hạ cấp**. Đã ghi đúng là hạ cấp.
- `core/models.py` — `Capabilities`/`Device`/`TransportState` có docstring viết
  như đang hoạt động ("UI đọc cái này thay vì hardcode"); thực tế **chưa nối
  dây**. Đã đánh dấu **Not wired up yet** ngay trong docstring — một kiểu dữ
  liệu trông như đang chịu lực mà thật ra trơ còn tệ hơn là không có.
- `ui/app.py` — `UI_FPS = 5` mồ côi sau khi dispatcher tiếp quản nhịp vẽ, và
  comment cạnh nó mô tả sai nhịp thật (25 Hz, không phải 5). Đã xoá.

### R-4 · Test tautology — trong chính các test mới của vòng này

Đây là phần đáng nói nhất, vì §5 của báo cáo này phê phán đúng lỗi đó ở người
khác:

| Test | Vì sao không thể fail | Sửa |
|---|---|---|
| `test_end_to_end` ×3 | `assert end_state is EngineState.IDLE` — `run_to_completion()` gọi `stop()` ở cuối, mà `stop()` **luôn** kết thúc ở IDLE. Pass dù tuyến chạy hết, lỗi, hay hết giờ. | Trả về trạng thái đạt được **trước** `stop()`, assert `DONE` |
| `test_alive_worker_count_never_exceeds_one` | `assert len(distinct_threads) <= 5` sau 5 lần start — chỉ 5 thread từng tồn tại | `== 5`, cộng kiểm không thread nào sống sót qua run của nó |
| `test_engine_callbacks_never_touch_tk_directly` | Chỉ *thu* các lambda, **không bao giờ gọi**; nếu `_apply_update` chạm widget thì không gì phát hiện | Tách thành test riêng cắm tripwire vào mọi thuộc tính widget, chạy `_on_update`/`_on_state` từ luồng nền |
| `test_models_and_errors_have_no_app_dependencies` | `_imports()` **bỏ qua relative import**, mà `core/models.py` mở đầu bằng `from .errors import …` — đúng cạnh mà nó tuyên bố canh | Thêm `include_relative=True`, khai báo allow-list tường minh |

Bài học ghi lại ở `CONTRIBUTING.md`: *nếu test pass dù code đúng hay sai thì nó
chưa phải test.*

---

## 9. Rủi ro còn lại

1. **`core/transport/ios.py` coverage 25 %.** Rủi ro lớn nhất còn lại. Giảm
   được bằng cách tách phần thuần logic (chọn tunnel, phân loại lỗi, phát hiện
   stall) ra khỏi phần I/O để mock được.
2. **Nhiều bản vá quan trọng chưa gặp phần cứng thật.** Generation stamp, trình
   tự tắt app, ngắt transport khi khởi động hỏng — đều đúng về logic và có test,
   nhưng chưa chạy với iPhone thật. `HARDWARE_TEST_PLAN.md` T3/T4 là để kiểm
   đúng chỗ này.
3. **`customtkinter` đã nhảy major (5 → 6)** trên máy dev. Đã chặn trên, nhưng
   nếu bản 6 có thay đổi hành vi thì test smoke UI mới bắt được.
4. **Phụ thuộc OSRM/OpenTopoData công cộng**, không SLA.
5. **Chưa ký số executable** — SmartScreen sẽ cảnh báo.

---

## 10. Nên làm tiếp

Theo thứ tự giá trị:

1. **Chạy `HARDWARE_TEST_PLAN.md`** trên iPhone và LDPlayer — đây là việc duy
   nhất không ai làm thay được, và nó gỡ được rủi ro #2.
2. **Tách logic khỏi I/O trong `ios.py`** để nâng coverage mà không cần thiết bị.
3. **`DeviceManager`** — model `Device`/`Capabilities` đã có ở `core/models.py`
   nhưng transport chưa dùng; UI vẫn tự parse output adb.
4. **Màn hình Settings + lưu mặc định** — hiện mọi thiết lập mất khi đóng app.
5. **`health_check()` cho transport** — engine đang suy ra sức khoẻ liên kết từ
   giá trị trả về của `send_location`.
6. Gom chuỗi giao diện lại một chỗ, chuẩn bị cho i18n.

---

## Phụ lục · Lệnh kiểm chứng lại

```bash
py -3.13 -m ruff check .
py -3.13 -m mypy core/
py -3.13 -m pytest tests/ --timeout=300
py -3.13 -m pytest tests/ --cov=core --cov=ui --cov-report=term
py -3.13 main.py --version
py -3.13 main.py --doctor
py -3.13 -m pip install --no-deps --dry-run .
```
