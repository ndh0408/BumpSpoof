# 02 · Thiết bị & kết nối

> ⚠️ **ĐỌC `00-dinh-chinh.md` TRƯỚC.** Bản tổng hợp chín spec phát hiện file
> này có chỗ sai so với code thật (tên API tự đặt, việc "mới" thật ra đã có,
> chuỗi action bar chép nhầm từ màn khác, mặc định lệch). Đính chính ở file đó
> **thắng** mọi thứ viết dưới đây.

> Nguồn: `pencil-new.pen`, frame `KAmsi` — 1600 × 1000, `clip: true`, nền `bg-root`, layout dọc.
> Bố cục: **Title Bar** (cao 46) → **Body** (cao 876: Rail 78 | Panel 368 | Map 1154) → **Action Bar** (cao 78).
> Trạng thái được vẽ ở màn hình này: iOS + WiFi, **chưa kết nối**, đang dò LAN, tuyến 320 điểm đã nạp nhưng chưa chạy.

---

## Khung chung (giống mọi màn hình, chỉ ghi phần khác biệt)

**Title Bar** (`cfXh7`, cao 46, nền `bg-panel`, viền dưới `border-soft`):
- Brand: logo gradient `#5B8CFF → #35D07F` (icon lucide `navigation`), chữ "BumpSpoof" 13.5/700, badge phiên bản "2.0.0" (mono 10, nền `bg-elev-2`).
- **Device Pill** — trạng thái *đang dò* (khác các màn khác): nền `#2A2113`, viền `#6B5424`, chấm `warn`, icon lucide `wifi` màu `warn`, nhãn **"Đang dò trên WiFi…"** (11.5/600), meta mono **"iOS · chưa nối"** màu `#C9B37A`.
- Window controls: `settings`, `minus`, `square`, `x` (15×15, `text-faint`).

**Rail** (`e33tO`, rộng 78): 6 instance `RailItem` — **Thiết bị** (đang chọn, nền `accent-soft`, icon `smartphone`, chữ `accent`), Tuyến (`route`), Mô phỏng (`sliders-horizontal`), Thư viện (`map-pinned`), Hỗ trợ (`life-buoy`), spacer đẩy xuống, Cài đặt (`settings-2`). 5 mục không chọn dùng `text-faint`.

---

## Panel trái

Frame `vxZXY`: rộng **368**, nền `bg-panel`, viền phải `border-soft`, `clip: true`.
Header padding `[14, 20]`, Body padding `[18, 20]`, gap giữa các nhóm **12**.

### 0. Panel Header (`PiSZC`)
| Thành phần | Nội dung | Ghi chú |
|---|---|---|
| Tiêu đề | **"Thiết bị"** | 15 / 700, letterSpacing −0.2, màu `text` |
| Icon phải | lucide `refresh-cw` 15×15 | `text-faint` — làm mới danh sách |
| Icon phải | lucide `ellipsis` 15×15 | `text-faint` — menu phụ |
| Phụ đề | **"iOS · WiFi · đang dò trên mạng LAN"** | 11, `text-faint`, wrap theo bề rộng |

### 1. NỀN TẢNG (`B7Wap`)
- Nhãn nhóm: **"NỀN TẢNG"** — text thường (KHÔNG phải component SectionLabel), 10 / 700, letterSpacing 1.4, `text-faint`.
- Segmented (`I6Jut`): nền `bg-root`, bo 10, viền `border`, padding 3, gap 3; 2 ô `Segment` chia đều `fill_container`:
  - **"iOS"** — đang chọn, nền `accent`, chữ `#FFFFFF`.
  - **"Android"** — nền trong suốt `#00000000`, chữ `text-dim`.
- Cao 35.

### 2. CÁCH KẾT NỐI (`sRvzM`)
- Nhãn nhóm: **"CÁCH KẾT NỐI"** — cùng style như trên.
- Segmented (`VlaDE`), cùng style, 2 ô:
  - **"USB"** — không chọn, `text-dim`.
  - **"WiFi"** — **đang chọn**, nền `accent`, chữ `#FFFFFF`.

