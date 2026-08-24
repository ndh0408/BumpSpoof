# 06 · Chẩn đoán & Giới thiệu

> ⚠️ **ĐỌC `00-dinh-chinh.md` TRƯỚC.** Bản tổng hợp chín spec phát hiện file
> này có chỗ sai so với code thật (tên API tự đặt, việc "mới" thật ra đã có,
> chuỗi action bar chép nhầm từ màn khác, mặc định lệch). Đính chính ở file đó
> **thắng** mọi thứ viết dưới đây.

> Frame `H91hkP`, 1600×1000, `clip: true`.
> Đây **không phải** một màn hình riêng: nền là màn hình **01 · Chạy tuyến** đang chạy
> (rail = `Hỗ trợ`, panel = `Tuyến`, bản đồ đang phát tuyến), phủ lên trên là **modal
> Chẩn đoán hệ thống**. Implementer dựng lại nền y như 01 rồi thêm lớp phủ.
>
> Khung xương: Title Bar `1600×46` → Body `1600×876` (Rail `78` | Panel `368` | Map `1154`)
> → Action Bar `1600×78`. Lớp phủ `GRGjm` là frame tuyệt đối `1600×1000`,
> fill `#05070ACC`, `background_blur radius 5`, căn giữa cả hai trục.

---

## Panel trái

Panel `368` rộng, nền `bg-panel`. Gồm **Panel Header** (`64` cao) + **Panel Body**.

### Panel Header

| phần tử | nội dung |
| --- | --- |
| Title | `Tuyến` — 18px |
| Icon `undo-2` | 15×15, bên phải |
| Icon `redo-2` | 15×15 |
| Icon `ellipsis` | 15×15 |
| Sub | `Xuyên Việt đầy đủ · 320 điểm · đã bám đường thật` |

### 1. Tóm tắt tuyến (thẻ, không có SectionLabel)

Thẻ `fill: bg-elev`, `cornerRadius 12`, `stroke: border 1`, padding `14`, gap `12`.

Hàng 1 — 3 × `Metric` (`pcuPy`), mỗi cái `fill_container`, value 13.5px:

| nhãn | giá trị |
| --- | --- |
| `QUÃNG ĐƯỜNG` | `3.412 km` |
| `THỜI GIAN` | `~85 g 20′` |
| `CHẶNG BIỂN` | `1` |

Hàng 2 — icon `database` 12×12 màu `live` + text
`Đã định tuyến & lưu đệm — lần sau mở trong 0,26 s` (11px, `text-dim`).

### 2. TUYẾN DỰNG SẴN & ĐÃ LƯU

`SectionLabel` (`s2W7K`) — nhãn `TUYẾN DỰNG SẴN & ĐÃ LƯU`, phần đuôi **bật**, nội dung `12 tuyến`.

| control | label / value | ghi chú |
| --- | --- | --- |
| `Select` (`ZywLL`) | `🇻🇳  Xuyên Việt đầy đủ — 320 điểm` | full width, chevron-down |
| `Button` (`G4TzAe`) primary | icon `download` 14×14 + `Tải tuyến` 12px | `fill_container`, padding `[8,10]` |
| `Button` ghost | icon `trash-2` (`text-dim`) + `Xoá tour` 12px `text-dim` | `fill_container`, `fill: bg-elev`, `stroke: border 1`, padding `[9,10]` |

Hai nút nằm cùng một hàng, mỗi nút `160` rộng, gap `8`.

### 3. TUỲ CHỌN TUYẾN

`SectionLabel` — nhãn `TUỲ CHỌN TUYẾN`, phần đuôi **tắt** (`enabled: false`, nội dung `—`).

| control | label | trạng thái vẽ |
| --- | --- | --- |
| `CheckRow` (`B4YjF`) | `Bám đường thật (OSRM)` | **đã tích** (box `accent`, tick trắng) |
| `Select` (`ZywLL`) | `Đường ô tô` | 12.5px, padding `[8,12]` — chỉ hiện khi OSRM bật; options gợi ý: `Đường ô tô` / `Xe máy` / `Đi bộ` |
| `CheckRow` | `Lặp lại tuyến (nhảy về điểm đầu)` | **chưa tích** (box trong suốt, viền `border 1.5`, tick ẩn), label màu `text-dim` |
| `CheckRow` | `Đi rồi quay lại (không teleport)` | **đã tích** |

### 4. ĐIỂM TRÊN TUYẾN

