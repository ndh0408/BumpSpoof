# 04 · Mô phỏng GPS

> ⚠️ **ĐỌC `00-dinh-chinh.md` TRƯỚC.** Bản tổng hợp chín spec phát hiện file
> này có chỗ sai so với code thật (tên API tự đặt, việc "mới" thật ra đã có,
> chuỗi action bar chép nhầm từ màn khác, mặc định lệch). Đính chính ở file đó
> **thắng** mọi thứ viết dưới đây.

> **Frame gốc:** `q2YNLU` — 1600×1000, `clip: true`, nền `bg-root`, `layout: vertical`.
> Màn này dùng **bố cục 3 vùng chuẩn** giống 01–07:
>
> | Vùng | id | Kích thước | Nền |
> |---|---|---|---|
> | Title Bar | `kkc8S` | 1600×46 | `bg-panel` |
> | Body | `Brg6t` | 1600×876 | — |
> | ├ Rail | `Jxl1W` | 78×876, x=0 | `bg-panel` |
> | ├ Panel | `daNFZ` | 368×876, x=78 | `bg-panel`, viền phải `border-soft` 1px |
> | └ Map | `iFcnt` | 1154×876, x=446 | bản đồ (xem mục Bản đồ) |
> | Action Bar | `u0eRF` | 1600×78, y=922 | `bg-panel` |
>
> **Rail (`Jxl1W`)** — 6 instance `RailItem`, mỗi cái 66×56, gap 4, bắt đầu y=12:
> `Thiết bị` (smartphone), `Tuyến` (route), **`Mô phỏng` (sliders-horizontal) = ĐANG CHỌN**
> (nền `accent-soft`, icon + chữ `accent`), `Thư viện` (map-pinned), `Hỗ trợ` (life-buoy),
> spacer 1×492, rồi `Cài đặt` (settings-2) ghim đáy (y=808). Các mục không chọn: nền
> `#00000000`, icon + chữ `text-faint`.
>
> **Title Bar (`kkc8S`)** — brand `BumpSpoof` + badge `2.0.0`; pill thiết bị `FmIgo`
> (nền `#2A2113`, chấm `warn`, icon lucide `wifi` `warn`, nhãn **`Đang dò trên WiFi…`**
> fill `text`, meta **`iOS · chưa nối`** fill `#C9B37A`); 4 icon cửa sổ 15×15 bên phải:
> `settings`, `minus`, `square`, `x` — tất cả `text-faint`.

---

## Panel trái

Frame `daNFZ` — 368 rộng, `layout: vertical`, `clip: true`.
Chia làm **Panel Header** (`zR6UE`, cao 64) + **Panel Body** (`o0eB7z`, cao 812,
`layout: vertical`, `gap 16`, `padding [18, 20]`).

### Header (`zR6UE`) — `padding [14, 20]`, gap 5

| Thành phần | Nội dung chính xác | Kiểu |
|---|---|---|
| Title (`CL0dj`) | `Mô phỏng` | font-ui 15px / 700 / fill `text` |
| Sub (`i3PifE`) | `Tốc độ · nhiễu GPS · độ cao · nghỉ chân` | font-ui 11px / normal / fill `text-faint` |
| Icon reset (`oKlHy`) | lucide `rotate-ccw` 15×15, fill `text-faint` | icon trần, **không** phải instance IconButton |
| Icon menu (`vAfkY`) | lucide `ellipsis` 15×15, fill `text-faint` | icon trần |

Hai icon nằm cuối hàng, cách nhau gap 9; giữa title và icon là spacer `uoFi5` (199×1).

---

### Mục 1 — Thẻ **Tốc độ** (`bChJi`)

Thẻ có khung: 328 rộng, nền `bg-elev`, `cornerRadius 12`, viền `border` 1px,
`layout: vertical`, `gap 11`, `padding 14`. **Không có SectionLabel** phía trên.

**1a. Hàng giá trị (`MzpHc`)**

| Phần tử | Nhãn / giá trị mặc định | Kiểu |
|---|---|---|
| Nhãn (`EJw52`) | `TỐC ĐỘ PHÁT` | font-ui 9px / 700 / fill `text-faint` |
| Giá trị (`C9temM`) | **`40 km/h`** | font-mono 26px / 600 / fill `text` |
| Chip (`hP13z`, ref `WPNaS`) | `Xe máy` | nền `accent-soft`, chấm `accent`, chữ font-ui 11px/500 fill `accent`, 71×23 |

