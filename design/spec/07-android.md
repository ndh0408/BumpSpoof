# 07 · Android & giả lập

> ⚠️ **ĐỌC `00-dinh-chinh.md` TRƯỚC.** Bản tổng hợp chín spec phát hiện file
> này có chỗ sai so với code thật (tên API tự đặt, việc "mới" thật ra đã có,
> chuỗi action bar chép nhầm từ màn khác, mặc định lệch). Đính chính ở file đó
> **thắng** mọi thứ viết dưới đây.

Frame `e35I4h`, 1600 × 1000. Bố cục 3 tầng:

| Vùng | id | Vị trí (x, y, w, h) |
|---|---|---|
| Title Bar | `GmDbn` | 0, 0, 1600, 46 |
| Body | `spUYY` | 0, 46, 1600, 876 |
| → Rail | `rDBrt` | 0, 0, 78, 876 |
| → Panel trái | `jBp7Z` | 78, 0, 368, 876 |
| → Map | `vXFxI` | 446, 0, 1154, 876 |
| Action Bar | `eXRzN` | 0, 922, 1600, 78 |

### Title bar (`GmDbn`) — giống mọi màn hình, chỉ khác nội dung pill

- Brand: logo icon `navigation` (15px) trong ô 28×28, chữ **BumpSpoof**, badge version **2.0.0** (`bg-elev-2`, radius 6, padding 3/7).
- Device Pill `c2vLNp` (bên phải, w 232, radius 99, fill `live-soft`, stroke `#1F4A34`, padding 5/12, gap 9): chấm 7px `live` + icon `tablet-smartphone` 13px + **"LDPlayer 9"** + meta **"Android 14 · ADB"**.
- Window controls: `settings`, `minus`, `square`, `x` (15px mỗi cái).

### Rail (`rDBrt`) — 6 × RailItem, item đang chọn là **Thiết bị**

| # | icon | label | trạng thái |
|---|---|---|---|
| 1 | `smartphone` | Thiết bị | **active** — fill `accent-soft`, icon + label `accent` |
| 2 | `route` | Tuyến | idle — fill trong suốt, `text-faint` |
| 3 | `sliders-horizontal` | Mô phỏng | idle |
| 4 | `map-pinned` | Thư viện | idle |
| 5 | `life-buoy` | Hỗ trợ | idle |
| — | spacer 492px đẩy item cuối xuống đáy | | |
| 6 | `settings-2` | Cài đặt | idle |

Mỗi item 66 × 56.

---

## Panel trái

Rộng 368. Header `WkcLD` cao 64, body `T9C2eS` cao 812, padding ngang 20, các nhóm cách nhau ~16–18px.

### Header (`WkcLD`)

- Tiêu đề **"Thiết bị"** — 15px / 700 / `text`, letterSpacing −0.2.
- Hai icon-action bên phải, 15px, `text-faint`: `refresh-cw` (`N78Rv`) và `ellipsis` (`MQSzx`).
- Phụ đề **"Android · ADB · không cần root, không cần APK"** — 11px / `text-faint`.

### 1. NỀN TẢNG (`QoSFA`)

- Nhãn nhóm rời (không dùng SectionLabel): text **"NỀN TẢNG"**, 10px / 700 / `text-faint`, letterSpacing 1.4.
- Segmented `Aw4jb` (fill `bg-root`, stroke `border`, radius 10, padding 3, gap 3, `fill_container`), 2 lựa chọn chia đôi:

| Giá trị | Nhãn | Trạng thái vẽ |
|---|---|---|
| `ios` | **iOS** | không chọn — fill trong suốt, label `text-dim` |
| `android` | **Android** | **đang chọn** — fill `accent`, label `#FFFFFF` |

Mặc định: **Android**.

### 2. MÁY ĐANG NỐI (`ZmJnc`)

