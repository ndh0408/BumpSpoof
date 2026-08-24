# BumpSpoof — Giả lập vị trí GPS (iOS + Android)

App desktop tiếng Việt để **giả lập vị trí GPS** cho iPhone/Android: chấm tuyến trên
bản đồ rồi cho thiết bị "đi" theo như thật — bám đường thực, tốc độ thực, độ cao
theo địa hình, nhiễu GPS tự nhiên, dừng nghỉ ở mỗi điểm tham quan.

Kèm sẵn **320 địa điểm Việt Nam** và **12 tuyến phượt**, trong đó có tuyến xuyên
Việt đầy đủ 320 điểm từ Mũi Cà Mau ra Cột cờ Lũng Cú.

> ⚠️ Chỉ dùng trên thiết bị của chính bạn. Giả lập vị trí có thể vi phạm điều khoản
> của một số ứng dụng — tự cân nhắc rủi ro.

---

## 1. Cài đặt

**Bắt buộc Python 3.13+** nếu muốn kết nối qua WiFi. Lý do: tunnel iOS 17+ dùng
TLS-PSK, mà `ssl.SSLContext.set_psk_client_callback` chỉ có từ Python 3.13. Trên
3.12 mọi thứ khác vẫn chạy nhưng **WiFi thì không thể** — app sẽ báo rõ thay vì
lỗi khó hiểu.

```powershell
cd C:\Users\Admin\Downloads\files
py -3.13 -m pip install -r requirements.txt
py -3.13 main.py
```

---

## 2. Chuẩn bị iPhone

Cắm USB, mở khoá máy, bấm **Tin cậy (Trust)**.

1. **Bật Developer Mode**
   `Cài đặt → Quyền riêng tư & Bảo mật → Chế độ nhà phát triển` → khởi động lại.

2. **Mount Developer Disk Image (DDI)** — bắt buộc cho iOS 17+ thì DVT mới set được
   vị trí. Cắm vào **Xcode** một lần, hoặc dùng **3uTools**, hoặc:
   ```powershell
   pymobiledevice3 mounter auto-mount
   ```
   App **không tự mount** (upload ảnh dễ làm rớt tunnel). Mount sẵn một lần là xong.

3. Trong app chọn **iOS** → **↻ Làm mới thiết bị** → hiện `Tên máy · iOS xx`.

### Kết nối qua WiFi (không cần cáp)

Cần iOS 17+ và Python 3.13+.

1. **Cắm USB**, bấm nút xanh **📶 Bật WiFi cho iPhone này**.
   Nút này bật cờ `EnableWifiConnections` trong domain
   `com.apple.mobile.wireless_lockdown`. **iPhone chỉ quảng bá dịch vụ
   RemotePairing lên mạng sau khi cờ này bật** — chưa bật thì dò mãi không ra.
   App đồng thời ghi nhớ UDID, vì WiFi cần UDID mà mDNS không hề cung cấp.

2. **Rút cáp**, để iPhone cùng WiFi với máy tính, **mở khoá màn hình**.

3. Chuyển nút **USB → WiFi**, bấm **↻ Làm mới thiết bị**.

Thứ tự dò: địa chỉ đã nhớ lần trước (tức thì) → mDNS → quét TCP dải /24. Bước
quét mất ~35 giây và chỉ cần khi router chặn mDNS (khá phổ biến — multicast bị
chặn nhưng TCP vẫn qua). Địa chỉ tìm được sẽ được nhớ nên lần sau vào ngay.

Tunnel chạy ở chế độ **userspace** (stack PyTCP thuần Python) nên **không cần
quyền Administrator**.

---

## 3. Chuẩn bị Android (tuỳ chọn)

Máy tính cần `adb` trong PATH. Bật **USB debugging**. App thử lần lượt:

1. **Companion APK** — **tự cài từ APK đi kèm**: nếu máy chưa có companion và
   build có sẵn `bumpspoof-companion.apk`, app tự chạy `adb install -r` khi kết
   nối (không cần cài tay). Sau đó vẫn phải chọn thủ công:
   `Developer Options → Chọn app mock location → BumpSpoof Companion` (bước này
   Android bắt làm tay — app không tự bật được). Companion nói **giao thức v2**:
   bắt tay `hello/hello_ack` và **ACK từng fix**, nên HUD biết fix nào đã được
   điện thoại áp dụng thật sự (phân biệt với gói chỉ mới gửi đi).

   Companion chiếm **ba provider**: `gps`, `network` và `fused`. Đây là điểm
   quyết định: gần như mọi ứng dụng hiện đại đọc vị trí qua Google Play
   Services, tức provider `fused` — bản chỉ chiếm `gps` vẫn hiện đúng vị trí
   trong Cài đặt nhưng để các app đó ngồi im ở toạ độ thật cũ. Provider nào
   chiếm được sẽ báo về trong `hello_ack` và hiện ở Doctor (dòng
   **Phủ provider**); thiếu `fused` là cảnh báo, không phải im lặng.

   > Companion là một Gradle project đầy đủ tại [`android_companion/`](android_companion/).
   > Build: `cd android_companion && ./gradlew assembleDebug` (wrapper ghim
   > Gradle 8.14, chỉ cần JDK 17). CI build lại ở mỗi push. APK đã build sẵn
   > nằm trong repo tại `core/resources/android/bumpspoof-companion.apk` để nút
   > "Cài Companion" chạy được ngay trên bản checkout.
   > Vị trí do test provider cung cấp **mang cờ mock của Android** — xem mục
   > "Tương thích ứng dụng bên thứ ba" dưới đây.

2. **Console giả lập** — `adb emu geo fix`. Dùng cho **mọi giả lập nền QEMU**:
   AVD của Android Studio, LDPlayer, MuMu, BlueStacks. Đặt vị trí ở tầng giả
   lập nên hệ điều hành khách coi đó là GPS bình thường.
   **Không dùng được trên máy Android thật** — máy thật không có console này.
3. **`cmd location`** — Android 10+, **không cần APK**, chạy được trên **máy
   thật** và cloud-phone. App tự cấp `mock_location` cho adb shell. Vị trí tạo
   ra mang cờ `isFromMockProvider = true`.

Chính sách fallback (Cài đặt › Kết nối): **warn** (mặc định) — rơi vào backend
hạn chế thì cảnh báo nổi; **auto** — im lặng; **strict** — không tự rơi vào
`cmd location`. Màn Thiết bị luôn hiển thị backend đang chạy, trạng thái mock
và cảnh báo tương ứng.

### Tương thích ứng dụng bên thứ ba

Một số ứng dụng kiểm tra Mock Location bằng nhiều tín hiệu:
`Location.isMock()`, tín hiệu toàn vẹn thiết bị, tính nhất quán chuyển động,
chính sách location nền và heuristic phía server. BumpSpoof **không cam kết**
mọi ứng dụng sẽ chấp nhận vị trí mô phỏng và **không tìm cách vượt qua** các cơ
chế kiểm tra đó:

- Companion / `cmd location`: vị trí do *test provider* cung cấp → Android đánh
  dấu mock, một số app sẽ từ chối.
- Console giả lập (`geo fix`): nạp ở tầng phần cứng ảo, hệ điều hành khách thấy
  như GPS thật — nhưng đây là môi trường giả lập, không phải máy thật.
- iOS (DVT/DtSimulate): Core Location mô phỏng trong tiến trình, không có khái
  niệm cờ mock công khai.

Trạng thái mock của từng backend hiển thị trung thực ngay trong app (màn Thiết
bị và màn Mô phỏng).

**Đã đo thật (2026-08-25, Android 14 / SDK 34, backend companion v2.1.0):**
vị trí mô phỏng vào được cả bốn provider hệ thống (`gps`, `network`, `fused`,
`passive`) và Android gắn cờ `mock` cho tất cả, đúng như thiết kế. Ứng dụng
**Bump** (`co.amo.android.location` 2.107.1) vẫn **không** dời theo: nó có đọc
vị trí (appops ghi nhận `FINE_LOCATION` và `MONITOR_HIGH_POWER_LOCATION` đang
chạy) nhưng giữ nguyên vị trí cũ, và log của nó cho thấy một mô hình toàn vẹn
thiết bị riêng (`is_emulator`, `is_rooted`). Nói cách khác Bump lọc vị trí mang
cờ mock ở phía nó.