**1b. Segmented (`t0xSn`)** — nền `bg-root`, 300×34, `padding 3`, gap 3.
**5 lựa chọn** (`Segment` / `d80IXC`), mỗi cái `width: fill_container` (≈56.4 rộng),
chữ font-ui 11.5px/600:

| # | id | Nhãn | Trạng thái như đã vẽ |
|---|---|---|---|
| 1 | `EU8H1` | `Đi bộ` | thường — nền `#00000000`, chữ `text-dim` |
| 2 | `edPzr` | `Xe đạp` | thường |
| 3 | `W2hkjP` | `Xe máy` | **ĐANG CHỌN** — nền `accent`, chữ `#FFFFFF` |
| 4 | `pcRda` | `Ô tô` | thường |
| 5 | `OSYl6` | `Tự nhập` | thường |

**1c. Ô tự nhập (`QutN1`, ref `ZKK3d`)** — `width: fill_container` (300×31),
`padding [8, 11]`, nền `bg-root`. Icon lucide `keyboard` 14×14 fill `text-faint`,
placeholder **`Nhập km/h rồi Enter…`** font-ui 12px fill `text-faint` (chưa nhập gì).

**1d. Hint (`R5kQpe`)** — font-ui 10.5px / lineHeight 1.4 / fill `text-faint`, rộng 300:

> `Đi bộ 5 · Xe đạp 15 · Xe máy 40 · Ô tô 60 km/h. Trên 200 km/h iPhone bắt đầu thấy nhảy cóc — nhãn sẽ chuyển vàng.`

**Giá trị mặc định theo hint:** Đi bộ **5**, Xe đạp **15**, Xe máy **40**, Ô tô **60** km/h.
Ngưỡng cảnh báo: **> 200 km/h** → đổi màu nhãn giá trị sang vàng (`warn`).

---

### Mục 2 — **NHIỄU GPS** (`Wa7Gh`) — không có khung, `layout: vertical`, gap 7

| Phần tử | Nội dung |
|---|---|
| Nhãn (`MZrfR`) | `NHIỄU GPS` — font-ui 10px / 700 / fill `text-faint` |
| Giá trị (`zgpNU`) | **`4.0 m`** — font-mono 12px / fill `text` (canh phải) |
| Slider (`e3YGk`, ref `SObiU`) | track 328×4 `border`, fill 65.6×4 `accent`, knob 14×14 `text` tại x=58.6 |
| Hint (`Q3MOxz`) | `0 m cho toạ độ hoàn hảo tới từng chữ số — thực tế không máy nào làm được, nên để 3–6 m.` |

**Range:** min **0 m**, mặc định **4.0 m**, max **20 m**.
Suy ra từ hình học: fill 65.6 / track 328 = **20 %**, mà 20 % ↔ 4.0 m ⇒ max = 20 m.
Bước hiển thị 1 chữ số thập phân (`4.0`). Khoảng khuyến nghị trong hint: **3–6 m**.

---

### Mục 3 — **NGHỈ Ở MỖI ĐIỂM** (`ySth2`) — `layout: vertical`, gap 7

| Phần tử | Nội dung |
|---|---|
| Nhãn (`z96Gm`) | `NGHỈ Ở MỖI ĐIỂM` — font-ui 10px / 700 / fill `text-faint` |
| Giá trị (`gODwj`) | **`20 giây`** — font-mono 12px / fill `text` |
| Slider (`nrb35`, ref `SObiU`) | fill 36.408×4 `accent`, knob tại x=29.408 |
| Hint (`GNgmi`) | `0–180 giây. Đi 1.900 km một mạch không nghỉ là chuyện không có thật.` |

**Range:** min **0 giây**, mặc định **20 giây**, max **180 giây** (khớp cả hint và hình học:
36.408 / 328 = 11.10 % ↔ 20 / 180). Đơn vị nguyên (giây).

---

### Mục 4 — **ĐỘ CAO** (`i6nl6`) — `layout: vertical`, gap 9