- SectionLabel: title **"MÁY ĐANG NỐI"**, action bên phải **"1 máy (đã gộp)"** (bật, màu `accent`).
- Select `XWlB2` (ZywLL, `fill_container`, cao 35), giá trị hiển thị **"emulator-5554 · LDPlayer 9"** (fontSize override 12.5). Đây là dropdown chọn thiết bị; danh sách options do backend cấp.
- Thẻ thiết bị `VJ8Vu` (fill `bg-elev`, stroke `border`, radius 12, padding 12, gap 10, cao 117):
  - Hàng đầu: ô 34×34 fill `live-soft` chứa icon `tablet-smartphone` 17px; khối chữ: tên **"Honor OXF-AN00"** (13px/600/`text`) + phụ **"Android 14 · 127.0.0.1:5555"** (10.5px/`text-faint`); Chip bên phải nhãn **"device"** (fill `live-soft`, chấm + chữ màu `live`).
  - Đường kẻ 1px `border`.
  - Hàng key/value 1: **"Quyền mock location"** (11px/`text-faint`) → **"đã cấp cho adb shell"** (10.5px/`live`).
  - Hàng key/value 2: **"Dịch vụ vị trí"** (11px/`text-faint`) → **"đã bật tự động"** (10.5px/`live`).

### 3. CÁCH GỬI VỊ TRÍ (`BaT7f`)

- SectionLabel: title **"CÁCH GỬI VỊ TRÍ"**, action **"tự chọn"** (bật, `accent`) — bấm để quay lại chế độ tự dò.
- 3 thẻ radio loại trừ nhau, mỗi thẻ cao 55, `fill_container`, radius 10, radio là ellipse 14×14 stroke 1.5:

| # | Radio | Tên (12.5px/600/`text`) | Mã lệnh (bên phải tên) | Dòng trạng thái (10.5px) | Style thẻ |
|---|---|---|---|---|---|
| 1 | rỗng, stroke `border` | **Companion APK** | `co.bumpspoof.companion` | **"Không thấy gói — bỏ qua"** — `text-faint` | fill `bg-elev`, stroke `border`, **opacity 0.62** (mờ / không khả dụng) |
| 2 | rỗng, stroke `border` | **Giả lập AOSP** | `adb emu geo fix` | **"Cổng 5554 từ chối — không phải AVD QEMU"** — `text-faint` | fill `bg-elev`, stroke `border`, **opacity 0.62** |
| 3 | **đặc**, fill + stroke `live` | **cmd location** | `Android 10+ · không cần APK` | **"Đang dùng — 15/15 gói tới nơi"** — `live` | fill `#11291E`, stroke `live`, opacity 1 (**đang chọn**) |

Mặc định: **cmd location**.

### 4. PROVIDER ĐÃ ĐỔI (`z6LF1j`)

- SectionLabel: title **"PROVIDER ĐÃ ĐỔI"**, action **"—"** với `enabled: false` (ẩn hẳn phần action).
- Hàng 3 Chip chia đều (`fill_container`, mỗi cái ~105px, fill `live-soft`), tất cả đều ở trạng thái "đã đổi": chấm + chữ màu `live`.
  - **gps** · **network** · **fused**

### 5. Nút thao tác (`iFmVV`)

| # | Component | Nhãn | Icon | Style | Cao |
|---|---|---|---|---|---|
| 1 | Button (G4TzAe) | **"Làm mới thiết bị"** | `refresh-cw` 15px | primary — fill `accent` (mặc định component), `fill_container` | 38 |
| 2 | Button (G4TzAe) | **"Cấp lại quyền mock cho adb shell"** | `shield` 14px, `text-dim` | secondary — fill `bg-elev`, stroke `border`, label 12px/500/`text-dim` | 33 |

### 6. Ghi chú cảnh báo (`dHcNo`)

Hộp fill `#241E10`, stroke `#5C4620`, radius 10, padding 11, gap 9, cao 70.
Icon `triangle-alert` 14px, nội dung nguyên văn:

> "Một số giả lập nhận lệnh qua stdin mà không thực thi — app tự dò và chuyển sang gửi từng gói một (one-shot) nếu shell không "ăn"."

---

## Bản đồ

Nền: lưới graticule (8 đường dọc tại x 90/240/390/540/690/840/990/1120, 7 đường ngang tại y 70/190/310/430/550/670/790), khối đất Trung Quốc · Lào-Campuchia-Thái · đảo Hải Nam, hình Việt Nam (`cuZLI`).

Tuyến: 2 path chồng nhau — glow stroke `#FFB4543D` dày 9, và tuyến chính stroke `route` dày 2.6 (`x1gv7j`).

