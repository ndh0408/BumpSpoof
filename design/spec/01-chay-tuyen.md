# 01 · Chạy tuyến

> ⚠️ **ĐỌC `00-dinh-chinh.md` TRƯỚC.** Bản tổng hợp chín spec phát hiện file
> này có chỗ sai so với code thật (tên API tự đặt, việc "mới" thật ra đã có,
> chuỗi action bar chép nhầm từ màn khác, mặc định lệch). Đính chính ở file đó
> **thắng** mọi thứ viết dưới đây.

> Nguồn: `pencil-new.pen`, frame `X1fJC` — "01 · Chạy tuyến", 1600 × 1000, `fill: bg-root`, layout dọc.
> Bố cục 3 tầng: **Title Bar** (cao 46) → **Body** (cao 876) → **Action Bar** (cao 78).
> Body chia 3 cột cố định: **Rail** 78 · **Panel** 368 · **Map** 1154 (tất cả cao `fill_container`).
>
> Đây là màn hình đang ở trạng thái **đang phát tuyến** (engine `running`). Mọi số dưới đây là giá trị mẫu được vẽ trong thiết kế — implementer copy nguyên văn làm dữ liệu mặc định/placeholder, còn lúc chạy thì lấy từ backend.

---

## Title Bar

Frame `k3gp0`, cao 46, `fill: bg-panel`, viền dưới 1px `border-soft`, padding `[0, 14]`, gap 12, canh giữa theo trục dọc.

| # | Thành phần | Nội dung | Ghi chú |
|---|---|---|---|
| 1 | Brand `K2K3xJ` | logo 28×28 (icon lucide `navigation`, 15px) + "**BumpSpoof**" (Inter 13.5/700, `text`) + badge "2.0.0" (JetBrains Mono 10, `text-faint`, nền `bg-elev-2`, radius 6, padding `[3,7]`) | |
| 2 | Spacer `P1TVI0` | — | đẩy phần còn lại sang phải |
| 3 | Device Pill `stGsz` | chấm 7px `live` · icon `smartphone` 13px · "**iPhone 15 Pro**" (Inter 11.5/600) · "iOS 18.2 · USB" (Mono 10.5, `#7FCBA4`) | nền `live-soft`, viền `#1F4A34`, radius 99, cao 24 |
| 4 | Window `s9GM5r` | 4 icon 15px, gap 14: `settings`, `minus`, `square`, `x` | window chrome tự vẽ (frameless window) |

---

## Panel trái

Frame `xjgOU`, rộng **368**, `fill: bg-panel`, viền phải 1px `border-soft`, layout dọc.
- **Panel Header** `MPhVP`: padding `[14, 20]`, gap 5, viền dưới 1px `border-soft`.
- **Panel Body** `xDjD8`: padding `[18, 20]`, gap **16** giữa các nhóm.

### 0. Header (không có section label)

| Control | Nội dung / mặc định | Ghi chú |
|---|---|---|
| Tiêu đề `w3fcHy` | "**Tuyến**" | Inter 15/700, `text` |
| Icon `undo-2` | — | 15px, `text-faint` — hoàn tác sửa tuyến |
| Icon `redo-2` | — | 15px, `text-faint` — làm lại |
| Icon `ellipsis` | — | 15px, `text-faint` — menu phụ của tuyến |
| Dòng phụ `Cacl2` | "Xuyên Việt đầy đủ · 320 điểm · đã bám đường thật" | Inter 11, `text-faint` |

### 1. Tóm tắt tuyến (card, không có section label)

Card `B3L0N`: `fill: bg-elev`, viền 1px `border`, radius 12, padding 14, gap 12.

Hàng 1 — 3 × **Metric** chia đều (`fill_container`), label Inter 9/700 letterSpacing 1 màu `text-faint`, value JetBrains Mono **13.5**/500 màu `text`:

| Label | Giá trị mặc định |
|---|---|
| QUÃNG ĐƯỜNG | `3.412 km` |
| THỜI GIAN | `~85 g 20′` |
| CHẶNG BIỂN | `1` |

Hàng 2 — icon `database` 12px màu `live` + text "Đã định tuyến & lưu đệm — lần sau mở trong 0,26 s" (Inter 10.5, `text-faint`).