| # | Phần tử | Nội dung / trạng thái |
|---|---|---|
| 4.0 | SectionLabel (`WaeRh`, ref `s2W7K`) | Title `ĐỘ CAO`; slot Action nội dung `—` nhưng **`enabled: false`** ⇒ **không vẽ link hành động** |
| 4.1 | CheckRow (`L7CEo`, ref `B4YjF`) | `Độ cao thật theo địa hình` — **ĐANG BẬT** (ô 17×17 nền `accent`, icon `check` 12×12 `#FFFFFF`); chữ font-ui 12.5px fill `text` |
| 4.2 | Select (`bRDZ1`, ref `ZywLL`) | Giá trị **`OpenTopoData · SRTM 30 m`** — font-ui 12.5px fill `text`, nền `bg-elev`, `padding [8,12]`, chevron-down 15×15 `text-faint`, 328×31 |
| 4.3 | Hint (`IsZXj`) | `Dự phòng Open-Elevation. Tắt thì dùng 10 m cố định ở mọi nơi.` |

Chỉ **một** lựa chọn được vẽ trong dropdown. Các lựa chọn còn lại suy từ hint + lõi:
`OpenTopoData · SRTM 30 m` (mặc định) và `Open-Elevation` (dự phòng).
Khi tắt checkbox: dùng **10 m cố định** ở mọi điểm.

---

### Mục 5 — **NHỊP GỬI TỚI THIẾT BỊ** (`F7S97`) — `layout: vertical`, gap 9

| # | Phần tử | Nội dung |
|---|---|---|
| 5.0 | SectionLabel (`wv1p3`, ref `s2W7K`) | Title `NHỊP GỬI TỚI THIẾT BỊ`; Action **`tự động`** — font-ui 11px/500 fill `accent`, **enabled** (link bấm được) |
| 5.1 | Thẻ biểu đồ (`aJL72`) | 328 rộng ×177, nền `bg-elev`, `cornerRadius 12`, viền `border` 1px, `padding 12`, gap 8 |

**Biểu đồ cột (`p8rAF7`)** — 304×100, **8 cột**, mỗi cột rộng 31.875, gap 7.
Đáy tất cả các cột canh ở y=84; chiều cao = `Hz × 8 + 4` px.
Nhãn Hz nằm **trên** cột, nhãn km/h nằm **dưới** (y=89) — cả hai font-mono 8.5px `text-faint`.

| Cột | km/h (trục dưới) | gói/giây (trục trên) | Cao (px) | Màu cột |
|---|---|---|---|---|
| 1 | `5` | `1` | 12 | `#2E3B57` |
| 2 | `15` | `1` | 12 | `#2E3B57` |
| 3 | `40` | `2` | 20 | **`accent`** (tốc độ đang chọn) |
| 4 | `60` | `3` | 28 | `#2E3B57` |
| 5 | `80` | `4` | 36 | `#2E3B57` |
| 6 | `120` | `5` | 44 | `#2E3B57` |
| 7 | `200` | `8` | 68 | `#2E3B57` |
| 8 | `300` | `8` | 68 | **`warn`** (vùng nguy hiểm) |

**Hint (`VWYLb`)** — font-ui 10.5px / lineHeight 1.4 / fill `text-faint`, rộng 304:

> `Trục dưới: km/h · trục trên: gói/giây. App tự tăng nhịp để mỗi bước nhảy luôn dưới ~12 m — trên 80 m Core Location coi là teleport và ghim thẳng pin.`

Hai hằng số nghiệp vụ rút từ hint: bước nhảy mục tiêu **≤ ~12 m**, ngưỡng teleport
của Core Location **80 m**.

> Panel Body kết thúc ở y=757 (trong vùng 812) — **thừa 55 px trống ở đáy, không cần cuộn.**

---

## Bản đồ

Frame `iFcnt` — 1154×876. Nền là hình vẽ tĩnh (không phải tile thật):
lưới `Graticule` (`YExOg`), path `Trung Quốc` (`gALhR`), path `Lào · Campuchia · Thái` (`jp2Q3`),
ellipse `Đảo Hải Nam` (`Ihfo4`), path `Việt Nam` (`g4GFe`, viền `#31414F` 1px).

**Tuyến vẽ 2 lớp:** `l96SQa` (glow, stroke `#FFB4543D` rộng 9) chồng bởi
`ZSttG` `Tuyến đã bám đường` (stroke `route` rộng 2.6). Toàn tuyến đang là màu `route` —
chưa có đoạn nào `live` vì engine chưa chạy.

**15 chấm waypoint** (`t1fG9w` … `RVgkw`) — mỗi chấm 20×20, `cornerRadius 10`,
nền `#0F2233`, viền `cyan` 1.6px, số bên trong font-mono 8.5px/600 fill `cyan`.
Số hiển thị (lấy thưa từ 320 điểm): **1, 18, 46, 77, 104, 131, 152, 171, 189, 214, 241, 268, 286, 304, 320**.

