# 08 · Khởi động lần đầu

> ⚠️ **ĐỌC `00-dinh-chinh.md` TRƯỚC.** Bản tổng hợp chín spec phát hiện file
> này có chỗ sai so với code thật (tên API tự đặt, việc "mới" thật ra đã có,
> chuỗi action bar chép nhầm từ màn khác, mặc định lệch). Đính chính ở file đó
> **thắng** mọi thứ viết dưới đây.

> **Lưu ý bố cục:** màn này KHÔNG dùng bố cục 3 vùng chuẩn (panel trái + bản đồ + thanh hành động)
> của các màn 01–07. Đây là một **wizard toàn màn hình** (frame `o5LbjB`, 1600×1000, `clip: true`,
> nền `bg-root`), chia làm 2 cột:
>
> | Cột | id | Kích thước | Nền |
> |---|---|---|---|
> | Cột trái (rail tiến trình) | `Lri9q` | 480×1000, x=0 | gradient tuyến tính 200°, `#131C2C` → `#0A0C0F` |
> | Cột phải (nội dung bước) | `fLqSj` | 1120×1000 (`fill_container`), x=480 | trong suốt (thấy `bg-root`) |
>
> Cột trái: `layout: vertical`, `gap 36`, `padding [56, 48]`.
> Cột phải: `layout: vertical`, `padding [64, 80]`, `justifyContent: center` (khối nội dung
> được canh giữa theo chiều dọc).
>
> Ảnh chụp của màn thể hiện **bước 2 / 4 — "Chuẩn bị iPhone"**. Ba bước còn lại chỉ hiện ở rail trái.

Phần dưới đây ánh xạ vào cấu trúc mục được yêu cầu:
"Panel trái" = cột trái `Lri9q`; "Bản đồ" = vùng nội dung chính `fLqSj`; "Thanh hành động" = chân trang `d1xgw`.

---

## Panel trái

Cột `Lri9q`. Có một hình trang trí nằm dưới mọi nội dung:

- **Hình bóng Việt Nam** (`KNTLL`, path) — `layoutPosition: absolute`, x=150, y=230, 300×636,
  `viewBox [0, 0, 330, 700]`, fill `#5B8CFF14` (accent 8% alpha). Thuần trang trí, không tương tác.

### 1. Brand (`D48W6`) — 141×38, y=56

| Thành phần | Nội dung / thuộc tính |
|---|---|
| Logo (`l7juLX`) | 38×38, `cornerRadius 12`, gradient tuyến tính 125°, `#5B8CFF` → `#35D07F`; icon lucide `navigation` 19×19, fill `#0A0C0F` |
| Tên app (`x3PwT`) | `BumpSpoof` — font-ui, 16px, weight 700, fill `text` |
| Phiên bản (`OmHCk`) | `2.0.0` — font-mono, 10.5px, weight normal, fill `text-faint` |

Khối chữ (`YJCOz`) cách logo `gap 11`, layout dọc, gap 2.

### 2. Tiêu đề (`SMoWX`) — layout dọc, gap 10, y=130

| Dòng | Nội dung chính xác | Kiểu |
|---|---|---|
| H (`MVTIu`) | `Thiết lập lần đầu` | font-ui 27px / 700 / letterSpacing −0.6 / fill `text` |
| S (`mLm25`) | `Bốn bước để máy của bạn sẵn sàng đi du lịch ảo.` | font-ui 13px / normal / lineHeight 1.5 / fill `text-dim` |

### 3. Các bước (`WM5tz`) — stepper dọc 4 bước, y=229, tổng cao 227

Mỗi bước là 1 hàng ngang `gap 14`, gồm cột "Trục" rộng 28 (chấm 26×26 `cornerRadius 13` +
đường nối 2×38) và cột "Chữ" (`layout dọc`, `gap 3`, `padding [3, 0, 24, 0]`; bước cuối
`padding [3, 0, 0, 0]`).

