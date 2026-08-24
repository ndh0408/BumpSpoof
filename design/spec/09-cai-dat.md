# 09 · Cài đặt

> ⚠️ **ĐỌC `00-dinh-chinh.md` TRƯỚC.** Bản tổng hợp chín spec phát hiện file
> này có chỗ sai so với code thật (tên API tự đặt, việc "mới" thật ra đã có,
> chuỗi action bar chép nhầm từ màn khác, mặc định lệch). Đính chính ở file đó
> **thắng** mọi thứ viết dưới đây.

Frame `MxcG1` — 1600 × 1000, `clip: true`.
Bố cục dọc: Title Bar (h 46) → Body (h 876) → Action Bar (h 78).
Body chia ngang: Rail 78 · Panel 368 · Map 1154 (fill).

Khung chung (Title Bar / Rail / Action Bar) giống mọi màn hình khác, chỉ khác trạng thái active:

- **Title Bar**: brand `BumpSpoof` + badge `2.0.0`; Device Pill (fill `#2A2113`, stroke `#6B5424`, dot + icon `wifi` màu `warn`) với label **"Đang dò trên WiFi…"** và meta mono **"iOS · chưa nối"**; nút cửa sổ: `settings`, `minus`, `square`, `x`.
- **Rail**: 6 RailItem — `Thiết bị` (smartphone), `Tuyến` (route), `Mô phỏng` (sliders-horizontal), `Thư viện` (map-pinned), `Hỗ trợ` (life-buoy), rồi spacer đẩy xuống đáy, `Cài đặt` (settings-2). **`Cài đặt` là item active** (fill `accent-soft`, icon + label `accent`); 5 item còn lại fill trong suốt, `text-faint`.

## Panel trái

Panel `BVyV1`: width 368, fill `bg-panel`, viền phải 1px `border-soft`, `clip: true`.

**Panel Header** (h 64, padding 14/20, viền dưới 1px `border-soft`):

- Tiêu đề **"Cài đặt"** — Inter 15 / 700 / letterSpacing −0.2, màu `text`.
- Bên phải cùng hàng: 2 icon lucide 15×15 màu `text-faint`, cách nhau 9 — `rotate-ccw` (khôi phục mặc định) và `ellipsis` (menu phụ).
- Dòng phụ: **"Mặc định đã hợp lý — chỉ đổi khi thật sự cần"** — Inter 11, `text-faint`.

**Panel Body**: layout dọc, padding 18/20, `gap: 16` giữa các nhóm. Có **6 nhóm**, mỗi nhóm mở đầu bằng một `SectionLabel`. Ở cả 6 nhóm, phần "Action" bên phải của SectionLabel bị **tắt** (`enabled: false`, nội dung `—`) → chỉ render chữ tiêu đề, không có link "Xem tất cả".

Control `Stepper` xuất hiện 3 lần và **không phải component có sẵn** — cần CSS mới: frame 116×26, fill `bg-root`, stroke 1px `border`, radius 8; ô `−` 26×26 (icon lucide `minus` 12px, `text-dim`), ô giá trị 64×26 (JetBrains Mono 11, `text`), ô `+` 26×26 (icon lucide `plus` 12px, `text-dim`).

### 1. ĐỊNH TUYẾN

| # | Control | Nhãn | Giá trị mặc định | Ghi chú |
|---|---|---|---|---|
| 1 | Select (`ZywLL`) | *(không có nhãn riêng, select chiếm cả hàng)* | `router.project-osrm.org` | Value dùng font `font-mono` 12; padding 8/12; cao 32 |
| 2 | Switch (`I2eZFZ`) | Dự phòng FOSSGIS khi lỗi | **BẬT** | fill `accent`, knob phải |
| 3 | Stepper | Chờ mỗi chặng | **12 s** | đơn vị hiển thị `" s"` |
| 4 | Stepper | Số lần thử lại | **2 lần** | đơn vị hiển thị `" lần"` |

Bản vẽ không thể hiện min/max cho hai stepper — chốt cùng backend trước khi code (đề xuất: chờ mỗi chặng 0–120 s bước 1; số lần thử lại 0–10 bước 1).

### 2. BẢN ĐỒ

| # | Control | Nhãn | Giá trị mặc định | Ghi chú |
|---|---|---|---|---|
| 1 | Select (`ZywLL`) | *(chiếm cả hàng)* | `OpenStreetMap chuẩn` | Inter 12; cao 31 |
| 2 | Hàng 2 dòng + Button | **Đệm ảnh trên đĩa** / dòng phụ mono `1.284 ô · 42 MB · đọc lại trong 0,039 s` | — | Nút **"Xoá đệm"** ở mép phải (Button `bg-elev` + stroke `border`, label 11.5 `text-dim`, **icon bị tắt** `enabled:false` → chỉ có chữ) |