`SectionLabel` — nhãn `ĐIỂM TRÊN TUYẾN`, phần đuôi **bật**, nội dung `Xem tất cả 320` (là link/nút).

Ngay dưới: text 10.5px màu `text-faint` — `⋯ 168 điểm đã đi qua`.

Rồi **đúng 5** `WaypointRow` (`m16WP`), cao `41`, gap `6`:

| # | tên | toạ độ | trạng thái |
| --- | --- | --- | --- |
| `169` | `Lăng Cô` | `16.26320, 108.07690` | đã qua — số màu `live`, badge `live-soft`, tên `text-dim` |
| `170` | `Đèo Hải Vân` | `16.19570, 108.12610` | đã qua — như trên |
| `171` | `Đà Nẵng · Cầu Rồng` | `16.06342, 108.22083` | **đang ở đây** — row `fill #241D12`, `stroke #5C4620`, số + grip màu `route`, badge `#3B2B12`, tên màu `text` |
| `172` | `Ngũ Hành Sơn` | `16.00360, 108.26350` | sắp tới — số màu `cyan`, badge `accent-soft`, tên `text` |
| `173` | `Hội An · Phố cổ` | `15.87940, 108.32690` | sắp tới — như trên |

Mỗi row có tay cầm `grip-vertical` bên trái (kéo để đổi thứ tự) và icon `x` bên phải (xoá điểm).

### 5. Nhập / xuất (lưới 2×2 nút, không có SectionLabel)

| vị trí | icon | label | kiểu |
| --- | --- | --- | --- |
| trái-trên | `folder-open` | `Nhập GPX/KML` | ghost (`bg-elev` + `border`) |
| phải-trên | `save` | `Xuất GPX` | ghost |
| trái-dưới | `clipboard-paste` | `Dán toạ độ` | ghost |
| phải-dưới | `trash-2` (`danger`) | `Xoá tuyến` | nguy hiểm — `fill #1F1416`, `stroke #4A2327`, chữ `danger` |

Mỗi nút `160` rộng, padding `[9,10]`, chữ 12px.

### 6. Lưu tour (hàng cuối)

| control | nội dung |
| --- | --- |
| `Input` (`ZKK3d`) | icon `bookmark` 14×14, placeholder `Tên tour để lưu…` 12.5px, rộng `247` |
| `Button` primary | icon `check` 14×14 + `Lưu` 12.5px, rộng `73`, padding `[9,14]` |

---

## Bản đồ

Vùng bản đồ `1154×876`, gốc toạ độ tính từ mép trái vùng bản đồ.

**Nền (không tương tác):** lưới graticule 8 đường dọc + 7 đường ngang; khối đất Trung Quốc /
Lào-Campuchia-Thái / đảo Hải Nam / Việt Nam; đường tuyến 3 lớp (glow → tuyến đã bám đường
`route` → đoạn đã đi `live`); **16 marker số** `20×20`:
`1, 18, 46, 77, 104, 131, 152, 171` màu **đã qua** (`fill #11291E`, `stroke live`) và
`189, 214, 241, 268, 286, 304, 320` màu **sắp tới** (`fill #0F2233`, `stroke cyan`);
6 nhãn thành phố: `Mũi Cà Mau`, `TP. Hồ Chí Minh`, `Nha Trang`, `Đà Nẵng`, `Hà Nội`,
`Cột cờ Lũng Cú`; chấm vị trí hiện tại (quầng `52` → vòng `30` → chấm `14`) tại điểm 171.

**Lớp phủ nổi trên bản đồ:**

| overlay | vị trí | nội dung |
| --- | --- | --- |
| **Công cụ bản đồ** | trái-trên `20,20`, `300×39` | 3 tab pill: `map-pin Chấm tuyến` (**đang chọn**, fill `accent`), `zap Nhảy tới`, `gamepad-2 Tự do` |
| **Tuyến đang chạy** | giữa-trên `400,22`, `427×31`, bo tròn 99 | `🇻🇳` · `Xuyên Việt đầy đủ` · gạch ngăn · `chặng 171/320 · Đèo Hải Vân → Đà Nẵng` |
| **Cảnh báo chặng biển** | ngay dưới banner trên, `376,68`, `473×32` | icon `ship` + `Chặng 96 → 97 vượt biển: OSRM không có đường, đã vẽ tuyến tàu 88 km.` + nút `x` đóng. Nền `#2A2113E6`, viền `#6B5424` |
| **Tìm nhanh** | phải-trên `800,20`, `334×37` | icon `search` + placeholder `Tìm địa điểm ở Việt Nam…` + phím tắt `Ctrl K` |
| **Điều khiển bản đồ** | phải, giữa `1098,82`, `36×156` | 5 nút dọc 28×28: `plus`, `minus`, `locate-fixed`, `layers`, `ruler` |
| **HUD · Chỉ số trực tiếp** | trái-dưới `20,706`, `452×124` | xem bảng dưới |
| **Chú giải** | phải-dưới `944,706`, `190×127` | tiêu đề `CHÚ GIẢI` + 4 mục: `Điểm đã qua`, `Điểm sắp tới`, `Tuyến bám đường`, `Đoạn đã phát` |
| **Thước tỉ lệ** | dưới, giữa `500,838`, `154×25` | thanh `114` + nhãn `0` … `200 km` |
| **Nguồn** | dưới, phải `706,856` | `Ảnh bản đồ © OpenStreetMap  ·  Định tuyến OSRM / FOSSGIS  ·  Độ cao OpenTopoData` |

