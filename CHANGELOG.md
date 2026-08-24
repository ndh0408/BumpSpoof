# Nhật ký thay đổi

Định dạng theo [Keep a Changelog](https://keepachangelog.com/vi/1.1.0/),
đánh số theo [Semantic Versioning](https://semver.org/lang/vi/).

Version chỉ định nghĩa ở một chỗ: `core/__init__.py`.

---

## [2.1.0] — Production hardening

### Sửa lỗi quan trọng

- **Companion chỉ bơm vào provider `gps`.** Ứng dụng đọc vị trí qua Google Play
  Services dùng provider `fused`, nên chúng không hề thấy vị trí mô phỏng: app
  báo "đã kết nối", `dumpsys location` cho thấy `fused` và `network` là `null`.
  Nghịch lý là backend dự phòng `cmd location` (kém hơn) lại phủ đủ cả ba.
  Companion nay chiếm `gps` + `network` + `fused`, bơm vào từng provider một và
  chỉ coi là hỏng khi **không** provider nào nhận. Đo trên Android 14: cả bốn
  provider (kể cả `passive`) đổi theo.
- **APK companion chưa từng được commit.** `.gitignore` có `*.apk` nên
  `git add` bỏ qua im lặng — commit "bundle companion apk" thực tế chỉ sửa
  `build.gradle.kts`. Bản checkout vì thế có nút "Cài Companion" chết. Nay có
  dòng phủ định cho đúng đường dẫn đó và APK đã nằm trong repo; có test canh.
- **Danh sách thiết bị Android chỉ hiện serial.** `emulator-5554` không cho
  biết đó là máy nào; nay đọc `model:` từ `adb devices -l` và hiện tên máy
  (giá trị lấy từ thiết bị nên được lọc + giới hạn độ dài).

### Thêm

- **Phủ provider trong chẩn đoán**: companion báo về danh sách provider nó
  chiếm được trong `hello_ack`; Doctor có dòng **Phủ provider**, cảnh báo khi
  thiếu `fused` thay vì để người dùng tự đoán vì sao app khác không thấy.
- **Mở Maps kiểm tra**: nút trên thanh hành động gửi intent `geo:` sang máy
  Android để mắt thường xác nhận; iPhone không có đường tương đương nên hiện
  hướng dẫn kèm toạ độ thay vì giả vờ đã mở.
- **Gradle wrapper cho companion** (`android_companion/gradlew`, ghim Gradle
  8.14): build lại được bằng đúng một lệnh, không cần cài Gradle sẵn.
- **Trạng thái transport có cấu trúc** (`core/transport/status.py`): BackendId,
  MockState, ErrorCode + câu tiếng Việt cho người dùng. UI/Doctor/log cùng đọc
  một hình dạng thay vì `_mode` private hay parse chuỗi.
- **Giữ vị trí lâu (Stay)**: STATIC + StayProfile — preset 3/5/10 phút/không
  giới hạn, tick ~1,5 s, hết giờ toast rồi tiếp tục giữ tới khi Dừng. Timer đo
  bằng `time.monotonic()`; rớt kết nối không reset đồng hồ giữ vị trí.
- **Telemetry phiên chạy**: số fix thành công/thất bại/chưa xác nhận, chuỗi fix
  liên tục, tuổi fix gần nhất, trạng thái reconnect (lần thử + ngân sách còn
  lại hoặc vô hạn). Backend có ACK thì đếm fix đã áp; không thì ghi rõ
  `best_effort`.
- **Companion protocol v2**: bắt tay `hello/hello_ack`, ACK/error từng fix,
  giới hạn khung 64 KB, bind loopback trên máy Android, JSON lỗi không làm sập
  service; tương thích ngược frame v1 (bỏ qua type/fix_id).
- **Tự cài Companion**: thiếu companion mà build có APK đi kèm thì tự
  `adb install -r`; nút Cài/Kiểm tra Companion và Mở Developer Options ở màn
  Thiết bị.
- **Chính sách fallback Android**: `auto | warn | strict` — strict không tự rơi
  vào `cmd location`.
- **Doctor theo nền tảng** (`android_diagnostics` / `ios_diagnostics`) với mức
  `UNKNOWN` trung thực cho mục ROM/iOS không kiểm từ xa được.
- **Wizard schema v2** (`~/.bumpspoof/wizard.json`): hoàn thành theo từng nền
  tảng, migrate boolean cũ, có "Chạy lại hướng dẫn".
- **Waypoint editor hoàn thiện**: kéo badge waypoint trên bản đồ (chỉ gọi API
  sau dragend), chèn điểm giữa hai điểm, đảo ngược tuyến — tất cả có undo/redo.
- **Gói debug đã lọc** (`Xuất gói debug`): ZIP chứa doctor + trạng thái
  transport + settings whitelist + đuôi log; loại UDID/IP/serial/secret.
- **Preset môi trường GPS** (Thành phố/Nông thôn/Trong nhà/Tắt/Tùy chỉnh) đặt
  nhiễu mặc định; cài đặt mới: chính sách fallback, mặc định Stay, nhịp Stay.

### Đổi

- **Packaging**: wheel giờ ship `ui_bridge`/`tile_server` + toàn bộ `webui/`
  (giao diện web chạy được ngay sau `pip install .`), pywebview là dependency
  cứng, APK companion đi kèm qua package data.
- **Version 2.1.0** đồng bộ: core ↔ installer ↔ companion gradle (có test chặn
  drift).
- OSRM host/tuỳ chọn fallback/timeout trong Cài đặt giờ **có tác dụng thật**
  (truyền vào `snap_road`); trước đây chỉ ghi settings rồi bị bỏ qua.

### An toàn & trung thực

- Không tuyên bố companion = `isMock=false`; trạng thái mock báo đúng bản chất
  test-provider của từng backend.
- Tách "fix đã gửi" khỏi "fix điện thoại đã áp dụng" (ACK) — không đếm best-
  effort như confirmed.

## [Chưa phát hành]

### Giao diện mới (pywebview + WebView2)

Chuyển tầng giao diện sang HTML render trong **cửa sổ native** bằng WebView2,
khớp thiết kế do chủ repo vẽ trong Pencil. **`core/` không đổi một dòng** —
446 test lõi giữ nguyên xanh suốt quá trình.

Lý do đổi: thiết kế dùng **55 chỗ `backdrop-filter: blur`, 50 `box-shadow`,
13 gradient**. Tk không có alpha compositing giữa các widget nên toàn bộ lớp
thẻ kính nổi trên bản đồ — thứ định hình ngôn ngữ thị giác của thiết kế — là
không dựng lại được. Trần độ trung thực của Tk ước tính ~70%, và 30% thiếu
chính là chiều sâu.

**Vẫn là app PC.** Đóng thành `.exe`, mở cửa sổ Windows thật, không trình
duyệt, không server ra ngoài, không mạng lúc chạy.

#### Thêm

- `webui/` — khung app (title bar 46 · rail 78 · panel 368 · action bar 78,
  đúng artboard 1600×1000), 15 component CSS, 67 icon Lucide inline, bảng soi
  component ở `preview.html`.
- Token CSS lấy **thẳng từ bảng biến của file `.pen`**, giữ nguyên tên người
  thiết kế đặt (`bg-elev`, `accent-soft`, `route`…) nên một câu "màu này sáng
  quá" chỉ vào đúng một dòng ở cả hai bên.
- Font **Inter + JetBrains Mono nằm trên đĩa** (21 file woff2, 740 KB, **có
  subset tiếng Việt**) — không gọi Google Fonts.
- `ui_bridge.py` — `Api` (48 hàm, UI→Python) và `UiBus` (Python→UI qua hàng
  đợi + `evaluate_js`). Mọi hàm `Api` trả `{ok, data}` hoặc `{ok:false,error}`;
  ngoại lệ không bao giờ vượt qua ranh giới pywebview.
- `tile_server.py` — HTTP loopback cổng ngẫu nhiên, phục vụ `webui/` **và**
  ảnh bản đồ. Trang chạy qua `http://` thay vì `file://` vì WebView2 coi mỗi
  tài liệu `file://` là một origin mờ, làm hỏng import ES module giữa chính
  các file của mình.
- `webui/map.js` — Leaflet vendor sẵn (không CDN), vẽ tuyến amber `#FFB454`,
  đoạn đã đi xanh `#35D07F`, marker đánh số (tối đa 60), chấm vị trí có quầng.
- `webui/format.js` — một chỗ duy nhất quyết định cách hiện số. Bản vẽ trộn
  `3.412 km` (chấm = ngăn nghìn) cạnh `38.4 km/h` (chấm = thập phân); chốt
  luật Việt Nam và mọi màn dùng chung, thay vì chín màn mỗi nơi một `toFixed`.
- `design/spec/` — spec triển khai cho 9 màn, rút thẳng từ file `.pen` đang mở
  qua MCP Pencil, cộng `00-tong-hop.md` (bảng API hợp nhất) và
  `00-dinh-chinh.md`.

#### Sửa lỗi

- **`pywebviewready`: app render đủ nhưng hoàn toàn trơ.** `boot()` chạy ở
  `DOMContentLoaded`, nhưng pywebview tiêm `window.pywebview.api` **sau** đó,
  nên app rơi vào chế độ mock và không gọi Python. Giấu rất kỹ: mock trả về
  đúng chuỗi `'2.0.0'` như bridge thật nên version trên title bar trông đúng.
  Thứ làm lộ ra là bản đồ không bao giờ mount, vì `get_boot_state` không có
  mock.
- **Bản đồ tải lại 80 MB ảnh đã có sẵn.** `core.tiles._cache_path` xếp ảnh
  theo *host* của URL. Bản Tk kế thừa mặc định của tkintermapview
  (`a.tile.openstreetmap.org`) còn tile server mới ghi
  `tile.openstreetmap.org`, nên nó đọc một thư mục rỗng bên cạnh **7.370 ảnh**
  đã tải. Không có gì báo lỗi — bản đồ chỉ chậm và tốn băng thông, mỗi lần
  chạy, mãi mãi. Có test chặn mạng chứng minh đã dùng lại đúng đệm cũ.
- **Icon SVG không set kích thước nở ra 300×150px**, đội layout lệch 30px.
  Đã chặn tận gốc bằng rule mặc định cho mọi icon sprite.

#### Kiểm thử

- **446 → 554 test.** Thêm `test_webui_assets.py` (33), `test_tile_server.py`,
  `test_tile_cache_shared.py` (24) — kiểm tĩnh tài sản web (token CSS, icon,
  hợp đồng module màn hình, tên `Api` mà JS gọi có tồn tại không), và kiểm
  động tile server (chặn path traversal, dùng lại đệm cũ, kiểu MIME).
- Không có bundler và không có test runner JS, nên các kiểm tra này parse và
  grep chính file nguồn — đủ bắt mọi lỗi "app trông như hỏng mà không có báo
  lỗi ở đâu".

#### Đổi

- `main.py` mặc định mở giao diện web; `--tk` vẫn mở bản CustomTkinter cũ.
  `--doctor` **không** import `webview` ở top-level nên vẫn chạy headless.
- `ui/` giữ nguyên, chưa xoá.

---

## [Chưa phát hành] — vòng audit trước

Vòng audit + refactor toàn diện. Chi tiết đầy đủ ở `AUDIT_REPORT.md`.

### Sửa lỗi

- **engine: hai worker cùng chạy sau khi `stop()` hết timeout join** *(P0)*
  `stop()` join có thời hạn rồi gán `_thread = None`. Một worker đang kẹt
  trong lời gọi transport chậm sống lâu hơn thời hạn đó, nên `start()` kế tiếp
  sinh worker thứ hai trong lúc worker thứ nhất còn sống — **hai luồng fix mâu
  thuẫn cùng đổ vào một thiết bị**. Nay mỗi worker mang một *generation*;
  `stop()` tăng generation nên worker cũ tự vô hiệu ngay cả khi chưa thoát.
  Tái hiện được, và có test.

- **storage: mất toàn bộ tour khi crash giữa lúc ghi** *(P1)*
  Ghi JSON thẳng vào file thật, và mọi lỗi parse trả về `{}` — nên một file ghi
  dở làm tour biến mất không báo, không sao lưu. Nay ghi atomic (file tạm cùng
  thư mục → `fsync` → `os.replace`) và file hỏng được **cách ly** thành
  `*.corrupt-N` thay vì bị vứt.

- **storage: `last_device()` trả về sai iPhone** *(P1)*
  Lấy khoá cuối trong dict, tức thứ tự chèn — mà chèn lại khoá đã có thì vị trí
  không đổi. Cắm máy A, rồi B, rồi A lại → vẫn trả về B. Ghép đôi WiFi dùng
  đúng UDID này nên hậu quả là cố kết nối tới máy không có mặt. Nay lưu số thứ
  tự tường minh.

- **geo: nội suy đi ngược vòng Trái Đất qua kinh tuyến 180°** *(P1)*
  Trung điểm của 179°Đ → 179°T ra 0°Đ, lệch ~20.000 km. `haversine` đo đúng nên
  `Polyline.length` vẫn đúng trong khi `sample` trả điểm sai bán cầu — không có
  gì báo mâu thuẫn. Nay nội suy theo cung ngắn. Tìm ra bằng property test.

- **ui: worker đọc widget Tk từ luồng nền** *(P1)*
  `_begin_worker` gọi `.get()` trên nhiều biến Tk và `self.after` từ luồng
  worker — tái nhập trình thông dịch Tcl từ sai luồng. Nay chụp toàn bộ thiết
  lập trên luồng Tk trước khi worker chạy, và mọi callback đi qua `UiDispatcher`.

- **ui: rò rỉ transport khi khởi động thất bại** *(P1)*
  `_fail_start` ngắt `self.transport`, mà biến này chỉ được gán *sau* điểm xảy
  ra lỗi — nên nó luôn là `None` và kết nối đã mở bị bỏ rơi cùng luồng asyncio
  của nó.

- **ui: dừng hai lần khi tuyến kết thúc đúng lúc bấm Dừng** *(P1)*
  Cả nút Dừng lẫn callback "done"/"error" đều gọi `_stop_worker`, hai luồng
  cùng gọi `transport.disconnect()` trên một đối tượng. Nay chỉ một stop được
  khởi động.

- **ui: đóng app đơ cửa sổ tới 15 giây** *(P1)*
  `engine.stop()` (join 3 s) và `transport.disconnect()` (join 12 s) chạy thẳng
  trên luồng Tk. Nay tắt theo trình tự có thời hạn, cửa sổ vẫn vẽ được.

- **ui: cập nhật vị trí có thể kẹt vĩnh viễn** *(P2)*
  Cờ `_ui_pending` được ghi từ luồng engine và xoá từ luồng Tk; thua race là
  cờ kẹt ở `True` và màn hình đứng hết chuyến. Nay dùng cơ chế gộp của
  dispatcher.

- **ui: marker waypoint nhân đôi** *(P2)*
  `add_waypoints_bulk` nối thêm thay vì thay thế, mà mọi nơi gọi đều truyền cả
  danh sách — dán toạ độ hai lần là hai lớp pin chồng nhau, lớp cũ giữ canvas
  item sống đến hết phiên.

- **tiles: khoá cache va chạm** *(P2)*
  Khoá `f"{zoom}{x}{y}"` khiến (1, 23, 4) và (12, 3, 4) cùng ra `"1234"`, phục
  vụ nhầm ô bản đồ của zoom khác.

- **ui: phím WASD được quảng cáo nhưng chưa bao giờ bind** *(P2)*
  Bảng điều khiển ghi "phím ← ↑ → ↓ hoặc WASD"; chỉ mũi tên được bind. Nay có
  cả WASD, và phím bấm trong ô nhập liệu không còn làm nhân vật đi bộ.

- **engine: độ cao sai ở chế độ tự do** *(P2)*
  Hồ sơ độ cao đánh chỉ số theo quãng đường *trên tuyến*, nhưng chế độ đi bộ tự
  do vẫn báo độ cao của điểm đầu tuyến bất kể đã đi tới đâu.

- **engine: nghỉ chân trôi trong lúc tạm dừng** *(P2)*
  Thời gian nghỉ lưu bằng hạn chót tuyệt đối nên vẫn đếm khi chuyến đang dừng.
  Nay lưu bằng thời lượng còn lại.

- **CI đỏ trên `main`** — `ruff` báo F841 ở `tests/test_transport_android.py`.

- **test chống shell-injection không kiểm gì** *(P1, an toàn)*
  `assert k_shell_false(fake_run) or True`, với helper trả về `True` vô điều
  kiện. Nay quét **mọi** đường gọi subprocess và kiểm cả `shell` lẫn `timeout`.

### Thêm

- `core/models.py` — `Coordinate` (có validate, tương thích tuple), `EngineState`
  cùng bảng chuyển trạng thái, `TransportState`, `Device`, `Capabilities`.
- `core/errors.py` — cây ngoại lệ, mỗi lỗi mang câu tiếng Việt cho người dùng
  tách khỏi chi tiết kỹ thuật cho log.
- `ui/dispatcher.py` — `UiDispatcher` cùng `post_latest` để gộp luồng cập nhật.
- Bắt ngoại lệ toàn cục cho callback Tk — trước đây traceback in ra console mà
  người dùng không có.
- `LICENSE` (MIT) — repo public trước đó **không có license**.
- `ARCHITECTURE.md`, `KNOWN_LIMITATIONS.md`, `HARDWARE_TEST_PLAN.md`,
  `CONTRIBUTING.md`, `CHANGELOG.md`, `AUDIT_REPORT.md`.
- Dọn cache ảnh bản đồ theo LRU (trước đây không giới hạn).

### Kiểm thử

- **177 → 446 test.** Thêm:
  - `tests/test_engine_concurrency.py` — chống worker trùng, khởi động lại,
    tắt giữa chừng, dừng khi đang backoff, đổi tuyến khi đang chạy.
  - `tests/test_geo_properties.py` — property test bằng `hypothesis`.
  - `tests/test_storage_durability.py` — atomic, cách ly file hỏng, validate.
  - `tests/test_ui_threading.py` — hợp đồng dispatcher, gộp cập nhật.
  - `tests/test_architecture.py` — chặn `core` import `ui`, `shell=True`,
    `except:` trần, `eval`, `pickle`, `time.sleep` trong engine.
- Sửa test đặt sai tên: `test_reconnect_succeeds_second_try` trước đây thành
  công ngay lần đầu nên vòng retry chưa từng chạy. Nay đổi tên thành
  `test_reconnect_retries_until_it_succeeds` (`tests/test_engine.py`) và thất
  bại 2 lần trước khi thành công.
- Sửa nhiễm trạng thái giữa các test UI dùng chung một cửa sổ.

### Đổi

- `SpoofEngine.start()` nay trả `bool` (`False` = đã đang chạy).
- `SpoofEngine.stop(timeout=…)` nhận tham số thời hạn.
- `SpoofEngine._reconnect(generation)` là nội bộ, đã đổi chữ ký.
- `storage.load_tour()` trả `None` khi tour không có waypoint hợp lệ.
- File dữ liệu nay có `schema_version`; file cũ vẫn đọc được.
- `test_on_dinh.py` (ở gốc repo) → `tools/stability_probe.py`. Tên cũ bắt đầu
  bằng `test_` nên `pytest` ở rootdir khác sẽ import nó và kéo theo cả
  transport iOS.

### Tài liệu

- README: sửa phần Android cho khớp code sau commit `8aaa9c8` (LDPlayer/MuMu
  nay đi nhánh `emu geo fix`, không phải `cmd location`).
- README: `android_companion/` được ghi đúng là **mã tham khảo, chưa build
  được** — không có `build.gradle` hay gradle wrapper.
- README §8: giữ nguyên số đo iPhone (chủ repo xác nhận đã đo thật) nhưng bổ
  sung xuất xứ, và ghi rõ số đo có trước bản vá IOS-001.
- `PRODUCTION_AUDIT.md`: sửa chỗ ghi iOS là `BLOCKED` — mâu thuẫn với README §8.

---

## [2.0.0]

Bản đầu tiên có kiến trúc `core/` + `ui/`, thay cho bản một-file ở `legacy/`.

### Thêm
- 320 địa điểm Việt Nam chia 6 vùng, 12 tuyến dựng sẵn tính từ chính tập dữ liệu đó
- Bám đường thật qua OSRM, có dự phòng FOSSGIS, cache theo waypoint
- Độ cao địa hình thật (OpenTopoData)
- iOS 16 (lockdown) và iOS 17+ (DVT qua RSD tunnel), cả USB lẫn WiFi
- Android: companion APK, `adb emu geo fix`, `cmd location`
- Nhiễu GPS tương quan thời gian, nghỉ chân ở waypoint, lặp/đi-về
- Nhập xuất GPX/KML/CSV, joystick đi bộ tự do
- Doctor tự kiểm tra (`--doctor`), log xoay vòng có che secret
- Đóng gói PyInstaller + Inno Setup
