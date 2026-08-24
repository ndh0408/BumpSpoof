# Kế hoạch kiểm thử phần cứng

CI không có iPhone và không có điện thoại Android. Mọi thứ chạm phần cứng thật
phải kiểm bằng tay, và tài liệu này là danh sách để làm việc đó — chứ không
phải để đọc cho vui.

**Quy tắc duy nhất:** chỉ đánh **PASS** cho ô mà bạn *đã thật sự chạy*. Ô chưa
chạy để nguyên `—`. Không suy ra kết quả từ một model gần giống.

---

## 0. Vì sao cần

`core/transport/ios.py` có coverage **25 %**; `ios_wifi.py` **38 %**. Phần còn
lại chỉ chạy được khi có máy thật. Test tự động chứng minh được logic *xung
quanh* transport (engine, reconnect, dừng, lưu trữ) — không chứng minh được
tunnel dựng lên nổi.

---

## 1. Chuẩn bị

```bash
py -3.13 main.py --doctor          # phải xanh trước khi bắt đầu
py -3.13 -m pytest --timeout=300   # baseline phần mềm
```

Ghi lại vào mỗi phiếu kết quả:

```
Ngày            :
Bản BumpSpoof   :  (py -3.13 main.py --version)
Python          :
Máy tính        :
Thiết bị        :  model + phiên bản OS
Đường kết nối   :  USB / WiFi
Quyền           :  có/không chạy Administrator
```

---

## 2. Ma trận iOS

| iOS | Model đã thử | USB | WiFi | Ghi chú |
|---|---|---|---|---|
| 16.x | — | — | ✗ n/a | WiFi cần 17+; dùng `DtSimulateLocation` |
| 17.0–17.3 | — | — | — | cần Administrator hoặc `tunneld` |
| 17.4+ | — | — | — | userspace tunnel, không cần admin |
| 18.x | — | — | — | |
| 26/27.x | iPhone của maintainer | **PASS** | **PASS** (máy mở khoá) | xem §5 |

**Đã kiểm chứng thật:** chỉ dòng cuối, trên iPhone cá nhân của maintainer.
Mọi dòng khác **untested** — đừng ghi "hỗ trợ iOS 17" trong README dựa trên
bảng này.

---

## 3. Ma trận Android

| Thiết bị | Android | companion | `emu geo fix` | `cmd location` | Trạng thái |
|---|---|---|---|---|---|
| LDPlayer 9 | 14 | — | — | **PASS** | Google Maps hiện đúng chấm |
| MuMu | ? | — | — | — | untested |
| AVD (Android Studio) | ? | — | — | — | untested |
| Pixel (máy thật) | ? | — | ✗ n/a | — | untested |
| Samsung | ? | — | ✗ n/a | — | untested |
| Xiaomi (MIUI) | ? | — | ✗ n/a | — | untested |

`emu geo fix` **không áp dụng** cho máy thật — không có console QEMU.

> **Lưu ý về nhãn cũ:** commit `8aaa9c8` đổi thứ tự ưu tiên và định tuyến
> LDPlayer sang nhánh `emu`, nhưng bằng chứng thực nghiệm ("PASS trên LDPlayer")
> được thu thập **trước đó**, trên nhánh `cmd location`. Cần đo lại nhánh `emu`
> trước khi gắn nhãn PASS cho nó.

---

## 4. Các bài test

Mỗi bài ghi PASS / FAIL / SKIP + một dòng quan sát.

### T1 — Kết nối & ngắt (5 phút)

1. Cắm máy, mở app, `↻ Làm mới thiết bị` → tên máy + phiên bản OS hiện đúng
2. Chọn một địa điểm, `🕹 Chế độ tự do` → app báo "Đang chạy"
3. Mở bản đồ **trên máy** → chấm ở đúng vị trí giả
4. `■ Dừng` → app báo đã khôi phục
5. Mở lại bản đồ trên máy → **về vị trí thật** trong vòng ~30 giây

Điểm dễ hỏng: bước 5. Nếu vị trí giả còn dính, `_teardown` chưa gọi được
`sim.clear()`.

### T2 — Chạy tuyến (10 phút)

1. Tải tuyến dựng sẵn "🏙️ Hà Nội" (20 điểm)
2. Bật "Bám đường thật", tốc độ Xe máy (40 km/h)
3. `▶ Chạy tuyến theo map`
4. Xem trên máy: chấm phải **bám đường**, không cắt chéo nhà cửa
5. Đổi tốc độ giữa chừng → tốc độ đổi ngay, không phải khởi động lại
6. `⏸ Tạm dừng` → chấm đứng yên; `▶ Tiếp tục` → đi tiếp **đúng chỗ cũ**

### T3 — Rớt kết nối & phục hồi (10 phút)

**Đây là bài quan trọng nhất, và là đường code ít được test tự động nhất.**

Đang chạy tuyến, lần lượt:

| Tình huống | Kỳ vọng |
|---|---|
| Rút cáp 10 giây rồi cắm lại | Báo "Mất kết nối — thử lại lần N", nối lại, **đi tiếp đúng vị trí cũ** |
| Khoá màn hình (USB) | Chạy tiếp bình thường |
| Khoá màn hình (WiFi) | Rớt — đây là hành vi đã biết, xem KNOWN_LIMITATIONS |
| Tắt WiFi router 30 giây | Vào RECONNECTING, phục hồi khi mạng về |
| Bấm `■ Dừng` **trong lúc đang backoff** | Dừng **ngay**, không chờ hết 60 giây |
| Rút cáp và không cắm lại | Sau 30 phút báo lỗi và dừng hẳn |

Ô cuối tốn 30 phút; có thể rút ngắn bằng cách sửa tạm `RECONNECT_BUDGET`.

### T4 — Tắt app giữa chuyến (2 phút)

1. Đang chạy tuyến, bấm **X** trên cửa sổ
2. Cửa sổ phải **vẫn vẽ được** trong lúc chờ (không trắng, không "Not Responding")
3. Đóng trong vòng 6 giây
4. Kiểm tra máy: **về vị trí thật**
5. Không còn tiến trình `python`/`BumpSpoof` sót lại

### T5 — Chạy dài

| Thời lượng | Theo dõi |
|---|---|
| 1 giờ | RAM, số luồng, số lần rớt |
| 4 giờ | như trên + máy có nóng bất thường không |
| 8 giờ | như trên |
| 12 giờ (qua đêm) | như trên + pin |

Công cụ: `py -3.13 tools/stability_probe.py 3600` chạy độc lập với UI và ghi
mọi lần rớt kèm thời gian phục hồi.

Ghi mỗi 30 phút:

```
t=+030m  RAM=___MB  luồng=___  gói đã nhận=____  rớt=__
```

Ngưỡng đáng lo: RAM tăng đều không dừng (rò rỉ), số luồng tăng (worker không
được dọn — chính là lỗi đã sửa bằng generation stamp).

### T6 — Nhập/xuất tuyến

1. Xuất tuyến → GPX, KML, CSV
2. Xoá tuyến, nhập lại từng file → số điểm khớp
3. Nhập một file GPX **thật** từ Strava/Garmin (không phải file app tự xuất)
4. Nhập một file rác (đổi đuôi .txt thành .gpx) → báo lỗi thân thiện, **không crash**

### T7 — Kịch bản người mới

Đưa máy cho người **chưa từng dùng app**, chỉ đưa README. Đo:

- Bao lâu thì họ giả lập được vị trí đầu tiên?
- Chỗ nào họ mắc kẹt?
- Có phải hỏi bạn câu nào không? Câu gì?

Mỗi câu hỏi họ phải hỏi = một lỗ hổng trong README.

---

## 5. Số đo đã có

**iOS — khoá màn hình, 150 giây, iPhone cá nhân của maintainer**
(người thực hiện: chủ repo; công cụ: `tools/stability_probe.py`)

| | WiFi | USB |
|---|---|---|
| Nối mới khi máy đang khoá | ✗ bắt tay treo, quá 8 s | ✓ được |
| Gói máy thật sự nhận | 183/240 — chết ở giây 95 | 300/300 |
| Số lần rớt | 1, không tự phục hồi | 0 |

Đo từng lớp trong lúc máy khoá: TCP 49152 mở (0,00 s), TCP 62078 mở, mDNS vẫn
quảng bá, **bắt tay RemotePairing treo**. Kết luận: mạng thông, iOS chặn pairing
khi khoá máy.

> Số đo này thu được **trước** bản vá IOS-001 (except lồng tuple làm chết đường
> tự dựng lại kênh DVT). Con số "0 rớt" trên USB vì thế chưa từng chạm vào
> đường phục hồi. **Nên đo lại** trên bản hiện tại.

**Android — LDPlayer 9 / Android 14**, `cmd location`: Google Maps hiện đúng vị
trí giả, 15/15 gói tới nơi. Xem cảnh báo ở §3 về việc code nay chọn nhánh khác.

---

## 6. Phiếu ghi kết quả

```
BumpSpoof — Phiếu kiểm thử phần cứng
Ngày:            Người thực hiện:
Bản:             Python:
Thiết bị:        OS:
Kết nối:         Administrator: có/không

T1 Kết nối/ngắt     [ ] PASS  [ ] FAIL  [ ] SKIP   ______________________
T2 Chạy tuyến       [ ] PASS  [ ] FAIL  [ ] SKIP   ______________________
T3 Rớt & phục hồi   [ ] PASS  [ ] FAIL  [ ] SKIP   ______________________
T4 Tắt giữa chuyến  [ ] PASS  [ ] FAIL  [ ] SKIP   ______________________
T5 Chạy dài ___giờ  [ ] PASS  [ ] FAIL  [ ] SKIP   ______________________
T6 Nhập/xuất        [ ] PASS  [ ] FAIL  [ ] SKIP   ______________________
T7 Người mới        [ ] PASS  [ ] FAIL  [ ] SKIP   ______________________

Log kèm theo: ~/.bumpspoof/logs/bumpspoof.log
```