### 3. THIẾT BỊ TÌM THẤY (`v016Jc`)
- SectionLabel (`XmA6l`): Title **"THIẾT BỊ TÌM THẤY"**, Action bên phải **"2 máy"** (màu `accent`, 11 / 500).
- Select (`Er918`): giá trị **"iPhone 15 Pro · 192.168.1.24"** (fontSize override 12.5), chevron-down. Danh sách xổ xuống không được vẽ; số máy trong danh sách = **2** (theo badge).
- **Thẻ thiết bị** (`UFeGS`) — nền `bg-elev`, bo 12, viền `border`, padding 12, gap 10:
  - Hàng 1: ô vuông 34×34 nền `accent-soft` bo 10 chứa icon `smartphone` 17×17 màu `accent`; tên **"iPhone 15 Pro"** (13 / 600); phụ **"iOS 18.2 · 192.168.1.24"** (mono 10.5, `text-faint`); Chip bên phải nền `live-soft`, chấm `live`, nhãn **"Đã ghép đôi"** màu `live`.
  - Đường kẻ `border-soft` cao 1.
  - Hàng 2: **"UDID đã nhớ"** → **"00008130-••••••••••••001C"** (mono 10.5, `text-dim`) — UDID **luôn hiển thị dạng che**, chỉ giữ 8 ký tự đầu và 4 ký tự cuối.
  - Hàng 3: **"Lần cuối thấy"** → **"2 phút trước · mDNS"** (mono 10.5, `text-dim`).

### 4. Nhóm hành động kết nối (`zgcXm`, không có nhãn nhóm)
Ba nút `Button` xếp dọc, gap 8, đều `fill_container`:

| # | Nhãn | Icon | Kiểu | Trạng thái |
|---|---|---|---|---|
| 1 | **"Làm mới thiết bị"** | `refresh-cw` | Primary — nền `accent`, padding `[11,12]` | Bật |
| 2 | **"Bật WiFi cho iPhone này (cắm USB)"** | `wifi` màu `live` | Nền `#12301F`, viền `#2C6B45`, chữ `live` 12.5, padding `[11,12]` | Bật |
| 3 | **"Quét lại kỹ — mDNS bị chặn (~35 s)"** | `radar` 14×14 màu `text-dim` | Nền `bg-elev`, viền `border`, chữ `text-dim` 12 / 500, padding `[9,10]` | Bật |

### 5. SẴN SÀNG CHƯA? (`NFwsX`)
- SectionLabel (`Zs8lK`): Title **"SẴN SÀNG CHƯA?"**, Action **"🩺 Chẩn đoán"** (màu `accent`) — mở màn 06.
- **5 hàng kiểm tra** (gap 9), mỗi hàng: chấm tròn 18×18 bo 9 + chữ 12 màu `text` + meta mono 9.5 màu `text-faint` canh phải:

| # | Nhãn | Icon / nền chấm | Meta |
|---|---|---|---|
| 1 | **"Đã mở khoá & bấm Tin cậy"** | `check` màu `live` / nền `live-soft` | `ok` |
| 2 | **"Developer Mode đang bật"** | `check` màu `live` / nền `live-soft` | `ok` |
| 3 | **"Đã mount Developer Disk Image"** | `check` màu `live` / nền `live-soft` | `iOS 18.2` |
| 4 | **"Python 3.13.2 — WiFi dùng được"** | `check` màu `live` / nền `live-soft` | `TLS-PSK` |
| 5 | **"Tunnel userspace — không cần Admin"** | `shield-check` màu `accent` / nền `accent-soft` | `PyTCP` |

Cả 5 hàng ở màn này đều PASS. Trạng thái WARN/FAIL cần dùng `warn` / `danger` với icon `alert-triangle` / `x` (chưa vẽ ở màn này).

### 6. Hai ghi chú (`VAu9N`, `s9ITG`) — không có nhãn nhóm
Khung bo 10, padding 11, gap 9, chữ 11 màu `text-dim`, lineHeight 1.45:

1. **Note xanh** — nền `#101B2E`, viền `#2C4574`, icon `lightbulb` màu `accent`:
   > "iPhone chỉ quảng bá RemotePairing lên mạng sau khi bật cờ EnableWifiConnections. Cắm USB rồi bấm nút xanh một lần là xong."
2. **Note vàng** — nền `#241E10`, viền `#5C4620`, icon `moon` màu `warn`:
   > "Khoá màn hình khi dùng WiFi: iOS chặn ghép đôi, đo được rớt ở giây 95. Treo qua đêm thì dùng USB — 300/300 gói, 0 rớt."

> **Không có slider, switch, input hay checkbox nào trên panel này.** Toàn bộ điều khiển là 2 segmented, 1 select, 3 nút và 2 icon ở header.

