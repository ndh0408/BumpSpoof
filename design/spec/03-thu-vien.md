# 03 · Thư viện địa điểm & tuyến

> ⚠️ **ĐỌC `00-dinh-chinh.md` TRƯỚC.** Bản tổng hợp chín spec phát hiện file
> này có chỗ sai so với code thật (tên API tự đặt, việc "mới" thật ra đã có,
> chuỗi action bar chép nhầm từ màn khác, mặc định lệch). Đính chính ở file đó
> **thắng** mọi thứ viết dưới đây.

> Nguồn: `pencil-new.pen`, frame `Ub4i9`, kích thước 1600 × 1000.
> Bố cục: Title Bar (cao 46) / Body (cao 876: Rail 78 + Panel 368 + Map 1154) / Action Bar (cao 78).
> Tất cả màu tham chiếu bằng **tên token** (`accent`, `live`, `route`, `cyan`, `bg-elev`, `text-faint`…), không hard-code hex trừ khi ghi rõ.

---

## Khung chung (đã có ở các màn khác, chỉ ghi trạng thái riêng của màn này)

**Title Bar** (`bg-panel`, viền dưới `border-soft`)
- Brand: logo gradient `#5B8CFF → #35D07F` (icon `navigation`) · "BumpSpoof" · badge phiên bản "2.0.0" (font-mono 10).
- Device Pill (phải): nền `live-soft`, viền `#1F4A34`, chấm `live` 7px, icon `smartphone`, nhãn **"iPhone 15 Pro"**, meta **"iOS 18.2 · USB"**.
- Window controls: `settings`, `minus`, `square`, `x` (15px, `text-faint`).

**Rail trái** (rộng 78) — 6 × `RailItem` (`tems6`), item đang active là **"Thư viện"**:

| # | icon (lucide) | nhãn | trạng thái |
|---|---|---|---|
| 1 | `smartphone` | Thiết bị | thường (`text-faint`) |
| 2 | `route` | Tuyến | thường |
| 3 | `sliders-horizontal` | Mô phỏng | thường |
| 4 | `map-pinned` | **Thư viện** | **active** — nền `accent-soft`, icon + chữ `accent` |
| 5 | `life-buoy` | Hỗ trợ | thường |
| — | (spacer đẩy xuống đáy) | | |
| 6 | `settings-2` | Cài đặt | thường |

---

## Panel trái

Panel rộng **368**. Header padding `[14, 20]`, Body padding `[18, 20]`, layout dọc, `gap: 16` giữa các section.

### 0. Panel Header

- Tiêu đề: **"Thư viện"** (15px / 700 / `text`).
- Hai icon bên phải cùng hàng: `star` và `ellipsis` (15px, `text-faint`).
  - `star` = bật/tắt bộ lọc "chỉ Yêu thích".
  - `ellipsis` = menu tràn (nhập/xuất GPX·KML·CSV, quản lý tuyến đã lưu).
- Phụ đề (11px, `text-faint`): **"320 địa điểm Việt Nam · 12 tuyến dựng sẵn · yêu thích"**

### 1. Ô tìm + nút Tới

Hàng ngang, `gap: 8`, căn giữa theo trục dọc.

| Loại | Nhãn / giá trị | Mặc định | Ghi chú |
|---|---|---|---|
| `Input` (`ZKK3d`) | placeholder **"Tìm địa điểm ở Việt Nam…"** | rỗng | `width: fill_container`, padding `[9,12]`, fontSize override **12.5**, icon `search` sẵn có trong component |
| `Button` (`G4TzAe`) | **"Tới"** | — | icon override `navigation` (14×14), fontSize 12.5, padding `[9,13]`, nền `accent` (mặc định của component) |

### 2. Segmented — loại nội dung

`Segmented` container: nền `bg-root`, viền `border`, bo 10, padding 3, `gap: 3`. Ba `Segment` (`d80IXC`) cùng `width: fill_container`.

| Vị trí | Nhãn | Trạng thái |
|---|---|---|
| 1 | **"Địa điểm"** | **đang chọn** — nền `accent`, chữ `#FFFFFF` |
| 2 | **"Tuyến"** | tắt — nền trong suốt, chữ `text-dim` |
| 3 | **"Yêu thích"** | tắt — nền trong suốt, chữ `text-dim` |

### 3. Bộ lọc vùng (7 chip, 2 hàng)