### 2. TUYẾN DỰNG SẴN & ĐÃ LƯU

SectionLabel `qfw9b`: title "**TUYẾN DỰNG SẴN & ĐÃ LƯU**", action bên phải "**12 tuyến**" (màu `accent`).
Gap trong nhóm: 8 giữa label và select, 8 giữa select và hàng nút.

| Control | Label / giá trị mặc định | Range / options |
|---|---|---|
| Select `aa7TK` | `🇻🇳  Xuyên Việt đầy đủ — 320 điểm` | 12 tour dựng sẵn + các tour người dùng đã lưu; placeholder gốc của component là "— Tuyến dựng sẵn —" |
| Button `MDpnW` (primary, `fill_container`) | icon `download` 14px + "**Tải tuyến**" (12px) | nền `accent` |
| Button `h5qD7` (secondary, `fill_container`) | icon `trash-2` 14px + "**Xoá tour**" (12px) | nền `bg-elev`, viền `border`, chữ/icon `text-dim` |

Hai nút cùng hàng, gap 8, mỗi nút 160px.

### 3. TUỲ CHỌN TUYẾN

SectionLabel `u3636R`: title "**TUỲ CHỌN TUYẾN**", action bị tắt (`enabled: false`) — không vẽ link bên phải.

| # | Control | Label | Trạng thái vẽ |
|---|---|---|---|
| 1 | CheckRow `Q7sy9` | "Bám đường thật (OSRM)" | **đã tick** (box `accent`, tick trắng) |
| 2 | Select `eVxy9` | "Đường ô tô" (12.5px, padding `[8,12]`) | options: Đường ô tô / Đi bộ / Xe đạp (profile OSRM) |
| 3 | CheckRow `KUwGm` | "Lặp lại tuyến (nhảy về điểm đầu)" | **chưa tick** (box trong suốt, viền 1.5px `border`, tick ẩn); label màu `text-dim` |
| 4 | CheckRow `f4zIK` | "Đi rồi quay lại (không teleport)" | **đã tick** |

Gap: 22 giữa các dòng (label→row 22, row→row 27 theo bounds; dùng gap 10 + chiều cao row).

### 4. ĐIỂM TRÊN TUYẾN

SectionLabel `qhoBp`: title "**ĐIỂM TRÊN TUYẾN**", action "**Xem tất cả 320**" (màu `accent`).

Dòng gộp `rWmNT`: "⋯ 168 điểm đã đi qua" (Inter 10.5, `text-faint`) — danh sách chỉ hiển thị **cửa sổ 5 waypoint** quanh vị trí hiện tại, phần trước bị gộp lại.

5 × **WaypointRow** (mỗi row cao 41, gap 6, radius 8, padding `[6,8]`; cấu trúc: grip `grip-vertical` 13px → badge số 20×20 tròn → tên (Inter 12/500) + toạ độ (Mono 9.5, `text-faint`) → nút `x` 14px):

| # | Tên | Toạ độ | Trạng thái |
|---|---|---|---|
| 169 | Lăng Cô | `16.26320, 108.07690` | **đã đi qua** — badge `live-soft` / số `live`, tên `text-dim`, nền `bg-elev` |
| 170 | Đèo Hải Vân | `16.19570, 108.12610` | **đã đi qua** — như trên |
| 171 | Đà Nẵng · Cầu Rồng | `16.06342, 108.22083` | **đang tới (current)** — nền `#241D12`, viền `#5C4620`, grip + số màu `route`, badge `#3B2B12`, tên màu `text` |
| 172 | Ngũ Hành Sơn | `16.00360, 108.26350` | **sắp tới** — badge `accent-soft` / số `cyan`, tên `text` |
| 173 | Hội An · Phố cổ | `15.87940, 108.32690` | **sắp tới** — như trên |

Toạ độ luôn 5 chữ số thập phân, dấu chấm.

### 5. Nhập / Xuất / Dán / Xoá (không có section label)

Nhóm `czcbl`: 2 hàng × 2 nút, mỗi nút `fill_container` (160px), gap 8 ngang, gap 8 dọc, padding nút `[9,10]`, chữ 12/500.