**15 marker waypoint**, mỗi cái 20×20 radius 10, fill `#0F2233`, stroke `cyan` 1.6, số bên trong màu `cyan`. Không có marker nào ở trạng thái "đã qua" (khớp với trạng thái CHƯA CHẠY). Số hiển thị:
`1, 18, 46, 77, 104, 131, 152, 171, 189, 214, 241, 268, 286, 304, 320`

**6 nhãn địa danh** vẽ cạnh marker: Mũi Cà Mau, TP. Hồ Chí Minh, Nha Trang, Đà Nẵng, Hà Nội, Cột cờ Lũng Cú.

### Các overlay nổi (toạ độ tính từ góc trái-trên của khung map 1154 × 876)

| Overlay | id | Vị trí | Kích thước | Nội dung |
|---|---|---|---|---|
| **Công cụ bản đồ** | `hQeOF` | trái-trên (20, 20) | 300 × 39 | 3 tab: **Chấm tuyến** (đang chọn, fill `accent`, label `#FFFFFF` 12px/600, icon `terminal`¹), **Nhảy tới** (icon `zap`, `text-dim`), **Tự do** (icon `gamepad-2`, `text-dim`) |
| **Tuyến đang chạy** | `OtzVD` | giữa-trên (400, 22) | 387 × 31 | 🇻🇳 + **"Xuyên Việt đầy đủ"** (12px/600) + gạch dọc + **"đã nạp 320 điểm · sẵn sàng chạy"** (11px/`text-dim`) |
| **Tìm nhanh** | `jGtRQ` | phải-trên (800, 20) | 334 × 37 | icon `search` + placeholder **"Tìm địa điểm ở Việt Nam…"** (12.5px/`text-faint`) + phím tắt **"Ctrl K"** (9.5px, nền `bg-elev-2`) |
| **Toast trạng thái** | `yniYB` | dưới hàng trên, giữa (376, 68) | 620 × 32 | nền `#11291EE6`, stroke `#265139`; icon `ship`¹ màu `warn`; text `#A9DCC0` 11.5px: **"cmd location: 15/15 gói tới nơi · gps · network · fused đều đã đổi. Google Maps hiện đúng chấm xanh."**; nút `x` (`#5A6C8E`) đóng toast |
| **Điều khiển bản đồ** | `RoRCK` | mép phải, dọc (1098, 82) | 36 × 156 | 5 nút 28×28 xếp dọc: `plus`, `minus`, `locate-fixed`, `layers`, `ruler` — icon `text-dim` |
| **HUD chỉ số trực tiếp** | `LsZYZ` | trái-dưới (20, 706) | 452 × 124 | xem bảng dưới |
| **Chú giải** | `ewA7i` | phải-dưới (944, 706) | 190 × 127 | tiêu đề **"CHÚ GIẢI"** + 4 dòng |
| **Thước tỉ lệ** | `Dcmep` | giữa-dưới (500, 838) | 154 × 25 | thanh 114px + nhãn **"0                    200 km"** |
| **Nguồn bản đồ** | `cyL5i` | dưới-phải (706, 856) | 394 × 11 | **"Ảnh bản đồ © OpenStreetMap · Định tuyến OSRM / FOSSGIS · Độ cao OpenTopoData"** |

¹ Hai icon này trông như lỗi vẽ trong bản thiết kế: tab "Chấm tuyến" dùng `terminal` (màu `live` trên nền `accent`) và toast Android dùng `ship` + màu `warn` trên nền xanh lá (node vốn tên "Cảnh báo chặng biển", bị tái sử dụng). Khi triển khai nên đổi sang icon phù hợp (`map-pin` / `check-circle`) và màu `live`, đồng thời báo lại designer.

#### HUD (`LsZYZ`), nền `#111419E6`, padding 16

- **Hàng trên**: badge trạng thái (radius 99, nền `bg-elev-2`, chấm 6px `text-faint`) chữ **"CHƯA CHẠY"** (9.5px/700/`text-dim`); bên cạnh **"tuyến đã sẵn sàng"** (10.5px/`text-faint`).
- **Hàng chỉ số**: 4 × Metric, tất cả đang ở giá trị nghỉ, màu `text-faint`:

| Nhãn | Giá trị vẽ |
|---|---|
| TOẠ ĐỘ | **—** (13px) |
| TỐC ĐỘ | **0.0 km/h** (14px) |
| ĐỘ CAO | **—** (14px) |
| HƯỚNG | **—** (14px) |