Frame dọc `gap: 7`; mỗi hàng ngang `gap: 6`. **Vẽ thủ công, KHÔNG dùng component `Chip` (`WPNaS`)** — vì mỗi chip có 2 text: nhãn (`font-ui` 11/500) + số đếm (`font-mono` 9.5). Chip bo `99`, padding `[5, 9]`, `gap: 5`.

Hàng 1:

| Nhãn | Số | Trạng thái |
|---|---|---|
| **Tất cả** | **320** | **đang chọn** — nền `accent`, chữ `#FFFFFF`, số `#D5E1FF` |
| **Nam** | **94** | thường — nền `bg-elev`, viền `border`, chữ `text-dim`, số `text-faint` |
| **Trung** | **98** | thường |
| **Bắc** | **46** | thường |

Hàng 2:

| Nhãn | Số | Trạng thái |
|---|---|---|
| **Đông Bắc** | **32** | thường |
| **Tây Nguyên** | **26** | thường |
| **Tây Bắc** | **24** | thường |

> Kiểm tra tổng: 94 + 98 + 46 + 32 + 26 + 24 = **320**. Backend phải trả về đúng bộ số này.

### 4. Danh sách địa điểm

- `SectionLabel` (`s2W7K`): tiêu đề **"ĐỊA ĐIỂM · VÙNG TRUNG"**, action bên phải **"98 điểm"** (action text bật `enabled: true`).
- **5 hàng** `PlaceRow` (`aLUhg`), frame dọc `gap: 6`, mỗi hàng cao 46:

| # | Tên (`V8uOvf`) | Phụ (`R04jl`) | Sao (`Fonlp`) |
|---|---|---|---|
| 1 | **Cầu Rồng** | Đà Nẵng · Trung | `star` màu **`warn`** (đã yêu thích) |
| 2 | **Phố cổ Hội An** | Quảng Nam · Trung | `star` màu **`warn`** (đã yêu thích) |
| 3 | **Kinh thành Huế** | Thừa Thiên Huế · Trung | `star` màu `text-faint` (chưa) |
| 4 | **Đèo Hải Vân** | Đà Nẵng · Trung | `star` màu `text-faint` (chưa) |
| 5 | **Bãi biển Mỹ Khê** | Đà Nẵng · Trung | `star` màu `text-faint` (chưa) |

> Danh sách trong thiết kế chỉ vẽ 5 hàng — đây là danh sách ảo/cuộn, không phải giới hạn cứng. Section label đang lọc theo vùng "Trung" (98 điểm) dù chip vùng đang là "Tất cả": khi triển khai, tiêu đề section phải bám theo chip vùng đang chọn.

### 5. Tuyến dựng sẵn

- `SectionLabel` (`s2W7K`): tiêu đề **"TUYẾN DỰNG SẴN"**, action **"Xem cả 12"**.
- **2 thẻ** `TourCard` (`b88VRg`), frame dọc `gap: 8`, mỗi thẻ cao 87:

| # | Cờ | Tên | Phụ đề | Meta 1 | Meta 2 | Meta 3 | Trạng thái |
|---|---|---|---|---|---|---|---|
| 1 | 🇻🇳 | **Xuyên Việt đầy đủ** | Mũi Cà Mau → Cột cờ Lũng Cú | **320 điểm** | **3.412 km** | **~85 giờ** | **đang chọn** — nền `#141C2E`, viền `accent`, chevron `accent` |
| 2 | ⛰️ | **Cung Đông – Tây Bắc** | Hà Giang · Lào Cai · Cao Bằng | **56 điểm** | **1.284 km** | **~32 giờ** | thường — nền `bg-elev`, viền `border`, chevron `text-faint` |

> Dấu chấm là **dấu phân cách nghìn kiểu Việt Nam** (3.412 km = 3412 km, 1.284 km = 1284 km). Giữ nguyên định dạng này khi render.

### 6. Nút lưu vị trí

`Button` (`G4TzAe`), `width: fill_container`, padding `[9, 10]`, nền `bg-elev`, viền `border` (biến thể phụ):
- Icon override: `star`, màu **`warn`**, 14×14.
- Nhãn: **"Lưu vị trí hiện tại vào Yêu thích"** (12px / 500 / `text-dim`).

---

## Bản đồ

Vùng bản đồ 1154 × 876. Nền: lưới toạ độ (8 đường dọc + 7 đường ngang), khối `Trung Quốc`, `Lào · Campuchia · Thái`, `Đảo Hải Nam`, khối `Việt Nam` (`#1C2531` nền, `#31414F` viền).