**6 nhãn tên** (font-ui 11px/600, fill `#B7C2D0`), canh thẳng hàng dọc với chấm tương ứng:

| Nhãn | Gắn với chấm | Vị trí so với chấm |
|---|---|---|
| `Mũi Cà Mau` | 1 | trái |
| `TP. Hồ Chí Minh` | 46 | trái |
| `Nha Trang` | 104 | phải |
| `Đà Nẵng` | 171 | phải |
| `Hà Nội` | 286 | trái |
| `Cột cờ Lũng Cú` | 320 | phải |

### Overlay nổi (toạ độ tính từ góc trên-trái của `iFcnt` 1154×876)

Tất cả overlay dạng thẻ đều dùng chung: nền `#111419E6`, viền `border` 1px,
`background_blur 18`, shadow ngoài `#00000059` offset (0,6) blur 24.

| # | Overlay | id | Góc / vị trí | Nội dung |
|---|---|---|---|---|
| 1 | **Công cụ bản đồ** | `K2paIM` | **trên-trái**, x=20 y=20, 300×39, r12, padding 4, gap 3 | 3 nút mỗi cái cao 31: **`Chấm tuyến`** (icon `mountain-snow`, **ĐANG CHỌN** — nền `accent`, chữ `#FFFFFF` 12px/600, icon `accent`), `Nhảy tới` (icon `zap`, nền trong, chữ `text-dim` 12px/500), `Tự do` (icon `gamepad-2`, nền trong, `text-dim`) |
| 2 | **Tuyến đang chạy** | `vWJJH` | **trên-giữa**, x=400 y=22, 387×31, `cornerRadius 99`, padding [8,14], gap 10 | `🇻🇳` · `Xuyên Việt đầy đủ` (font-ui 12px/600 `text`) · vạch ngăn 1×12 `border` · `đã nạp 320 điểm · sẵn sàng chạy` (font-mono 11px `text-dim`) |
| 3 | **Banner thông báo** | `FWNng` | **giữa, dưới overlay 2**, x=376 y=68, 558×32, r10, viền `#2C4574`, nền `#101B2EE6` | icon `ship` `warn` 14×14 · `Đã lấy độ cao địa hình cho 320 điểm — cao nhất 1.489 m (Đèo Ô Quy Hồ), thấp nhất 2 m.` (font-ui 11.5px, fill `#BDD0F0`) · nút đóng icon `x` 13×13 fill `#5A6C8E` |
| 4 | **Tìm nhanh** | `nWXQt` | **trên-phải**, x=800 y=20, 334×37, r11, padding [10,13] | icon `search` `text-faint` · placeholder `Tìm địa điểm ở Việt Nam…` (font-ui 12.5px `text-faint`) · badge phím `Ctrl K` (nền `bg-elev-2`, font-mono 9.5px, 47×17) |
| 5 | **Điều khiển bản đồ** | `s5MkEg` | **cạnh phải**, x=1098 y=82, 36×156, r11, dọc, gap 2, padding 4 | 5 nút vuông 28×28, icon 15×15 fill `text-dim`: `plus`, `minus`, `locate-fixed`, `layers`, `ruler` |
| 6 | **HUD · Chỉ số trực tiếp** | `j0ZX4` | **dưới-trái**, x=20 y=706, 452×124, r14, dọc, gap 14, padding 16 | xem bảng dưới |
| 7 | **Chú giải** | `anIwu` | **dưới-phải**, x=944 y=706, 190×127, r12, dọc, gap 9, padding 14 | xem bảng dưới |
| 8 | **Thước tỉ lệ** | `L5ceA` | **dưới-giữa**, x=500 y=838, 154×25 | vạch 114×8 (2 đầu mút 2×8 + thanh 110×2, fill `text-faint`) + chữ `0                    200 km` font-mono 9.5px `text-faint` |
| 9 | **Nguồn bản đồ** | `S4XNYT` | **dưới-phải, sát mép**, x=706 y=856, 394×11 | `Ảnh bản đồ © OpenStreetMap  ·  Định tuyến OSRM / FOSSGIS  ·  Độ cao OpenTopoData` — fill `#4C5563` |

**HUD (`j0ZX4`) chi tiết — 3 tầng:**