| # | Tiêu đề (13.5px) | Phụ đề (11px) | Trạng thái như đã vẽ | Chấm | Đường nối |
|---|---|---|---|---|---|
| 1 | `Chọn nền tảng` — weight 600, fill `text` | `iOS · đã chọn` — fill `text-faint` | **xong** | fill `live`, icon lucide `check` 14×14 fill `#07130D` | `#1E6B45` |
| 2 | `Chuẩn bị thiết bị` — weight **700**, fill `text` | `Developer Mode · DDI · Tin cậy` — fill `text-faint` | **đang làm** (nổi bật bằng weight 700) | fill `accent`, số `2` font-mono 14px/600 | `border-soft` |
| 3 | `Chọn tuyến đầu tiên` — weight 600, fill `text-faint` | `320 địa điểm · 12 tuyến dựng sẵn` — fill `text-faint` | **chưa tới** | nền trong suốt `#00000000`, viền `border` 1.5px, số `3` font-mono 14px/600 fill `text-faint` | `border-soft` |
| 4 | `Chạy thử 30 giây` — weight 600, fill `text-faint` | `kiểm tra vị trí đã đổi chưa` — fill `text-faint` | **chưa tới** | như bước 3, số `4` | không có (bước cuối) |

> Số bước trong chấm dùng font-mono; riêng bước đã xong thay số bằng icon `check`.
> Màu số chấm bước 2 là `accent` chỉ ở khối "Số" bên phải; chấm rail dùng nền đặc `accent`.

### 4. Đệm (`mRYnI`) — spacer 1×399, đẩy chân trang xuống đáy

### 5. Chân (`bKrTn`) — y=927

Text: `Mở lại bất cứ lúc nào ở Hỗ trợ → Thiết lập lần đầu.`
font-ui 11px / normal / lineHeight 1.5 / fill `#4C5563`.

---

## Bản đồ

**Màn này không có bản đồ.** Vùng bên phải là khối nội dung wizard. Ghi lại ở đây các lớp
"nổi" thực sự có trên màn:

| Overlay | id | Vị trí | Mô tả |
|---|---|---|---|
| Nút cửa sổ (window controls) | `QKqyx` | góc **trên phải** — `layoutPosition: absolute`, x=1020, y=20 trong cột phải (⇒ x=1500, y=20 trong frame), `gap 16` | 3 icon lucide 15×15: `minus`, `square`, `x` |
| Hình bóng Việt Nam | `KNTLL` | nền cột **trái**, absolute x=150 y=230 | đã mô tả ở trên |

### Khối nội dung (`nFS1m`) — 820 rộng, layout dọc, gap 26, canh giữa dọc (y=172.5)

**a) Eyebrow (`VxhLG`)** — pill `fill accent-soft`, `cornerRadius 99`, `padding [5, 11]`, `gap 8`.
Text `BƯỚC 2 / 4` — font-ui 10px / 700 / letterSpacing 1.2 / fill `accent`.

**b) Tiêu đề (`h7eWjJ`)** — layout dọc, gap 12.

| Dòng | Nội dung chính xác | Kiểu |
|---|---|---|
| H (`hP96N`) | `Chuẩn bị iPhone` | font-ui 34px / 700 / letterSpacing −1 / fill `text` |
| S (`B7beE`) | `Ba việc làm một lần duy nhất. Xong rồi thì những lần sau chỉ cần cắm cáp là chạy.` | font-ui 14.5px / normal / lineHeight 1.55 / fill `text-dim` |

**c) Việc cần làm (`Rfynm`)** — layout dọc, gap 12, **3 thẻ**.

Mỗi thẻ: `width fill_container`, `fill bg-panel`, `cornerRadius 14`, `strokeWidth 1`,
`gap 16`, `padding 18`. Bên trái là ô "Số" 36×36 `cornerRadius 11`, giữa là khối chữ,
bên phải là 1 Chip trạng thái.

| # | Ô số | Tiêu đề (15px/600, `text`) | Mô tả (12.5px, `text-dim`, lineHeight 1.55) | Chip | Viền thẻ | Cao |
|---|---|---|---|---|---|---|
| 1 | nền `live-soft`, số `1` font-mono 14/600 fill `live` | `Bật Developer Mode` | `Cài đặt → Quyền riêng tư & Bảo mật → Chế độ nhà phát triển, rồi khởi động lại máy.` | `Đã xong` | `#22412F` | 80 |
| 2 | nền `live-soft`, số `2` font-mono 14/600 fill `live` | `Mount Developer Disk Image` | `iOS 17+ bắt buộc có DDI thì DVT mới set được vị trí. Cắm vào Xcode một lần là xong — app cố tình không tự mount vì upload ảnh dễ làm rớt tunnel.` | `Đã xong` | `#22412F` | 135 |
| 3 | nền `accent-soft`, số `3` font-mono 14/600 fill `accent` | `Mở khoá máy và bấm Tin cậy` | `Cắm cáp USB, mở khoá màn hình, chọn Tin cậy trên hộp thoại của iPhone.` | `Đang chờ` | `border` | 80 |