Đây là kết quả **quan sát tham khảo**, không phải tiêu chí phát hành, và
BumpSpoof **sẽ không** thêm cách vượt qua nó: che cờ mock, giả mạo
`Location.isMock()`, vượt Play Integrity hay móc vào app bên thứ ba đều nằm
ngoài phạm vi dự án. Nếu ứng dụng bạn cần dùng cũng lọc mock thì BumpSpoof
không phải công cụ phù hợp cho ứng dụng đó.

Giả lập không chạy được companion thì không sao — chọn **Android**, bấm
**↻ Làm mới thiết bị**, thấy serial rồi **▶ Chạy**.

**LDPlayer:** LDPlayer 9 / Android 14, ADB ở `127.0.0.1:5555` (cũng hiện là
`emulator-5554` — app tự gộp còn một dòng). Đã đo thật: 15/15 gói tới nơi, cả
ba provider `gps` / `network` / `fused` đều đổi, Google Maps hiện đúng chấm.

> **Số đo đó thu được trên nhánh `cmd location`.** Code hiện tại (từ commit
> `8aaa9c8`) định tuyến LDPlayer/MuMu sang nhánh `emu geo fix` trước, nên
> **nhánh đó chưa được đo lại**. Xem
> [HARDWARE_TEST_PLAN.md](HARDWARE_TEST_PLAN.md) §3.
>
> Nhánh **companion** thì đã đo lại (2026-08-25): 198/198 fix được ACK liên tục
> trong 5 phút, cả bốn provider đổi theo. Xem §3 của cùng tài liệu.

> App bắt buộc phải thấy gói `co.bumpspoof.companion` mới chọn đường companion.
> Lý do: `adb forward` mở cổng ở máy tính **bất kể** phía điện thoại có ai nghe
> hay không, nên phép thử "mở socket được là có companion" luôn đúng — app từng
> báo "Đã kết nối companion APK" trên máy chưa hề cài APK, rồi mọi lệnh gửi im
> lặng thất bại và không bao giờ rơi xuống `cmd location`.

---

## 4. Cách dùng

### Chạy một tuyến có sẵn

Mục **TUYẾN** → ô tuyến → chọn một **Tuyến dựng sẵn** → **Tải** → **▶ Chạy tuyến
theo map**. 12 tuyến dựng sẵn được **sinh trực tiếp từ 320 địa điểm** (không phải
toạ độ chép tay), nên mọi waypoint đều là địa danh có thật.

| Tuyến dựng sẵn | Số điểm | Ghi chú |
|---|---|---|
| 🇻🇳 Xuyên Việt đầy đủ — Cà Mau → Lũng Cú | 320 | toàn bộ địa danh, chạy dọc đất nước |
| 🇻🇳 Xuyên Việt rút gọn — mỗi tỉnh 1 điểm | 68 | bản spine gọn theo tỉnh |
| ⛰️ Cung Đông – Tây Bắc | 56 | Hà Giang, Lào Cai, Cao Bằng… |
| 🌾 Miền Tây sông nước | 55 | vòng đồng bằng sông Cửu Long |

Thêm 8 tuyến theo tỉnh/thành: **Hà Nội** (20), **Sài Gòn** (18), **Huế** (16),
**Đà Nẵng** (9), **Đà Lạt** (11), **Nha Trang** (8), **Hạ Long** (8),
**Phú Quốc & Kiên Giang** (9).

Quãng đường thật và ETA hiện trên thanh trạng thái sau khi **Tải** rồi bật
**Bám đường thật (OSRM)** — con số phụ thuộc đường nên app tính trực tiếp thay vì
ghi cứng.

### Tự chấm tuyến

1. **CÔNG CỤ BẢN ĐỒ** = *Chấm tuyến* → bấm lên bản đồ để thêm điểm (cần ≥ 2).
2. Chọn **Tốc độ**: Đi bộ 5 · Xe đạp 15 · Xe máy 40 · Ô tô 60 km/h, hoặc *Tự nhập*.
   Nhãn dưới luôn hiện km/h thật; trên 200 km/h sẽ cảnh báo vàng vì iPhone bắt
   đầu thấy nhảy cóc.
3. Bật **Bám đường thật (OSRM)** và chọn loại đường (ô tô / đi bộ / xe đạp).
4. **▶ Chạy tuyến theo map**.