| Vị trí | Button | Icon | Style |
|---|---|---|---|
| hàng 1 trái | "Nhập GPX/KML" | `folder-open` 14px | secondary: `bg-elev` + viền `border`, chữ `text-dim` |
| hàng 1 phải | "Xuất GPX" | `save` 14px | secondary |
| hàng 2 trái | "Dán toạ độ" | `clipboard-paste` 14px | secondary |
| hàng 2 phải | "Xoá tuyến" | `trash-2` 14px | **danger**: nền `#1F1416`, viền `#4A2327`, chữ + icon `danger` |

### 6. Lưu tour (không có section label)

Hàng `jr0HI`, cao 33, gap 8:

| Control | Nội dung | Kích thước |
|---|---|---|
| Input `fN1XS` | icon `bookmark` 14px + placeholder "**Tên tour để lưu…**" (12.5px, `text-faint`), nền `bg-root`, viền `border`, radius 9, padding `[9,12]` | 247px (`fill_container`) |
| Button `npQHY` | icon `check` 14px + "**Lưu**" (12.5px), nền `accent`, padding `[9,14]` | 73px |

---

## Bản đồ

Frame `XSi44`, 1154 × 876, `fill: map-water` (`#0B1017`).
Nền tĩnh (không phải overlay): lưới toạ độ `l0luGv` (8 đường dọc + 7 đường ngang, 1px), khối đất láng giềng `#101620` (Trung Quốc, Lào·Campuchia·Thái, đảo Hải Nam), khối Việt Nam `#1C2531` viền `#31414F`.

Lớp tuyến (vẽ theo path, không phải overlay UI):
- `GifR2` **Tuyến · glow** — stroke `#FFB4543D`, dày 9
- `pRcgE` **Tuyến đã bám đường** — stroke `route` (`#FFB454`), dày 2.6
- `Y6SSXG` **Đoạn đã đi** — stroke `live` (`#35D07F`), dày 2.6, đè lên phần đã phát
- 15 marker số 20×20 tròn, Mono 10/600: `1, 18, 46, 77, 104, 131, 152, 171, 189, 214, 241, 268, 286, 304, 320`
  - **1 → 171**: đã qua — nền `#11291E`, viền 1.6px `live`
  - **189 → 320**: sắp tới — nền `#0F2233`, viền 1.6px `cyan`
- 6 nhãn thành phố (Inter 11/600, `#B7C2D0`): Mũi Cà Mau, TP. Hồ Chí Minh, Nha Trang, Đà Nẵng, Hà Nội, Cột cờ Lũng Cú
- Con trỏ vị trí: quầng 52px `#FFB45426` → vòng 30px → chấm 14px `route` viền 2.5px `bg-root`

### Overlay nổi (toạ độ tính trong khung 1154 × 876)

Tất cả overlay dùng nền kính `#111419E6` + viền 1px `border`.

