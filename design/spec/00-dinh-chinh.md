# Đính chính — đọc TRƯỚC khi dựng bất kỳ màn nào

Bản tổng hợp chín spec phát hiện các chỗ **spec sai so với code thật**, và các
chỗ **bản vẽ tự mâu thuẫn**. Những điều dưới đây thắng spec từng màn.

---

## 1. Tên API: dùng `ui_bridge.Api`, tuyệt đối không tự đặt

Chín spec được viết độc lập nên đặt **tám bộ tên khác nhau cho cùng một việc**
— riêng ba nút công cụ bản đồ có **sáu bộ enum**. Dựng theo từng spec sẽ đẻ ra
khoảng 40 method trùng chức năng.

`ui_bridge.py` đã có mặt cắt chuẩn ~48 method. **Đọc file đó, gọi đúng tên
trong đó.** Spec gọi tên gì không quan trọng.

Ví dụ ánh xạ:

| Spec viết | Gọi thật |
|---|---|
| `places.search` · `search_places` · `place.lookup` · `find_place` | `search_place(query)` |
| `device.status` · `get_device` · `device_state` (+3 nữa) | `list_devices(platform, link)` / `select_device(device)` |
| `freemode.set_vector` · `joy` · `walk` (+4 nữa) | `joystick(heading, magnitude)` |
| `map.tool` · `set_tool` · `tool_mode` (+3 nữa) | thuộc UI, không có API |

Thiếu thật thì **báo trong `missingApi`, dựng nút ở trạng thái disabled kèm ghi
chú ngắn** — không tự thêm method Python, không vòng qua bridge.

## 2. Những thứ spec khai là "việc mới" nhưng **đã có sẵn**

Đừng dựng lại:

- `joystick(heading, magnitude)` — đã có, `core.engine.Mode.MANUAL` cũng có.
- Geocode Nominatim — `core.places.geocode()` đã có, `Api.search_place` đã gọi.
- Tiến độ snap — `Api.snap_route` đã phát sự kiện `snap` với `{done,total,pct}`.
- `wizard_step` / `wizard_done` — đã có trong `DEFAULT_SETTINGS`.

Ở màn 05, **chỉ** `boost` (chạy nhanh khi giữ Shift) và `stop_moving` là mới.

## 3. Chuỗi placeholder chết trong action bar — KHÔNG dựng nguyên văn

Ba màn có action bar chép nhầm từ màn khác:

- **07 · Android**, thiết bị **đang nối**, mà vẫn ghi *"chọn iPhone rồi bấm
  Chạy"* và *"WiFi cần iOS 17+"*.
- Hai dòng đó bị chép y hệt sang **04** và **09**.

Đây là placeholder sót lại, không phải nội dung. **Dựng action bar theo trạng
thái thật**: nút bật/tắt theo `engine` + `device`, chữ hướng dẫn sinh từ trạng
thái hiện tại, không hardcode câu của một nền tảng khác.

## 4. Luật bật/tắt nút — dùng chung, đừng tự suy

Chỉ spec 02 nêu luật; tám màn còn lại vẽ trạng thái mà không nói vì sao. Luật
chuẩn, khớp `RUN_UI` trong `webui/app.js`:

| Trạng thái engine | Chạy | Tạm dừng | Dừng |
|---|---|---|---|
| `idle` · `done` · `error` | bật *(nếu có thiết bị + đủ điểm)* | tắt | tắt |
| `starting` | tắt | tắt | bật |
| `running` · `paused` | tắt | bật | bật |
| `reconnecting` | tắt | tắt | bật |
| `stopping` | tắt | tắt | tắt |

"Chạy tuyến" còn cần `waypoints.length >= 2`; "Chế độ tự do" thì không.

## 5. `rest_s`: mặc định code là 0, bản vẽ ghi 20

HUD của 8/9 màn vẽ chip *"Nghỉ 20 s/điểm"*. `DEFAULT_SETTINGS['rest_s']` là
`0.0` (tắt).