---

## Bản đồ

Frame `csT9V`: `fill_container` × `fill_container` (1154 × 876), nền `map-water`, `layout: none`, `clip: true`.

**Nền tĩnh (không phải overlay):**
- Graticule: 8 đường dọc (x = 90, 240, 390, 540, 690, 840, 990, 1120) + 7 đường ngang (y = 70, 190, 310, 430, 550, 670, 790), mỗi đường 1 px.
- Khối đất: `Trung Quốc`, `Lào · Campuchia · Thái`, `Đảo Hải Nam` (ellipse), `Việt Nam` — màu `map-land`.
- Tuyến: 2 path chồng nhau — glow `#FFB4543D` strokeWidth 9, và **"Tuyến đã bám đường"** màu `route` strokeWidth 2.6, linecap/linejoin round.
- **15 marker điểm dừng**, tất cả ở trạng thái *chưa chạy*: vòng tròn 20×20, nền `#0F2233`, viền `cyan` 1.6, số mono 8.5 màu `cyan`. Số hiển thị: **1, 18, 46, 77, 104, 131, 152, 171, 189, 214, 241, 268, 286, 304, 320**.
- 6 nhãn địa danh, 11 px, màu `#B7C2D0`: **Mũi Cà Mau, TP. Hồ Chí Minh, Nha Trang, Đà Nẵng, Hà Nội, Cột cờ Lũng Cú**.

**Overlay nổi** (toạ độ x/y tính từ góc trên-trái của khung Map; tất cả nền `#111419E6` + `background_blur 18` + shadow `0 6 24 #00000059`, trừ banner):

| Overlay | Vị trí | Nội dung |
|---|---|---|
| **Công cụ bản đồ** (`y5dYN9`) | góc trên-trái, x 20 / y 20, 300 × 39 | 3 tab bo 9, padding `[8,12]`: **"Chấm tuyến"** (đang chọn, nền `accent`, icon `radar`, chữ `#FFFFFF` 12/600) · **"Nhảy tới"** (icon `zap`, `text-dim`) · **"Tự do"** (icon `gamepad-2`, `text-dim`) |
| **Tuyến đang chạy** (`g30g5`) | trên-giữa, x 400 / y 22, pill bo 99 | 🇻🇳 + **"Xuyên Việt đầy đủ"** (12/600) + vạch ngăn + mono **"đã nạp 320 điểm · chưa chạy"** (11, `text-dim`) |
| **Banner quét mạng** (`kyt6F`) | trên-giữa, ngay dưới pill, x 376 / y 68, 558 × 32 | Nền `#101B2EE6`, viền `#2C4574`; icon `ship` màu `warn`; chữ `#BDD0F0` 11.5: **"Đang quét dải 192.168.1.0/24 … 34/254 — router chặn mDNS nên phải dò TCP (~35 giây)."**; nút `x` màu `#5A6C8E` để đóng |
| **Tìm nhanh** (`YmP1Y`) | trên-phải, x 800 / y 20, rộng **334** | icon `search`; placeholder **"Tìm địa điểm ở Việt Nam…"** (12.5, `text-faint`); phím tắt **"Ctrl K"** (mono 9.5 trong ô `bg-elev-2` bo 5) |
| **Điều khiển bản đồ** (`mEPvq`) | cạnh phải, x 1098 / y 82, 36 × 156 | Cột 5 nút 28×28 bo 8, icon 15×15 `text-dim`: `plus`, `minus`, `locate-fixed`, `layers`, `ruler` |
| **HUD · Chỉ số trực tiếp** (`xZ6Ux`) | dưới-trái, x 20 / y 706, rộng **452**, bo 14, padding 16 | Xem bảng dưới |
| **Chú giải** (`Np8gK`) | dưới-phải, x 944 / y 706, rộng **190** | Tiêu đề **"CHÚ GIẢI"**; 4 mục 11 px `text-dim`: **Điểm đã qua** (vòng tròn 8, viền `live`) · **Điểm sắp tới** (vòng tròn 8, viền `cyan`) · **Tuyến bám đường** (vạch 14×2.5 màu `route`) · **Đoạn đã phát** (vạch 14×2.5 màu `live`) |
| **Thước tỉ lệ** (`Jvrgu`) | dưới-giữa, x 500 / y 838 | Vạch dài **110** px + nhãn mono 9.5 **"0                    200 km"** |
| **Nguồn** (`eGj1q`) | dưới, x 706 / y 856, màu `#4C5563` 9.5 | **"Ảnh bản đồ © OpenStreetMap  ·  Định tuyến OSRM / FOSSGIS  ·  Độ cao OpenTopoData"** |