### Giữ vị trí lâu (Stay)

Màn **MÔ PHỎNG** › *Giữ vị trí lâu*: đứng yên một chỗ để thử ứng dụng cần vị trí
liên tục / nền. Chọn preset **3 · 5 · 10 phút** hoặc **Không giới hạn**, bấm
**Giữ vị trí tại điểm hiện tại**:

- Vẫn là chế độ STATIC của engine (không có worker thứ hai), refresh chậm
  ~1,5 s với nhiễu nhẹ liên quan thời gian (OU process) — không phải random
  jitter từng tick.
- **Hết giờ chỉ báo toast "Đã hoàn tất thời gian giữ vị trí" rồi app TIẾP TỤC
  giữ** tới khi bấm Dừng — timer thông báo, không tự dừng.
- Telemetry hiển thị: thời gian đã giữ, số fix thành công/thất bại, chuỗi fix
  liên tục, tuổi fix gần nhất. Backend có ACK (companion v2) thì đếm fix đã
  được áp; không thì ghi rõ `best_effort` (đếm gói đã gửi).
- Rớt kết nối ngắn không reset đồng hồ giữ vị trí — chỉ reset chuỗi fix liên
  tục. Đổi điểm hoặc chạy phiên mới mới reset.

### Các nút khác

- **Nhảy tới**: đổi công cụ rồi bấm bản đồ để dời vị trí ngay lập tức.
- **🕹 Chế độ tự do**: đứng một chỗ rồi kéo joystick (hoặc `← ↑ → ↓`) để đi bộ.
- **Tìm & tới**: gõ tên địa điểm bất kỳ ở VN (qua Nominatim).
- **Địa điểm**: lọc theo vùng trước (Nam 94 · Trung 98 · Bắc 46 · Đông Bắc 32 ·
  Tây Nguyên 26 · Tây Bắc 24) rồi chọn — 320 điểm trong một danh sách thì không
  chọn nổi.
- **Nghỉ ở mỗi điểm** (0–180 giây): dừng lại ở từng waypoint. Đi 1.900 km một mạch
  không nghỉ là chuyện không có thật.
- **Độ cao thật theo địa hình**: lấy độ cao mặt đất dọc tuyến (OpenTopoData SRTM
  30 m, dự phòng Open-Elevation). Tắt thì dùng 10 m cố định ở mọi nơi.
- **Lặp lại tuyến** / **Đi rồi quay lại** — xem bảng bên dưới, có bẫy.

| Tick gì | Đến cuối tuyến thì |
|---|---|
| không tick | dừng hẳn |
| **chỉ** Lặp lại tuyến | **nhảy tức thì** về điểm đầu rồi chạy lại |
| chỉ Đi rồi quay lại | quay đầu đi ngược về, rồi dừng |
| **cả hai** | đi → quay về → đi tiếp, lặp mãi |

Muốn chạy vòng liên tục mà không teleport thì phải tick **cả hai**.

Thanh trên bản đồ hiện **trạng thái · toạ độ · tốc độ · độ cao · tiến độ/ETA**.
**■ Dừng** để khôi phục vị trí GPS thật.

Dữ liệu lưu ở `~/.bumpspoof/`: `tours.json`, `favorites.json`, `devices.json`,
`routes/` (đệm tuyến), `tiles/` (đệm ảnh bản đồ).

---

## 5. Vài quyết định thiết kế đáng biết

**Nhịp gửi co theo tốc độ.** Một fix cách fix trước 80 m bị Core Location hiểu là
*teleport* — nó ghim thẳng pin thay vì vẽ chuyển động. App tự tăng nhịp gửi (tới
8 lần/giây) để mỗi bước nhảy luôn dưới ~12 m. Màn hình máy tính thì chỉ vẽ lại 5
lần/giây, tách riêng khỏi nhịp gửi thiết bị.

**Định tuyến từng chặng.** Nhét cả 9 waypoint vào một request OSRM mất 10–17 giây
và hay vượt timeout; tách thành từng cặp thì mỗi chặng ~2 giây, retry được, và có
engine dự phòng (FOSSGIS). Chặng nào thất bại thì app **báo ra màn hình** chứ
không âm thầm nối đường thẳng.