Có FAIL thì mở issue kèm log (log đã tự che UDID/PSK — xem
`core/logging_setup.py`).


---

## 9. Bổ sung v2.1 — ma trận cần đo (mặc định: NOT VERIFIED)

Đánh dấu VERIFIED kèm ngày + thiết bị khi chạy xong. Mọi mục còn `[ ]` là
**NOT VERIFIED** — đừng suy ra "chạy được" từ việc unit test xanh.

**Thiết bị đã dùng cho đợt đo 2026-08-25:** Android 14 / SDK 34, serial
`emulator-5554`, model `23116PN5BC` (giả lập nền QEMU có Google Play Services),
companion 2.1.0 versionCode 4, backend **companion**. Không có iPhone và không
có máy Android vật lý trong đợt này, nên toàn bộ mục iOS và "Android máy thật
(vật lý)" vẫn NOT VERIFIED.

### Android máy thật
- [x] **VERIFIED 2026-08-25** — ADB nhận máy, `adb install -r` APK đi kèm chạy được
      (APK nay đã nằm sẵn trong repo, không phải copy tay nữa)
- [x] **VERIFIED 2026-08-25** — Companion v2 handshake, ACK từng fix: 5/5 rồi
      198/198 fix được ACK liên tục trong 5 phút, không rớt lần nào
- [x] **VERIFIED 2026-08-25** — Phủ provider: `dumpsys location` xác nhận cả
      `gps`, `network`, `fused`, `passive` đều mang toạ độ đã gửi, đúng
      alt/accuracy/speed, và Android gắn cờ `mock` cho tất cả. **Trước bản vá
      này chỉ có `gps`+`passive`; `network` và `fused` là `null`.**
- [x] **VERIFIED 2026-08-25** — `hello_ack` trả về `["gps","network","fused"]`,
      hiện đúng trong `backend_status().detail.providers`
- [x] **VERIFIED 2026-08-25** — Tên máy thân thiện: picker hiện `23116PN5BC`
      thay vì `emulator-5554`
- [x] **VERIFIED 2026-08-25** — `Mở Maps kiểm tra`: intent `geo:` được máy nhận
- [ ] (máy Android **vật lý** — chưa có thiết bị, vẫn NOT VERIFIED)
- [ ] Companion cũ v1 (nếu còn) — status báo COMPANION_VERSION_MISMATCH, vẫn chạy best_effort
- [ ] Stay 3 phút trên companion: toast hết giờ, tiếp tục giữ tới Dừng, screen-off/background
- [ ] Rớt USB → reconnect giữ stay_elapsed, reset chuỗi fix
- [ ] Stop khôi phục GPS thật (không sót worker)

### Android giả lập (LDPlayer/MuMu/AVD)
- [ ] Backend emu được chọn, UI hiển thị đúng backend + mock=false
- [ ] Fallback warn hiện cảnh báo khi rơi vào cmd
- [ ] Strict policy chặn fallback cmd

### iOS USB
- [ ] Start Route / Static / Stay / Stop với DVT
- [ ] Rớt tunnel → RECONNECTING, HUD hiện số lần thử + ngân sách

### iOS WiFi
- [ ] Khoá màn hình → WAITING_FOR_UNLOCK (thông điệp), mở khoá → resume giữ nguyên route index
- [ ] last-known endpoint được thử trước, không quét /24 nếu thành công

### Ứng dụng bên thứ ba (quan sát tham khảo, KHÔNG phải tiêu chí phát hành)
- [x] **QUAN SÁT 2026-08-25 — Bump (`co.amo.android.location` 2.107.1): KHÔNG
      nhận vị trí mô phỏng.** App có đọc vị trí (`appops` ghi `FINE_LOCATION`
      vừa đọc, `MONITOR_HIGH_POWER_LOCATION` đang chạy) nhưng bản đồ không dời
      khỏi vị trí cũ kể cả sau khi bấm nút định vị lại và khởi động lại app.
      Log của app cho thấy mô hình toàn vẹn thiết bị riêng (`is_emulator`,
      `is_rooted`) → app lọc vị trí mang cờ mock ở phía nó.
      **Không có hành động sửa nào được lên kế hoạch**: che cờ mock nằm ngoài
      phạm vi dự án (xem KNOWN_LIMITATIONS.md).
- [ ] Ứng dụng bản đồ thông thường trên máy vật lý — chưa đo

### Khác
- [ ] Xuất gói debug → mở ZIP kiểm không có UDID/IP/serial
- [ ] Drag waypoint trên bản đồ → OSRM chỉ snap 1 lần sau dragend
- [ ] Chèn điểm giữa / đảo ngược tuyến / undo-redo
- [ ] Tốc độ >200 km/h: Enter lần 1 cảnh báo, lần 2 xác nhận
- [x] **VERIFIED 2026-08-25** — `pip install .` trong venv Python 3.12 sạch:
      bumpspoof-2.1.0 cài xong, mọi dependency runtime kéo về đủ
- [ ] Mở cửa sổ web UI từ bản cài sạch đó (chưa chạy — cần phiên có màn hình)