**HUD · Chỉ số trực tiếp** (nền `#111419E6`, blur 18, bo `14`, padding `16`, gap `14`):

- Hàng trên: pill `ĐANG PHÁT TUYẾN` (chấm + chữ 9.5px màu `live`, nền `live-soft`)
  + text phải `8 gói/giây · bước 11.9 m`
- Hàng giữa: 4 × `Metric` (`pcuPy`) — `TOẠ ĐỘ` `16.06342, 108.22083` (13px) ·
  `TỐC ĐỘ` `38.4 km/h` · `ĐỘ CAO` `496 m` · `HƯỚNG` `148°`
- Hàng dưới: icon `radio` + `Nhiễu GPS 4.0 m` │ `Độ cao SRTM 30 m` │ `Nghỉ 20 s/điểm`

---

## Thanh hành động

Cao `78`, từ trái sang phải:

| # | control | trạng thái vẽ |
| --- | --- | --- |
| 1 | `Button` primary — icon `pause` + `Tạm dừng` (13.5px), padding `[13,20]` | **bật** |
| 2 | `Button` nguy hiểm — icon `square` (`danger`) + `Dừng & khôi phục GPS thật` (13.5px), `fill #25161A`, `stroke #5A2A2E`, padding `[13,18]` | **bật** |
| — | gạch ngăn dọc `1×30` | |
| 3 | `Button` ghost — icon `gamepad-2` (`text-dim`) + `Chế độ tự do` (13.5px), `fill bg-elev`, `stroke border` | **bật nhưng phụ** (ghost) |
| 4 | Khối trạng thái (text, không bấm được) — dòng 1 `Đã gửi 12.480 gói · 0 lần rớt · mất kết nối sẽ tự nối lại trong 30 phút và đi tiếp đúng chỗ`; dòng 2 `~/.bumpspoof/logs/bumpspoof.log` | — |
| 5 | Khối tiến độ `330×48` — `TIẾN ĐỘ  53%` / `ETA 04:12:37`, thanh track `330×6` fill `175` (≈53%), chân `1.808 / 3.412 km  ·  còn 1.604 km` | — |

Không có nút `Bắt đầu` trên màn này (đang chạy). Rail đang chọn mục `Hỗ trợ`.

---

## Modal Chẩn đoán hệ thống

Frame `ff9Js` — `960` rộng × `562` cao, `fill: bg-panel`, `cornerRadius 18`,
`stroke: border 1`, shadow `0 24 64 #000000A6`, `clip: true`, layout dọc.

### Header (`960×74`)

| phần tử | nội dung |
| --- | --- |
| Ô icon `38×38` | icon `stethoscope` 19×19 |
| Tiêu đề | `Chẩn đoán hệ thống` (19px) |
| Phụ đề | `py -3.13 main.py --doctor  ·  chạy lúc 14:32:07` |
| `Chip` (`WPNaS`) | `9 PASS · 2 WARN · 0 FAIL`, nền `live-soft`, chữ `live` |
| Icon `x` 17×17 | đóng modal |

### Body trái — “Kết quả kiểm tra” (`652×427`, padding `[10,14]`)

**Đúng 11 dòng**, mỗi dòng cao `37`, gap `12`, padding `[9,8]`, viền dưới `border-soft 1`.
Cấu trúc dòng: badge `52` rộng, bo `6`, chữ mono 9.5px/600 → tên `224` rộng, 12.5px/500, màu `text`
→ mô tả `fill_container`, 11.5px, màu `text-dim`.