| Tầng | Nội dung như đã vẽ |
|---|---|
| Top (`dB5MG`) | Pill trạng thái (`etjjI`, nền `bg-elev-2`, r99, 97×19): chấm 6×6 fill `text-faint` + `CHƯA CHẠY` (font-ui 9.5px/700 `text-dim`). Bên phải: `tuyến đã sẵn sàng` (font-mono 10.5px `text-faint`) |
| Metrics (`cpxfU`) | 4 instance `Metric`, gap 12 — `TOẠ ĐỘ` = **`—`** (mono 13px) · `TỐC ĐỘ` = **`0.0 km/h`** (mono 14px) · `ĐỘ CAO` = **`—`** · `HƯỚNG` = **`—`**. Tất cả nhãn font-ui 9px/700 `text-faint`, giá trị fill `text-faint` (chưa có dữ liệu) |
| Foot (`T78kT`) | icon `radio` 12×12 + `Nhiễu GPS 4.0 m` │ `Độ cao SRTM 30 m` │ `Nghỉ 20 s/điểm` — font-ui 10.5px `text-faint`, ngăn bởi 2 vạch 1×10 `border`. **Ba giá trị này phản chiếu panel trái, phải đồng bộ realtime.** |

**Chú giải (`anIwu`) — tiêu đề `CHÚ GIẢI` + 4 mục** (chữ font-ui 11px `text-dim`):

| Mục | Ký hiệu |
|---|---|
| `Điểm đã qua` | vòng tròn 8×8 rỗng, viền **`live`** 2px |
| `Điểm sắp tới` | vòng tròn 8×8 rỗng, viền **`cyan`** 2px |
| `Tuyến bám đường` | thanh 14×2.5 fill **`route`** |
| `Đoạn đã phát` | thanh 14×2.5 fill **`live`** |

---

## Thanh hành động

Frame `u0eRF` — 1600×78, nền `bg-panel`, các phần tử canh y=18 (cao 42) trừ nơi ghi khác.