**Chặng vượt biển.** OSRM luôn bám điểm gần nhất, nên hỏi đường ra Côn Đảo nó trả
về tuyến kết thúc cách đó 88 km ở bờ Vũng Tàu. App kiểm tra điểm cuối có đúng chỗ
đã hỏi không; lệch quá 3 km thì nhận đó là chặng đi tàu và vẽ tuyến vượt biển.

**Đệm tuyến.** Tuyến 320 điểm mất ~5 phút định tuyến. Kết quả chỉ phụ thuộc
waypoint nên tính một lần rồi lưu — lần sau mở trong 0,26 giây.

**Rút gọn giữ hình dạng.** Đường 503.000 điểm không vẽ nổi lên canvas. Lấy mẫu đều
theo chỉ số thì nhanh nhưng **cắt góc** — đo được lệch tới 1.190 m so với đường
thật. Dùng Douglas-Peucker thì lệch còn 6 m. Bản rút gọn được tính sẵn và lưu cùng
đệm tuyến, vì làm lúc vẽ sẽ treo UI 17 giây.

**Đệm ảnh bản đồ.** TkinterMapView gọi `requests.get` trần cho từng ô, không tái
dùng kết nối, và tuỳ chọn `database_path` của nó chỉ đọc — tải về không bao giờ
ghi lại. App thay bằng một `Session` có pool cộng đệm PNG trên đĩa: 8 ô mất 2,36s
→ 0,60s, lần sau đọc từ đĩa còn 0,039s.

---

## 6. Cấu trúc dự án

```
main.py                 # điểm chạy
ui_bridge.py            # cầu nối web UI ↔ core (Api + UiBus, hàng đợi sự kiện)
tile_server.py          # HTTP loopback phục vụ webui/ + đệm ảnh bản đồ
tools/stability_probe.py         # đo độ ổn định kết nối (rớt / tự phục hồi)
core/
  models.py             # từ vựng chung: Coordinate, EngineState + bảng chuyển trạng thái
  errors.py             # cây exception; mỗi lỗi kèm câu giải thích cho người dùng
  geo.py                # toán GPS + rút gọn đường (Douglas-Peucker)
  route.py              # Polyline + bám đường từng chặng + nhận diện chặng biển
  route_cache.py        # đệm tuyến đã định (~/.bumpspoof/routes)
  routefile.py          # nhập/xuất GPX/KML/CSV, chặn XML-bomb, cap kích thước
  elevation.py          # độ cao địa hình dọc tuyến
  noise.py              # nhiễu GPS tự nhiên
  places.py             # 320 địa điểm VN + lọc theo vùng + geocoding
  tours.py              # 12 tuyến dựng sẵn, sinh từ 320 địa điểm
  storage.py            # tour / yêu thích / thiết bị đã nhớ / wizard v2
  tiles.py              # đệm ảnh bản đồ + tái dùng kết nối
  resources.py          # định vị tài liệu đóng gói (checkout/wheel/frozen)
  debug_bundle.py       # ZIP gỡ lỗi đã lọc (không UDID/IP/secret)
  diagnostics.py        # doctor hệ thống + doctor Android/iOS → PASS/WARN/UNKNOWN/FAIL
  logging_setup.py      # log ra file xoay vòng, che UDID/PSK trước khi ghi
  engine.py             # phát tuyến, nghỉ chân, độ cao, tự nối lại, StayProfile + telemetry
  transport/
    base.py             # giao diện chung cho mọi transport
    status.py           # BackendId/MockState/ErrorCode — trạng thái có cấu trúc
    android_adb.py      # Android qua ADB: companion v2 (ACK), emu, cmd + fallback policy
    ios.py              # iOS: DVT (17+) + DtSimulateLocation (16), USB & WiFi
    ios_wifi.py         # dò iPhone trên LAN (mDNS + quét TCP)
webui/                  # giao diện web mặc định (HTML/CSS/JS + Leaflet, offline fonts)
ui/                     # giao diện Tk cũ (--tk)
  app.py                # cửa sổ chính
  dispatcher.py         # cầu nối luồng nền → luồng Tk (hàng đợi + gộp cập nhật)
  control_panel.py      # cột điều khiển
  map_panel.py          # bản đồ + marker
  joystick.py, theme.py
android_companion/      # project Gradle đầy đủ của companion APK (protocol v2)
legacy/                 # bản một-file cũ (tham khảo)
```

