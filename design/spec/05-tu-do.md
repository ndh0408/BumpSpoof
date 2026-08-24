# 05 · Chế độ tự do

> ⚠️ **ĐỌC `00-dinh-chinh.md` TRƯỚC.** Bản tổng hợp chín spec phát hiện file
> này có chỗ sai so với code thật (tên API tự đặt, việc "mới" thật ra đã có,
> chuỗi action bar chép nhầm từ màn khác, mặc định lệch). Đính chính ở file đó
> **thắng** mọi thứ viết dưới đây.

> Nguồn: `pencil-new.pen`, frame `ktwWR` — "05 · Chế độ tự do". Khung 1600×1000, 228 node.
> Bố cục dọc: Title Bar 46px · Body 876px · Action Bar 78px.
> Body chia ngang: Rail 78px · Panel 368px · Map 1154px.
>
> Tất cả màu tham chiếu theo token (`accent`, `live`, `route`, `bg-elev`, `text-faint`, …) và
> component tái sử dụng đã có sẵn trong CSS — không mô tả lại nội tại component.

## Khung ngoài (đã có ở mọi màn, chỉ ghi phần khác biệt)

**Title Bar** (`wIEkg`, cao 46)
- Brand: logo icon `navigation` trong ô 28×28, tên **"Chế độ tự do"** (16px/600), badge phiên bản **"2.0.0"**.
- Device Pill (phải, 271×24): chấm màu `warn` 7px · icon `wifi` · **"Đang dò trên WiFi…"** · meta **"iOS · chưa nối"**.
- Window controls: `settings`, `minus`, `square`, `x` (15×15, cách nhau 29px).

**Rail** (`HfyOf`, rộng 78) — 6 instance `RailItem` (66×56), **không mục nào đang active trên màn này**
(tất cả `fill: transparent`, icon + label `text-faint`):

| # | icon | nhãn | vị trí y |
|---|------|------|----------|
| 1 | `smartphone` | Thiết bị | 12 |
| 2 | `route` | Tuyến | 72 |
| 3 | `sliders-horizontal` | Mô phỏng | 132 |
| 4 | `map-pinned` | Thư viện | 192 |
| 5 | `life-buoy` | Hỗ trợ | 252 |
| 6 | `settings-2` | Cài đặt | 808 (ghim đáy, có spacer 1×492 phía trên) |

- ⚠️ **Lệch thiết kế**: màn 01 có "Tuyến" active (`fill: accent-soft`, icon/label `accent`). Màn 05 không có mục nào
  active. Khi dựng, nên để **"Tuyến"** active (chế độ tự do là một chế độ con của Tuyến) — hỏi lại designer nếu cần.

---

## Panel trái

Rộng **368**, nền panel chuẩn. Header cao **64**, Body padding **20** (trên 18), khoảng cách giữa các nhóm **16**.

### Header (`GqXSm`)
- Tiêu đề: **"Chế độ tự do"** — 18px cao dòng, đậm.
- Sub: **"Đứng một chỗ rồi kéo joystick hoặc bấm phím mũi tên"** — 11px, `text-faint`, wrap `fill_container`.
- Hai icon phải (icon trần 15×15, `text-faint`, **không** phải `IconButton`): `crosshair` (`mXUWW`), `ellipsis` (`RYI98`).

### 1. VỊ TRÍ HIỆN TẠI (`QyfPz`)
Card `bg-elev`, viền `border`, bo **12**, padding **14**, gap **10**, cao 137.

| dòng | nội dung | kiểu |
|------|----------|------|
| Nhãn | **"VỊ TRÍ HIỆN TẠI"** | 9px/700, `text-faint`, letter-spacing 1 |
| Giá trị | **"16.06718, 108.22415"** | 17px/500, `font-mono`, `text` |
| Gần | icon `map-pin` 12×12 + **"Gần: Cầu Rồng, Hải Châu, Đà Nẵng"** | 11px, `text-dim` |
| Hàng nút | 2 × `Button` (`G4TzAe`) chia đôi `fill_container`, padding [9,10], nền `bg-elev`, viền `border` | |