| # | badge | tên | mô tả |
| --- | --- | --- | --- |
| 1 | `PASS` | `Python` | `3.13.2 — đủ cho cả USB và WiFi` |
| 2 | `PASS` | `pymobiledevice3` | `4.14.0` |
| 3 | `PASS` | `customtkinter · tkintermapview` | `5.2.2 · 1.29` |
| 4 | `PASS` | `iOS WiFi (TLS-PSK)` | `ssl.set_psk_client_callback có sẵn` |
| 5 | `PASS` | `Tunnel userspace (pmd-pytcp)` | `không cần quyền Administrator` |
| 6 | **`WARN`** | `adb (Android)` | `không thấy adb trong PATH — chỉ cần nếu dùng Android` |
| 7 | `PASS` | `Thư mục dữ liệu` | `~/.bumpspoof — ghi được, 42 MB đệm` |
| 8 | `PASS` | `Mạng · OSRM` | `router.project-osrm.org — 214 ms` |
| 9 | `PASS` | `Mạng · Nominatim` | `nominatim.openstreetmap.org — 188 ms` |
| 10 | `PASS` | `Mạng · Ảnh bản đồ` | `tile.openstreetmap.org — 96 ms · đệm 1.284 ô` |
| 11 | **`WARN`** | `Mạng · OpenTopoData` | `chậm 2,1 s — sẽ rơi sang Open-Elevation` |

Màu badge: `PASS` → nền `live-soft`, chữ `live`. `WARN` → nền `#241E10`, chữ `warn`.
`FAIL` (chưa vẽ trên màn này) → dùng nền `#1F1416`, chữ `danger`.

### Body phải — “Giới thiệu” (`308×427`, nền `#0D1015`, padding `20`)

1. **Brand** — logo (icon `navigation`) + `BumpSpoof` / `2.0.0 · Windows x64`
2. 4 hàng key–value (key 10px `text-faint`, value 11.5px `text-dim`):

| key | value |
| --- | --- |
| `DỮ LIỆU` | `~/.bumpspoof/` |
| `LOG` | `logs/ · đã che UDID & PSK` |
| `ĐỊA ĐIỂM` | `320 · 12 tuyến dựng sẵn` |
| `KIỂM THỬ` | `165 test, không cần thiết bị` |

3. **Hộp quyền riêng tư** (`268×52`, nền `#11291E`) — icon `shield-check` màu `live` +
   `Toàn bộ dữ liệu ở máy bạn. Không máy chủ riêng, không telemetry.` (chữ `#9FD6B8`)
4. **Hộp cảnh báo** (`268×67`, nền `#241E10`) — icon `triangle-alert` màu `warn` +
   `Chỉ dùng trên thiết bị của chính bạn. Giả lập vị trí có thể vi phạm điều khoản của một số ứng dụng.` (chữ `#DCC9A0`)

### Footer (`960×61`)

Trái: `Sẵn sàng chạy. Hai cảnh báo chỉ ảnh hưởng Android và độ cao địa hình.` (12px, `text-dim`)

Phải, từ trái sang phải:

| # | control | trạng thái |
| --- | --- | --- |
| 1 | `Button` ghost — icon `folder-open` + `Mở thư mục log` (12px), rộng `138` | bật |
| 2 | `Button` ghost — icon `copy` + `Sao chép báo cáo` (12px), rộng `152` | bật |
| 3 | `Button` **primary** — icon `refresh-cw` + `Chẩn đoán lại` (12px), rộng `131` | bật |

---

## Title Bar (dùng chung)

`BumpSpoof` + badge `2.0.0` bên trái · Device Pill phải: chấm trạng thái + icon `smartphone`
+ `iPhone 15 Pro` + `iOS 18.2 · USB` · nút cửa sổ: `settings`, `minus`, `square`, `x`.

Rail 6 mục: `smartphone Thiết bị`, `route Tuyến`, `sliders-horizontal Mô phỏng`,
`map-pinned Thư viện`, `life-buoy Hỗ trợ` (**đang chọn**, nền `accent-soft`, màu `accent`),
spacer, `settings-2 Cài đặt`.

---

## Cần từ backend