**Lớp dữ liệu vẽ trên bản đồ ở màn này:**
- **135 chấm địa điểm** (ellipse 5×5, màu `#4FC3F7B0`, tức `cyan` mờ) — đại diện cho toàn bộ 320 điểm đang hiển thị.
- **Đường tuyến đã bám đường** (`route`, stroke 2.6, **opacity 0.28**) — bản xem trước mờ của tuyến đang chọn.
- Lớp **glow của tuyến** và **15 marker số thứ tự** (Điểm 1/18/46/77/104/131/152/171/189/214/241/268/286/304/320) đều đang **`enabled: false`** — tức **KHÔNG hiển thị** ở màn Thư viện. Chúng chỉ bật khi tuyến đang chạy (màn 01). Không render chúng ở đây.
- **6 nhãn thành phố** (11px): Mũi Cà Mau, TP. Hồ Chí Minh, Nha Trang, Đà Nẵng, Hà Nội, Cột cờ Lũng Cú.

**Các overlay nổi (tất cả cùng style: nền `#111419E6`, viền `border`, background-blur 18, shadow ngoài y+6 blur 24):**

| Overlay | Vị trí (x, y trong vùng map) | Kích thước | Nội dung |
|---|---|---|---|
| **Công cụ bản đồ** | góc **trên-trái** (20, 20) | 300 × 39 | 3 nút chế độ, bo 12, padding 4, gap 3 |
| **Tuyến đang chạy** | **trên-giữa** (400, 22) | 354 × 31 | pill bo 99 |
| **Tìm nhanh** | góc **trên-phải** (800, 20) | 334 × 37 | ô tìm + phím tắt |
| **Điều khiển bản đồ** | **cạnh phải**, dưới ô Tìm nhanh (1098, 82) | 36 × 156 | cột dọc 5 nút 28×28 |
| **HUD · Chỉ số trực tiếp** | góc **dưới-trái** (20, 706) | 452 × 124 | badge + 4 metric + dòng chân |
| **Chú giải** | góc **dưới-phải** (944, 706) | 190 × 127 | 4 mục |
| **Thước tỉ lệ** | **dưới-giữa** (500, 838) | 154 × 25 | thanh + nhãn |
| **Nguồn bản đồ** | **đáy phải**, text trần (706, 856) | 394 × 11 | dòng attribution |

### Công cụ bản đồ (trên-trái)

| # | Icon | Nhãn | Trạng thái |
|---|---|---|---|
| 1 | `radar` | **"Chấm tuyến"** | **đang chọn** — nền `accent`, chữ `#FFFFFF` 12/600 |
| 2 | `zap` | **"Nhảy tới"** | tắt — nền trong suốt, icon + chữ `text-dim` 12/500 |
| 3 | `gamepad-2` | **"Tự do"** | tắt — nền trong suốt, `text-dim` |

### Tuyến đang chạy (trên-giữa)

`🇻🇳` · **"Xuyên Việt đầy đủ"** (12/600 `text`) · vạch ngăn 1×12 · **"320 địa điểm đang hiển thị"** (font-mono 11, `text-dim`).

### Tìm nhanh (trên-phải)

Icon `search` (15) · placeholder **"Tìm địa điểm ở Việt Nam…"** (12.5, `text-faint`) · badge phím tắt **"Ctrl K"** (font-mono 9.5, nền `bg-elev-2`, bo 5).

### Điều khiển bản đồ (cạnh phải)

Cột dọc 5 nút vuông 28×28, bo 8, icon 15px `text-dim`, từ trên xuống: `plus` (phóng to), `minus` (thu nhỏ), `locate-fixed` (về vị trí hiện tại), `layers` (đổi lớp tile), `ruler` (đo khoảng cách).

### HUD · Chỉ số trực tiếp (dưới-trái)

Padding 16, layout dọc, `gap: 14`.
- **Hàng trên:** badge trạng thái (pill `bg-elev-2`, chấm 6px `text-faint`) chữ **"CHƯA CHẠY"** (9.5 / 700 / letterSpacing 0.8 / `text-dim`); bên phải căn phải **"tuyến đã sẵn sàng"** (font-mono 10.5, `text-faint`).
- **Hàng metric:** 4 × `Metric` (`pcuPy`), `gap: 12` — **tất cả đều ở trạng thái rỗng, giá trị màu `text-faint`**:

| Nhãn | Giá trị vẽ | fontSize override |
|---|---|---|
| **TOẠ ĐỘ** | **"—"** | 13 |
| **TỐC ĐỘ** | **"0.0 km/h"** | 14 |
| **ĐỘ CAO** | **"—"** | 14 |
| **HƯỚNG** | **"—"** | 14 |

