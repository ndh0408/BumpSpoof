# Giới hạn đã biết

Mọi thứ ở đây là **hạn chế thật của bản hiện tại**, không phải bug chờ sửa
trong tuần này. Danh sách này tồn tại để không ai phải tự phát hiện lại.

Ký hiệu mức kiểm chứng dùng xuyên suốt tài liệu dự án:

| Nhãn | Nghĩa |
|---|---|
| **hardware-tested** | Đã chạy trên thiết bị thật, có số đo |
| **integration-tested** | Đã chạy end-to-end với mock/giả lập, không có phần cứng thật |
| **unit-tested** | Chỉ có test đơn vị |
| **untested** | Chưa có test nào |

---

## 1. Nền tảng

### Chỉ chạy trên Windows (thực tế)

Code lõi là Python thuần và **về nguyên tắc** chạy được trên macOS/Linux,
nhưng:

- `core/transport/ios.py` gọi `ctypes.windll` trong `_is_admin()` — có
  try/except nên không nổ, nhưng luôn trả `False` ngoài Windows.
- `core/logging_setup.py` dùng `os.startfile` cho Windows, có nhánh `open` /
  `xdg-open` cho macOS/Linux — **untested**.
- Đóng gói (`packaging/`) chỉ có PyInstaller + Inno Setup, tức chỉ Windows.
- CI chỉ chạy `windows-latest`.

→ macOS/Linux: **untested**, không tuyên bố hỗ trợ.

### WiFi bắt buộc Python 3.13+

Tunnel iOS 17+ dùng TLS-PSK, mà `ssl.SSLContext.set_psk_client_callback` chỉ
có từ Python 3.13. Trên 3.12 đường WiFi **không thể chạy**, không có cách vòng.
USB vẫn chạy bình thường trên 3.12.

---

## 2. iOS

### iOS 17+ cần DDI đã mount sẵn

App **không tự mount** Developer Disk Image. Kinh nghiệm từ dự án tham khảo:
việc upload DDI hay làm rớt tunnel đang mở. App chỉ phát hiện và cảnh báo; bạn
phải mount bằng Xcode, 3uTools, hoặc `pymobiledevice3 mounter auto-mount`.

### Khoá màn hình khi dùng WiFi

Không chạy được, và **không phải lỗi app**. iOS chủ động chặn thao tác ghép đôi
(pairing) khi máy khoá — đây là cơ chế bảo mật, không có hộp thoại nào bấm
"đồng ý" để tắt. USB đi qua usbmux với pair record đã lưu nên không phải bắt
tay lại. Chi tiết + số đo: README §8. **hardware-tested**.

### iOS 17.0–17.3 cần quyền Administrator

`UserspaceRsdTunnel` (không cần admin) chỉ có từ 17.4. Với 17.0–17.3 phải chạy
app bằng Administrator, hoặc chạy sẵn `pymobiledevice3 remote tunneld`.

### Chỉ một iPhone tại một thời điểm

`create_using_usbmux()` được gọi không kèm UDID nên lấy máy đầu tiên. Cắm hai
iPhone thì hành vi không xác định. **untested**.

### Quét WiFi sâu là quét cổng thật

Khi mDNS bị router chặn, "Quét sâu" duyệt 16.384 cổng trên các host trả lời ở
cổng lockdown 62078. Mất khoảng 35 giây, tạo lưu lượng đáng kể trong LAN, và
**không huỷ được giữa chừng**. Chỉ nên dùng trên mạng của chính bạn.

---

## 3. Android

### `adb emu geo fix` chỉ dùng được với giả lập

Đường này nói chuyện với console QEMU của giả lập. Máy Android thật không có
console đó, nên rơi xuống `cmd location`.

### Ứng dụng chặn mock location

Vị trí đặt bằng `cmd location providers set-test-provider-*` mang cờ
`isFromMockProvider = true`. Ứng dụng nào lọc cờ đó — nhiều app chia sẻ vị trí
kiểu Zenly/Life360, một số app ngân hàng và game — sẽ **không nhận** vị trí giả.
Đó là hành vi cố ý của những app đó.