---

## 7. Xử lý sự cố

### iOS — USB

| Hiện tượng | Cách xử lý |
|---|---|
| "Không thấy iPhone" | Cắm USB, mở khoá, bấm Tin cậy. |
| "Chưa mount Developer Disk Image" | Cắm Xcode một lần, hoặc `pymobiledevice3 mounter auto-mount`. |
| Lỗi tunnel trên iOS 17.0–17.3 | Chạy app bằng Administrator, hoặc mở sẵn `pymobiledevice3 remote tunneld`. |

### iOS — WiFi

| Hiện tượng | Nguyên nhân |
|---|---|
| "WiFi cần Python 3.13+" | Đang chạy bằng 3.12. Dùng `py -3.13 main.py`. |
| Dò mãi không ra iPhone | Chưa bấm nút xanh 📶 khi cắm USB → iPhone chưa quảng bá RemotePairing. Hoặc còn cắm cáp, hoặc đang khoá màn hình. |
| mDNS ra 0 nhưng máy vẫn trong mạng | Router chặn multicast. App tự chuyển sang quét TCP dải /24 (~35 giây). |
| `OSError: [Errno 5] Access is denied` | Tunnel đang tạo card mạng ảo ở tầng kernel (cần Administrator). App đã bật chế độ userspace; nếu vẫn gặp thì `pip install -U pymobiledevice3 pmd-pytcp`. |
| `OSError: [WinError 121] semaphore timeout` | RSD đang nối bằng socket thường, trong khi tunnel userspace chỉ tồn tại trong tiến trình. Đã sửa bằng `UserspaceDialPlane`; gặp lại nghĩa là bản pymobiledevice3 quá cũ. |
| Bắt tay thất bại ở mọi cổng | iOS đổi cổng RemotePairing mỗi lần khởi động. App duyệt lần lượt các cổng mở, mỗi cổng 8 giây. Thử khởi động lại iPhone rồi dò lại. |

### Android

| Hiện tượng | Cách xử lý |
|---|---|
| "Không kết nối được companion (:12345)" | Bản cũ. Cập nhật code: giả lập Android 10+ không cần APK. |
| Thấy `emulator-5554` nhưng bấm Chạy là lỗi | Companion chưa cài. App phải tự chuyển sang `cmd location`. Nếu vẫn lỗi: `adb devices` phải ra `device`, không phải `offline`. |
| **Đã kết nối nhưng app KHÔNG có vị trí** | Một số giả lập (LDPlayer) có `adb shell` nhận lệnh qua stdin mà **không thực thi** → app tưởng đã gửi nhưng vị trí không đổi. App nay **tự dò**: nếu shell không "ăn", nó chuyển sang gửi từng gói một (one-shot) chắc chắn hơn, và tự **bật location + cấp quyền mock cho adb**. Nếu vẫn không: vào *Tùy chọn nhà phát triển → Chọn ứng dụng vị trí giả* và chọn một app (hoặc dùng companion APK). **Không cần root.** |
| Thấy LDPlayer 2 lần (`emulator-5554` và `127.0.0.1:5555`) | Cùng một máy — app tự gộp còn 1 dòng. |
| Google Maps nhảy, Snapchat không | Snapchat hay cache / từ chối cờ mock. Đóng hẳn app (không vuốt), mở lại. |
| `adb emu` báo refused port 5554 | Không có console giả lập — bình thường trên máy thật và cloud-phone. App tự rơi xuống `cmd location`. |
| App chia sẻ vị trí (Zenly/Life360…) không nhận vị trí giả | Đúng như thiết kế của app đó: chúng lọc cờ `isFromMockProvider`. BumpSpoof không tìm cách vượt qua kiểm tra này — xem [CONTRIBUTING.md](CONTRIBUTING.md). |

> **Đã đo trên LDPlayer 9 / Android 14** (chuỗi model do giả lập báo là
> `Honor OXF-AN00` — đây là giả lập chạy trên PC, không phải máy Honor thật):
> kết nối bằng `cmd location`, vị trí giả cập nhật liên tục theo tuyến, và
> **Google Maps hiện đúng chấm xanh** — không cần root, không cần APK.
> Mức kiểm chứng: **hardware-tested** trên nhánh `cmd location`; nhánh
> `emu geo fix` hiện được ưu tiên thì **chưa đo lại**.