- Nút trái: icon `copy` + **"Sao chép"** (12px/500, `text-dim`).
- Nút phải: icon `star` + **"Lưu yêu thích"** (12px/500, `text-dim`).

### 2. TỐC ĐỘ ĐI (`a3yiOQ`)
`SectionLabel` (`s2W7K`) — nhãn **"TỐC ĐỘ ĐI"**, ô value bên phải **bị tắt** (`enabled: false`).

Segmented (`FBsGr`): nền `bg-root`, viền `border`, bo **10**, padding 3, gap 3, cao 34.
4 × `Segment` (`d80IXC`), mỗi cái `fill_container` (78×28), label 11.5px:

| # | nhãn | trạng thái vẽ |
|---|------|----------------|
| 1 | **Đi bộ** | **ĐANG CHỌN** — nền `accent`, chữ `#FFFFFF` |
| 2 | **Xe đạp** | nền trong suốt, chữ `text-dim` |
| 3 | **Xe máy** | nền trong suốt, chữ `text-dim` |
| 4 | **Ô tô** | nền trong suốt, chữ `text-dim` |

Hint (10.5px, `text-faint`, 2 dòng):
**"5 km/h. Joystick kéo càng xa thì đi càng nhanh, tối đa bằng mức đã chọn."**

- Giá trị tốc độ mỗi profile **không vẽ trên màn này**; lấy theo màn 04 · Mô phỏng GPS:
  **Đi bộ 5 · Xe đạp 15 · Xe máy 40 · Ô tô 60 km/h**. Mặc định của màn 05 = **Đi bộ / 5 km/h**.

### 3. NHẢY TỚI (`IswaP`)
`SectionLabel` — nhãn **"NHẢY TỚI"**, ô value tắt.

Hàng ngang (gap tự nhiên, cao 33):
- `Input` (`ZKK3d`) `fill_container` (240×33), padding [9,12], icon dẫn `crosshair` 14×14,
  giá trị hiển thị **"16.06718, 108.22415"** (12px, `text-dim` → tức **placeholder/giá trị mờ**, không phải chữ đã gõ).
- `Button` (`G4TzAe`) 80×33, padding [9,13], icon `zap` + nhãn **"Nhảy"** (12.5px). Nút primary (giữ nguyên fill mặc định của Button).

Hint (10.5px, `text-faint`, 1 dòng):
**"Hoặc chọn công cụ Nhảy tới rồi bấm thẳng lên bản đồ."**

### 4. NHIỄU GPS (`Ucc3p`)
⚠️ Nhóm này **không dùng** `SectionLabel`; là hàng tự dựng: nhãn trái **"NHIỄU GPS"**
(10px/700, `text-faint`, letter-spacing 1.4, `fill_container`) + giá trị phải **"4.0 m"** (12px, `font-mono`, `text`).

`Slider` (`SObiU`) rộng **328**:
- Track 328×4, Fill **65×4**, Knob 14×14 tại **x = 58**.
- ⇒ giá trị **4.0 m** trên thang **0 – 20 m** (65/328 ≈ 19.8% ≈ 4/20). Bước hiển thị 0.1 m.
- Thang 0–20 m suy ra từ slider cùng loại ở màn 01 (fill 65.6/328 = đúng 20%, hint ghi "0 m … nên để 3–6 m").
  **Không có nhãn min/max vẽ trên màn 05** và **không có hint** dưới slider ở màn này.

### 5. PHÍM TẮT (`mQ5Od`)
`SectionLabel` — nhãn **"PHÍM TẮT"**, ô value tắt. **6 hàng**, mỗi hàng cao 19, cách nhau 8.

Mỗi hàng = chip Kbd (frame **rộng cố định 52**, nền `bg-elev-2`, viền `border`, bo 6, chữ 10px `font-mono` `text-dim`)
+ mô tả (11.5px, `text-dim`, `fill_container`):

| # | phím | mô tả |
|---|------|-------|
| 1 | `↑ / W` | **Đi tới** |
| 2 | `↓ / S` | **Lùi lại** |
| 3 | `← →` | **Rẽ trái · rẽ phải** |
| 4 | `Shift` | **Giữ để chạy nhanh ×3** |
| 5 | `Space` | **Đứng lại tại chỗ** |
| 6 | `Ctrl K` | **Tìm địa điểm** |