### Cần chọn "ứng dụng vị trí giả" trên một số máy

Trên nhiều thiết bị thật, `appops set com.android.shell android:mock_location
allow` là chưa đủ; phải vào Tuỳ chọn nhà phát triển → "Chọn ứng dụng vị trí
giả". App phát hiện được tình huống này (probe qua `dumpsys location`) và báo
rõ thay vì chạy mà không đặt được gì.

### Companion APK là nhị phân được commit vào repo

`android_companion/` là **Gradle project đầy đủ** có wrapper
(`./gradlew assembleDebug`, chỉ cần JDK 17) với protocol v2 (handshake + ACK).

APK đã build **được commit** vào `core/resources/android/bumpspoof-companion.apk`
vì `core/resources.py` phải tìm thấy nó lúc chạy — bản checkout không có file
này thì nút "Cài Companion" chết. Hệ quả phải chấp nhận: mỗi lần sửa companion
là phải build lại và commit lại nhị phân, nếu không APK trong repo sẽ lệch với
mã nguồn. `.gitignore` có dòng phủ định riêng cho đúng đường dẫn này (`*.apk`
vẫn chặn mọi APK khác) — **đừng dọn dòng đó đi**: trước 2.1.0 nó chính là thứ
đã âm thầm nuốt file, khiến commit "bundle companion apk" thực ra không hề kèm
APK nào.

### Vị trí companion vẫn mang cờ mock — và một số app từ chối vì thế

Companion dùng đúng API test provider của Android (`addTestProvider`
+ `setTestProviderLocation`) cho `gps`, `network` và `fused`, nên hệ thống đánh
dấu vị trí là mock như thiết kế. App **báo trung thực** trạng thái này ở màn
Thiết bị/Mô phỏng và **không** tìm cách che nó.

Đo thật ngày 2026-08-25 trên Android 14: **Bump** (`co.amo.android.location`)
đọc vị trí nhưng không dời theo vị trí mô phỏng — nó lọc ở phía nó. Muốn qua
được thì phải che cờ mock ở tầng hệ thống (root/Xposed hoặc ROM sửa), tức là
đúng những kỹ thuật dự án này **cố ý không làm**. Ghi ở đây để không ai mất
thời gian tìm "lỗi" trong BumpSpoof: về phía BumpSpoof, vị trí đã tới nơi.

### Provider `fused` có thể không chiếm được trên vài ROM

`addTestProvider("fused")` chỉ chắc chắn có từ API 31. ROM cũ hoặc ROM tuỳ biến
có thể từ chối riêng provider này; companion vẫn chạy với `gps`/`network`. Khi
đó Doctor báo **Phủ provider** ở mức WARN, vì ứng dụng dùng Google Play Services
sẽ không thấy vị trí mô phỏng.

---

## 4. Toán GPS

### Nội suy tuyến tính trên chặng rất dài

`geo.lerp` nội suy trong không gian lat/lon, không phải theo cung tròn lớn.
Trên chặng ~10.000 km sai lệch lên tới **~29 %** (đo được, ghim trong
`tests/test_geo_properties.py::test_lerp_long_segment_deviation_is_documented_not_silent`).

Không ảnh hưởng thực tế: engine chỉ gọi `lerp` giữa hai đỉnh polyline liền kề,
mà chặng thẳng đã được `_densify` chẻ nhỏ 25 m trước đó. Trong khoảng ≤ 200 km
sai lệch dưới 1 %.

### Đơn giản hoá tuyến gần cực

`geo.simplify` chiếu phẳng bằng `cos(lat)`, có sàn 0.05 để không sụp hẳn ở
vùng cực. Vẫn là xấp xỉ mặt phẳng; với tuyến ở vĩ độ > 85° kết quả chọn đỉnh
không tối ưu. Không liên quan tới phạm vi dùng thực tế (Việt Nam).

### Kinh tuyến 180°

