# Kiến trúc BumpSpoof

Tài liệu này mô tả **code hiện tại**, không phải code mong muốn. Chỗ nào chưa
làm thì ghi rõ là chưa làm.

> **Đang chuyển giao diện.** App có **hai** front-end cùng tồn tại:
> `webui/` (pywebview + WebView2, khớp thiết kế mới) là mặc định, và `ui/`
> (CustomTkinter) vẫn chạy được bằng `py -3.13 main.py --tk`. Bản Tk được giữ
> nguyên hoạt động cho tới khi bản web phủ hết mọi màn. **Cả hai dùng chung
> `core/` không đổi một dòng.**

---

## 0. Vì sao là WebView chứ không phải Tk

Thiết kế mới (file `.pen`, xuất ra `design/`) dùng **55 chỗ `backdrop-filter:
blur`, 50 `box-shadow`, 13 gradient**. Tk không có alpha compositing giữa các
widget — một widget con luôn đục hoàn toàn — nên toàn bộ lớp thẻ kính nổi trên
bản đồ, thứ định hình ngôn ngữ thị giác của thiết kế, là không thể dựng lại.
Trần độ trung thực ước tính của Tk là ~70%, và 30% thiếu chính là chiều sâu.

WebView2 có sẵn trong Windows 11, render đúng 100% những gì thiết kế vẽ, và
**app vẫn là .exe mở cửa sổ native** — không trình duyệt, không server, không
mạng lúc chạy.

---

## 1. Tổng quan

BumpSpoof là ứng dụng desktop một tiến trình. Không có server, không có
database, không có telemetry. Toàn bộ trạng thái nằm ở `~/.bumpspoof/`.

```mermaid
flowchart TD
    UI["Presentation — webui/<br/>index.html · app.css · screens/*.js"]
    DISP["ui_bridge.py<br/>Api (UI→Py) · UiBus (Py→UI)"]
    ENG["Spoof Engine — core/engine.py<br/>máy trạng thái + luồng worker"]
    subgraph SVC["Dịch vụ lõi"]
        RT["route.py<br/>Polyline · snap OSRM"]
        EL["elevation.py"]
        NS["noise.py"]
        GEO["geo.py<br/>haversine · lerp · Douglas-Peucker"]
        ST["storage.py<br/>ghi atomic"]
        RC["route_cache.py"]
    end
    TR["BaseTransport — core/transport/base.py"]
    IOS["ios.py<br/>USB + WiFi"]
    AND["android_adb.py<br/>companion · emu · cmd"]

    UI -->|"lệnh người dùng"| ENG
    ENG -->|"callback (luồng engine)"| DISP
    DISP -->|"chạy trên luồng Tk"| UI
    ENG --> SVC
    ENG --> TR
    TR --> IOS
    TR --> AND
```

Mũi tên callback đi **qua dispatcher**, không đi thẳng. Đó là điểm quan trọng
nhất của sơ đồ này — xem §4.

---

## 2. Các lớp

| Lớp | Thư mục | Trách nhiệm | Được phép biết về |
|---|---|---|---|
| Presentation | `ui/` | Widget, bố cục, thao tác người dùng | core (một chiều) |
| Dispatcher | `ui/dispatcher.py` | Cầu nối luồng worker → luồng Tk | chỉ Tk |
| Engine | `core/engine.py` | Tiến trình chuyển động theo thời gian thực | transport interface, services |
| Services | `core/` | Toán GPS, định tuyến, độ cao, nhiễu, lưu trữ | không biết gì về UI |
| Transport | `core/transport/` | Đẩy một fix tới đúng một thiết bị | không biết gì về UI/engine |

**Quy tắc phụ thuộc:** `core/` **không được import** `ui/`. Có test kiểm điều
này (`tests/test_architecture.py`). Chiều ngược lại thì được.

`core/models.py` và `core/errors.py` là từ vựng chung — cả hai bên đều dùng
được, và cả hai đều không import gì của app.

---

## 3. Máy trạng thái engine