### Chạy giữa chừng

| Hiện tượng | Cách xử lý |
|---|---|
| Rớt kết nối giữa chuyến | Mặc định app tự thử lại **không giới hạn** tới khi bấm Dừng (giãn cách 2→60 giây), **giữ nguyên vị trí trên tuyến** nên nối lại là đi tiếp đúng chỗ. Đặt giới hạn thời gian ở Cài đặt › Kết nối (xem §8). |
| iPhone đứng im giữa chuyến | Chạy `py -3.13 tools/stability_probe.py 150` để xem có rớt thật không. |
| Khoá màn hình khi dùng **WiFi** | **Không chạy được** — xem §8. Dùng USB, hoặc đặt `Cài đặt → Màn hình & Độ sáng → Tự động khoá → Không bao giờ`. |
| Khoá màn hình khi dùng **USB** | Chạy bình thường. Đo 150 giây: 300/300 gói tới máy, 0 rớt. Đây là cách để treo qua đêm. |
| Chấm nhảy cóc trên iPhone | Tốc độ quá cao. Giữ dưới 200 km/h. |
| Bản đồ giật lúc mới mở | Đang tải ảnh bản đồ lần đầu. Vùng đã xem một lần sẽ vào tức thì nhờ đệm đĩa. |


---

## 8. Khoá màn hình / treo qua đêm

**Mức kiểm chứng: `hardware-tested`.** Đo trên iPhone cá nhân của chủ repo
bằng `py -3.13 tools/stability_probe.py 150`, cùng một bài 150 giây, chỉ khác
đường kết nối:

| | WiFi | USB |
|---|---|---|
| Nối mới khi máy **đang khoá** | ✗ bắt tay treo, quá 8s | ✓ được |
| Gói iPhone thật sự nhận | 183/240 — **chết ở giây 95** | **300/300** |
| Số lần rớt | 1, không tự phục hồi | 0 |

**Kết luận: treo qua đêm thì dùng USB.** Cắm sạc + cáp, khoá màn hình, chạy tuyến.

> ⚠️ **Số đo này có trước bản vá IOS-001** (một `except` lồng tuple làm chết
> đường tự dựng lại kênh DVT). Con số "0 lần rớt" trên USB vì thế **chưa từng
> chạm vào đường phục hồi** — không có cú rớt nào để nó lộ ra. Nên đo lại trên
> bản hiện tại; xem [HARDWARE_TEST_PLAN.md](HARDWARE_TEST_PLAN.md) §5.
>
> Các phiên bản iOS khác chưa được đo. Bảng ma trận đầy đủ (cái gì đã thử, cái
> gì chưa) nằm ở HARDWARE_TEST_PLAN §2 — đừng suy ra "hỗ trợ iOS 17" từ mục này.

### Vì sao WiFi chết mà USB không

Đo riêng từng lớp trong lúc iPhone đang khoá:

```
TCP cổng 49152   MỞ,  trả lời 0.00s
TCP cổng 62078   MỞ
mDNS quảng bá    vẫn chạy, thấy 1 thiết bị
bắt tay RemotePairing   TREO
```

Mạng thông hoàn toàn. iOS chủ động **chặn thao tác ghép đôi (pairing) khi máy
khoá** — đây là cơ chế bảo mật, không có hộp thoại nào bấm "đồng ý" để tắt.
USB đi qua **usbmux** với pair record đã lưu sẵn nên không phải bắt tay lại,
vì vậy khoá màn hình không đụng tới.

### Cách tự kiểm chứng

```powershell
py -3.13 tools/stability_probe.py 150 --usb
```

Nối xong nó đếm ngược 5 giây — khoá màn hình lúc đó. Con số cần xem là
**"gói iPhone THẬT SỰ nhận"**, không phải "gói đưa vào hàng đợi": hàng đợi vẫn
nuốt gói bình thường kể cả khi tunnel đã chết, nên đếm ở đầu vào sẽ báo "ổn
định hoàn toàn" cho một kết nối thực ra đã đứt.