Ba con số ở dòng phụ là số liệu sống, phải đọc từ backend: số ô, dung lượng, thời gian đọc lại. Định dạng số kiểu VN (dấu `.` ngăn nghìn, dấu `,` thập phân).

### 3. ĐỘ CAO

| # | Control | Nhãn | Giá trị mặc định | Ghi chú |
|---|---|---|---|---|
| 1 | Select (`ZywLL`) | *(chiếm cả hàng)* | `OpenTopoData · SRTM 30 m` | Inter 12 |
| 2 | Switch (`I2eZFZ`) | Dự phòng Open-Elevation | **BẬT** | |

### 4. KẾT NỐI

| # | Control | Nhãn | Giá trị mặc định | Ghi chú |
|---|---|---|---|---|
| 1 | Stepper | Tự nối lại tối đa | **30 phút** | đơn vị hiển thị `" phút"`; min/max không vẽ — đề xuất 0–120, bước 5 |
| 2 | Switch (`I2eZFZ`) | Quét TCP dải /24 khi mDNS im | **BẬT** | |
| 3 | Switch (`I2eZFZ`) | Nhớ thiết bị & địa chỉ WiFi | **BẬT** | |

### 5. DỮ LIỆU

| # | Control | Nhãn | Ghi chú |
|---|---|---|---|
| 1 | Text mono + Button | `~/.bumpspoof/` (JetBrains Mono 11.5, `text-dim`, chiếm chỗ trống) | Nút **"Mở"** 61×28, icon lucide `folder-open` 13px `text-dim`, label 11.5 `text-dim` |
| 2 | 2 Button chia đôi hàng (gap 8, mỗi nút `fill_container`, cao 33) | **"Xoá đệm tuyến"** — icon `eraser` 14px, fill `bg-elev`, stroke `border`, chữ `text-dim` 12/500 | |
| | | **"Xoá toàn bộ dữ liệu"** — icon `trash-2` 14px, fill `#1F1416`, stroke `#4A2327`, chữ + icon màu `danger` 12/500 | Nút phá huỷ, bắt buộc hộp xác nhận |

Lưu ý: tên node là "Xoá tất cả" nhưng **nhãn hiển thị là "Xoá toàn bộ dữ liệu"** — dùng nhãn hiển thị.

### 6. GIAO DIỆN

| # | Control | Nhãn | Giá trị mặc định | Ghi chú |
|---|---|---|---|---|
| 1 | Segment (`d80IXC`) ×3 trong track 328×34 (fill `bg-root`, stroke 1px `border`, radius 10, padding 3, gap 3, mỗi segment `fill_container` cao 28) | **Tối** / **Sáng** / **Theo hệ thống** | **Tối** đang chọn (fill `accent`, chữ trắng 11.5); 2 cái còn lại fill trong suốt, chữ `text-dim` 11.5 | |
| 2 | Select (`ZywLL`) | *(chiếm cả hàng)* | `Tiếng Việt` | Inter 12 |

Panel Body kết thúc ở y ≈ 721 trong vùng 812 → còn ~91px trống dưới cùng, không có nội dung nào khác.

## Bản đồ

Nền bản đồ (không phải overlay): lưới graticule 8 đường dọc + 7 đường ngang; các mảng `Trung Quốc`, `Lào · Campuchia · Thái`, `Đảo Hải Nam`, `Việt Nam`; tuyến vẽ 2 lớp — glow stroke 9px `route` @24% và tuyến chính stroke 2.6px `route`; **15 marker số** (1, 18, 46, 77, 104, 131, 152, 171, 189, 214, 241, 268, 286, 304, 320) — tất cả đều ở trạng thái *chưa qua*: tròn 20px, fill `#0F2233`, stroke 1.6px `cyan`, số mono 8.5/600 màu `cyan`; **6 nhãn thành phố**: Mũi Cà Mau, TP. Hồ Chí Minh, Nha Trang, Đà Nẵng, Hà Nội, Cột cờ Lũng Cú.

Overlay nổi trên màn hình này (toạ độ tính trong vùng Map 1154×876). Tất cả overlay dùng cùng "kính": fill `bg-panel` @90% (`#111419E6`), stroke 1px `border`, background-blur 18, shadow 0/6/24 `#00000059`.