Trước đây engine mang ba biến bool rời (`_running`, `_paused`, `_done`), nên
tồn tại những tổ hợp vô nghĩa mà vẫn *đến được* — ví dụ "đã dừng nhưng vẫn
đang tạm dừng". Nay chỉ có một `EngineState`.

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> STARTING: start()
    STARTING --> RUNNING: worker nhận việc
    STARTING --> STOPPING: stop() trước khi worker kịp chạy
    STARTING --> ERROR: lỗi khởi động
    RUNNING --> PAUSED: pause()
    PAUSED --> RUNNING: resume()
    RUNNING --> RECONNECTING: send_location() thất bại
    RECONNECTING --> RUNNING: nối lại được
    RECONNECTING --> ERROR: hết ngân sách 30 phút
    RUNNING --> DONE: hết tuyến, không lặp
    RUNNING --> ERROR: lỗi không phục hồi được
    PAUSED --> ERROR: lỗi khi đang tạm dừng
    RUNNING --> STOPPING: stop()
    PAUSED --> STOPPING: stop()
    RECONNECTING --> STOPPING: stop()
    STOPPING --> IDLE
    DONE --> STARTING: chạy tuyến mới
    DONE --> STOPPING: stop() sau khi hết tuyến
    DONE --> IDLE: dọn về trạng thái nghỉ
    ERROR --> STARTING: thử lại
    ERROR --> STOPPING: stop() khi đang lỗi
    ERROR --> IDLE: xoá lỗi, về nghỉ
```

`ALLOWED_TRANSITIONS` trong `core/models.py` là bảng thật; chuyển trạng thái
không nằm trong bảng bị từ chối (trả `False`) chứ không âm thầm ghi đè. Sơ đồ
trên **liệt kê đủ mọi cạnh của bảng** — không rút gọn. Sơ đồ cũ thiếu 7 cạnh
(`STARTING→STOPPING`, `RUNNING→ERROR`, `PAUSED→ERROR`, `DONE→STOPPING`,
`DONE→IDLE`, `ERROR→STOPPING`, `ERROR→IDLE`), tức là những chuyển đổi **hợp lệ
trong code** lại trông như bị cấm khi đọc tài liệu — đúng loại sai lệch khiến
người sửa engine tưởng mình đang phá bất biến. Sửa bảng thì sửa sơ đồ luôn.

### Generation stamp — bất biến quan trọng nhất

> **Tại một thời điểm, tối đa MỘT worker được phép gửi fix.**

`stop()` không chỉ hạ cờ mà **tăng `_generation`**. Mỗi worker giữ generation
của riêng nó và kiểm tra ngay trước mỗi `send_location()`.

Vì sao cần: `stop()` join có timeout. Một worker đang kẹt trong lời gọi
transport chậm (tunnel iOS treo 20 giây) sẽ sống lâu hơn timeout đó. Code cũ
sau khi join hết giờ liền gán `_thread = None`, nên `start()` kế tiếp sinh
**worker thứ hai trong lúc worker thứ nhất vẫn còn sống** — hai luồng fix mâu
thuẫn cùng đổ vào một máy. Với generation, worker cũ tỉnh dậy thấy mình đã cũ
và tự thoát, không gửi thêm gì.

Kiểm chứng ở `tests/test_engine_concurrency.py::test_stop_whose_join_times_out_still_neuters_the_old_worker`.

---

## 4. Mô hình luồng

| Luồng | Sinh ra bởi | Làm gì | Được đụng widget? |
|---|---|---|---|
| Tk main | `main.py` | Vòng lặp sự kiện, mọi thao tác vẽ | ✅ chỉ luồng này |
| `bumpspoof-engine-N` | `SpoofEngine.start()` | Tính vị trí, đẩy fix | ❌ |
| `bumpspoof-start` | `_begin()` | Snap đường, lấy độ cao, connect | ❌ |
| `bumpspoof-stop` | `_request_stop()` | `engine.stop()` + `transport.disconnect()` | ❌ |
| asyncio loop iOS | `IOSTransport.connect()` | Tunnel RSD + DVT | ❌ |

**Hai luật:**

1. **Chỉ luồng Tk chạm widget.** Worker không gọi `.get()` trên biến Tk. Mọi
   thiết lập được chụp lại (`_snapshot_settings`) *trên luồng Tk* trước khi
   worker khởi động. Có test tĩnh chặn hồi quy: `test_snapshot_settings_covers_everything_the_worker_reads`
   đọc source của `_begin_worker` và fail nếu thấy `self.cp.`.

2. **Không gọi `self.after` từ worker.** Nó tái nhập trình thông dịch Tcl từ
   sai luồng — thường thì chạy được, thỉnh thoảng thì giết tiến trình mà không
   để lại traceback Python, nên trông giống lỗi phần cứng hơn là lỗi luồng.
   `UiDispatcher` thay thế: worker `post()` vào hàng đợi, một vòng lặp `after`
   duy nhất trên luồng Tk rút hàng đợi mỗi 40 ms.

`post_latest(key, fn)` gộp luồng cập nhật: engine đẩy tới 8 fix/giây, canvas
không vẽ kịp, nên chỉ giữ lại lệnh vẽ **mới nhất** cho mỗi key. Tốc độ gửi
xuống thiết bị không bị ảnh hưởng.

### Trình tự tắt app

```
_on_close()
  ├─ engine.stop(timeout=0)     ← cắt luồng fix tức thì (generation)
  ├─ hạ trạng thái nút
  ├─ transport còn trong tay?  → luồng nền: transport.disconnect()
  │  KHÔNG, nhưng _stopping?   → luồng nền: chờ worker dừng làm xong
  │  cả hai đều không          → xong ngay
  ├─ _await_release() bằng after(100)    ← cửa sổ vẫn vẽ được
  ├─ hết 6 giây thì thoát dù sao
  └─ dispatch.stop() → destroy()