- **Hàng chân** (10.5px `text-faint`, ngăn bằng gạch dọc `border`): icon `radio` + **"Nhiễu GPS 4.0 m"** · **"Độ cao SRTM 30 m"** · **"Nghỉ 20 s/điểm"**.

#### Chú giải (`ewA7i`) — 4 dòng

| Mẫu | Nhãn |
|---|---|
| vòng tròn 8px rỗng, stroke `live` | **Điểm đã qua** |
| vòng tròn 8px rỗng, stroke `cyan` | **Điểm sắp tới** |
| thanh màu `route` | **Tuyến bám đường** |
| thanh màu `live` | **Đoạn đã phát** |

---

## Thanh hành động

Cao 78, fill `bg-panel`, viền trên `border-soft`. Trái → phải:

| # | Nút | id | Nhãn | Icon | Trạng thái vẽ | Kích thước |
|---|---|---|---|---|---|---|
| 1 | Button primary | `DlnSA` | **"Chạy tuyến theo map"** (13.5px/700, chữ `#07130D`) | `play` `#07130D` | **enabled**, fill `live` | 207 × 42 |
| 2 | Button secondary | `tBk0A` | **"Chế độ tự do"** (13.5px, `text-dim`) | `gamepad-2` `text-dim` | **enabled**, fill `bg-elev` + stroke `border` | 143 × 42 |
| — | Gạch phân cách `BiFYX`, 1 × 30, `border-soft` | | | | | |
| 3 | Button | `VEVBQ` | **"Tạm dừng"** (13.5px, `text-faint`) | `pause` `text-faint` | **disabled** — fill `#14171C`, opacity 0.5 | 121 × 42 |
| 4 | Button | `vqhV2` | **"Dừng"** (13.5px, `text-faint`) | `square` `text-faint` | **disabled** — fill `#14171C`, opacity 0.5 | 91 × 42 |
| 5 | Khối trạng thái `p5VHb` (x 641, w 599, 2 dòng) | | dòng 1 (11.5px/`text-dim`): **"Chưa kết nối thiết bị — chọn iPhone rồi bấm Chạy. Tuyến 320 điểm đã nạp sẵn."**² <br> dòng 2 (10px/`#4C5563`): **"WiFi cần iOS 17+ và Python 3.13+ (TLS-PSK)"**² | | | |
| 6 | Khối tiến độ `FYOe9` (x 1252, w 330) | | **"TIẾN ĐỘ  0%"** (10.5px/700/`text-faint`) — **"ETA —"** (11.5px); thanh 330 × 6 radius 3 nền `bg-elev-2` **không có phần fill (0%)**; chú thích **"0 / 3.412 km"** (10px) | | | |

² Hai dòng này là chữ còn sót từ màn hình iOS (nhắc iPhone / WiFi / iOS 17+) trong khi màn hình đang ở nền tảng Android và thiết bị **đã** kết nối. Implementer phải bind chúng vào state thật, không copy nguyên văn. Với ngữ cảnh màn hình này, chuỗi đúng phải theo dạng: dòng 1 = "Đã nối {device} qua {transport} — bấm Chạy. Tuyến {n} điểm đã nạp sẵn.", dòng 2 = gợi ý riêng cho Android (ví dụ "cmd location cần Android 10+; giả lập cần bật ADB debugging").

---

## Cần từ backend