Đã sửa (`lerp`, `simplify` đều unwrap kinh độ) và có test. Nhưng
**không có tuyến dựng sẵn nào đi qua đó**, nên đường này chỉ **unit-tested**.

---

## 5. Định tuyến & mạng

### Phụ thuộc máy chủ OSRM công cộng

Dùng `router.project-osrm.org`, dự phòng `routing.openstreetmap.de`. Cả hai là
dịch vụ miễn phí do cộng đồng vận hành, **không có SLA**, có thể giới hạn tốc
độ hoặc ngừng. Không snap được thì tuyến đi thẳng — app báo rõ chứ không giấu.

### Tuyến dài mất rất nhiều thời gian lần đầu

Tuyến "Xuyên Việt đầy đủ" có 320 waypoint = 319 chặng, mỗi chặng một request.
Lần đầu mất khoảng **10 phút**. Sau đó `route_cache` làm cho tức thì.

Đóng cửa sổ hoặc bấm ■ Dừng sẽ **bỏ dở** việc tìm đường trong khoảng 2 giây
(kiểm tra giữa các chặng), thay vì giữ tiến trình sống hết mười phút. Nhưng
**chưa có nút Huỷ riêng**, và phần đã snap được của lần bỏ dở **không được
cache** — lần sau vẫn phải chạy lại từ đầu.

### Độ cao dựa vào OpenTopoData

Giới hạn 100 điểm/request và 1 request/giây, nên tuyến dài mất vài giây. Hỏng
thì độ cao lùi về mặc định 10 m — chuyến vẫn chạy.

---

## 6. Giao diện

### Cài đặt đã có — nhưng một số tinh chỉnh vẫn là theo phiên

Màn **Cài đặt** (web UI) lưu bền vững qua `~/.bumpspoof/settings.json`: tốc độ,
nhiễu, nghỉ chân, định tuyến, kết nối, chính sách fallback Android, mặc định
Stay… Tuy nhiên các giá trị đang chạy chỉ được áp vào engine **live** cho nhóm
khoá được liệt kê trong `Api.set_settings`; những gì không nằm trong danh sách
đó áp từ phiên kế tiếp. "Tour đã lưu" vẫn giữ thiết lập riêng của tour.

### Chưa có auto-discovery thiết bị

Danh sách thiết bị chỉ cập nhật khi bấm "↻ Làm mới thiết bị". Rút cáp giữa
chừng thì UI không biết cho tới lần bấm sau (engine thì biết — nó chuyển sang
RECONNECTING).

### Chỉ có tiếng Việt

Chuỗi giao diện nằm rải trong code, chưa gom lại. Chưa có hạ tầng i18n.

### Đóng app có thể mất tới 6 giây

Khi đang chạy, tắt app phải ngắt tunnel để khôi phục GPS thật. Cửa sổ vẫn vẽ
được trong lúc chờ (không đơ như trước), nhưng vẫn phải chờ. Quá 6 giây thì
thoát luôn, và trong trường hợp đó **vị trí giả có thể còn sót trên máy** cho
tới khi bạn cắm lại hoặc khởi động lại thiết bị.

---

## 7. Kiểm thử & đóng gói

### Đường iOS gần như không được test tự động

`core/transport/ios.py` có coverage **25 %**. Phần lớn logic chỉ chạy được khi
có iPhone thật, nên CI không chạm tới. Xem `HARDWARE_TEST_PLAN.md`.

### Chưa có test độ bền dài hạn tự động

`tools/stability_probe.py` (trước đây là `test_on_dinh.py`) là công cụ **chạy
tay**, cần thiết bị thật, và cần người tương tác (khoá màn hình, tắt WiFi).

### Executable chưa được ký số

`BumpSpoof-Setup.exe` không có chữ ký code, nên Windows SmartScreen sẽ cảnh
báo. Ký số cần chứng chỉ trả phí; chưa làm.

### `legacy/` là code chết

Giữ lại để đọc tham khảo. Import đã hỏng, có chốt chặn từ chối chạy. Bị loại
khỏi lint, test và packaging.