**Chi tiết HUD (`xZ6Ux`)** — trạng thái *chưa chạy*, mọi số liệu là placeholder:

| Phần | Nội dung |
|---|---|
| Badge trạng thái | chấm `text-faint` + **"CHƯA CHẠY"** (9.5 / 700, letterSpacing 0.8, `text-dim`), nền `bg-elev-2` bo 99 |
| Dòng phải | mono 10.5 `text-faint`: **"tuyến đã sẵn sàng"** |
| 4 Metric (gap 12) | **TOẠ ĐỘ** = `—` (13 px) · **TỐC ĐỘ** = `0.0 km/h` (14 px) · **ĐỘ CAO** = `—` (14 px) · **HƯỚNG** = `—` (14 px). Cả 4 giá trị đang màu `text-faint` (mờ vì chưa chạy); khi chạy đổi sang `text`. |
| Chân HUD | icon `radio` + **"Nhiễu GPS 4.0 m"** \| **"Độ cao SRTM 30 m"** \| **"Nghỉ 20 s/điểm"** (10.5, `text-faint`, ngăn bởi vạch 1×10 `border`) |

> Lưu ý cho người dựng: node `kyt6F` vẫn mang tên cũ "Cảnh báo chặng biển" nhưng **nội dung là banner tiến trình quét LAN**. Dựng theo nội dung, không theo tên node.

---

## Thanh hành động

Frame `tjYb8`: cao **78**, nền `bg-panel`, viền trên `border-soft`, padding `[0, 18]`, gap 12, canh giữa theo chiều dọc. Từ trái sang phải:

| # | Nút / khối | Nội dung | Style | Trạng thái vẽ |
|---|---|---|---|---|
| 1 | Button `VvZhd` | icon `play` + **"Chạy tuyến theo map"** | Nền `live`, chữ + icon `#07130D`, 13.5 / 700, padding `[13,22]` | **Bật** (primary) |
| 2 | Button `Mzv6i` | icon `gamepad-2` + **"Chế độ tự do"** | Nền `bg-elev`, viền `border`, chữ `text-dim` 13.5, padding `[13,18]` | **Bật** |
| — | Vạch ngăn | rectangle 1 × 30, `border-soft` | | |
| 3 | Button `yzieY` | icon `pause` + **"Tạm dừng"** | Nền `#14171C`, **opacity 0.5**, chữ + icon `text-faint`, 13.5, padding `[13,16]` | **Tắt (disabled)** |
| 4 | Button `GVaDd` | icon `square` + **"Dừng"** | Nền `#14171C`, **opacity 0.5**, chữ + icon `text-faint`, 13.5, padding `[13,16]` | **Tắt (disabled)** |
| 5 | Khối trạng thái `OiHxi` | `fill_container`, padding `[0,10]`, 2 dòng | Dòng 1 (11.5, `text-dim`): **"Chưa kết nối thiết bị — chọn iPhone rồi bấm Chạy. Tuyến 320 điểm đã nạp sẵn."**<br>Dòng 2 (mono 10, `#4C5563`): **"WiFi cần iOS 17+ và Python 3.13+ (TLS-PSK)"** | — |
| 6 | Khối tiến độ `gCAtm` | rộng **330**, 3 dòng, gap 7 | Trái **"TIẾN ĐỘ  0%"** (10.5 / 700, letterSpacing 0.8) — Phải mono **"ETA —"** (11.5)<br>Track 330 × 6 bo 3 nền `bg-elev-2`, **không có thanh fill nào được vẽ (0 %)**<br>Chân: mono 10 **"0 / 3.412 km"** | — |

---

## Cần từ backend