### Nếu vẫn rớt giữa đêm

App thử nối lại **không giới hạn theo mặc định** (giãn cách 2s → 60s; đặt
giới hạn phút ở Cài đặt › Kết nối), giữ nguyên vị trí trên
tuyến nên nối lại là đi tiếp đúng chỗ. Ngoài ra, kể cả khi kênh chết hẳn thì
**vị trí giả cuối cùng vẫn nằm nguyên trên máy** — iPhone đứng im ở đó chứ
không bật lại vị trí thật.

---

## 9. Tiện ích trong app

- **🩺 Chẩn đoán** (mục HỖ TRỢ) hoặc `py -3.13 main.py --doctor`: kiểm tra Python,
  các thư viện, khả năng WiFi (TLS-PSK), `adb`, thư mục dữ liệu, và mạng (OSRM /
  Nominatim / tiles) — báo PASS/WARN/FAIL để biết thiếu gì trước khi chạy.
- **📁 Mở log**: log ghi ở `~/.bumpspoof/logs/` (xoay vòng, **đã che UDID/PSK**).
- **📂 Nhập / 💾 Xuất GPX**: nhập tuyến từ **GPX / KML / CSV**, xuất tuyến đang
  chấm ra các định dạng đó (dùng chung với app bản đồ khác).

## 10. Kiểm thử & phát triển

```powershell
py -3.13 -m pip install -r requirements.txt -r requirements-dev.txt
py -3.13 -m pytest          # không cần thiết bị hay mạng
py -3.13 -m ruff check core ui main.py
```

Bộ test bao trùm phần lõi không cần phần cứng: toán GPS + rút gọn Douglas-Peucker,
định tuyến từng chặng (mock OSRM), nhận diện chặng biển, đệm tuyến (kể cả file
hỏng), độ cao (mock mạng), nhiễu GPS, 320 địa điểm, 12 tuyến dựng sẵn, vòng đời
engine (lặp / đi-về / nghỉ chân / ETA / tự nối lại), transport Android (mock adb),
nhập/xuất GPX/KML/CSV (kể cả chống XML-bomb), che secret trong log, chẩn đoán, và
logic UI. Các đường **cần phần cứng thật** — iPhone qua USB/WiFi, tunnel iOS 17+,
máy Android thật — không tự động hoá được ở đây; dùng `tools/stability_probe.py` để đo trực
tiếp khi có máy.

**Đóng gói .exe / installer:** xem [`packaging/BUILD.md`](packaging/BUILD.md)
(PyInstaller → thư mục chạy không cần Python, rồi Inno Setup → `BumpSpoof-Setup.exe`).

`tools/stability_probe.py` đo độ ổn định kết nối thật (rớt / tự phục hồi) — cần iPhone.

## 11. Quyền riêng tư

- Toàn bộ dữ liệu ở **local**: `~/.bumpspoof/` (tour, yêu thích, thiết bị đã nhớ,
  đệm tuyến, đệm ảnh bản đồ). Không có máy chủ của app, **không telemetry**,
  không âm thầm tải tuyến của bạn đi đâu.
- App có gọi dịch vụ ngoài **chỉ để** định tuyến (OSRM, FOSSGIS), tìm địa điểm
  (Nominatim/OpenStreetMap), độ cao (OpenTopoData, Open-Elevation) và ảnh bản đồ
  (OpenStreetMap tiles). Toạ độ bạn chấm sẽ được gửi tới các dịch vụ này khi bật
  các tính năng tương ứng — tắt "Bám đường thật" và "Độ cao thật" nếu muốn tránh.
- `devices.json` lưu UDID + tên iPhone + địa chỉ WiFi gần nhất để khỏi dò lại.
  Đây là dữ liệu nhạy cảm ở mức thiết bị — file nằm trong thư mục người dùng, và
  `.gitignore` đã chặn `.bumpspoof/` khỏi bị commit.

> ⚠️ **Chỉ dùng trên thiết bị của chính bạn.** Giả lập vị trí có thể vi phạm điều
> khoản dịch vụ của một số ứng dụng. Công cụ này dành cho phát triển / kiểm thử /
> dùng cá nhân, **không** nhằm gian lận, né anti-cheat hay lừa dịch vụ.