```

Nhánh giữa quan trọng hơn vẻ ngoài của nó: `_request_stop()` **xoá**
`self.engine`/`self.transport` trước khi trao cho worker của nó, nên chỉ đọc hai
trường đó sẽ kết luận sai là "không có gì để giải phóng" — rồi thoát, giết
daemon worker giữa lúc `disconnect()`. Bấm ■ Dừng rồi bấm X là đủ để trúng.

Trước đây cả hai lời gọi chặn chạy thẳng trên luồng Tk (3 giây + 12 giây), nên
bấm X là cửa sổ đơ tới 15 giây — người dùng đọc thành "app treo".

---

## 5. Vòng đời một fix

```
engine._advance(dt)          → toạ độ thô theo quãng đường đã đi
  └─ Polyline.sample(dist)   → nội suy giữa hai đỉnh
noise.apply(fix)             → nhiễu tương quan thời gian (Ornstein-Uhlenbeck)
transport.send_location(...) → đẩy xuống máy
  ├─ iOS   : queue → asyncio loop → DVT LocationSimulation.set()
  └─ Android: socket companion | adb emu geo fix | cmd location
tick_for(speed)              → chọn nhịp kế tiếp (0.12–0.5 s)
```

`tick_for` giữ **mỗi fix cách fix trước ≤ 12 m**. Fix rơi cách 80 m bị ngăn xếp
định vị của máy hiểu là *dịch chuyển tức thời* nên nó nhảy cóc thay vì di
chuyển mượt.

Nhịp dùng **hạn chót tuyệt đối** (`next_due += tick`) chứ không `sleep(tick)`,
nên độ trễ tunnel bị hấp thụ chứ không cộng dồn — chạy 8 tiếng vẫn không trôi
đồng hồ. Toàn bộ tính giờ dùng `time.monotonic()`, đổi giờ hệ thống không ảnh
hưởng chuyến đi.

---

## 6. Xử lý lỗi

`core/errors.py` định nghĩa cây ngoại lệ. Mỗi lỗi mang hai thứ:

- `str(exc)` — chi tiết kỹ thuật, dành cho log
- `.user_message` — câu tiếng Việt dành cho hộp thoại

```
BumpSpoofError
├── TransportError
│   ├── DeviceNotFoundError
│   ├── DeviceLockedError
│   ├── DeviceNotTrustedError
│   ├── DeveloperModeRequiredError
│   ├── DeveloperImageMissingError
│   ├── UnsupportedDeviceError
│   ├── TransportConnectionError
│   └── TransportUnavailableError
├── NetworkError
│   └── RouteServiceError  (cũng là RouteError)
├── RouteError
├── FileImportError
├── ConfigurationError
├── ValidationError
└── EngineError
    └── InvalidStateError