**Ô lệnh trong thẻ 2** (`q9Yh4`) — chỉ thẻ 2 có; nằm dưới phần mô tả, rộng 297, cao 29.
`fill bg-root`, `cornerRadius 8`, viền `border-soft` 1px, `padding [7, 11]`, `gap 8`:

- icon lucide `terminal` 12×12, fill `text-faint`
- text `pymobiledevice3 mounter auto-mount` — font-mono 11.5px, fill `#9FD6B8`
- icon lucide `copy` 12×12, fill `text-faint` — **nút copy-to-clipboard**

**d) Đang thấy (`A9Do7`)** — banner trạng thái thiết bị, `width fill_container`, cao 43,
`fill #11291E` (= `live-soft`), `cornerRadius 12`, viền `#265139` 1px, `padding 14`, `gap 11`,
`alignItems center`:

- chấm `nM2p2` — ellipse 8×8, fill `live`
- text `DSZBd`: `Đang thấy: iPhone 15 Pro · iOS 18.2 · USB — DDI đã mount, sẵn sàng cho bước tiếp theo.`
  — font-ui 12.5px, fill `#A9DCC0`
- link `VoWee`: `Kiểm tra lại` — font-ui 12px / 600, fill `live`, canh phải

**e) Đệm (`n5Do7w`)** — spacer 1×26 trước chân trang.

---

## Thanh hành động

Chân trang `d1xgw` — hàng ngang, rộng 820, cao 40, ở đáy khối nội dung (y=615 trong `nFS1m`).
Từ trái sang phải:

| # | Điều khiển | id | Nội dung / icon | Kiểu như đã vẽ | Trạng thái |
|---|---|---|---|---|---|
| 1 | Button (secondary) | `gQYxH` | icon lucide `arrow-left` + `Quay lại` | override `fill bg-elev`, `stroke border` 1px, `padding [12, 18]`; icon & label fill `text-dim`; 110×40 | **bật** (bước 2 nên có bước trước để lùi) |
| 2 | *spacer* | `x9Sp0s` | — | rectangle 456×1 | — |
| 3 | Text link | `w2qj0` | `Bỏ qua thiết lập` | font-ui 12.5px / 500, fill `text-faint` | **bật** |
| 4 | *spacer* | `Q6XYC0` | — | rectangle 22×1 | — |
| 5 | Button (primary) | `tPXhZ` | icon lucide `arrow-right` + `Tiếp tục` | mặc định `fill accent`; override `padding [12, 22]`, label 13.5px; 121×40 | **bật** (nhấn mạnh) |

> Trong Button component, icon nằm **trước** label. Ở "Tiếp tục" icon là `arrow-right`
> nhưng vẫn ở bên trái theo cấu trúc component — implementer giữ đúng như thiết kế vẽ.

---

## Cần từ backend

| gọi | tham số | trả về | ghi chú |
|---|---|---|---|
| `wizard.get_state()` | — | `{completed: bool, current_step: int (1..4), platform: "ios"\|"android", steps: [{id, title, subtitle, state: "done"\|"current"\|"todo"}]}` | Nguồn dữ liệu cho rail trái + eyebrow `BƯỚC n / 4`. **Mới** — cần settings store bền vững |
| `wizard.set_step(step)` | `step: int` | `wizard.get_state()` | Dùng cho "Quay lại" / "Tiếp tục" |
| `wizard.skip()` | — | `{ok: bool}` | "Bỏ qua thiết lập" — ghi cờ `first_run_done = true` |
| `wizard.complete()` | — | `{ok: bool}` | Gọi khi qua hết bước 4 |
| `wizard.reopen()` | — | `{ok: bool}` | Cho mục "Hỗ trợ → Thiết lập lần đầu" ở chân cột trái |
| `ios.get_prereqs()` | — | `{dev_mode: "done"\|"pending"\|"unknown", ddi: "done"\|"pending"\|"unknown", trust: "done"\|"pending"\|"unknown"}` | 3 chip trạng thái của 3 thẻ. Ánh xạ từ các check sẵn có của "doctor" |
| `device.get_current()` | — | `{connected: bool, model: str, os_version: str, transport: "USB"\|"WiFi", ddi_mounted: bool, summary: str}` | Nội dung banner "Đang thấy: …". Đã có sẵn từ lớp iOS transport |
| `device.rescan()` | — | như `device.get_current()` | Link `Kiểm tra lại` |
| `app.get_version()` | — | `{version: "2.0.0"}` | Hiển thị dưới tên brand |
| `clipboard.copy(text)` | `text: str` | `{ok: bool}` | Icon `copy` trong ô lệnh thẻ 2 |
| `catalog.get_counts()` | — | `{places: 320, tours: 12}` | Phụ đề bước 3 `320 địa điểm · 12 tuyến dựng sẵn` — nên đọc động, không hardcode |