### 6. Ghi chú (`Q7rUs`, không có heading)
Hộp info: nền `#101B2E`, viền `#2C4574`, bo 10, padding 11, gap 9. Icon `info` 14×14.
Nội dung 2 dòng:
**"Chế độ tự do không cần tuyến. Bấm Dừng để trả lại GPS thật cho máy."**

> Sau hộp này Panel Body còn ~144px trống ở đáy — không có phần tử nào khác.

---

## Bản đồ

Vùng map **1154×876**. Nền là bản đồ đường phố Đà Nẵng (36 ô phố, đại lộ dọc/ngang, Sông Hàn,
Công viên APEC) + 6 nhãn phố: **Đường Bạch Đằng, Đường Trần Phú, Công viên APEC, Sông Hàn, Cầu Rồng, Nguyễn Văn Linh**.

### Marker vị trí (không phải overlay nổi, vẽ trên lớp bản đồ)
- **Vệt đã đi bộ** (`tlpQF`): polyline dọc, nét `#35D07FA0` (tông `live`), dày 3, đầu/nối bo tròn, cao 400px.
- **Vòng chính xác** (`DYHml`): ellipse 104×104, nền `#5B8CFF1F`, viền `#5B8CFF44` — bán kính độ chính xác GPS.
- **Nón hướng** (`rkpwt`): path 92×70, `#5B8CFF3D`, chỉ hướng **lên (Bắc)**.
- **Chấm vị trí** (`wNTEN`): ellipse 18×18, nền `accent`, viền trắng 2.5px.

### Overlay nổi trên màn này (toạ độ tính trong vùng map)

Tất cả overlay dùng chung style: nền `#111419E6`, viền `border`, `background_blur 18`, shadow `0 6 24 #00000059`.

| # | overlay | góc / vị trí | kích thước |
|---|---------|--------------|------------|
| 1 | **Công cụ bản đồ** (`s5x8FO`) | trên–trái, x 20 / y 20 | 300×39, bo 12, padding 4, gap 3 |
| 2 | **Tuyến đang chạy** (`Zra4E`) | trên–giữa, x 400 / y 22 | 453×31, bo 99 (pill), padding [8,14] |
| 3 | **Banner hướng dẫn phím** (`xJ9e8`) | trên–giữa, ngay dưới pill, x 376 / y 68 | 503×32, bo 10, nền `#101B2EE6`, viền `#2C4574` |
| 4 | **Tìm nhanh** (`jS725`) | trên–phải, x 800 / y 20 (cách phải 20) | 334×37, bo 11, padding [10,13] |
| 5 | **Điều khiển bản đồ** (`DwnnB`) | phải, x 1098 / y 82 (cách phải 20) | 36×156, bo 11, padding 4, gap 2 |
| 6 | **Joystick** (`D77Dt`) | dưới–phải, x 894 / y 566 (cách phải 20, cách đáy 40) | 240×270, bo 18, padding 16, gap 12 |
| 7 | **HUD chỉ số trực tiếp** (`cZc13`) | dưới–trái, x 20 / y 706 (cách đáy 46) | 452×124, bo 14, padding 16, gap 14 |
| 8 | **Thước tỉ lệ** (`Bhbod`) | dưới–giữa, x 500 / y 838 | 149×25, **không** nền nổi |
| 9 | **Nguồn bản đồ** (`OCDJQ`) | dưới–phải, x 706 / y 856 | text 394×11, `#4C5563`, 9.5px |

#### 1. Công cụ bản đồ — 3 chế độ con trỏ (loại trừ lẫn nhau)
Mỗi tool là frame bo 9, cao 31, icon 14×14 + label 12.5px.

| tool | icon | nhãn | trạng thái vẽ |
|------|------|------|----------------|
| Chấm tuyến | `keyboard` ⚠️ | **Chấm tuyến** | nền trong suốt, label `text-dim`, **icon lại là `accent`** |
| Nhảy tới | `zap` | **Nhảy tới** | nền trong suốt, icon + label `text-dim` |
| Tự do | `gamepad-2` | **Tự do** | **ĐANG CHỌN** — nền `accent`, icon + label `#FFFFFF` |