| Overlay | Góc / vị trí | Nội dung |
|---|---|---|
| **Công cụ bản đồ** `DGNfC` | trên-trái, `x:20 y:20`, 300×39, radius 12, padding 4 | 3 tab, radius 9, cao 31: **Chấm tuyến** (`map-pin`, **đang chọn** — nền `accent`, chữ `#FFFFFF`) · **Nhảy tới** (`zap`, nền trong suốt, chữ `text-dim`) · **Tự do** (`gamepad-2`, chữ `text-dim`) |
| **Tuyến đang chạy** `w60NAM` | trên-giữa, `x:400 y:22`, 427×31, radius 99 | "🇻🇳" + "**Xuyên Việt đầy đủ**" (Inter 12) + vạch dọc + "chặng 171/320 · Đèo Hải Vân → Đà Nẵng" (`text-dim`) |
| **Cảnh báo chặng biển** `K1L3Wv` | trên-giữa, ngay dưới pill, `x:376 y:68`, 473×32, radius 10, nền `#2A2113E6` viền `#6B5424` | icon `ship` 14px màu `warn` + "Chặng 96 → 97 vượt biển: OSRM không có đường, đã vẽ tuyến tàu 88 km." (Inter 11.5, `#E8D9A8`) + nút đóng `x` 13px `#8A7A4E` |
| **Tìm nhanh** `i31sFL` | trên-phải, `x:800 y:20`, 334×37, radius 11 (lề phải 20) | icon `search` 15px + "Tìm địa điểm ở Việt Nam…" (12.5, `text-faint`) + phím tắt "**Ctrl K**" (Mono 9.5, nền `bg-elev-2`, radius 5) |
| **Điều khiển bản đồ** `jH1ne` | giữa-phải, `x:1098 y:82`, 36×156, radius 11 (lề phải 20) | 5 nút 28×28 xếp dọc gap 2: `plus`, `minus`, `locate-fixed`, `layers`, `ruler` (icon 15px) |
| **HUD · Chỉ số trực tiếp** `s0jVP` | dưới-trái, `x:20 y:706`, 452×124, radius 14, padding 16, gap 14 | xem bảng dưới |
| **Chú giải** `x0eqd` | dưới-phải, `x:944 y:706`, 190×127, radius 12, padding 14 | tiêu đề "**CHÚ GIẢI**" (Inter 9/700, `text-faint`) + 4 dòng gap 9: ○ viền `live` "Điểm đã qua" · ○ viền `cyan` "Điểm sắp tới" · ▬ `route` "Tuyến bám đường" · ▬ `live` "Đoạn đã phát" |
| **Thước tỉ lệ** `DVzup` | dưới-giữa, `x:500 y:838`, 154×25 | thanh 114×8 + "0                    200 km" (Mono 9.5, `text-faint`) |
| **Nguồn** `eG93V` | dưới-phải, `x:706 y:856` | "Ảnh bản đồ © OpenStreetMap  ·  Định tuyến OSRM / FOSSGIS  ·  Độ cao OpenTopoData" (Inter 9.5, `#4C5563`) |

#### HUD · Chỉ số trực tiếp — chi tiết

| Dòng | Nội dung |
|---|---|
| Trên | chấm 6px `live` + "**ĐANG PHÁT TUYẾN**" (Inter 9.5/700, `live`) · "8 gói/giây · bước 11.9 m" (Mono 10.5, `text-faint`) |
| Giữa | 4 × Metric (label Inter 9/700 ls 1 `text-faint`, value Mono `text`): **TOẠ ĐỘ** `16.06342, 108.22083` (13px) · **TỐC ĐỘ** `38.4 km/h` (14px) · **ĐỘ CAO** `496 m` (14px) · **HƯỚNG** `148°` (14px) |
| Dưới | icon `radio` 12px + "Nhiễu GPS 4.0 m" │ "Độ cao SRTM 30 m" │ "Nghỉ 20 s/điểm" (Inter 10.5, `text-faint`, ngăn bằng vạch 1×10) |

---

## Thanh hành động

Frame `t3CkZ`, cao 78, `fill: bg-panel`, viền trên 1px `border-soft`, padding `[0, 18]`, gap 12, canh giữa dọc.

| # | Thành phần | Nội dung | Trạng thái vẽ |
|---|---|---|---|
| 1 | Button `DWJS7` — **Tạm dừng** | icon `pause` 15px + "Tạm dừng" (13.5) | **enabled, primary** — nền `accent`, padding `[13,20]`, 129×42 |
| 2 | Button `M9RlhJ` — **Dừng** | icon `square` màu `danger` + "Dừng & khôi phục GPS thật" (13.5, `danger`) | **enabled, danger** — nền `#25161A`, viền `#5A2A2E`, 234×42 |
| 3 | Vạch ngăn `l1wLdB` | 1 × 30, màu `border` | |
| 4 | Button `k7MVds` — **Chế độ tự do** | icon `gamepad-2` + "Chế độ tự do" (13.5), cả hai màu `text-dim` | **enabled, secondary** — nền `bg-elev`, viền `border`, 143×42 |
| 5 | Khối trạng thái `actG4` | Dòng 1: "Đã gửi 12.480 gói · 0 lần rớt · mất kết nối sẽ tự nối lại trong 30 phút và đi tiếp đúng chỗ" (Inter 11.5, `text-dim`)<br>Dòng 2: `~/.bumpspoof/logs/bumpspoof.log` (Mono 10, `#4C5563`) | co giãn `fill_container`, padding `[0,10]` |
| 6 | Khối tiến độ `T0WLkT` | rộng 330: "**TIẾN ĐỘ  53%**" (Inter 10.5/700, `text-dim`) ‖ "ETA 04:12:37" (Mono 11.5, `text`)<br>Thanh 330×6 radius 3, nền `bg-elev-2`, fill 175px (**53 %**) gradient `live → route` (dọc, 270°)<br>"1.808 / 3.412 km  ·  còn 1.604 km" (Mono 10, `text-faint`) | |