| gọi | tham số | trả về | ghi chú |
|---|---|---|---|
| `platform.get()` / `platform.set(platform)` | `platform: "ios" \| "android"` | `platform` hiện hành | Nạp/ghi lựa chọn Segmented "NỀN TẢNG"; phải bền qua các lần mở app (settings store) |
| `android.list_devices()` | — | `[{ serial, label, model, android_version, address, transport: "usb"\|"tcp", is_emulator, emulator_brand, merged_from: [serial…] }]`, kèm `merged_count` | Nguồn cho Select "Chọn máy" + action "1 máy (đã gộp)". Backend phải **gộp** các serial trỏ về cùng một máy (USB + `127.0.0.1:5555`) |
| `android.refresh_devices()` | — | như trên | Gắn vào icon `refresh-cw` ở header **và** nút "Làm mới thiết bị" |
| `android.select_device(serial)` | `serial` | `ok` | Ghi nhớ máy đang chọn |
| `android.device_info(serial)` | `serial` | `{ name, android_version, address, adb_state: "device"\|"offline"\|"unauthorized", mock_permission: {granted, holder}, location_services: {enabled, auto_enabled} }` | Đổ vào Thẻ thiết bị: chip trạng thái + 2 hàng key/value |
| `android.grant_mock_permission(serial)` | `serial` | `{ ok, granted, message }` | Nút "Cấp lại quyền mock cho adb shell" |
| `android.probe_transports(serial)` | `serial` | `[{ mode: "companion"\|"emu_geo"\|"cmd_location", available, chosen, package_or_cmd, status_text, tone: "ok"\|"muted" }]` | Ba thẻ radio; `status_text` chính là dòng chữ nhỏ và `tone` quyết định màu `live` / `text-faint` + opacity 0.62 |
| `android.set_transport(serial, mode)` | `mode` như trên, hoặc `"auto"` | `{ chosen }` | Chọn radio; action "tự chọn" của SectionLabel gọi với `"auto"` |
| `android.transport_stats(serial)` | `serial` | `{ sent, acked, window }` → hiển thị "15/15 gói tới nơi" | Cập nhật liên tục khi đang chạy |
| `android.provider_status(serial)` | `serial` | `{ gps: bool, network: bool, fused: bool }` | 3 chip "PROVIDER ĐÃ ĐỔI"; chip nào `false` phải đổi sang màu trung tính |
| `route.current()` | — | `{ name, flag, point_count, total_km, waypoints: [{index, lat, lon, label?, passed}], ready }` | Overlay "Tuyến đang chạy", 15 marker + 6 nhãn địa danh, chú thích "0 / 3.412 km" |
| `engine.state()` | — | `EngineState` + `{ label, sublabel }` | Badge "CHƯA CHẠY" + dòng "tuyến đã sẵn sàng"; quyết định enable/disable 4 nút action bar |
| `engine.start()` / `engine.pause()` / `engine.stop()` | — | `ok` / lỗi | 3 nút action bar |
| `engine.telemetry()` (stream/poll) | — | `{ lat, lon, speed_kmh, altitude_m, heading_deg, progress_pct, eta_s, done_km, total_km, current_index }` | 4 Metric HUD + thanh tiến độ + tô đoạn đã phát trên map |
| `sim.settings()` | — | `{ noise_sigma_m, terrain_source, terrain_res_m, rest_s }` | Hàng chân HUD: "Nhiễu GPS 4.0 m", "Độ cao SRTM 30 m", "Nghỉ 20 s/điểm" |
| `freedrive.enter()` | — | `ok` | Nút "Chế độ tự do" và tab map "Tự do" |
| `map.set_tool(tool)` | `tool: "draw"\|"jump"\|"freedrive"` | `ok` | 3 tab của "Công cụ bản đồ" |
| `map.jump_to(lat, lon)` | toạ độ | `ok` | Tab "Nhảy tới" |
| `places.search(query, limit)` | `query`, `limit` | `[{ id, name, province, region, lat, lon }]` | Ô "Tìm nhanh" + phím tắt Ctrl+K, chạy trên 320 địa điểm sẵn có |
| `map.view()` / `map.set_view(zoom, center, layer)` | `zoom`, `center`, `layer` | `{ zoom, center, layer, scale_label }` | 5 nút zoom/locate/layers/ruler + nhãn thước tỉ lệ "0 … 200 km" |
| `map.measure(points)` | mảng toạ độ | `{ distance_m }` | Nút `ruler` |
| `ui.dismiss_toast(id)` | `id` | `ok` | Nút `x` trên toast |
| `window.settings()` / `window.minimize()` / `window.maximize()` / `window.close()` | — | — | 4 icon title bar |

---

## Việc mới

Những thứ màn hình này vẽ mà lõi Python hiện **chưa** có:

1. **Gộp thiết bị trùng (device de-dup)** — cùng một máy hiện 2 lần trong `adb devices` (serial USB + `127.0.0.1:5555`) phải được gộp thành 1 dòng, và UI phải hiển thị số lượng đã gộp ("1 máy (đã gộp)").
2. **Dò từng phương thức gửi kèm chẩn đoán một dòng** — hiện `doctor` chỉ trả PASS/WARN/FAIL chung. Ở đây cần probe riêng 3 transport và sinh câu giải thích cụ thể: "Không thấy gói — bỏ qua", "Cổng 5554 từ chối — không phải AVD QEMU", "Đang dùng — 15/15 gói tới nơi".
3. **Đếm gói tới nơi (delivery accounting)** — tỉ số `acked/sent` theo cửa sổ trượt, hiển thị "15/15 gói tới nơi" ở cả thẻ radio lẫn toast.
4. **Kiểm tra provider thực sự đã đổi** — đọc lại `gps` / `network` / `fused` từ LocationManager sau khi bơm toạ độ và render 3 chip trạng thái.
5. **Đọc trạng thái quyền mock location + dịch vụ vị trí** và nút **cấp lại quyền cho `adb shell`** bằng một cú bấm (appops / pm grant), kèm phản hồi trong UI.
6. **Tự dò shell "nuốt" stdin và fallback sang one-shot** — hành vi được mô tả trong ghi chú cảnh báo; hiện chưa có cơ chế phát hiện + chuyển chế độ gửi.
7. **Nhận diện & đặt tên giả lập** (LDPlayer 9 / MuMu / AVD) để hiển thị trong pill title bar và trong Select thiết bị.
8. **Chọn nền tảng iOS/Android là state lưu lâu dài** (settings store) chứ không phải cờ chạy một lần.
9. **Thanh công cụ bản đồ 3 chế độ** (Chấm tuyến / Nhảy tới / Tự do) — vẽ tuyến bằng cách click lên map là tương tác mới.
10. **Tìm nhanh có phím tắt Ctrl+K** tra cứu trong 320 địa điểm, kèm dropdown kết quả.
11. **Điều khiển bản đồ**: đổi lớp bản đồ (`layers`), định vị lại (`locate-fixed`), và **thước đo khoảng cách** (`ruler`) — công cụ đo chưa tồn tại.
12. **Thanh tỉ lệ động** ("0 … 200 km") phải tính lại theo mức zoom.
13. **Toast có thể đóng** với hàng đợi thông báo (nút `x`).
14. **Chú giải bản đồ 4 mục** và phân biệt marker "đã qua" (viền `live`) vs "sắp tới" (viền `cyan`) theo `current_index` của engine.
15. **Nút refresh + menu `…` ở header panel** (menu ngữ cảnh của panel thiết bị) chưa có hành vi định nghĩa trong lõi.

---

## Component dùng

Tổng cộng **26 instance**, thuộc 7 trên 15 component:

| Component | id | Số instance | Ở đâu |
|---|---|---|---|
| Rail Item | `tems6` | 6 | Rail: Thiết bị (active) · Tuyến · Mô phỏng · Thư viện · Hỗ trợ · Cài đặt |
| Button | `G4TzAe` | 6 | Panel: Làm mới thiết bị, Cấp lại quyền mock · Action bar: Chạy tuyến theo map, Chế độ tự do, Tạm dừng, Dừng |
| Chip | `WPNaS` | 4 | Thẻ thiết bị: "device" · Provider: gps, network, fused |
| Metric | `pcuPy` | 4 | HUD: TOẠ ĐỘ, TỐC ĐỘ, ĐỘ CAO, HƯỚNG |
| Section Label | `s2W7K` | 3 | MÁY ĐANG NỐI, CÁCH GỬI VỊ TRÍ, PROVIDER ĐÃ ĐỔI |
| Segment | `d80IXC` | 2 | Segmented NỀN TẢNG: iOS, Android |
| Select | `ZywLL` | 1 | Chọn máy |

**Không dùng** trên màn hình này: Switch (`I2eZFZ`), Icon Button (`P1dC9p`), Slider (`SObiU`), Input (`ZKK3d`), Check Row (`B4YjF`), Place Row (`aLUhg`), Waypoint Row (`m16WP`), Tour Card (`b88VRg`).

Lưu ý: các icon-action ở header panel (`refresh-cw`, `ellipsis`), 5 nút điều khiển bản đồ và 4 nút window đều là icon trần chứ **không** phải instance của Icon Button — nhưng khi code nên dùng lại class IconButton đã có cho nhất quán. Ba thẻ radio "CÁCH GỬI VỊ TRÍ" cũng là frame tự vẽ (không phải Check Row), vì Check Row là checkbox còn đây là radio loại trừ.