---

## Việc mới

Những thứ được vẽ mà lõi Python hiện tại **chưa có**:

1. **Wizard khởi động lần đầu (4 bước)** — toàn bộ luồng: máy trạng thái bước, điều hướng
   tiến/lùi, bỏ qua, và cờ "đã chạy lần đầu". Chưa tồn tại.
2. **Settings store bền vững** để nhớ `first_run_done`, bước đang dở, và nền tảng đã chọn
   giữa các lần mở app.
3. **Điểm vào "mở lại wizard"** từ Hỗ trợ → Thiết lập lần đầu (theo dòng chân cột trái).
4. **API tổng hợp điều kiện tiên quyết iOS thành 3 trạng thái rời rạc**
   (`dev_mode` / `ddi` / `trust`) với 3 giá trị `Đã xong` / `Đang chờ` / chưa xác định.
   Doctor hiện trả PASS/WARN/FAIL cho danh sách check chung — cần lớp ánh xạ riêng
   và cần polling để chip tự đổi khi người dùng làm xong ngoài app.
5. **Sao chép lệnh vào clipboard** (`pymobiledevice3 mounter auto-mount`) từ UI.
6. **Banner "Đang thấy" dạng một dòng tóm tắt** — cần API gộp model + phiên bản iOS +
   kiểu kết nối + trạng thái DDI thành một chuỗi hiển thị, kèm nút quét lại thủ công.
7. **Đọc động số 320 địa điểm / 12 tuyến** để hiển thị trong phụ đề (hiện là hằng số trong lõi,
   chưa expose ra UI).
8. **Bố cục 2 cột toàn màn hình không có bản đồ** — khác hẳn shell panel+map của các màn khác;
   cần một layout mode riêng trong web view.
9. **Cửa sổ không viền (frameless) với nút minimize / maximize / close tự vẽ** ở góc trên phải.

Không phải việc mới (đã có sẵn, không được viết lại): danh mục 320 địa điểm + 12 tuyến,
phát hiện thiết bị iOS qua USB, trạng thái mount DDI, và các check của doctor.

---

## Component dùng

Chỉ **2 trong 15** component tái sử dụng xuất hiện trên màn này, tổng **5 instance**:

| Component | id | Số instance | Instance & override |
|---|---|---|---|
| Chip | `WPNaS` | **3** | `tFK4Q` + `qHZIv`: `fill live-soft`, Dot `fill live`, Label `Đã xong` `fill live` (76×23) · `Lz01e`: `fill bg-elev-2`, Dot `fill text-faint`, Label `Đang chờ` `fill text-faint` (83×23) |
| Button | `G4TzAe` | **2** | `gQYxH` "Quay lại": `padding [12,18]`, `fill bg-elev`, `stroke border` 1px, icon → `arrow-left` `fill text-dim`, label `fill text-dim` · `tPXhZ` "Tiếp tục": `padding [12,22]`, giữ `fill accent` mặc định, icon → `arrow-right`, label `fontSize 13.5` |

**Không dùng trên màn này:** Switch (`I2eZFZ`), IconButton (`P1dC9p`), Segment (`d80IXC`),
RailItem (`tems6`), Metric (`pcuPy`), Slider (`SObiU`), Input (`ZKK3d`), Select (`ZywLL`),
SectionLabel (`s2W7K`), CheckRow (`B4YjF`), PlaceRow (`aLUhg`), WaypointRow (`m16WP`),
TourCard (`b88VRg`).

Phần còn lại của màn là frame/text/icon/path dựng riêng — stepper rail trái, thẻ "việc cần làm",
ô lệnh, và banner "Đang thấy" đều là cấu trúc mới, chưa có component.