| Overlay | Vị trí | Nội dung |
|---|---|---|
| **Công cụ bản đồ** | Trên-trái, x 20 / y 20, 300×39, radius 12 | 3 tab: **Chấm tuyến** (active — fill `accent`, icon `radar`, chữ trắng 12/600), **Nhảy tới** (icon `zap`, chữ `text-dim` 12/500), **Tự do** (icon `gamepad-2`, chữ `text-dim` 12/500) |
| **Tuyến đang chạy** | Trên-giữa, x 400 / y 22, 407×31, pill radius 99 | 🇻🇳 · **Xuyên Việt đầy đủ** (Inter 12/600) · vạch ngăn · mono 11 `text-dim`: **"đã nạp 320 điểm · đệm tuyến 0,26 s"** |
| **Tìm nhanh** | Trên-phải, x 800 / y 20, 334×37, radius 11 | icon `search` 15px · placeholder **"Tìm địa điểm ở Việt Nam…"** (Inter 12.5, `text-faint`) · phím tắt **`Ctrl K`** (chip `bg-elev-2`, mono 9.5) |
| **Điều khiển bản đồ** | Cạnh phải, x 1098 / y 82, 36×156, radius 11 | Cột dọc 5 nút 28×28, icon lucide 15px `text-dim`: `plus`, `minus`, `locate-fixed`, `layers`, `ruler` |
| **HUD · Chỉ số trực tiếp** | Dưới-trái, x 20 / y 706, 452×124 | Hàng trên: pill trạng thái **"CHƯA CHẠY"** (fill `bg-elev-2`, dot `text-faint`, chữ `text-dim` 9.5/700) + text mono phải **"tuyến đã sẵn sàng"** (`text-faint` 10.5). Hàng giữa: 4 Metric — **TOẠ ĐỘ** `—`, **TỐC ĐỘ** `0.0 km/h`, **ĐỘ CAO** `—`, **HƯỚNG** `—`. Hàng chân (mono 10, `text-faint`, ngăn bằng vạch 1×10): **"Nhiễu GPS 4.0 m"** · **"Độ cao SRTM 30 m"** · **"Nghỉ 20 s/điểm"** |
| **Chú giải** | Dưới-phải, x 944 / y 706, 190×127, radius 12 | Tiêu đề **CHÚ GIẢI** (9/700, ls 1, `text-faint`) + 4 mục: `Điểm đã qua` (vòng tròn 8px viền `live`), `Điểm sắp tới` (vòng tròn 8px viền `cyan`), `Tuyến bám đường` (vạch 14×2.5 `route`), `Đoạn đã phát` (vạch 14×2.5 `live`) |
| **Thước tỉ lệ** | Dưới-giữa, x 500 / y 838, 154×25 | Thanh 114×8 + nhãn **"0                    200 km"** |
| **Nguồn (attribution)** | Dưới, x 706 / y 856 | **"Ảnh bản đồ © OpenStreetMap · Định tuyến OSRM / FOSSGIS · Độ cao OpenTopoData"** |

Không có overlay riêng nào của màn Cài đặt — bản đồ ở đây giữ nguyên trạng thái nền của app.

## Thanh hành động

Thanh cao 78, fill `bg-panel`, viền trên 1px `border-soft`, padding ngang 18, gap 12, căn giữa dọc. Các nút trái → phải:

| Thứ tự | Nút | Nhãn | Trạng thái vẽ |
|---|---|---|---|
| 1 | Button `G4TzAe` | **Chạy tuyến theo map** | **Bật / primary** — fill `live`, icon `play` + chữ `#07130D` 13.5/700, padding 13/22 |
| 2 | Button `G4TzAe` | **Chế độ tự do** | **Bật / secondary** — fill `bg-elev`, stroke `border`, icon `gamepad-2` + chữ `text-dim` 13.5, padding 13/18 |
| — | Vạch ngăn | — | rectangle 1×30 tại x 392 |
| 3 | Button `G4TzAe` | **Tạm dừng** | **Vô hiệu** — fill `#14171C`, `opacity: 0.5`, icon `pause` + chữ `text-faint` |
| 4 | Button `G4TzAe` | **Dừng** | **Vô hiệu** — fill `#14171C`, `opacity: 0.5`, icon `square` + chữ `text-faint` |

Bên phải các nút:

- **Khối trạng thái** (x 641, rộng 599, 2 dòng):
  - Dòng 1 (Inter 11.5, `text-dim`): **"Chưa kết nối thiết bị — chọn iPhone rồi bấm Chạy. Tuyến 320 điểm đã nạp sẵn."**
  - Dòng 2 (mono 10, `#4C5563`): **"WiFi cần iOS 17+ và Python 3.13+ (TLS-PSK)"**