**Quyết định: giữ mặc định 0.** Bản vẽ đang minh hoạ một phiên đã bật nghỉ,
không phải khai báo mặc định — và bật sẵn 20 giây/điểm sẽ làm tuyến 320 điểm
dài thêm hơn một tiếng rưỡi mà người dùng không hề chọn. Chip HUD phải **đọc
giá trị thật** và ẩn khi bằng 0.

Cùng nguyên tắc cho mọi con số trong HUD/chip: hiển thị state, không hardcode
số của ảnh chụp.

## 6. Luật định dạng số

Bản vẽ trộn hai kiểu trong cùng một HUD: `3.412 km` (chấm = ngăn nghìn) cạnh
`38.4 km/h` (chấm = thập phân). Không spec nào nêu luật, nên chốt ở đây theo
quy ước Việt Nam:

- **Ngăn nghìn: dấu chấm.** `3.412 km`, `1.284 ô`
- **Thập phân: dấu phẩy.** `38,4 km/h`, `4,0 m`, `0,26 s`
- **Toạ độ: dấu chấm thập phân, 5 chữ số**, luôn mono: `16.06342, 108.22083`
  (toạ độ là dữ liệu kỹ thuật, giữ nguyên quy ước quốc tế)
- Thời lượng: `04:12:37`, hoặc `~85 g 20′` cho ETA dài

Dùng một helper chung; đừng để mỗi màn tự `toFixed`.

## 7. `mode_switch` (màn 05) đòi sửa máy trạng thái — hoãn

Spec 05 muốn đổi giữa chạy-tuyến và tự-do **trong lúc engine đang chạy**.
`core.models.ALLOWED_TRANSITIONS` không có đường `RUNNING → RUNNING`, và sửa
máy trạng thái là chạm vào `core/` — điều bị cấm ở vòng này.

**Dựng nút, gọi `stop_run()` rồi `start_free()`.** Có một khoảng dừng ngắn;
ghi chú trong `problems` để lần sau xử lý đúng.

## 8. Ba API "sức khoẻ" chồng nhau — chọn một nguồn

Doctor (11 dòng), checklist "SẴN SÀNG CHƯA" (5 dòng) và prereqs của wizard (3
giá trị) hỏi cùng một tập điều kiện nhưng là ba lời gọi khác nhau — nên có thể
trả lời khác nhau về việc DDI đã mount chưa.

**Nguồn duy nhất: `Api.run_diagnostics()`** → sự kiện `diagnostics`. Màn 02 và
08 **lọc** kết quả đó theo tên check, không gọi đường riêng.

## 9. Chỗ bản vẽ chưa quyết — làm theo đây, và ghi vào `problems`

| Câu hỏi | Làm tạm |
|---|---|
| Màn 05 rail nào sáng? | Giữ nguyên mục đang sáng trước đó — 05 là *mode*, không phải đích |
| "Hỗ trợ" là màn hay modal? | **Màn** (có mục trên rail); doctor là **modal** mở từ trong đó |
| Vào wizard từ đâu? | Nút trong màn Hỗ trợ, mục "Thiết lập lần đầu" |
| Phạm vi undo/redo? | Chỉ thao tác waypoint (thêm/xoá/đổi thứ tự), tối đa 50 bước |
| Chip "Nghỉ 20 s/điểm" ở màn tự do? | **Ẩn** — chế độ tự do không có waypoint |
| Min/max của Stepper (3 chỗ) | timeout 5–60 s · retry 0–5 · reconnect 5–120 phút |
| Thang slider nhiễu | 0–20 m, bước 0,5 — suy từ hình học, không có nhãn trên bản vẽ |
| OSRM có profile xe máy không? | **Không.** Máy chủ công khai chỉ có car/foot/bike. Bỏ khỏi danh sách hoặc ánh xạ về `driving` kèm ghi chú |

## 10. Bảy menu `ellipsis` không màn nào vẽ nội dung

Dựng nút, **không** dựng menu. Bấm vào thì hiện toast "Chưa có mục nào" hoặc
để disabled. Ghi vào `problems`.