- **Dòng chân** (icon `radio` 12px + 3 mục, `text-faint` 10.5, ngăn bằng vạch 1×10): **"Nhiễu GPS 4.0 m"** · **"Độ cao SRTM 30 m"** · **"Nghỉ 20 s/điểm"**.

### Chú giải (dưới-phải)

Tiêu đề **"CHÚ GIẢI"** (11px). 4 mục, chữ 11px `text-dim`:

| Ký hiệu | Nhãn |
|---|---|
| vòng tròn rỗng 8px, viền `live` 2px | **"Điểm đã qua"** |
| vòng tròn rỗng 8px, viền `cyan` 2px | **"Điểm sắp tới"** |
| gạch 14×3 màu `route` | **"Tuyến bám đường"** |
| gạch 14×3 màu `live` | **"Đoạn đã phát"** |

### Thước tỉ lệ (dưới-giữa)

Thanh 114×8 (2 chân + gạch ngang 110×2), nhãn **"0                    200 km"** (chuỗi có khoảng trắng để đẩy "200 km" về cuối; khi code nên dùng flex `space_between` giữa "0" và "200 km").

### Nguồn bản đồ (đáy phải)

Text 11px `text-faint`: **"Ảnh bản đồ © OpenStreetMap  ·  Định tuyến OSRM / FOSSGIS  ·  Độ cao OpenTopoData"**

---

## Thanh hành động

Cao 78, nền `bg-panel`, viền trên `border-soft`, padding ngang 18, `gap: 12`, căn giữa dọc. Từ trái sang phải:

| # | Thành phần | Nhãn / nội dung | Trạng thái như vẽ |
|---|---|---|---|
| 1 | `Button` (`G4TzAe`) icon `play` | **"Chạy tuyến theo map"** | **BẬT — nút chính.** Nền `live`, icon + chữ `#07130D`, 13.5 / 700, padding `[13, 22]` |
| 2 | `Button` (`G4TzAe`) icon `gamepad-2` | **"Chế độ tự do"** | **BẬT — nút phụ.** Nền `bg-elev`, viền `border`, chữ `text-dim` 13.5, padding `[13, 18]` |
| 3 | Vạch ngăn | — | rectangle 1 × 30, màu `border-soft` |
| 4 | `Button` (`G4TzAe`) icon `pause` | **"Tạm dừng"** | **TẮT.** Nền `#14171C`, **`opacity: 0.5`**, icon + chữ `text-faint`, padding `[13, 16]` |
| 5 | `Button` (`G4TzAe`) icon `square` | **"Dừng"** | **TẮT.** Nền `#14171C`, **`opacity: 0.5`**, icon + chữ `text-faint`, padding `[13, 16]` |
| 6 | Khối trạng thái (`fill_container`, padding ngang 10, dọc gap 3) | Dòng 1 (11.5, `text-dim`): **"Chưa kết nối thiết bị — chọn iPhone rồi bấm Chạy. Tuyến 320 điểm đã nạp sẵn."**<br>Dòng 2 (font-mono 10, `#4C5563`): **"WiFi cần iOS 17+ và Python 3.13+ (TLS-PSK)"** | tĩnh |
| 7 | Khối tiến độ (rộng **330**, dọc, gap 7) | Trái: **"TIẾN ĐỘ  0%"** (10.5 / 700 / letterSpacing 0.8, `text-faint`) — Phải: **"ETA —"** (font-mono 11.5)<br>Thanh track 330 × 6, bo 3, nền `bg-elev-2`, **không có phần đã chạy (0%)**<br>Dưới: **"0 / 3.412 km"** (font-mono 10, `text-faint`) | 0% |

> **Mâu thuẫn cần xử lý khi code:** Device Pill ở Title Bar vẽ trạng thái đã kết nối ("iPhone 15 Pro / iOS 18.2 · USB", chấm `live`), nhưng dòng trạng thái ở Action Bar lại ghi "Chưa kết nối thiết bị". Trong app thật, cả hai phải cùng đọc từ một nguồn `device.status()`; dòng trạng thái là chuỗi động, không hard-code.

---

## Cần từ backend