- **Khối tiến độ** (x 1252, rộng 330): hàng trên **"TIẾN ĐỘ  0%"** (Inter 10.5/700, ls 0.8, `text-faint`) ↔ **"ETA —"** (mono 11.5); track 330×6 radius 3 fill `bg-elev-2` (fill 0%, không vẽ phần đã chạy); dòng dưới mono 10 **"0 / 3.412 km"**.

## Cần từ backend

| gọi | tham số | trả về | ghi chú |
|---|---|---|---|
| `settings.get()` | — | dict toàn bộ cài đặt (osrm_url, fossgis_fallback, leg_wait_s, retry_count, tile_source, elevation_source, elevation_fallback, reconnect_max_min, tcp_scan_24, remember_device, theme, language) | Gọi khi mở màn hình để nạp mọi control |
| `settings.set(key, value)` | `key: str`, `value: any` | dict cài đặt sau khi lưu | Ghi ngay khi người dùng đổi (không có nút Lưu trong bản vẽ) |
| `settings.reset()` | — | dict cài đặt mặc định | Cho icon `rotate-ccw` ở header panel; phải hỏi xác nhận |
| `settings.osrm_servers()` | — | `[{id, label, url}]` | Nạp option cho Select "Máy chủ OSRM"; phải cho phép nhập URL tự do |
| `settings.tile_sources()` | — | `[{id, label, url_template, attribution}]` | Select "Nguồn ảnh"; mặc định `OpenStreetMap chuẩn` |
| `settings.elevation_sources()` | — | `[{id, label}]` | Select "Nguồn độ cao"; mặc định `OpenTopoData · SRTM 30 m` |
| `settings.languages()` | — | `[{code, label}]` | Select "Ngôn ngữ"; mặc định `Tiếng Việt` |
| `cache.tile_stats()` | — | `{tiles: int, bytes: int, last_read_ms: float}` | Sinh chuỗi `1.284 ô · 42 MB · đọc lại trong 0,039 s` |
| `cache.clear_tiles()` | — | `{removed_tiles, freed_bytes}` + stats mới | Nút "Xoá đệm" |
| `cache.clear_routes()` | — | `{removed_legs, freed_bytes}` | Nút "Xoá đệm tuyến" |
| `data.paths()` | — | `{root: "~/.bumpspoof/", logs, cache, tours}` | Hiển thị đường dẫn ở nhóm DỮ LIỆU |
| `data.open_folder(which)` | `which: str = "root"` | `bool` | Nút "Mở" → mở Explorer |
| `data.wipe_all(confirm_token)` | `confirm_token: str` | `{removed_bytes}` | Nút "Xoá toàn bộ dữ liệu"; bắt buộc hộp xác nhận hai bước |
| `ui.set_theme(theme)` | `theme: "dark"\|"light"\|"system"` | `str` theme đang áp dụng | Segment Tối/Sáng/Theo hệ thống |
| `ui.set_language(code)` | `code: str` | bảng chuỗi mới | Đổi ngôn ngữ phải nạp lại chuỗi UI |
| `device.status()` | — | `{state, transport, label, meta}` | Device Pill title bar: `Đang dò trên WiFi…` / `iOS · chưa nối` |
| `engine.state()` | — | `{state, lat, lon, speed_kmh, alt_m, heading, progress_pct, eta_s, done_km, total_km, noise_m, rest_s}` | Nuôi HUD + khối tiến độ; poll khi chạy |
| `tour.current()` | — | `{name, flag, point_count, route_cache_ms, total_km}` | Pill "Xuyên Việt đầy đủ · đã nạp 320 điểm · đệm tuyến 0,26 s" và "0 / 3.412 km" |
| `engine.start(mode)` | `mode: "route"\|"free"` | `EngineState` | Nút "Chạy tuyến theo map" / "Chế độ tự do" |
| `engine.pause()` / `engine.stop()` | — | `EngineState` | Hai nút này vẽ ở trạng thái vô hiệu vì engine đang `idle` |
| `places.search(query, limit)` | `query: str`, `limit: int = 8` | `[{name, province, region, lat, lon}]` | Overlay "Tìm nhanh" + phím tắt Ctrl K |
| `map.set_tool(tool)` | `tool: "pick"\|"jump"\|"free"` | `str` | 3 tab "Chấm tuyến / Nhảy tới / Tự do" |

## Việc mới

Những thứ được vẽ mà lõi Python hiện chưa có:

1. **Kho cài đặt có ghi đĩa** (`settings.get/set/reset`): hiện chưa có nơi lưu tuỳ chọn người dùng. Cần schema, giá trị mặc định, migration khi đổi version, và hành vi "lưu ngay khi đổi".
2. **Khôi phục mặc định** — icon `rotate-ccw` ở header panel, kèm hộp xác nhận.
3. **Menu phụ của panel** — icon `ellipsis`, bản vẽ không mở menu; cần chốt nội dung (đề xuất: xuất/nhập file cài đặt, mở log).
4. **Máy chủ OSRM chọn được** — lõi đang cố định endpoint; nay cần danh sách + nhập URL tự do, và validate trước khi lưu.
5. **Bật/tắt dự phòng FOSSGIS và Open-Elevation** — lõi luôn tự fallback; nay phải cho tắt.
6. **Chờ mỗi chặng (12 s) và Số lần thử lại (2 lần)** thành tham số người dùng chỉnh được (hiện là hằng số trong code định tuyến).
7. **Chọn nguồn ảnh bản đồ** (tile layer switcher) — lõi chưa quản lý tile, đây là phần render mới hoàn toàn.
8. **Thống kê đệm ảnh trên đĩa**: đếm số ô, tổng dung lượng, **và đo thời gian đọc lại (0,039 s)** — cần instrument đo hiệu năng và trả về UI.
9. **Đo thời gian đệm tuyến (0,26 s)** hiển thị trên pill tuyến — cùng nhóm instrument như trên.
10. **Xoá đệm ảnh / xoá đệm tuyến / xoá toàn bộ dữ liệu** — chưa có API dọn dẹp, và cần luồng xác nhận cho nút `danger`.
11. **Mở thư mục dữ liệu bằng Explorer** — tiện ích shell mới.
12. **Thời gian tự nối lại tối đa (30 phút)** — máy trạng thái `reconnecting` hiện không có trần thời gian cấu hình được.
13. **Quét TCP dải /24 khi mDNS im** — phương thức dò thiết bị mới, chưa có trong transport WiFi hiện tại.
14. **Nhớ thiết bị & địa chỉ WiFi** — kho thiết bị đã ghép nối, có ý nghĩa riêng tư (phải nằm trong danh sách redaction của log).
15. **Chủ đề Sáng và Theo hệ thống** — hiện chỉ có bảng màu tối; cần token cho theme sáng + theo dõi thay đổi theme Windows.
16. **Đa ngôn ngữ (i18n)** — chưa có bảng chuỗi; cần tách toàn bộ chuỗi UI.
17. **Tìm nhanh Ctrl K trên bản đồ** — palette tìm địa điểm với phím tắt toàn cục.
18. **Công cụ bản đồ `layers` và `ruler`** trong cột điều khiển — chuyển lớp bản đồ và đo khoảng cách, cả hai đều mới.

## Component dùng

Tổng cộng **35 instance** của **7 / 15** component có sẵn:

| Component | id | Số instance | Dùng ở đâu |
|---|---|---|---|
| Button | `G4TzAe` | **8** | Panel: "Xoá đệm", "Mở", "Xoá đệm tuyến", "Xoá toàn bộ dữ liệu" (4) · Action Bar: "Chạy tuyến theo map", "Chế độ tự do", "Tạm dừng", "Dừng" (4) |
| SectionLabel | `s2W7K` | **6** | 6 tiêu đề nhóm; slot Action tắt ở cả 6 |
| RailItem | `tems6` | **6** | Rail trái; `Cài đặt` active |
| Select | `ZywLL` | **4** | Máy chủ OSRM, Nguồn ảnh, Nguồn độ cao, Ngôn ngữ |
| Switch | `I2eZFZ` | **4** | FOSSGIS, Open-Elevation, Quét TCP /24, Nhớ thiết bị — **cả 4 đều BẬT** |
| Metric | `pcuPy` | **4** | HUD: TOẠ ĐỘ, TỐC ĐỘ, ĐỘ CAO, HƯỚNG |
| Segment | `d80IXC` | **3** | Tối / Sáng / Theo hệ thống |

**Không dùng** trên màn này: Chip (`WPNaS`), IconButton (`P1dC9p`), Slider (`SObiU`), Input (`ZKK3d`), CheckRow (`B4YjF`), PlaceRow (`aLUhg`), WaypointRow (`m16WP`), TourCard (`b88VRg`).

**Cần dựng mới (chưa có component)**: `Stepper` (3 instance — Chờ mỗi chặng, Số lần thử lại, Tự nối lại tối đa). Nên tách thành component dùng chung cho các màn khác.