Không có nút **Chạy** trên màn hình này: engine đang chạy nên nút chính là **Tạm dừng**. Khi `EngineState = paused` nút này đổi sang icon `play` + nhãn "Tiếp tục"; khi `idle` đổi sang "Chạy tuyến" (giá trị mặc định của component `Button`).

---

## Cần từ backend

| gọi | tham số | trả về | ghi chú |
|---|---|---|---|
| `list_tours()` | — | `[{id, name, flag, place_count, is_builtin}]` | 12 tour dựng sẵn + tour đã lưu; đếm đổ vào action "12 tuyến" của SectionLabel |
| `load_tour(tour_id, opts)` | `opts = {snap_osrm: bool, profile: "car"\|"foot"\|"bike", loop: bool, ping_pong: bool}` | `{route_id, waypoints[], distance_km, duration_s, sea_leg_count, from_cache: bool, resolve_ms: float}` | `resolve_ms` đổ vào "lần sau mở trong 0,26 s"; `sea_leg_count` đổ vào metric CHẶNG BIỂN |
| `delete_tour(tour_id)` | | `{ok}` | nút "Xoá tour" — chỉ cho tour do người dùng lưu |
| `save_tour(name, waypoints[])` | | `{tour_id}` | input "Tên tour để lưu…" + nút "Lưu" |
| `get_route_summary(route_id)` | | `{distance_km, duration_s, sea_legs[{from_idx,to_idx,km}], cached}` | 3 metric card + banner chặng biển |
| `get_waypoints(route_id, center_idx, window)` | `window = 5` | `{total, passed_count, items[{idx, name, lat, lon, state}]}` | `state ∈ passed\|current\|upcoming`; `passed_count` đổ vào "⋯ 168 điểm đã đi qua" |
| `list_waypoints_all(route_id)` | | `[{idx, name, lat, lon}]` | cho link "Xem tất cả 320" |
| `add_waypoint(route_id, lat, lon)` | | `{route_id, waypoints[]}` | công cụ "Chấm tuyến" trên bản đồ |
| `remove_waypoint(route_id, idx)` | | `{route_id, waypoints[]}` | nút `x` trên WaypointRow |
| `reorder_waypoint(route_id, from_idx, to_idx)` | | `{route_id, waypoints[]}` | kéo-thả bằng grip |
| `undo_route()` / `redo_route()` | — | `{route_id, waypoints[], can_undo, can_redo}` | icon `undo-2` / `redo-2` ở header panel |
| `clear_route()` | — | `{ok}` | nút "Xoá tuyến" (cần hộp xác nhận) |
| `import_route(path)` | file GPX/KML/CSV | `{route_id, waypoints[], imported_count}` | nút "Nhập GPX/KML" |
| `export_route(route_id, format, path)` | `format = "gpx"\|"kml"\|"csv"` | `{path}` | nút "Xuất GPX" |
| `paste_coords(text)` | chuỗi từ clipboard | `{waypoints[], parsed_count, errors[]}` | nút "Dán toạ độ" |
| `search_places(query, limit)` | | `[{name, province, region, lat, lon}]` | ô "Tìm nhanh" (Ctrl K) trên bản đồ |
| `start_route(route_id, opts)` | | `{ok, state}` | |
| `pause_route()` / `resume_route()` | — | `{state}` | nút "Tạm dừng" |
| `stop_route(restore_real_gps=True)` | | `{state}` | nút "Dừng & khôi phục GPS thật" |
| `enter_freewalk()` | — | `{ok}` | nút "Chế độ tự do" + tab bản đồ "Tự do" |
| `jump_to(lat, lon)` | | `{ok}` | công cụ "Nhảy tới" |
| `subscribe_telemetry()` | — (push/poll) | `{state, lat, lon, speed_kmh, alt_m, heading_deg, leg_idx, leg_total, leg_from, leg_to, packets_sent, packets_dropped, packet_rate_hz, step_m, noise_m, terrain_src, rest_s, progress_pct, done_km, total_km, eta_s}` | nuôi toàn bộ HUD + thanh tiến độ + dòng trạng thái; ~4–8 Hz |
| `get_device_status()` | — | `{connected, model, os_version, transport}` | pill "iPhone 15 Pro · iOS 18.2 · USB" trên title bar |
| `get_map_viewport()` / `set_map_viewport(zoom, center)` | | `{zoom, center, scale_label}` | 5 nút điều khiển bản đồ + thước tỉ lệ "200 km" |
| `set_map_layer(layer_id)` | | `{ok}` | nút `layers` |
| `measure(points[])` | | `{km}` | nút `ruler` |
| `open_log_file()` | — | `{path}` | click `~/.bumpspoof/logs/bumpspoof.log` |
| `window_command(cmd)` | `"settings"\|"minimize"\|"maximize"\|"close"` | `{ok}` | window chrome tự vẽ |