| gọi | tham số | trả về | ghi chú |
|---|---|---|---|
| `get_platform_state()` | — | `{platform: "ios"\|"android", transport: "usb"\|"wifi"}` | Nạp trạng thái 2 segmented khi mở màn |
| `set_platform(platform)` | `"ios"` \| `"android"` | `{ok, transports_available[]}` | Đổi sang Android phải chuyển sang màn 07 hoặc đổi danh sách transport |
| `set_transport(transport)` | `"usb"` \| `"wifi"` | `{ok, warnings[]}` | Chọn WiFi → hiện phụ đề header "đang dò trên mạng LAN" và bắt đầu discovery |
| `list_devices()` | — | `[{id, name, os_version, ip, udid_masked, paired: bool, last_seen_ts, last_seen_via}]` | Nuôi Select + badge "2 máy" + thẻ thiết bị. `udid_masked` do backend che sẵn, UI không nhận UDID thật |
| `select_device(device_id)` | `device_id` | `{ok, device}` | Ghi nhớ lựa chọn giữa các phiên |
| `refresh_devices()` | — | `{scan_id}` | Nút "Làm mới thiết bị" + icon `refresh-cw` ở header |
| `deep_scan_subnet(cidr?)` | mặc định lấy subnet hiện tại | `{scan_id, cidr, total_hosts, eta_seconds}` | Nút "Quét lại kỹ" — vẽ ra `192.168.1.0/24`, `254`, `~35 giây` |
| `on_scan_progress` (event) | — | `{scan_id, done, total, cidr, method: "mdns"\|"tcp", eta_s}` | Đẩy banner trên bản đồ: "34/254", "router chặn mDNS nên phải dò TCP" |
| `cancel_scan(scan_id)` | `scan_id` | `{ok}` | Nút `x` đóng banner |
| `enable_wifi_pairing(device_id)` | `device_id` (máy đang cắm USB) | `{ok, flag_set: bool, message}` | Nút xanh "Bật WiFi cho iPhone này (cắm USB)" — ghi cờ `EnableWifiConnections` |
| `get_readiness()` | `device_id` | `[{key, label, state: "pass"\|"warn"\|"fail", meta}]` | 5 hàng "SẴN SÀNG CHƯA?" — `meta` là chuỗi ngắn: `ok`, `iOS 18.2`, `TLS-PSK`, `PyTCP` |
| `open_doctor()` | — | — | Action "🩺 Chẩn đoán" → điều hướng màn 06 (dùng doctor sẵn có) |
| `on_connection_state` (event) | — | `{state, label, meta, color}` | Device Pill ở Title Bar: "Đang dò trên WiFi…" / "iOS · chưa nối" |
| `get_active_route()` | — | `{name, flag, point_count, total_km, snapped: bool, status}` | Pill "Xuyên Việt đầy đủ · đã nạp 320 điểm · chưa chạy", "0 / 3.412 km" |
| `get_route_geometry()` | — | `{polyline, waypoints:[{index, lat, lon, name, passed: bool}]}` | Vẽ path + 15 marker + 6 nhãn địa danh |
| `search_place(query, limit)` | chuỗi, limit | `[{name, province, region, lat, lon}]` | Ô "Tìm nhanh" (Ctrl K), tìm trong 320 địa điểm sẵn có |
| `set_map_tool(tool)` | `"draw"` \| `"jump"` \| `"free"` | `{ok}` | 3 tab "Chấm tuyến / Nhảy tới / Tự do" |
| `map_action(action)` | `zoom_in`, `zoom_out`, `recenter`, `cycle_layers`, `measure` | `{ok, state}` | 5 nút cột phải |
| `start_playback()` | — | `{ok, engine_state}` | Nút "Chạy tuyến theo map" |
| `pause_playback()` / `stop_playback()` | — | `{ok, engine_state}` | 2 nút disabled cho tới khi engine ở `running` |
| `enter_free_mode()` | — | `{ok}` | Nút "Chế độ tự do" → màn 05 |
| `on_telemetry` (event) | — | `{lat, lon, speed_kmh, altitude_m, heading_deg, progress_pct, eta_s, done_km, total_km, engine_state}` | HUD + thanh tiến độ + badge "CHƯA CHẠY" |
| `get_sim_summary()` | — | `{noise_sigma_m: 4.0, elevation_source: "SRTM 30 m", rest_s_per_waypoint: 20}` | Dòng chân HUD; chỉ đọc ở màn này, sửa ở màn 04 |

---

## Việc mới

Những thứ được vẽ mà Python core hiện tại **chưa** có:

1. **Tiến trình quét LAN có số đếm** — `34/254` host, tên dải `192.168.1.0/24`, phương pháp dò (`mDNS` bị chặn → fallback TCP) và **ETA `~35 giây`**. Core hiện chỉ dò được/không được, không phát sự kiện tiến trình từng host.
2. **Nút một chạm bật `EnableWifiConnections`** qua USB ("Bật WiFi cho iPhone này"). Hiện phải làm thủ công/ngoài app.
3. **Sổ ghi nhớ thiết bị (device store)** — lưu `udid_masked`, tên, IP cuối, **timestamp "Lần cuối thấy"** và **phương pháp phát hiện** (`mDNS` / TCP), để render "2 phút trước · mDNS". Cần định dạng thời gian tương đối tiếng Việt.
4. **Che UDID ngay ở tầng API** — `00008130-••••••••••••001C`. Core mới chỉ redact trong log, chưa có hàm che cho UI.
5. **Readiness checklist rút gọn 5 mục có meta ngắn** (`ok`, `iOS 18.2`, `TLS-PSK`, `PyTCP`) — khác định dạng PASS/WARN/FAIL của doctor; cần một endpoint riêng, nhẹ, gọi liên tục khi cắm/rút máy.
6. **Kiểm tra phiên bản Python runtime** như một mục readiness ("Python 3.13.2 — WiFi dùng được") và **kiểm tra tunnel userspace không cần quyền Admin** ("PyTCP").
7. **Badge đếm thiết bị "2 máy"** trên nhãn mục, cập nhật realtime theo kết quả dò.
8. **Banner nổi trên bản đồ, đóng được** (`x`) — hệ thống toast/banner cấp màn hình chưa tồn tại.
9. **Ô tìm nhanh địa điểm với phím tắt Ctrl K**, tìm gần đúng trên 320 địa điểm (kèm tỉnh/vùng) và bay tới toạ độ.
10. **Bộ chọn công cụ bản đồ 3 chế độ** (Chấm tuyến / Nhảy tới / Tự do) như một *mode* cấp bản đồ, và **thước đo khoảng cách** (`ruler`) + **đổi lớp bản đồ** (`layers`) + **recenter** (`locate-fixed`).
11. **Thước tỉ lệ động** (110 px ↔ 200 km) và **dòng ghi nguồn bản đồ** — cần theo mức zoom.
12. **Chú giải 4 mục** phân biệt điểm đã qua / sắp tới / tuyến bám đường / đoạn đã phát → engine phải phát ra chỉ số waypoint đã đi qua để marker đổi màu `cyan → live`.
13. **Trạng thái kết nối dạng pill có 3 mức màu** (`live` / `warn` / `danger`) ở Title Bar, cập nhật từ transport layer.
14. **Điều kiện bật/tắt nút** theo `EngineState` được vẽ tường minh: Tạm dừng/Dừng mờ ở `idle`; Chạy mờ khi chưa chọn thiết bị. Cần một `capabilities` map từ engine cho UI.

---

## Component dùng

Tổng **25 instance** trên frame `KAmsi`:

| Component | id | Số instance | Dùng ở đâu |
|---|---|---|---|
| **RailItem** | `tems6` | **6** | Rail trái: Thiết bị (active) · Tuyến · Mô phỏng · Thư viện · Hỗ trợ · Cài đặt |
| **Button** | `G4TzAe` | **7** | Panel: Làm mới thiết bị, Bật WiFi cho iPhone, Quét lại kỹ · Action Bar: Chạy tuyến theo map, Chế độ tự do, Tạm dừng, Dừng |
| **Segment** | `d80IXC` | **4** | 2 segmented: iOS/Android, USB/WiFi |
| **Metric** | `pcuPy` | **4** | HUD: TOẠ ĐỘ, TỐC ĐỘ, ĐỘ CAO, HƯỚNG |
| **SectionLabel** | `s2W7K` | **2** | "THIẾT BỊ TÌM THẤY · 2 máy", "SẴN SÀNG CHƯA? · 🩺 Chẩn đoán" |
| **Select** | `ZywLL` | **1** | Chọn máy |
| **Chip** | `WPNaS` | **1** | "Đã ghép đôi" trong thẻ thiết bị |

**Không dùng ở màn này:** IconButton (`P1dC9p`), Switch (`I2eZFZ`), Slider (`SObiU`), Input (`ZKK3d`), CheckRow (`B4YjF`), PlaceRow (`aLUhg`), WaypointRow (`m16WP`), TourCard (`b88VRg`).

Ba khối vẽ **không** dùng component, phải dựng riêng bằng CSS: **Thẻ thiết bị** (`UFeGS`), **5 hàng readiness** (`PVs7M`…`Fv0oW`), **2 Note** (`VAu9N`, `s9ITG`) — cùng toàn bộ overlay bản đồ.