| gọi | tham số | trả về | ghi chú |
| --- | --- | --- | --- |
| `doctor.run()` | `—` | `{ ran_at: "14:32:07", command: str, summary: {pass:9, warn:2, fail:0}, checks: [{id, name, status: PASS\|WARN\|FAIL, detail}] }` | 11 check theo đúng thứ tự bảng trên; `detail` là chuỗi đã format sẵn để hiển thị nguyên văn |
| `doctor.run_async(on_progress)` | `callback(check_id, status)` | stream | cho nút `Chẩn đoán lại` — chạy nền, cập nhật từng dòng, không khoá UI |
| `doctor.copy_report()` | `—` | `str` (báo cáo text đầy đủ) | UI đẩy vào clipboard |
| `doctor.open_log_dir()` | `—` | `bool` | mở Explorer tại `~/.bumpspoof/logs` |
| `net.probe(host)` | `host: str` | `{ ok: bool, latency_ms: int }` | dùng cho 4 check mạng — **cần số ms**, hiện core chỉ trả PASS/WARN |
| `cache.tile_stats()` | `—` | `{ tiles: 1284, bytes: int }` | cho `đệm 1.284 ô` |
| `cache.data_dir_stats()` | `—` | `{ path: str, writable: bool, size_mb: 42 }` | cho check `Thư mục dữ liệu` |
| `app.about()` | `—` | `{ version: "2.0.0", platform: "Windows x64", data_dir, log_dir, place_count: 320, tour_count: 12, test_count: 165 }` | panel Giới thiệu |
| `device.current()` | `—` | `{ name: "iPhone 15 Pro", os: "iOS 18.2", transport: "USB", connected: bool }` | Device Pill |
| `tours.list()` | `—` | `[{ id, flag, name, point_count }]` | 12 mục cho Select |
| `tours.load(id)` | `id: str` | `Route` | nút `Tải tuyến` |
| `tours.delete(id)` | `id: str` | `bool` | nút `Xoá tour` (hỏi xác nhận) |
| `tours.save(name)` | `name: str` | `id` | Input + nút `Lưu` |
| `route.summary()` | `—` | `{ distance_km: 3412, duration_text: "~85 g 20′", sea_legs: 1, cached: true, cache_load_s: 0.26 }` | thẻ Tóm tắt tuyến |
| `route.options_set(opts)` | `{ snap_osrm: bool, profile: "car"\|"bike"\|"foot", loop: bool, ping_pong: bool }` | `Route` | 3 CheckRow + Select `Đường ô tô` |
| `route.waypoints(offset, limit)` | `offset: int, limit: int` | `{ total: 320, passed: 168, items: [{index, name, lat, lon, state}] }` | panel chỉ vẽ 5 dòng quanh điểm hiện tại |
| `route.reorder(from, to)` | `int, int` | `Route` | kéo `grip-vertical` |
| `route.remove_waypoint(index)` | `int` | `Route` | icon `x` trên row |
| `route.undo()` / `route.redo()` | `—` | `{ route: Route, can_undo: bool, can_redo: bool }` | 2 icon trên Panel Header |
| `route.sea_leg_warnings()` | `—` | `[{ from: 96, to: 97, distance_km: 88 }]` | banner cảnh báo chặng biển |
| `io.import_track(path)` | `path: str` | `Route` | GPX/KML |
| `io.export_gpx(path)` | `path: str` | `bool` | |
| `io.paste_coords(text)` | `text: str` | `Route` | `Dán toạ độ` |
| `route.clear()` | `—` | `bool` | `Xoá tuyến` |
| `places.search(q, limit)` | `q: str, limit: int` | `[{name, province, lat, lon, source}]` | ô `Tìm nhanh` (Ctrl+K) — 320 điểm nội bộ + Nominatim |
| `playback.state()` | `—` | `{ state: EngineState, leg: 171, total: 320, from: "Đèo Hải Vân", to: "Đà Nẵng", percent: 53, eta: "04:12:37", done_km: 1808, total_km: 3412, packets: 12480, drops: 0, rate_hz: 8, step_m: 11.9 }` | poll ~1 Hz cho HUD + Action Bar |
| `playback.pause()` / `playback.stop()` | `—` | `EngineState` | 2 nút Action Bar |
| `playback.live_fix()` | `—` | `{ lat, lon, speed_kmh: 38.4, alt_m: 496, heading: 148 }` | 4 Metric HUD |
| `sim.params()` | `—` | `{ noise_m: 4.0, elevation_source: "SRTM 30 m", rest_s: 20 }` | chân HUD |
| `map.tools_set(tool)` | `"pin"\|"jump"\|"free"` | `—` | 3 tab công cụ |
| `map.measure(points)` | `[(lat,lon)]` | `{ distance_km }` | nút `ruler` |
| `map.layer_set(id)` | `str` | `—` | nút `layers` |