---

## Việc mới

Những thứ được vẽ mà lõi Python **chưa** có:

1. **Undo / redo sửa tuyến** — icon `undo-2` / `redo-2` ở header panel; cần một lịch sử thao tác (thêm/xoá/đổi thứ tự waypoint) với trạng thái bật/tắt.
2. **Kéo-thả đổi thứ tự waypoint** — mỗi WaypointRow có tay nắm `grip-vertical`; cần API `reorder_waypoint` + tính lại đoạn OSRM cho 2 chặng lân cận.
3. **Xoá từng waypoint** — nút `x` trên mỗi row.
4. **Cửa sổ trượt danh sách waypoint** — chỉ render 5 dòng quanh vị trí hiện tại, kèm dòng gộp "⋯ 168 điểm đã đi qua" và link "Xem tất cả 320". Backend phải trả `passed_count` + cửa sổ, không trả cả 320 dòng.
5. **Đếm thời gian nạp từ cache** — "lần sau mở trong 0,26 s" cần đo và lưu `resolve_ms` cho lần hit cache, hiện chưa có.
6. **Xoá tour đã lưu** — nút "Xoá tour" ngay cạnh "Tải tuyến".
7. **Công cụ vẽ trên bản đồ** — 3 chế độ *Chấm tuyến* (click thêm waypoint), *Nhảy tới* (teleport 1 điểm), *Tự do*; cần state machine cho con trỏ bản đồ.
8. **Bộ điều khiển bản đồ** — zoom +/−, `locate-fixed` (bám vị trí hiện tại), `layers` (đổi lớp bản đồ), `ruler` (đo khoảng cách). Cả 4 đều mới.
9. **Thước tỉ lệ động** — "0 … 200 km" phải đổi theo mức zoom.
10. **Ô tìm nhanh trên bản đồ với phím tắt Ctrl K** — command palette tìm 320 địa điểm VN, khác với thư viện địa điểm ở màn 03.
11. **Banner cảnh báo chặng biển có thể đóng** — lõi đã *phát hiện* sea leg, nhưng phần mới là: đưa ra chỉ số chặng nào (`96 → 97`), độ dài tuyến tàu (`88 km`), và trạng thái đã-đóng của banner.
12. **Chú giải bản đồ** — khối 4 dòng, hiện chưa có.
13. **Chỉ số truyền tải trực tiếp** — "8 gói/giây · bước 11.9 m" và "Đã gửi 12.480 gói · 0 lần rớt": cần đếm gói đã gửi/rớt và tần suất thực tế, chưa có trong telemetry hiện tại.
14. **Tiến độ + ETA** — phần trăm, `ETA 04:12:37`, `1.808 / 3.412 km · còn 1.604 km`, thanh gradient `live → route`. Engine có state nhưng chưa xuất bộ số tiến độ này.
15. **Đồng hồ đếm ngược tự nối lại** — câu "mất kết nối sẽ tự nối lại trong 30 phút và đi tiếp đúng chỗ" cần cấu hình timeout reconnect và hiển thị nó.
16. **Nguồn ghi công bản đồ** — dòng attribution OSM / OSRM / OpenTopoData ở góc dưới.
17. **Dán toạ độ từ clipboard** — parser cho text dán vào (khác với import file GPX/KML/CSV đã có).
18. **Menu phụ của tuyến** (`ellipsis`) — nội dung chưa được vẽ, cần chốt trước khi làm.
19. **Title bar tự vẽ + window chrome** — nút settings / minimize / maximize / close và pill thiết bị trực tiếp; app hiện dùng khung cửa sổ mặc định.
20. **Rail điều hướng 6 mục** — chuyển màn hình 01–09, chưa có.
21. **Nhãn thành phố trên bản đồ** — 6 nhãn text vẽ cạnh marker; cần chọn nhãn nào hiển thị theo zoom.