```

`user_message_for(exc)` xử lý cả ngoại lệ ngoài cây: trả lời chung + ghi
traceback vào log. Người dùng phổ thông không bao giờ thấy `ConnectionResetError(10054, ...)`.

`BumpSpoofApp.report_callback_exception` bắt mọi thứ callback Tk ném ra. Trước
đây Tkinter in traceback ra console mà người dùng không có, rồi chạy tiếp — nên
một nút hỏng trông như nút không làm gì.

---

## 7. Bền vững dữ liệu

`~/.bumpspoof/` chứa:

```
tours.json        tour đã lưu
favorites.json    địa điểm yêu thích
devices.json      UDID iPhone đã cắm + địa chỉ WiFi nhớ được
routes/           cache tuyến đã snap (theo hash waypoint+profile)
tiles/            ảnh bản đồ đã tải
logs/             bumpspoof.log (xoay vòng 1 MB × 4)
```

Độ bền khi ghi **không đồng đều giữa các file** — và đó là chủ ý, vì mất mỗi
loại dữ liệu tốn giá khác nhau. Đừng đọc "atomic" như một lời hứa toàn cục:

| Nơi ghi | file tạm + `os.replace()` | `fsync` | Mất khi mất điện thì sao |
|---|---|---|---|
| `core/storage.py` (`tours.json`, `favorites.json`, `devices.json`) | ✅ | ✅ | Không mất — dữ liệu người dùng tự tay tạo, không dựng lại được |
| `core/route_cache.py` (`routes/`) | ✅ | ❌ | Mất một mục cache → lần sau snap lại từ mạng |
| `core/tiles.py` (`tiles/`) | ✅ | ❌ | Mất một ảnh tile → tải lại |
| `core/routefile.py` `save_route()` (xuất GPX/KML/CSV) | ❌ ghi thẳng ra file đích | ❌ | File xuất có thể cụt/hỏng |

Chỉ `core/storage.py` làm đủ cả ba bước. `route_cache` và `tiles` dùng
tmp + `os.replace()` nên **người đọc không bao giờ thấy file ghi dở**, nhưng
không `fsync` — sau khi mất điện đột ngột, tên file có thể đã đổi mà nội dung
chưa kịp xuống đĩa. Với cache thì đây là đánh đổi đúng: một `fsync` cho mỗi tile
sẽ làm việc pan bản đồ giật, còn hậu quả xấu nhất chỉ là tải lại thứ vốn tải
được.

`save_route()` thì **không atomic chút nào**: nó `open(path, "w")` thẳng vào file
người dùng chọn. Ghi đè một file GPX đã có mà tiến trình chết giữa chừng thì file
cũ đã mất còn file mới chưa xong. Chưa sửa vì đường này do người dùng bấm nút và
thấy kết quả ngay, khác với ghi nền — nhưng nó **là** một khoảng trống, đừng ghi
vào tài liệu như thể không có.

Chỗ nào dùng tmp + `os.replace()` thì file tạm luôn nằm *cùng thư mục* với đích.
Bắt buộc: `os.replace` chỉ atomic trong cùng một hệ thống file, mà thư mục temp
hệ thống thường nằm ổ khác.

File hỏng được **cách ly** (`tours.json.corrupt-1`) chứ không bị vứt. Code cũ
trả `{}` cho mọi lỗi parse, nên một file ghi dở làm toàn bộ tour biến mất
không báo, rồi lần lưu kế tiếp ghi đè luôn phần còn sót.

`schema_version` nằm trong file. File không có khoá này được đọc như v1.

---

## 8. Transport

`BaseTransport` là hợp đồng: `connect() -> bool`, `disconnect()`,
`send_location(...) -> bool`, `status() -> str`. Engine chỉ biết chừng đó.

### iOS (`core/transport/ios.py`)

pymobiledevice3 ≥ 10 là async-first, nên transport chạy một **vòng lặp asyncio
riêng trên luồng riêng**; luồng engine đẩy fix qua `asyncio.Queue` bằng
`call_soon_threadsafe`.

| iOS | Đường đi |
|---|---|
| 16.x | `DtSimulateLocation(lockdown)` |
| 17+ | DVT `LocationSimulation` qua RSD tunnel |

Thứ tự thử tunnel: daemon `tunneld` đang chạy → `UserspaceRsdTunnel` (17.4+,
không cần admin) → `CoreDeviceTunnelProxy` (mọi 17.x, cần admin).

`send_location` trả `False` khi **stall** — fix đã xếp hàng nhưng lâu rồi
không có cái nào tới máy. Trước đây nó trả `True` ngay khi toạ độ vào queue,
tức là không nói gì về cái điện thoại: tunnel chết thì pump chặn, queue phình,
app vẫn báo "đang chạy" trong khi máy đứng im.

### Android (`core/transport/android_adb.py`)

Ba backend, thử theo thứ tự:

1. **Companion APK** — socket qua `adb forward`
2. **`adb emu geo fix`** — console giả lập; đặt vị trí ở tầng QEMU nên hệ điều
   hành khách coi đó là GPS thật (không mang cờ mock). Chỉ dùng được với giả
   lập QEMU (AVD, LDPlayer, MuMu…), không dùng được trên máy thật.
3. **`cmd location providers set-test-provider-*`** — Android 10+, không cần
   APK, chạy được trên máy thật. Vị trí tạo ra mang `isMock() = true`.

Mỗi backend đều **tự kiểm chứng** bằng `dumpsys location` sau khi đặt thử một
toạ độ đặc trưng, thay vì tin `returncode == 0` — `adb forward` mở cổng dù
không có gì nghe phía sau, nên "connected" từng là lời nói dối.

---

## 9. Chỗ chưa làm

Ghi ở đây để khỏi ai tưởng là đã có:

- **Chưa có `DeviceManager`.** UI vẫn tự parse output adb / probe iOS. Model
  `Device`/`Capabilities` đã có trong `core/models.py` nhưng **transport chưa
  dùng**.
- **Chưa có auto-discovery nền.** Danh sách thiết bị chỉ làm mới khi bấm nút.
- **Chưa có màn hình Settings.** Nhiễu/tốc độ/nghỉ là theo phiên, không lưu
  thành mặc định.
- **Transport chưa có `health_check()`.** Engine vẫn suy ra "sống hay chết" từ
  giá trị trả về của `send_location`.
- **`legacy/` là code chết**, giữ lại để tham khảo, có chốt chặn không cho chạy.

Xem `KNOWN_LIMITATIONS.md` để biết giới hạn về hành vi.


---

## 10. Bổ sung v2.1 — production hardening

### Trạng thái transport có cấu trúc (`core/transport/status.py`)

Trước 2.1, ba nơi (màn Thiết bị, Doctor, log) mỗi nơi tự đọc `_mode` private
hoặc parse chuỗi `status()`. Giờ một dataclass `TransportStatus` trả dict chuẩn:
`backend_id / mock_state / connection_type / connected / healthy / supports_ack /
last_error_code…`. Mọi transport expose qua `backend_status()`; bridge gom thành
một snapshot duy nhất cho UI + debug bundle.

Nguyên tắc trung thực: mock_state mô tả **hệ điều hành đánh dấu fix thế nào**
(companion/cmd → TRUE vì test provider; emu → FALSE vì nạp tầng phần cứng;
iOS → NOT_APPLICABLE), không tuyên bố "che được" bất cứ thứ gì.

### Stay mode = STATIC + StayProfile

Không có EngineMode thứ tư. `StayProfile` (duration/tick) gắn vào STATIC; timer
đo bằng `time.monotonic()` với hai mốc độc lập: `stay_anchor` (reset khi đổi
target hoặc phiên mới) và `_fix_streak_anchor` (reset khi gửi/ACK thất bại hoặc
reconnect). Rớt kết nối không reset stay_elapsed — đúng kỳ vọng người dùng.
Hết giờ chỉ toast một lần rồi tiếp tục giữ; Dừng mới kết thúc.

### Companion protocol v2

`hello/hello_ack` khi nối; mỗi fix v2 có `fix_id` và nhận `ack|error` từ reader
thread. Frame v1 (không envelope) vẫn parse được nhờ cùng các khoá số — tương
thích ngược cả hai chiều. `supports_ack` quyết định telemetry đếm `ack` hay ghi
nhãn `best_effort`; hai khái niệm "đã gửi" và "đã áp dụng" không bị trộn.

### Luồng sự kiện giữ nguyên bất biến

Engine thread không đụng WebView/Tk: mọi push đi qua `UiBus` (hàng đợi +
coalesce) hoặc `ui/dispatcher.py`. Generation guard của engine vẫn là rào chắn
worker cũ sau Stop; telemetry chỉ đọc thêm dưới lock, một writer (worker) duy
nhất.