- ⚠️ **Lệch thiết kế**: ở màn 01 tool "Chấm tuyến" dùng icon **`map-pin`**. Trên màn 05 nó bị đặt thành `keyboard`
  và icon vẫn tô `accent` dù tool không active. Khi dựng: dùng **`map-pin` + `text-dim`**.

#### 2. Pill "Tuyến đang chạy"
`🕹` (13px) · **"Xuyên Việt đầy đủ"** (12px/600, `text`) · vạch ngăn 1×12 (`border`) ·
**"Đà Nẵng · Đường Bạch Đằng · đi bộ 1.284 m"** (11px, `font-mono`, `text-dim`).

- Ghi chú: màn 01 pill hiển thị `🇻🇳` + tên tour + "chặng 171/320 · …". Ở chế độ tự do cờ đổi thành `🕹`
  và phần chặng đổi thành **tỉnh · tên đường · phương tiện + quãng đường đã đi tự do**.

#### 3. Banner hướng dẫn phím
Icon `ship` màu `warn` ⚠️ + text `#BDD0F0`:
**"Dùng ← ↑ → ↓ hoặc WASD để đi · giữ Shift để chạy nhanh · Space để đứng lại."**
Nút đóng `x` 13×13, `#5A6C8E`, ở mép phải.

- ⚠️ **Lệch thiết kế**: node tên "Cảnh báo chặng biển" và icon `ship` là di sản từ màn khác. Nội dung là hướng dẫn phím
  → nên dùng icon **`keyboard`** (hoặc `info`). Banner có nút đóng ⇒ **dismissible**, chỉ hiện lần đầu vào chế độ tự do.

#### 4. Tìm nhanh
Icon `search` 15×15 + placeholder **"Tìm địa điểm ở Việt Nam…"** (15px hộp text, `text-dim`) +
chip Kbd **"Ctrl K"** (nền `bg-elev-2`, bo 5, padding [2,6], 47×17).

#### 5. Điều khiển bản đồ (dọc, 5 nút 28×28, icon 15×15)
`plus` → `minus` → `locate-fixed` → `layers` → `ruler`.

#### 6. Joystick (`D77Dt`)
- Tiêu đề: **"ĐI BỘ TỰ DO"** (9.5px/700, `text-faint`, letter-spacing 1.2) — chữ này **đổi theo profile đang chọn**.
- Pad 190×190: nền ellipse `#0C1219` viền `border`; vành trong ellipse 146×146 viền `#212A38` (mép giới hạn kéo).
- 4 mũi chevron 16×16 tại 4 hướng: `chevron-up` (trên), `chevron-right` (phải), `chevron-down` (dưới), `chevron-left` (trái).
- **Vệt kéo** (`DZorY`): ellipse 58×110 mờ `#5B8CFF14`, nối từ tâm pad lên tới núm.
- **Núm** (`XIqau`): 58×58, bo 29, nền `accent`, viền `#93B4FF`, icon `move` 20×20 ở giữa.
  Vị trí vẽ: x 66 / y 40 trong pad ⇒ tâm núm (95, 69), lệch **26px lên trên** so với tâm pad (95, 95)
  ⇒ đang đẩy **hướng Bắc**, độ lớn ≈ 26/66 của tầm kéo tối đa (tầm tối đa = bán kính pad 95 − bán kính núm 29 = **66px**).
- Hint dưới pad: **"← ↑ → ↓  ·  WASD  ·  Shift để chạy"** (10.5px, `text-faint`).

#### 7. HUD chỉ số trực tiếp (`cZc13`) — 3 hàng
**Hàng trên** (cao 19):
- Badge live (`d7XLx`, nền `#1B2540`, bo 99, padding [4,9]): chấm `accent` 6px + **"TỰ DO · ĐANG ĐI BỘ"** (9.5px/700, `accent`, ls 0.8).
- Bên phải: **"4 gói/giây · bước 0.4 m"** (10.5px, `font-mono`, `text-faint`, `fill_container`).

**Hàng giữa** — 4 × `Metric` (`pcuPy`), gap 12:

| nhãn | giá trị vẽ | cỡ chữ giá trị |
|------|-----------|----------------|
| TOẠ ĐỘ | **16.06718, 108.22415** | 13 |
| TỐC ĐỘ | **5.0 km/h** | 14 |
| ĐỘ CAO | **7 m** | 14 |
| HƯỚNG | **0° Bắc** | 14 |

**Hàng dưới** (cao 13), phân cách bằng vạch 1×10 `border`:
- icon `radio` 12×12 + **"Nhiễu GPS 4.0 m"**
- **"Độ cao SRTM 30 m"**
- **"Nghỉ 20 s/điểm"**

- ⚠️ **"Nghỉ 20 s/điểm"** là chỉ số của chế độ chạy tuyến (nghỉ tại waypoint). Ở chế độ tự do không có waypoint
  → nên **ẩn mục này** hoặc thay bằng chỉ số hợp lý (ví dụ "Đã đi 1.284 m"). Xác nhận với designer.

#### 8. Thước tỉ lệ
Bar 114×8 + nhãn **"0                    200 m"** (9.5px, `font-mono`, `text-faint`).

#### 9. Nguồn bản đồ
**"Ảnh bản đồ © OpenStreetMap  ·  Định tuyến OSRM / FOSSGIS  ·  Độ cao OpenTopoData"**

---

## Thanh hành động

Cao **78**, các phần tử từ trái sang phải:

| # | phần tử | nội dung | trạng thái vẽ |
|---|---------|----------|----------------|
| 1 | `Button` **Dừng** (`XMND9`) | icon `square` + **"Dừng & khôi phục GPS thật"** (13.5px) | **BẬT** (danger) — nền `#25161A`, viền `#5A2A2E`, icon + chữ `danger`. 238×42, padding [13,20], x 18 |
| 2 | `Button` **Chuyển chế độ** (`t3uQ3`) | icon `route` + **"Chuyển sang chạy tuyến"** (13.5px) | **BẬT** (secondary) — nền `bg-elev`, viền `border`, icon + chữ `text-dim`. 221×42, padding [13,18], x 268 |
| 3 | Khối trạng thái (`dCFY6`), x 501, rộng 929 | dòng 1: **"Đang đi bộ tự do quanh Đà Nẵng · nhiễu GPS 4.0 m · độ cao lấy theo địa hình"**<br>dòng 2: **"iPhone 15 Pro · USB · 0 lần rớt"** | chỉ đọc |
| 4 | 2 × `Metric` (`pcuPy`), x 1442 | **ĐÃ ĐI → "1.284 m"** · **THỜI GIAN → "15:24"** (giá trị 14px) | chỉ đọc |

- Trên màn này **không có nút "Chạy"/"Tạm dừng"** — engine đã ở trạng thái chạy tự do, nên hành động chính là **Dừng**.
- ⚠️ Dòng 2 ghi **"USB"** trong khi Device Pill ở Title Bar ghi **"Đang dò trên WiFi… / iOS · chưa nối"** — mâu thuẫn
  trạng thái kết nối. Hai chỗ phải bind cùng một nguồn `device.status()`.

---

## Cần từ backend