| # | Nút / khối | id | x | Nhãn & icon | Trạng thái như đã vẽ |
|---|---|---|---|---|---|
| 1 | Button (`G4TzAe`) | `bd4Zs` | 18 | icon `play` + `Chạy tuyến theo map` (13.5px/**700**, fill `#07130D`) | **BẬT — nút chính**, nền `live`, `padding [13,22]`, 207×42 |
| 2 | Button (`G4TzAe`) | `Ztf8B` | 237 | icon `gamepad-2` + `Chế độ tự do` (13.5px/600) | **BẬT — nút phụ**, nền `bg-elev`, chữ + icon `text-dim`, 143×42 |
| — | Vạch ngăn | `PTCf9` | 392 | 1×30, fill `border-soft`, y=24 | — |
| 3 | Button (`G4TzAe`) | `y28KC` | 405 | icon `pause` + `Tạm dừng` | **TẮT** — nền `#14171C`, **`opacity 0.5`**, chữ + icon `text-faint`, `padding [13,16]`, 121×42 |
| 4 | Button (`G4TzAe`) | `wRheM` | 538 | icon `square` + `Dừng` | **TẮT** — nền `#14171C`, **`opacity 0.5`**, `text-faint`, 91×42 |
| 5 | Khối trạng thái | `DIy9R` | 641 | 599×30, y=24, 2 dòng | Dòng 1 (`EJrhX`): `Chưa kết nối thiết bị — chọn iPhone rồi bấm Chạy. Tuyến 320 điểm đã nạp sẵn.` (font-ui 11.5px `text-dim`) · Dòng 2 (`D1Ico9`): `WiFi cần iOS 17+ và Python 3.13+ (TLS-PSK)` (font-mono 10px, fill `#4C5563`) |
| 6 | Khối tiến độ | `zHydE` | 1252 | 330×48, y=15 | `TIẾN ĐỘ  0%` (font-ui 10.5px/700 `text-faint`) ⟷ `ETA —` (font-mono 11.5px) · thanh `Tl0B3` 330×6 r3 nền `bg-elev-2` **không có phần fill (0 %)** · `0 / 3.412 km` (font-mono 10px `text-faint`) |

**Trạng thái tổng thể của màn:** engine ở `idle` — Chạy/Tự do bật, Tạm dừng/Dừng tắt,
HUD hiển thị `CHƯA CHẠY`, tiến độ 0 %, ETA `—`, thiết bị chưa nối (`Đang dò trên WiFi…`).

---

## Cần từ backend

| gọi | tham số | trả về | ghi chú |
|---|---|---|---|
| `sim.get_settings()` | — | `{profile: "walk"\|"bike"\|"moto"\|"car"\|"custom", speed_kmh: 40, custom_kmh: null, noise_m: 4.0, rest_s: 20, elevation_on: true, elevation_source: "opentopodata_srtm30", tick_mode: "auto"}` | Nạp toàn bộ panel trái khi mở màn |
| `sim.set_profile(profile)` | `profile: str` | `{speed_kmh: int}` | 5 segment. Mặc định: walk 5, bike 15, moto 40, car 60 |
| `sim.set_custom_speed(kmh)` | `kmh: float` | `{ok, speed_kmh, warn: bool}` | Ô `Nhập km/h rồi Enter…`. `warn = kmh > 200` → nhãn `40 km/h` chuyển màu `warn` |
| `sim.set_noise(m)` | `m: float` 0–20, 1 chữ số thập phân | `{ok}` | Slider nhiễu. Lõi đã có random-walk sigma theo mét — chỉ cần setter + đọc lại |
| `sim.set_rest(seconds)` | `seconds: int` 0–180 | `{ok}` | Slider nghỉ. Lõi đã có dwell-at-waypoint |
| `sim.set_elevation(enabled, source)` | `enabled: bool`, `source: str\|null` | `{ok}` | Checkbox + dropdown. Tắt ⇒ dùng hằng 10 m |
| `sim.list_elevation_sources()` | — | `[{id, label: "OpenTopoData · SRTM 30 m", is_fallback: bool}]` | Đổ dữ liệu cho Select `bRDZ1` |
| `sim.get_tick_curve()` | — | `{mode: "auto", points: [{kmh: 5, hz: 1}, …8 mục], max_step_m: 12, teleport_m: 80, warn_kmh: 200}` | Vẽ 8 cột biểu đồ + 2 hằng số trong hint. Cột trùng `speed_kmh` tô `accent`, cột `kmh >= warn_kmh` tô `warn` |
| `sim.set_tick_mode(mode, hz?)` | `mode: "auto"\|"manual"`, `hz?: int` | `{ok, mode}` | Link `tự động` ở SectionLabel |
| `sim.reset_settings()` | — | như `sim.get_settings()` | Icon `rotate-ccw` ở header panel |
| `route.get_active()` | — | `{name: "Xuyên Việt đầy đủ", flag: "🇻🇳", points: 320, total_km: 3412.0, loaded: true}` | Pill `Tuyến đang chạy` + dòng trạng thái + `0 / 3.412 km` |
| `route.get_marker_points(sample)` | `sample: int` | `[{index, lat, lon, name?, label_side: "left"\|"right"}]` | 15 chấm số + 6 nhãn tên trên bản đồ |
| `route.get_elevation_summary()` | — | `{count: 320, max_m: 1489, max_point: "Đèo Ô Quy Hồ", min_m: 2}` | Nội dung banner `FWNng`. Lõi đã lấy độ cao nhưng **chưa gộp thống kê + tra ngược tên điểm cao nhất** |
| `engine.start()` | — | `{ok, state}` | Nút `Chạy tuyến theo map` |
| `engine.pause()` / `engine.resume()` | — | `{ok, state}` | Nút `Tạm dừng` (chỉ bật khi state = `running`/`paused`) |
| `engine.stop()` | — | `{ok, state}` | Nút `Dừng` (bật khi state ≠ `idle`) |
| `engine.subscribe_telemetry()` | — (push ~2–8 Hz) | `{state, lat, lon, speed_kmh, alt_m, heading_deg, leg_index, progress_pct, eta_s, done_km, total_km, packets_per_s}` | Nguồn duy nhất cho HUD (4 Metric + pill + dòng tốc độ gói), thanh tiến độ, ETA, và việc tô đoạn đã phát bằng `live` |
| `freemode.start()` | — | `{ok}` | Nút `Chế độ tự do` → chuyển sang màn 05 |
| `device.get_status()` | — | `{connected: bool, transport: "USB"\|"WiFi", label: "Đang dò trên WiFi…", meta: "iOS · chưa nối", tone: "warn"\|"live"\|"idle"}` | Pill title bar + dòng trạng thái thanh hành động |
| `places.search(q, limit)` | `q: str`, `limit: int` | `[{id, name, province, region, lat, lon}]` | Ô `Tìm nhanh` / Ctrl+K. Chạy trên 320 địa điểm sẵn có |
| `map.set_tool(tool)` | `tool: "route_pick"\|"jump_to"\|"free"` | `{ok}` | 3 nút `Chấm tuyến` / `Nhảy tới` / `Tự do` |
| `map.set_layer(layer)` | `layer: str` | `{tile_url, attribution}` | Nút `layers` ở cột điều khiển phải |
| `map.recenter()` | — | `{lat, lon, zoom}` | Nút `locate-fixed` |
| `ui.dismiss_banner(id)` | `id: str` | `{ok}` | Nút `x` trên banner `FWNng` — cần nhớ đã ẩn |
| `app.get_version()` | — | `{version: "2.0.0"}` | Badge title bar |

Zoom `+`/`−` và thước đo (`ruler`) xử lý phía web view, không cần backend
ngoài `map.set_layer` để biết tỉ lệ tile.

---

## Việc mới

Những thứ được vẽ mà lõi Python hiện tại **chưa có**:

1. **Biểu đồ nhịp gửi tới thiết bị + chế độ `tự động`** — lõi có engine phát tuyến nhưng
   không expose đường cong km/h → gói/giây, không có bộ điều nhịp thích ứng giữ mỗi bước
   nhảy ≤ ~12 m, và không có 2 hằng số ngưỡng (**80 m** teleport Core Location,
   **200 km/h** cảnh báo). Cần API trả 8 điểm dữ liệu + đánh dấu cột đang chọn / cột nguy hiểm.
2. **Cảnh báo tốc độ tuỳ nhập > 200 km/h** làm nhãn `40 km/h` chuyển vàng — validate + trạng thái màu.
3. **Settings store bền vững cho panel mô phỏng** (profile, tốc độ tự nhập, nhiễu, nghỉ,
   độ cao, nguồn độ cao, tick mode) + nút **reset** (`rotate-ccw`) và **menu ellipsis** ở header.
4. **Cho người dùng chọn nguồn độ cao** — lõi có OpenTopoData + fallback Open-Elevation nhưng
   không cho chọn, và không nêu độ phân giải (`SRTM 30 m`). Cần liệt kê nguồn + ghi lựa chọn.
5. **Thống kê độ cao toàn tuyến** — `cao nhất 1.489 m (Đèo Ô Quy Hồ), thấp nhất 2 m`:
   phải gộp min/max và **tra ngược tên waypoint** đạt đỉnh. Lõi mới chỉ lấy độ cao từng điểm.
6. **Ba chế độ tương tác bản đồ** (`Chấm tuyến` / `Nhảy tới` / `Tự do`) — máy trạng thái
   công cụ bản đồ, chưa tồn tại.
7. **Tìm nhanh Ctrl+K** — ô tìm địa điểm toàn cục có phím tắt, gõ tới đâu lọc tới đó.
8. **Bộ điều khiển bản đồ:** đổi lớp tile (`layers`), thước đo khoảng cách (`ruler`),
   và recenter (`locate-fixed`) — cả ba là mới.
9. **HUD trực tiếp có `HƯỚNG` (bearing)** và tốc độ tức thời + toạ độ đang phát,
   cập nhật realtime. Engine chưa phát ra bearing.
10. **Tô đoạn đã phát khác đoạn chưa phát** (`live` vs `route`) và **chấm đã qua vs sắp tới**
    (`live` vs `cyan`) — cần engine phát ra chỉ số điểm hiện tại để cắt polyline theo tiến độ.
11. **Thanh tiến độ % + ETA + `km đã đi / tổng km`** — engine chưa tính ETA và quãng đường tích luỹ.
12. **Thước tỉ lệ động** (`0 … 200 km`) đổi theo mức zoom.
13. **Banner thông báo đóng được** (nút `x`) — cần hệ thống banner/toast có ghi nhớ đã ẩn.
14. **Đánh số waypoint thưa trên bản đồ** (1, 18, 46, …, 320) + **6 nhãn tên có chọn bên
    trái/phải** — cần thuật toán lấy mẫu và tránh nhãn chồng nhau.
15. **Dòng trạng thái 2 tầng ở thanh hành động** gộp tình trạng thiết bị + yêu cầu môi trường
    (`iOS 17+`, `Python 3.13+ TLS-PSK`) thành chuỗi hiển thị.
16. **Chú giải bản đồ** 4 mục — thuần UI, chưa có.
17. **Cửa sổ frameless** với 4 nút tự vẽ (`settings`, `minus`, `square`, `x`) ở title bar.

**Không phải việc mới** (đã có, không được viết lại): 320 địa điểm + 12 tuyến dựng sẵn,
bám đường OSRM/FOSSGIS có cache và phát hiện chặng biển, lấy độ cao OpenTopoData +
Open-Elevation, nhiễu GPS random-walk theo sigma mét, nghỉ ở waypoint, engine phát tuyến
với `EngineState` (idle/starting/running/paused/reconnecting/stopping/done/error),
transport iOS (USB + WiFi/RemotePairing) và Android, import/export GPX·KML·CSV, doctor, log xoay vòng.

---

## Component dùng

**10 trong 15** component tái sử dụng xuất hiện trên màn này, tổng **27 instance**:

| Component | id | Số instance | Instance & override |
|---|---|---|---|
| RailItem | `tems6` | **6** | `AdLqq` Thiết bị · `p3NAfK` Tuyến · **`hAEN0` Mô phỏng (đang chọn: fill `accent-soft`, icon+label `accent`)** · `qBvls` Thư viện · `wHcRr` Hỗ trợ · `FyT4f` Cài đặt. Còn lại fill `#00000000`, icon+label `text-faint` |
| Segment | `d80IXC` | **5** | `EU8H1` Đi bộ · `edPzr` Xe đạp · **`W2hkjP` Xe máy (fill `accent`, label `#FFFFFF`)** · `pcRda` Ô tô · `OSYl6` Tự nhập. Mọi instance `width: fill_container`, label `fontSize 11.5` |
| Button | `G4TzAe` | **4** | `bd4Zs` `padding [13,22]` fill `live`, icon→`play`, label 13.5px/700 fill `#07130D` · `Ztf8B` fill `bg-elev`, icon→`gamepad-2` `text-dim` · `y28KC` `padding [13,16]` fill `#14171C` **opacity 0.5** icon→`pause` `text-faint` · `wRheM` như `y28KC`, icon→`square`, label `Dừng` |
| Metric | `pcuPy` | **4** | `n8w4tu` TOẠ ĐỘ `—` (13px) · `sWYR7` TỐC ĐỘ `0.0 km/h` (14px) · `ozgdp` ĐỘ CAO `—` · `z2RRu5` HƯỚNG `—`. Tất cả giá trị override `fill text-faint` (trạng thái chưa chạy) |
| Slider | `SObiU` | **2** | `e3YGk` nhiễu: Fill `width 65.6`, Knob `x 58.6` · `nrb35` nghỉ: Fill `width 36.408`, Knob `x 29.408`. Track gốc 328×4 |
| SectionLabel | `s2W7K` | **2** | `WaeRh` Title `ĐỘ CAO`, Action `—` **`enabled: false`** · `wv1p3` Title `NHỊP GỬI TỚI THIẾT BỊ`, Action `tự động` enabled |
| Chip | `WPNaS` | **1** | `hP13z` fill `accent-soft`, Dot fill `accent`, Label `Xe máy` fill `accent` (71×23) |
| Input | `ZKK3d` | **1** | `QutN1` `width: fill_container`, `padding [8,11]`, icon→`keyboard` 14×14, placeholder `Nhập km/h rồi Enter…` 12px |
| Select | `ZywLL` | **1** | `bRDZ1` `padding [8,12]`, giá trị `OpenTopoData · SRTM 30 m` `fontSize 12.5` |
| CheckRow | `B4YjF` | **1** | `L7CEo` label `Độ cao thật theo địa hình`, giữ trạng thái **đã tick** mặc định của component |

**Không dùng trên màn này:** Switch (`I2eZFZ`), IconButton (`P1dC9p`), PlaceRow (`aLUhg`),
WaypointRow (`m16WP`), TourCard (`b88VRg`).

Phần còn lại đều là frame/text/icon/path dựng riêng: thẻ Tốc độ, biểu đồ nhịp gửi,
9 overlay bản đồ, chấm waypoint, và khối trạng thái + tiến độ ở thanh hành động.
Hai icon `rotate-ccw` / `ellipsis` ở header panel là **icon trần**, không phải IconButton —
khi cài đặt nên đổi sang IconButton cho nhất quán, hoặc giữ đúng như thiết kế.