---

## Việc mới

Những thứ có trên bản vẽ mà lõi Python hiện **chưa** có:

1. **Modal Chẩn đoán** — lõi mới trả PASS/WARN/FAIL; bản vẽ đòi mỗi check có thêm
   `name` ngắn + `detail` một dòng đã format, và badge 3 màu.
2. **Số mili-giây cho từng check mạng** (`214 ms`, `188 ms`, `96 ms`, `2,1 s`) — phải đo
   latency thật, không chỉ ping ok/fail.
3. **Check Nominatim** — dịch vụ geocoding chưa nằm trong doctor hiện tại.
4. **Ô tìm nhanh địa điểm + phím tắt Ctrl+K**, tra cứu ngoài 320 điểm dựng sẵn
   (forward geocoding qua Nominatim) và reverse geocoding để đặt tên waypoint.
5. **Thống kê đệm ô bản đồ** (`đệm 1.284 ô`) và **dung lượng thư mục dữ liệu** (`42 MB đệm`).
6. **Đo & hiển thị thời gian nạp tuyến từ cache** (`lần sau mở trong 0,26 s`).
7. **`Sao chép báo cáo`** — sinh báo cáo doctor dạng text rồi đẩy vào clipboard Windows.
8. **`Mở thư mục log`** — mở Explorer đúng thư mục.
9. **`Chẩn đoán lại`** — chạy lại doctor bất đồng bộ ngay trong app, cập nhật từng dòng.
10. **Undo / Redo chỉnh sửa tuyến** (2 icon Panel Header) — cần history stack cho route.
11. **Kéo thả đổi thứ tự waypoint** (tay cầm `grip-vertical`) và xoá 1 waypoint tại chỗ.
12. **Banner cảnh báo chặng biển có nút đóng**, kèm số hiệu chặng + km — lõi phát hiện
   được chặng biển nhưng chưa expose dạng danh sách cảnh báo có thể tắt.
13. **Bộ đếm gói đã gửi / số lần rớt / tần suất gói-giây / bước m** (`12.480 gói`, `0 lần rớt`,
   `8 gói/giây`, `bước 11.9 m`) trên Action Bar và HUD.
14. **ETA đồng hồ + % tiến độ + km còn lại** dạng thanh tiến trình.
15. **Công cụ thước đo khoảng cách** (`ruler`) và **đổi lớp bản đồ** (`layers`).
16. **Chuỗi phiên bản/nền tảng** `2.0.0 · Windows x64` và **số lượng test** `165` đọc được từ app.
17. **Hai khối văn bản pháp lý/riêng tư** trong panel Giới thiệu (nội dung tĩnh, cần đúng nguyên văn).
18. **Select hồ sơ định tuyến** `Đường ô tô` — lõi có OSRM nhưng chưa cho chọn profile từ UI.

---

## Component dùng

Tổng **41 instance** trên frame này:

| component | id | số instance | dùng ở đâu |
| --- | --- | --- | --- |
| Button | `G4TzAe` | **13** | Panel 7 (Tải tuyến, Xoá tour, Nhập GPX/KML, Xuất GPX, Dán toạ độ, Xoá tuyến, Lưu) · Action Bar 3 · Modal footer 3 |
| Metric | `pcuPy` | **7** | Tóm tắt tuyến 3 · HUD 4 |
| Rail Item | `tems6` | **6** | Rail |
| Waypoint Row | `m16WP` | **5** | ĐIỂM TRÊN TUYẾN |
| Section Label | `s2W7K` | **3** | 3 nhóm panel |
| Check Row | `B4YjF` | **3** | TUỲ CHỌN TUYẾN |
| Select | `ZywLL` | **2** | Chọn tuyến · Loại đường |
| Input | `ZKK3d` | **1** | Tên tour |
| Chip | `WPNaS` | **1** | Tổng kết `9 PASS · 2 WARN · 0 FAIL` |

**Không dùng** trên màn này: Switch (`I2eZFZ`), Icon Button (`P1dC9p`), Segment (`d80IXC`),
Slider (`SObiU`), Place Row (`aLUhg`), Tour Card (`b88VRg`).

Các khối còn lại (dòng check trong modal, các overlay bản đồ, HUD, thanh tiến độ, hộp
quyền riêng tư/cảnh báo) là frame dựng riêng cho màn này, **không** phải component tái dùng —
riêng dòng check nên tách thành CSS class `.doctor-row` vì lặp 11 lần.