| gọi | tham số | trả về | ghi chú |
|-----|---------|--------|---------|
| `freemode.start` | `profile` (`walk`\|`bike`\|`moto`\|`car`), `noise_sigma_m` (float), `lat`, `lon` | `{ok, session_id, state}` | **MỚI** — đưa EngineState sang chế độ tự do (không cần tuyến). Bắt đầu từ vị trí hiện tại của thiết bị hoặc điểm cuối lần trước |
| `freemode.set_vector` | `heading_deg` (0–360), `throttle` (0.0–1.0), `boost` (bool = Shift) | `{lat, lon, speed_kmh, heading_deg, elevation_m, distance_m}` | **MỚI** — gọi ~4 lần/giây khi joystick/phím đang giữ. `throttle` = tỉ lệ kéo núm trên tầm 66px. `boost` nhân ×3 |
| `freemode.stop_moving` | — | `{ok}` | **MỚI** — Space / nhả joystick: đứng yên nhưng vẫn giữ phiên (vẫn phát toạ độ) |
| `freemode.set_profile` | `profile` | `{max_speed_kmh}` | Đi bộ 5 · Xe đạp 15 · Xe máy 40 · Ô tô 60 km/h |
| `freemode.set_noise` | `sigma_m` (0.0–20.0, bước 0.1) | `{ok}` | Đổi sigma của bộ nhiễu correlated random walk đang chạy |
| `freemode.jump_to` | `lat`, `lon` | `{ok, lat, lon, elevation_m}` | **MỚI** — nút "Nhảy" + tool "Nhảy tới" click lên map. Cần validate chuỗi `"lat, lon"` người dùng gõ |
| `freemode.stop` | — | `{ok, state:"idle"}` | Nút "Dừng & khôi phục GPS thật" — có sẵn qua engine stop |
| `mode.switch` | `target` (`"route"`) | `{ok, screen}` | **MỚI** — "Chuyển sang chạy tuyến" mà không phải dừng phiên |
| `engine.telemetry` (stream/poll 4 Hz) | — | `{state, lat, lon, speed_kmh, heading_deg, heading_label, elevation_m, elevation_source, noise_m, packets_per_sec, step_m, distance_m, elapsed}` | Nuôi HUD, pill, thanh hành động. `heading_label` = "Bắc/Đông Bắc/…" |
| `engine.track` | `since_index` (int) | `[[lat,lon], …]` | **MỚI** — breadcrumb polyline "Đường đã đi bộ" vẽ dần trên map |
| `geo.reverse` | `lat`, `lon` | `{place, ward, district, province, label}` | **MỚI** — dòng "Gần: Cầu Rồng, Hải Châu, Đà Nẵng". Cần cache + debounce (chỉ gọi khi dịch > ~50 m) |
| `elevation.at` | `lat`, `lon` | `{elevation_m, source}` | Đã có (OpenTopoData → Open-Elevation). Nhãn "Độ cao SRTM 30 m" lấy từ `source` |
| `places.search` | `query`, `limit` | `[{id, name, province, region, lat, lon}]` | Đã có (320 địa điểm). Dùng cho Ctrl K + ô "Tìm nhanh" |
| `favourites.add` | `lat`, `lon`, `label` | `{id}` | Đã có — nút "Lưu yêu thích" |
| `clipboard.write` | `text` | `{ok}` | Nút "Sao chép" — ghi `"16.06718, 108.22415"` |
| `device.status` | — | `{platform, model, transport, connected, state_label, drop_count}` | Nuôi Device Pill (Title Bar) **và** dòng 2 thanh hành động — cùng một nguồn |
| `map.set_layer` | `layer` (`street`\|`satellite`\|`terrain`) | `{ok}` | **MỚI** — nút `layers` |
| `map.measure` | `points: [[lat,lon], …]` | `{distance_m}` | **MỚI** — nút `ruler` |
| `settings.get` / `settings.set` | `key`, `value` | giá trị | **MỚI** — nhớ profile, sigma nhiễu, tool đang chọn, vị trí cuối, cờ đã đóng banner |

---

## Việc mới

Những thứ được vẽ mà **Python core hiện tại chưa làm**:

1. **Chế độ tự do (free-roam) trong engine.** Toàn bộ engine hiện phát lại một tuyến đã tính sẵn. Cần thêm một
   mode điều khiển theo **vector (heading + throttle)** theo thời gian thực, tích hợp vào EngineState hiện có
   (nhánh mới bên cạnh `running`, hoặc `EngineState.free`).
2. **Joystick analog.** Kéo núm trong bán kính **66px**; hướng núm → `heading_deg`, độ dài kéo → `throttle` 0–1,
   tốc độ = `throttle × max_speed(profile)`. Cần vẽ vệt kéo và snap núm về tâm khi nhả.
3. **Điều khiển bằng bàn phím toàn cửa sổ.** ↑/W đi tới, ↓/S lùi, ←/→ xoay hướng, giữ Shift ×3, Space đứng lại,
   Ctrl K mở tìm kiếm. Cần hook keydown/keyup ở tầng WebView và chống lặp phím.
4. **Reverse geocoding.** "Gần: Cầu Rồng, Hải Châu, Đà Nẵng" — core chỉ có 320 địa điểm cố định, chưa tra ngược từ
   toạ độ tuỳ ý. Cần nguồn (Nominatim/Photon) + cache đĩa + fallback "điểm gần nhất trong 320 điểm" khi offline.