| gọi | tham số | trả về | ghi chú |
|---|---|---|---|
| `library.region_counts()` | — | `{total: 320, regions: [{key, label, count}]}` | Đúng 7 mục: Tất cả 320, Nam 94, Trung 98, Bắc 46, Đông Bắc 32, Tây Nguyên 26, Tây Bắc 24 |
| `library.list_places()` | `query`, `region`, `favourites_only`, `offset`, `limit` | `{items: [{id, name, province, region, lat, lon, favourite}], total}` | Nguồn cho PlaceRow; danh sách ảo, phân trang. Đã có 320 điểm trong core |
| `library.search_places()` | `query`, `limit` | `[{id, name, province, region, score}]` | Dùng chung cho ô tìm ở panel và overlay "Tìm nhanh" (Ctrl+K). Cần xếp hạng có dấu/không dấu |
| `library.toggle_favourite()` | `place_id`, `on` | `{place_id, favourite}` | Icon `star` trên PlaceRow; core đã có favourites |
| `library.save_current_as_favourite()` | `lat`, `lon`, `name?` | `{place_id, name, province, region}` | Nút "Lưu vị trí hiện tại vào Yêu thích". Nếu không truyền `name` phải tự đặt tên → cần reverse geocoding |
| `library.list_tours()` | `limit`, `offset` | `{items: [{id, flag, name, subtitle, point_count, distance_km, duration_h}], total: 12}` | Panel hiển thị 2 thẻ, action "Xem cả 12" mở toàn bộ. `distance_km`/`duration_h` phải là số đã cache |
| `library.tour_summary()` | `tour_id` | `{point_count, distance_km, duration_h}` | Số hiển thị trên TourCard; tính từ OSRM nên **bắt buộc cache**, không tính lúc render |
| `library.select_tour()` | `tour_id` | `{route_id, bbox, waypoints, snapped_polyline}` | Chọn thẻ tuyến → vẽ preview mờ trên map + cập nhật pill "Tuyến đang chạy" |
| `map.viewport_places()` | `bbox`, `zoom`, `region`, `favourites_only` | `[{id, lat, lon}]` | Lớp 135 chấm; phải giảm mật độ (cluster/decimate) theo zoom |
| `map.goto_place()` | `place_id` | `{lat, lon, zoom}` | Nút "Tới" và chọn kết quả tìm nhanh |
| `map.set_tool()` | `tool` ∈ `route_pick` \| `jump` \| `freewalk` | `{tool}` | 3 nút overlay "Chấm tuyến / Nhảy tới / Tự do" |
| `map.pick_point()` | `lat`, `lon` | `{index, waypoint}` | Chỉ khi tool = `route_pick`: click bản đồ thêm waypoint |
| `map.jump_to()` | `lat`, `lon` | `{ok}` | Chỉ khi tool = `jump`: đặt vị trí tức thì lên thiết bị |
| `map.set_tile_layer()` | `layer_id` | `{layer_id}` | Nút `layers` |
| `map.measure()` | `points: [[lat, lon], …]` | `{distance_m, legs}` | Nút `ruler` |
| `map.set_zoom()` | `delta` \| `zoom` | `{zoom, scale_bar_label}` | Nút `plus`/`minus`; trả luôn nhãn thước tỉ lệ ("200 km") |
| `map.recenter_current()` | — | `{lat, lon}` | Nút `locate-fixed` |
| `device.status()` | — | `{connected, name, os_version, transport, state}` | Device Pill ở Title Bar + dòng 1 của Action Bar |
| `engine.state()` | — | `{state, progress_pct, eta_s, distance_done_km, distance_total_km, lat, lon, speed_kmh, altitude_m, heading_deg}` | Đẩy realtime cho HUD + khối tiến độ. Core đã có EngineState |
| `engine.start()` | `route_id` | `{state}` | Nút "Chạy tuyến theo map" |
| `engine.pause()` / `engine.stop()` | — | `{state}` | Điều khiển bật/tắt 2 nút "Tạm dừng"/"Dừng" |
| `freewalk.enter()` | — | `{ok}` | Nút "Chế độ tự do" ở Action Bar và tool "Tự do" trên map |
| `sim.settings_summary()` | — | `{noise_m: 4.0, terrain_source: "SRTM 30 m", rest_s: 20}` | Dòng chân HUD; chỉ đọc, không sửa ở màn này |

---

## Việc mới

Những thứ được vẽ mà **nhân Python hiện tại chưa có**:

1. **Đếm số điểm theo vùng** — 7 con số facet (320/94/98/46/32/26/24) phải là một API tổng hợp; core mới chỉ có danh sách 320 điểm kèm region/province.
2. **Tìm kiếm có xếp hạng, không dấu** — ô tìm ở panel + overlay "Tìm nhanh". Cần index tên/tỉnh, chuẩn hoá dấu tiếng Việt.
3. **Command palette `Ctrl+K`** — overlay "Tìm nhanh" có badge phím tắt; cần đăng ký phím tắt toàn cục trong WebView2 và một lớp overlay tìm kiếm riêng.
4. **Tóm tắt tuyến đã cache (`distance_km` + `duration_h`)** — TourCard hiển thị "3.412 km · ~85 giờ" ngay khi mở danh sách. Tính bằng OSRM cho cả 12 tuyến là quá đắt lúc render → cần bảng cache tóm tắt tuyến, tự tính nền và tự làm mới.
5. **Danh sách ảo (virtual list)** cho 320 điểm trong panel 368px — core trả cả list; UI cần phân trang/cuộn ảo.
6. **"Lưu vị trí hiện tại vào Yêu thích"** — tạo địa điểm mới từ toạ độ đang chạy. Muốn có tên + tỉnh + vùng như các PlaceRow khác thì phải **reverse geocoding** (chưa có trong core).
7. **Chấm tuyến trực tiếp trên bản đồ** (tool `radar` "Chấm tuyến") — chọn waypoint bằng click. Core mới có tuyến dựng sẵn + import GPX/KML/CSV, chưa có editor waypoint tương tác.
8. **"Nhảy tới"** (tool `zap`) — teleport tức thì tới điểm click, tách biệt với playback engine.
9. **Thước đo khoảng cách** (nút `ruler`) — đo ad-hoc giữa các điểm click, không liên quan tuyến.
10. **Chuyển lớp tile** (nút `layers`) — cần danh mục tile + có thể thống kê/quản lý cache tile.
11. **Thước tỉ lệ động + nhãn km theo zoom** — phải tính từ zoom hiện tại.
12. **Nhóm danh sách theo vùng với header động** ("ĐỊA ĐIỂM · VÙNG TRUNG" + "98 điểm") — header đổi theo chip vùng đang chọn.
13. **Menu tràn `ellipsis` ở Panel Header** và **nút `star` lọc yêu thích** — chưa xác định nội dung menu, cần chốt trước khi code.
14. **Màn "Xem cả 12"** — danh sách đầy đủ 12 tuyến (sheet/màn phụ chưa được vẽ ở đây).
15. **Đồng bộ một nguồn trạng thái thiết bị** giữa Device Pill và dòng trạng thái Action Bar (hiện thiết kế đang mâu thuẫn).

---

## Component dùng

Tổng **29 instance** của **8/15** component có sẵn:

| Component | id | Số instance | Ở đâu |
|---|---|---|---|
| `RailItem` | `tems6` | **6** | Rail trái (Thiết bị, Tuyến, Mô phỏng, **Thư viện** = active, Hỗ trợ, Cài đặt) |
| `Button` | `G4TzAe` | **6** | "Tới", "Lưu vị trí hiện tại vào Yêu thích", "Chạy tuyến theo map", "Chế độ tự do", "Tạm dừng", "Dừng" |
| `PlaceRow` | `aLUhg` | **5** | Danh sách địa điểm |
| `Metric` | `pcuPy` | **4** | HUD (TOẠ ĐỘ, TỐC ĐỘ, ĐỘ CAO, HƯỚNG) |
| `Segment` | `d80IXC` | **3** | Segmented Địa điểm / Tuyến / Yêu thích |
| `SectionLabel` | `s2W7K` | **2** | "ĐỊA ĐIỂM · VÙNG TRUNG", "TUYẾN DỰNG SẴN" |
| `TourCard` | `b88VRg` | **2** | Xuyên Việt đầy đủ, Cung Đông – Tây Bắc |
| `Input` | `ZKK3d` | **1** | Ô tìm ở panel |

**Không dùng ở màn này:** `Chip` (`WPNaS`), `Switch` (`I2eZFZ`), `IconButton` (`P1dC9p`), `Slider` (`SObiU`), `Select` (`ZywLL`), `CheckRow` (`B4YjF`), `WaypointRow` (`m16WP`).

**Lưu ý cho implementer:**
- 7 chip vùng và 3 nút công cụ bản đồ và 5 nút zoom **được vẽ thủ công**, không phải instance của `Chip`/`IconButton`. Chip vùng cần thêm slot số đếm (`font-mono` 9.5) mà `Chip` hiện không có — hoặc mở rộng `Chip`, hoặc làm CSS class riêng `.region-chip`.
- **Màn này không có slider nào.**