---

## Component dùng

Tổng **37 instance** trên màn hình này, dùng **8 / 15** component có sẵn:

| Component | id | Số instance | Dùng ở đâu |
|---|---|---|---|
| **Button** | `G4TzAe` | **10** | Tải tuyến · Xoá tour · Nhập GPX/KML · Xuất GPX · Dán toạ độ · Xoá tuyến · Lưu · Tạm dừng · Dừng & khôi phục GPS thật · Chế độ tự do |
| **Metric** | `pcuPy` | **7** | 3 trong card tóm tắt (QUÃNG ĐƯỜNG / THỜI GIAN / CHẶNG BIỂN) + 4 trong HUD (TOẠ ĐỘ / TỐC ĐỘ / ĐỘ CAO / HƯỚNG) |
| **Rail Item** | `tems6` | **6** | Thiết bị · **Tuyến (active)** · Mô phỏng · Thư viện · Hỗ trợ · Cài đặt |
| **Waypoint Row** | `m16WP` | **5** | waypoint 169–173 |
| **Check Row** | `B4YjF` | **3** | Bám đường thật (OSRM) · Lặp lại tuyến · Đi rồi quay lại |
| **Section Label** | `s2W7K` | **3** | TUYẾN DỰNG SẴN & ĐÃ LƯU · TUỲ CHỌN TUYẾN · ĐIỂM TRÊN TUYẾN |
| **Select** | `ZywLL` | **2** | Chọn tuyến · Loại đường |
| **Input** | `ZKK3d` | **1** | Tên tour để lưu… |

**Không dùng trên màn hình này:** Chip (`WPNaS`), Switch (`I2eZFZ`), Icon Button (`P1dC9p`), Segment (`d80IXC`), Slider (`SObiU`), Place Row (`aLUhg`), Tour Card (`b88VRg`).

> Lưu ý: các cụm sau **không** dùng component có sẵn mà vẽ tay, cần CSS riêng — 3 tab công cụ bản đồ (`Công cụ bản đồ`), 5 nút điều khiển bản đồ (`Điều khiển bản đồ`), ô Tìm nhanh trên bản đồ, badge "Ctrl K", pill thiết bị ở title bar, pill "Tuyến đang chạy", banner chặng biển, khối chú giải, thước tỉ lệ và thanh tiến độ ở action bar.

---

## Token dùng

`bg-root` `bg-panel` `bg-elev` `bg-elev-2` `border` `border-soft` `text` `text-dim` `text-faint` `accent` `accent-soft` `live` `live-soft` `route` `danger` `warn` `cyan` `map-water` `map-land` · font `font-ui` (Inter), `font-mono` (JetBrains Mono).

Màu vẽ trực tiếp (chưa có token, implementer nên thêm biến cục bộ):
`#111419E6` nền kính overlay · `#25161A`/`#5A2A2E` nút danger nền/viền · `#1F1416`/`#4A2327` nút Xoá tuyến · `#241D12`/`#5C4620`/`#3B2B12` waypoint đang tới · `#2A2113E6`/`#6B5424`/`#E8D9A8`/`#8A7A4E` banner chặng biển · `#0F2233` marker sắp tới · `#11291E` marker đã qua · `#1F4A34`/`#7FCBA4` pill thiết bị · `#B7C2D0` nhãn bản đồ · `#4C5563` chữ mờ nhất · `#101620`/`#1C2531`/`#31414F` khối đất bản đồ · `#FFB4543D` glow tuyến · `#FFB45426` quầng vị trí.