5. **Nhảy tới toạ độ.** Ô nhập `"lat, lon"` + parse/validate, và tool con trỏ "Nhảy tới" bấm thẳng lên bản đồ
   (map click → lat/lon).
6. **3 chế độ con trỏ bản đồ** (Chấm tuyến / Nhảy tới / Tự do) loại trừ lẫn nhau, đổi hành vi click của map.
7. **Breadcrumb tự do.** Vệt "Đường đã đi bộ" tự bồi theo thời gian thực (không có tuyến tính trước), cùng
   **vòng bán kính chính xác** và **nón hướng** quanh chấm vị trí.
8. **Chỉ số nhịp phát.** "4 gói/giây · bước 0.4 m" — core chưa expose tần số gói và bước dịch chuyển mỗi tick.
9. **Quãng đường & đồng hồ tích luỹ cho chế độ tự do** ("ĐÃ ĐI 1.284 m", "THỜI GIAN 15:24") — tính dồn từ các
   bước tự do chứ không đọc từ độ dài tuyến.
10. **Sao chép toạ độ vào clipboard** (nút "Sao chép").
11. **Chuyển chế độ nóng** ("Chuyển sang chạy tuyến") mà không phải `stop` rồi `start` lại transport.
12. **Command palette Ctrl K** tìm địa điểm, dùng chung với ô "Tìm nhanh" trên map.
13. **Chuyển lớp bản đồ (`layers`) và thước đo khoảng cách (`ruler`)** trên cụm điều khiển bản đồ.
14. **Kho cài đặt bền vững** (`settings.get/set`): nhớ profile, sigma nhiễu, tool đang chọn, vị trí cuối,
    và cờ "đã đóng banner hướng dẫn phím".
15. **Banner hướng dẫn có thể đóng** — cần lưu trạng thái đã đóng để không hiện lại.

---

## Component dùng

Tổng **26 instance** của **7 / 15** component tái sử dụng (frame có 228 node).

| component | id | số instance | dùng ở đâu |
|-----------|-----|------------|-----------|
| RailItem | `tems6` | **6** | Rail trái (Thiết bị, Tuyến, Mô phỏng, Thư viện, Hỗ trợ, Cài đặt) |
| Metric | `pcuPy` | **6** | HUD 4 (TOẠ ĐỘ, TỐC ĐỘ, ĐỘ CAO, HƯỚNG) + thanh hành động 2 (ĐÃ ĐI, THỜI GIAN) |
| Button | `G4TzAe` | **5** | Sao chép, Lưu yêu thích, Nhảy, Dừng & khôi phục GPS thật, Chuyển sang chạy tuyến |
| Segment | `d80IXC` | **4** | Đi bộ / Xe đạp / Xe máy / Ô tô |
| SectionLabel | `s2W7K` | **3** | TỐC ĐỘ ĐI, NHẢY TỚI, PHÍM TẮT |
| Input | `ZKK3d` | **1** | Ô toạ độ "Nhảy tới" |
| Slider | `SObiU` | **1** | Nhiễu GPS |

**Không dùng trên màn này:** `WPNaS` Chip · `I2eZFZ` Switch · `P1dC9p` IconButton · `B4YjF` CheckRow ·
`aLUhg` PlaceRow · `m16WP` WaypointRow · `b88VRg` TourCard.

Các phần tử sau **được dựng tay** (không phải component) — cân nhắc chuẩn hoá khi code:
- Hàng "NHIỄU GPS + 4.0 m" (đáng lẽ dùng `SectionLabel` với ô value bật, vì `s2W7K` có sẵn slot value `tkEtv`).
- 6 chip Kbd trong PHÍM TẮT + chip "Ctrl K" trong ô Tìm nhanh (nên tách thành component `Kbd`).
- 3 nút tool bản đồ, 5 nút điều khiển bản đồ (đáng lẽ dùng `IconButton` `P1dC9p`).
- 2 icon `crosshair` / `ellipsis` ở Panel Header (đáng lẽ dùng `IconButton`).
