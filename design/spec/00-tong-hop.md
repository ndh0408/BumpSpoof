# 00 · Tổng hợp — hợp đồng giữa 9 màn hình và lõi Python

> Tài liệu này gộp chín spec `01`–`09` thành **một** bản hợp đồng cho cầu nối Python ↔ WebView.
> Nó không mô tả lại giao diện; nó trả lời bốn câu hỏi mà không spec đơn lẻ nào trả lời được:
> *cần dựng những API nào*, *engine phải đẩy ra những sự kiện gì*, *màn nào sở hữu state gì*,
> *dựng theo thứ tự nào*, và *chỗ nào thiết kế tự mâu thuẫn*.
>
> Cột "đã có trong core?" đối chiếu với `ui_bridge.py` (`class Api`) và `core/` **tại thời điểm viết**:
>
> | ký hiệu | nghĩa |
> |---|---|
> | ✅ | đã có, gọi được ngay, chỉ cần đổi tên/định dạng cho khớp |
> | ⚠️ | có một phần — lõi làm được việc chính nhưng thiếu trường/tham số/độ chính xác thiết kế đòi |
> | ❌ | chưa có gì, việc mới hoàn toàn |

---

## 1. Bảng API cần dựng

Chín spec đặt **tám bộ tên khác nhau** cho cùng một tập việc (`places.search` / `search_place` /
`search_places` / `library.search_places`…). Bảng dưới dùng **một tên chuẩn duy nhất** theo dạng
`nhóm.hành_động`, và ghi các bí danh đã xuất hiện trong spec để người dựng tra ngược được.
Xem thêm §5.1 — việc thống nhất tên này là quyết định bắt buộc, không phải sở thích.

### 1.1 App · cửa sổ · phiên bản

| method | tham số | trả về | màn dùng | đã có trong core? |
|---|---|---|---|---|
| `app.get_boot_state()` | — | `{version, engine, settings, waypoints, counts:{places,tours,regions}}` | mọi màn (lần vẽ đầu) | ✅ `get_boot_state()` |
| `app.get_version()` | — | `"2.0.0"` | 01·02·03·04·08 (badge title bar) | ✅ `get_version()` |
| `app.about()` | — | `{version, platform:"Windows x64", data_dir, log_dir, place_count, tour_count, test_count}` | 06 (panel Giới thiệu) | ⚠️ version + counts có; `platform`, `test_count` (165) chưa expose |
| `app.open_logs()` | — | `{opened, dir}` | 01 (click đường dẫn log) · 06 (Mở thư mục log) | ✅ `open_logs()` |
| `window.minimize()` | — | `{ok}` | mọi màn | ✅ `window_minimize()` |
| `window.toggle_max()` | — | `{ok}` | mọi màn | ✅ `window_toggle_max()` |
| `window.close()` | — | `{ok}` | mọi màn | ✅ `window_close()` |
| `window.open_settings()` | — | `{ok}` | 01–07·09 (icon `settings` ở title bar) | ❌ — xem §5.4 (icon này mở màn 09 hay cái khác?) |

*Bí danh trong spec:* `window_command(cmd)` (01), `window.settings/minimize/maximize/close` (07),
`app.get_version` (04·08), `catalog.get_counts` (08).

### 1.2 Cài đặt (settings store)

| method | tham số | trả về | màn dùng | đã có trong core? |
|---|---|---|---|---|
| `settings.get()` | — | dict đầy đủ (schema = `DEFAULT_SETTINGS`) | 04·05·07·08·09 | ✅ `get_settings()` |
| `settings.set(patch)` | `patch: dict` (khoá lạ bị từ chối) | dict sau khi lưu | 04·05·07·09 | ✅ `set_settings()` — lưu ý spec 09 viết `set(key, value)`, lõi nhận **patch dict** |
| `settings.reset()` | — | dict mặc định | 04 (`rotate-ccw`) · 09 (`rotate-ccw`) | ✅ `reset_settings()` |
| `settings.osrm_servers()` | — | `[{id, label, url}]` + cho nhập URL tự do | 09 | ❌ |
| `settings.tile_sources()` | — | `[{id, label, url_template, attribution}]` | 09 · 03/05 (nút `layers`) | ❌ |
| `settings.elevation_sources()` | — | `[{id, label, is_fallback}]` | 04 · 09 | ❌ (lõi có 2 nguồn nhưng không liệt kê được) |
| `settings.languages()` | — | `[{code, label}]` | 09 | ❌ |

### 1.3 Đệm & dữ liệu trên đĩa

| method | tham số | trả về | màn dùng | đã có trong core? |
|---|---|---|---|---|
| `cache.stats(which)` | `which: "tiles"\|"routes"\|"all"` | `{tiles, bytes, last_read_ms}` | 06 (`đệm 1.284 ô`) · 09 (`1.284 ô · 42 MB · 0,039 s`) | ⚠️ `cache_stats()` đếm được; **thiếu `last_read_ms`** — phải instrument đo đọc lại |
| `cache.clear(which)` | `which: "tiles"\|"routes"` | `{removed, freed_bytes, stats}` | 09 (Xoá đệm · Xoá đệm tuyến) | ✅ `clear_cache()` |
| `data.paths()` | — | `{root, logs, cache, tours}` | 06 · 09 | ⚠️ `core.storage.APP_DIR` có, chưa có method expose |
| `data.open_folder(which)` | `which="root"` | `{ok}` | 09 (nút Mở) | ✅ `open_data_dir()` |
| `data.wipe_all(confirm_token)` | `confirm_token: str` | `{removed_bytes}` | 09 (Xoá toàn bộ dữ liệu) | ❌ — cần cả luồng xác nhận 2 bước |

### 1.4 Thư viện địa điểm · yêu thích · tour

| method | tham số | trả về | màn dùng | đã có trong core? |
|---|---|---|---|---|
| `places.list(region, query, favourites_only, offset, limit)` | | `{items:[{id,name,province,region,lat,lon,favourite}], total}` | 03 (PlaceRow, danh sách ảo) | ⚠️ `list_places()` có; **thiếu `offset`, `favourites_only`, `id`, `favourite`** |
| `places.region_counts()` | — | `{total:320, regions:[{key,label,count}]}` | 03 (7 chip vùng) | ✅ `region_counts()` (đổi shape phẳng → mảng) |
| `places.search(query, limit)` | | `[{id,name,province,region,lat,lon,score,source}]` | 01·02·03·04·05·06·07·09 (Ctrl K + ô tìm panel) | ⚠️ `search_place()` có, **đã có fallback Nominatim**; thiếu xếp hạng & so khớp **không dấu** |
| `places.viewport(bbox, zoom, region, favourites_only)` | | `[{id, lat, lon}]` giảm mật độ theo zoom | 03 (135 chấm trên map) | ❌ |
| `places.goto(place_id)` | | `{lat, lon, zoom}` | 03 (nút Tới) | ❌ (ghép từ `places.list` + `map.set_view`) |
| `favourites.toggle(place_id, on)` | | `{place_id, favourite}` | 03 (icon `star` trên PlaceRow) | ⚠️ `save_favourite`/`delete_favourite` theo **tên**, chưa theo id, chưa có toggle |
| `favourites.save_current(lat, lon, name?)` | | `{place_id, name, province, region}` | 03 (Lưu vị trí hiện tại) · 05 (Lưu yêu thích) | ⚠️ `save_favourite()` có; **tự đặt tên cần `geo.reverse` (❌)** |
| `geo.reverse(lat, lon)` | | `{place, ward, district, province, label}` | 05 ("Gần: Cầu Rồng, Hải Châu, Đà Nẵng") · 03 · 06 | ❌ — cần nguồn (Nominatim/Photon) + cache đĩa + debounce >50 m + fallback "điểm gần nhất trong 320" |
| `tours.list()` | — | `[{id, flag, name, subtitle, point_count, distance_km, duration_h, is_builtin}]` | 01·03·06 | ⚠️ `list_tours()` có; **thiếu `distance_km`/`duration_h` đã cache** |
| `tours.summary(tour_id)` | | `{point_count, distance_km, duration_h}` | 03 (TourCard) | ❌ — **bắt buộc cache**, không được tính OSRM lúc render 12 thẻ |
| `tours.load(tour_id, opts)` | `opts={snap,profile,loop,ping_pong}` | `{route_id, waypoints[], distance_km, duration_s, sea_leg_count, from_cache, resolve_ms}` | 01·06 | ⚠️ `load_tour(name)` có; **`opts` hiện đọc từ settings, không nhận theo call**; `resolve_ms` ❌ |
| `tours.save(name, waypoints?)` | | `{tour_id}` | 01·06 | ✅ `save_tour()` |
| `tours.delete(tour_id)` | | `{ok}` | 01·06 | ✅ `delete_tour()` |
| `tours.preview(tour_id)` | | `{route_id, bbox, waypoints, snapped_polyline}` | 03 (chọn thẻ → vẽ mờ, **không** nạp) | ❌ — phân biệt *xem trước* và *nạp thật*, xem §5.2 |

### 1.5 Tuyến (route)

| method | tham số | trả về | màn dùng | đã có trong core? |
|---|---|---|---|---|
| `route.get()` | — | `{route_id, waypoints[], draw[], length_m, snapped}` | 01·02·04·06·07·09 | ✅ `get_route()` |
| `route.set_waypoints(list)` | | route payload | 01 | ✅ `set_waypoints()` |
| `route.add_waypoint(lat, lon, index)` | | route payload | 01·03·07 (tool Chấm tuyến) | ✅ `add_waypoint()` |
| `route.remove_waypoint(index)` | | route payload | 01·06 (nút `x` trên WaypointRow) | ✅ `remove_waypoint()` |
| `route.move_waypoint(from, to)` | | route payload | 01·06 (kéo `grip-vertical`) | ✅ `move_waypoint()` |
| `route.clear()` | — | `{ok}` | 01·06 | ✅ `clear_route()` |
| `route.undo()` / `route.redo()` | — | `{route, can_undo, can_redo}` | 01·06 (header panel) | ❌ — cần history stack; xem §5.5 về phạm vi |
| `route.snap(profile)` | `profile: "driving"\|"foot"\|"bike"` | chạy nền → sự kiện `snap`/`snapped` | 01·06 | ✅ `snap_route()` + `cancel_snap()` |
| `route.summary()` | — | `{distance_km, duration_s, duration_text, sea_legs[], cached, cache_load_s}` | 01·06 (3 Metric thẻ tóm tắt) | ⚠️ km tính được; **`duration_text` ("~85 g 20′"), `cache_load_s` (0,26 s) ❌** |
| `route.waypoint_window(center_idx, window)` | `window=5` | `{total, passed_count, items:[{idx,name,lat,lon,state}]}` | 01·06 (5 WaypointRow + "⋯ 168 điểm đã đi qua") | ❌ — lõi trả cả 320; **không được trả cả list cho panel 368px** |
| `route.list_all()` | — | `[{idx,name,lat,lon}]` | 01 ("Xem tất cả 320") | ✅ (= `get_route()`), nhưng **màn đích chưa được vẽ** |
| `route.sea_legs()` | — | `[{from_idx, to_idx, distance_km}]` | 01·06 (banner + Metric CHẶNG BIỂN) | ⚠️ `SnapResult.sea_legs` **đếm** được; **danh sách from/to/km ❌** |
| `route.marker_points(sample)` | `sample: int` | `[{index, lat, lon, name?, label_side}]` | 01–04·06·07·09 (15 chấm + 6 nhãn) | ❌ — thuật toán lấy mẫu thưa + chọn bên trái/phải tránh chồng nhãn |
| `route.elevation_summary()` | — | `{count, max_m, max_point, min_m}` | 04 (banner "cao nhất 1.489 m (Đèo Ô Quy Hồ)") | ❌ — lõi lấy độ cao từng điểm, chưa gộp min/max + **tra ngược tên** |
| `route.parse_coords(text)` | | `{waypoints[], parsed_count, errors[]}` | 01·06 (Dán toạ độ) | ✅ `parse_coords()` |
| `route.import(path?)` | GPX/KML/CSV | route payload + `imported_count` | 01·06 | ✅ `import_route()` |
| `route.export(fmt, path?)` | `fmt:"gpx"\|"kml"\|"csv"` | `{path}` | 01·06 | ✅ `export_route()` |

### 1.6 Thiết bị — iOS

| method | tham số | trả về | màn dùng | đã có trong core? |
|---|---|---|---|---|
| `device.list(platform, link)` | `"ios"\|"android"`, `"usb"\|"wifi"` | `[{id,name,os_version,ip,udid_masked,paired,last_seen_ts,last_seen_via}]` | 02·07 | ⚠️ `list_devices()` có; **`udid_masked`, `last_seen_ts`, `last_seen_via` ❌** (§1.10) |
| `device.select(device)` | dict thiết bị | `{ok, device}` | 02·07 | ✅ `select_device()` |
| `device.status()` | — | `{connected, platform, model, os_version, transport, label, meta, tone, drop_count}` | **mọi màn** (Device Pill + dòng trạng thái) | ⚠️ có sự kiện `device`; **chưa có getter đồng bộ** với `label`/`meta`/`tone`. **Đây là API bị đặt 8 tên khác nhau — xem §5.1** |
| `device.scan(deep, cidr?)` | `deep: bool` | `{scan_id, cidr, total_hosts, eta_seconds}` | 02 (Làm mới · Quét lại kỹ) | ⚠️ `scan_wifi(deep)` có; **`scan_id`, `total_hosts`, `eta_seconds` ❌** |
| `device.cancel_scan(scan_id)` | | `{ok}` | 02 (nút `x` trên banner quét) | ❌ |
| `device.enable_wifi_pairing(device_id)` | | `{ok, flag_set, message}` | 02 (nút xanh "Bật WiFi cho iPhone này") | ✅ `enable_wifi_pairing()` |
| `device.readiness()` | — | `[{key, label, state:"pass"\|"warn"\|"fail", meta}]` — **đúng 5 mục**, `meta` ngắn (`ok`, `iOS 18.2`, `TLS-PSK`, `PyTCP`) | 02 (SẴN SÀNG CHƯA?) | ❌ — khác shape doctor; gọi liên tục khi cắm/rút. Xem §5.6 (ba API sức khoẻ chồng nhau) |
| `ios.get_prereqs()` | — | `{dev_mode, ddi, trust}` ∈ `done\|pending\|unknown` | 08 (3 chip trong wizard) | ❌ — lớp ánh xạ thứ ba trên cùng bộ check |

### 1.7 Thiết bị — Android

| method | tham số | trả về | màn dùng | đã có trong core? |
|---|---|---|---|---|
| `android.list_devices()` | — | `[{serial,label,model,android_version,address,transport,is_emulator,emulator_brand,merged_from[]}]` + `merged_count` | 07 | ⚠️ `list_devices(platform="android")` có; **gộp trùng USB + `127.0.0.1:5555` ❌** |
| `android.device_info(serial)` | | `{name, android_version, address, adb_state, mock_permission:{granted,holder}, location_services:{enabled,auto_enabled}}` | 07 (thẻ thiết bị) | ❌ |
| `android.probe_transports(serial)` | | `[{mode, available, chosen, package_or_cmd, status_text, tone}]` | 07 (3 thẻ radio) | ⚠️ `android_modes()` có `available` + `note`; **thiếu `chosen`, `tone`; id lõi là `companion\|emu\|cmd` còn spec viết `companion\|emu_geo\|cmd_location` — §5.1** |
| `android.set_transport(serial, mode)` | `mode` hoặc `"auto"` | `{chosen}` | 07 (chọn radio · link "tự chọn") | ❌ |
| `android.transport_stats(serial)` | | `{sent, acked, window}` → `"15/15 gói tới nơi"` | 07 (thẻ radio + toast) | ❌ |
| `android.provider_status(serial)` | | `{gps, network, fused}` | 07 (3 chip PROVIDER ĐÃ ĐỔI) | ❌ — phải **đọc lại** LocationManager sau khi bơm |
| `android.grant_mock_permission(serial)` | | `{ok, granted, message}` | 07 (Cấp lại quyền mock) | ❌ |

### 1.8 Engine · chạy tuyến · chế độ tự do

| method | tham số | trả về | màn dùng | đã có trong core? |
|---|---|---|---|---|
| `engine.start_route()` | — | `{started, mode:"route"}` → sự kiện `state` | 01·02·03·04·07·09 | ✅ `start_route()` |
| `engine.pause()` / `engine.resume()` | — | `{state}` | 01·02·03·04·06·07·09 | ✅ `pause_run()` (toggle) |
| `engine.stop(restore_real_gps=True)` | | `{state}` | 01·05·06 + mọi màn | ✅ `stop_run()` |
| `engine.teleport(lat, lon)` | | `{ok}` | 01·03·05·07 (tool Nhảy tới) | ✅ `teleport()` |
| `engine.start_free(lat?, lon?)` | | `{started, mode:"free", session_id}` | 01·02·03·04·05·07·09 | ✅ `start_free()` — **7 tên khác nhau trong spec, §5.1** |
| `engine.set_vector(heading_deg, throttle, boost)` | `throttle 0–1`, `boost=Shift` | `{lat,lon,speed_kmh,heading_deg,elevation_m,distance_m}` | 05 (joystick + phím, ~4 Hz) | ⚠️ `joystick(heading, magnitude)` **đã có**; thiếu `boost` ×3 và giá trị trả về |
| `engine.stop_moving()` | — | `{ok}` | 05 (Space / nhả joystick — đứng yên nhưng vẫn phát) | ❌ |
| `engine.track(since_index)` | | `[[lat,lon], …]` | 05 (breadcrumb "Đường đã đi bộ") | ❌ |
| `engine.mode_switch(target)` | `"route"\|"free"` | `{ok, screen}` | 05 ("Chuyển sang chạy tuyến" không dừng phiên) | ❌ — **đổi cả máy trạng thái**, không chỉ là API. §5.9 |
| `engine.capabilities()` | — | `{can_start, can_pause, can_stop, can_free, reasons{}}` | 02 (nêu rõ) + **mọi màn** (bật/tắt 4 nút action bar) | ❌ — hiện mỗi màn tự suy từ `EngineState`; §5.7 |

### 1.9 Mô phỏng (sim)

| method | tham số | trả về | màn dùng | đã có trong core? |
|---|---|---|---|---|
| `sim.get_settings()` | — | `{profile, speed_kmh, custom_kmh, noise_m, rest_s, elevation_on, elevation_source, tick_mode}` | 04 | ✅ tập con của `get_settings()` |
| `sim.set_profile(profile)` | `walk\|bike\|moto\|car\|custom` | `{speed_kmh}` | 04 (5 segment) · 05 (4 segment) | ✅ qua `set_settings({speed_mode, speed_kmh})` |
| `sim.set_custom_speed(kmh)` | | `{ok, speed_kmh, warn}` | 04 (ô "Nhập km/h rồi Enter…") | ⚠️ ghi được; **`warn = kmh > 200` ❌** |
| `sim.set_noise(m)` | `0–20`, bước 0.1 | `{ok}` | 04·05 | ✅ `set_settings({noise_m})` |
| `sim.set_rest(seconds)` | `0–180` | `{ok}` | 04 | ✅ `set_settings({rest_s})` — **nhưng mặc định lõi là 0, thiết kế vẽ 20. §5.11** |
| `sim.set_elevation(enabled, source)` | | `{ok}` | 04·09 | ⚠️ `terrain: bool` có; **chọn nguồn ❌** |
| `sim.tick_curve()` | — | `{mode, points:[{kmh,hz}]×8, max_step_m:12, teleport_m:80, warn_kmh:200}` | 04 (biểu đồ 8 cột) | ❌ — cả đường cong lẫn 3 hằng số |
| `sim.set_tick_mode(mode, hz?)` | `"auto"\|"manual"` | `{ok, mode}` | 04 (link "tự động") | ❌ |
| `sim.summary()` | — | `{noise_m, terrain_source, terrain_res_m, rest_s}` | **01–07·09** (dòng chân HUD, 8/9 màn) | ⚠️ đọc từ settings được; **`terrain_source`/`terrain_res_m` ("SRTM 30 m") chưa expose**. 4 tên + 4 bộ tên trường trong spec — §5.1 |

### 1.10 Bản đồ

| method | tham số | trả về | màn dùng | đã có trong core? |
|---|---|---|---|---|
| `map.set_tool(tool)` | `"pick"\|"jump"\|"free"` (chốt §5.1) | `{tool}` | **01–07·09** | ❌ — máy trạng thái con trỏ bản đồ |
| `map.set_view(zoom?, center?)` | | `{zoom, center, scale_label}` | 01–07·09 (nút `plus`/`minus`) | ❌ — **`scale_label` phải tính theo zoom**, không hard-code "200 km" |
| `map.recenter()` | — | `{lat, lon, zoom}` | 01–07·09 (`locate-fixed`) | ❌ |
| `map.set_layer(layer_id)` | | `{layer_id, tile_url, attribution}` | 01–07·09 (`layers`) | ⚠️ `tile_source` có trong settings; **đổi lớp lúc chạy + danh mục ❌** |
| `map.measure(points)` | `[[lat,lon],…]` | `{distance_m, legs}` — **thống nhất mét, §5.1** | 01–07·09 (`ruler`) | ❌ |

*Gộp:* "Chấm tuyến" click map = `route.add_waypoint` ✅ · "Nhảy tới" click map = `engine.teleport` ✅.
Chỉ có *chế độ* con trỏ là mới.

### 1.11 Chẩn đoán (doctor)

| method | tham số | trả về | màn dùng | đã có trong core? |
|---|---|---|---|---|
| `doctor.run(check_network)` | | `{ran_at, command, summary:{pass,warn,fail}, checks:[{id,name,status,detail}]}` | 06 (11 dòng) | ⚠️ `run_diagnostics()` có; **thiếu `name` ngắn + `detail` một dòng đã format** |
| `doctor.run_async()` | — | stream sự kiện từng dòng | 06 (Chẩn đoán lại) | ⚠️ đã chạy nền qua worker + bus; **chưa đẩy từng check** |
| `doctor.copy_report()` | — | `str` báo cáo text | 06 | ❌ (nhưng `copy_text()` ✅ đã có để đẩy vào clipboard) |
| `net.probe(host)` | | `{ok, latency_ms}` | 06 (`214 ms`, `188 ms`, `96 ms`, `2,1 s`) | ❌ — lõi chỉ trả PASS/WARN, **không đo ms** |
| `doctor.check_nominatim()` | — | như trên | 06 | ❌ — dịch vụ geocoding chưa nằm trong doctor |

### 1.12 Wizard khởi động lần đầu

| method | tham số | trả về | màn dùng | đã có trong core? |
|---|---|---|---|---|
| `wizard.get_state()` | — | `{completed, current_step, platform, steps:[{id,title,subtitle,state}]}` | 08 | ⚠️ `wizard_done`/`wizard_step` **đã có** trong `DEFAULT_SETTINGS`; **mảng `steps` ❌** |
| `wizard.set_step(step)` | `int 1..4` | như trên | 08 (Quay lại · Tiếp tục) | ⚠️ ghi qua `set_settings` |
| `wizard.skip()` / `wizard.complete()` | — | `{ok}` | 08 | ⚠️ như trên |
| `wizard.reopen()` | — | `{ok}` | 08 (Hỗ trợ → Thiết lập lần đầu) | ❌ — **điểm vào chưa được vẽ ở màn 06** |

### 1.13 Tiện ích UI

| method | tham số | trả về | màn dùng | đã có trong core? |
|---|---|---|---|---|
| `clipboard.copy(text)` | | `{copied}` | 05 (Sao chép toạ độ) · 06 (Sao chép báo cáo) · 08 (copy lệnh) | ✅ `copy_text()` |
| `ui.dismiss_banner(id)` | `id: str` | `{ok}` — **nhớ đã ẩn** | 02·04·05·07 | ❌ — 4 màn, 4 cơ chế khác nhau trong spec. §5.1 |
| `ui.set_theme(theme)` | `"dark"\|"light"\|"system"` | theme đang áp dụng | 09 | ⚠️ khoá settings có; **token theme sáng ❌**, §5.13 |
| `ui.set_language(code)` | | bảng chuỗi mới | 09 | ⚠️ khoá settings có; **i18n ❌**, §5.13 |

---

**Tổng kết bảng:** khoảng **96 method** sau khi khử trùng —
**≈31 ✅ dùng được ngay · ≈22 ⚠️ phải mở rộng · ≈43 ❌ việc mới.**
Nói cách khác: lõi Python đã làm xong phần *khó* (engine, transport, OSRM, độ cao, nhiễu, GPX,
doctor, storage), phần thiếu gần như toàn bộ là **lớp đo đạc & trình bày** — đếm gói, đo ms,
đo cache, cắt cửa sổ danh sách, đường cong nhịp, và **toàn bộ tương tác bản đồ**.

---

## 2. Sự kiện engine → UI

`ui_bridge.UiBus` **đã tồn tại** và đã đẩy 7 loại sự kiện qua `window.bus.emit(event, payload)`,
có gộp (coalesce) cho các sự kiện tần suất cao. Bảng dưới là *toàn bộ* push mà chín màn cần.

### 2.1 Đã có

| sự kiện | payload hiện tại | tần suất | ai nghe | thiết kế còn đòi thêm |
|---|---|---|---|---|
| `fix` | `{lat, lon, speed, altitude, bearing, accuracy}` | ~4–8 Hz, **có coalesce** | HUD 4 Metric (01–07·09), chấm vị trí, breadcrumb (05) | `heading_label` ("Bắc/Đông Bắc") cho 05; `step_m` (bước dịch mỗi tick) cho 01·05 |
| `progress` | `{pct, mode, eta_s, traveled_m, length_m, resting, state}` | ~4–8 Hz, coalesce | thanh tiến độ + ETA + "1.808 / 3.412 km" (mọi màn) | `leg_idx`/`leg_total`/`leg_from`/`leg_to` (pill "chặng 171/320 · Đèo Hải Vân → Đà Nẵng", 01·06); `current_index` để **cắt polyline** và đổi màu marker `cyan → live` (01·04·06·07) |
| `state` | `{state, detail}` — `state` ∈ `idle\|starting\|running\|paused\|reconnecting\|stopping\|done\|error` | mỗi lần chuyển | badge HUD, bật/tắt 4 nút action bar, rail | kèm `capabilities` (§1.8) để UI khỏi tự suy luật enable/disable ở 9 nơi |
| `toast` | `{text, kind}` — `kind` ∈ `info\|live\|warn\|danger` | rời rạc | toast/banner nổi trên bản đồ | `id` + `dismissible` + `sticky` — vì 02·04·05·07 đều vẽ banner **có nút `x` và phải nhớ đã đóng** |
| `device` | dict thiết bị, hoặc `null` khi mất | mỗi lần đổi | Device Pill title bar (**mọi màn**) + dòng 2 action bar | `label`, `meta`, `tone` (`live\|warn\|danger`), `drop_count` — để hai chỗ hiển thị **cùng một nguồn**, §5.3 |
| `snap` | `{done, total, pct}` hoặc `{failed}` / `{cancelled}` | trong lúc bám đường | tiến trình OSRM | (đủ) |
| `snapped` | route payload đầy đủ | 1 lần khi xong | vẽ lại polyline + 3 Metric tóm tắt | `sea_legs[]` chi tiết `{from,to,km}` thay vì chỉ số đếm |

### 2.2 Phải thêm

| sự kiện | payload | tần suất | màn cần | ghi chú |
|---|---|---|---|---|
| `scan_progress` | `{scan_id, done, total, cidr, method:"mdns"\|"tcp", eta_s}` | ~1 Hz trong lúc quét | 02 (banner "34/254 … router chặn mDNS … ~35 giây") | Lõi hiện chỉ báo được/không được; **không phát tiến trình từng host** |
| `doctor_progress` | `{check_id, name, status, detail}` | mỗi check | 06 (Chẩn đoán lại — cập nhật **từng dòng**, không khoá UI) | |
| `reconnect` | `{attempt, deadline_s, held_position, max_minutes}` | khi vào/ra `reconnecting` + ~1 Hz đếm ngược | 01·06 ("mất kết nối sẽ tự nối lại trong 30 phút và đi tiếp đúng chỗ") | Lõi **có** state `RECONNECTING` và khoá `auto_reconnect_min: 30`; thiếu payload đếm ngược |
| `packets` | `{sent, dropped, acked, window, rate_hz, step_m}` | ~1 Hz | 01·06 ("Đã gửi 12.480 gói · 0 lần rớt", "8 gói/giây · bước 11.9 m") · 05 ("4 gói/giây · bước 0.4 m") · 07 ("15/15 gói tới nơi") | **Ba màn đếm ba thứ khác nhau** — xem §5.8. Nên là *một* sự kiện, ba cách render |
| `route_changed` | `{route_id, waypoints[], can_undo, can_redo, source}` | sau mỗi sửa | 01·03·06 | Undo/redo/kéo-thả/xoá điểm phải đẩy chứ không chỉ trả về, vì bản đồ và panel là hai vùng render tách nhau |
| `provider_changed` (Android) | `{gps, network, fused}` | sau mỗi lần bơm | 07 (3 chip) | |
| `settings_changed` | `{key, value}` | khi đổi | 04↔05 (cả hai cùng ghi `noise_m`, `profile`) · dòng chân HUD ở 8 màn | Bắt buộc, xem §5.10 (hai màn cùng ghi một state) |

> **Ghi chú tần suất:** spec ghi bốn con số khác nhau cho cùng một luồng telemetry —
> `~4–8 Hz` (01), `~2–8 Hz` (04), `4 Hz` (05), `poll ~1 Hz` (06).
> Đề xuất chốt: **`fix` + `progress` push 4–8 Hz có coalesce** (đúng cơ chế `UiBus` đang làm),
> **`packets` push 1 Hz**. Không dùng polling — lõi đã là push.

---

## 3. Trạng thái dùng chung

Bảy khối state được **nhiều hơn một màn** đọc hoặc ghi. Cột "chủ sở hữu" = màn duy nhất được
phép ghi; mọi màn khác chỉ đọc qua sự kiện.

| # | State | Nội dung | Chủ sở hữu (ghi) | Ai đọc | Rủi ro |
|---|---|---|---|---|---|
| 1 | **Thiết bị đang chọn** | platform · transport · device dict · trạng thái kết nối · `drop_count` | **02** (iOS) và **07** (Android) — cùng một khoá `settings.device` | **cả 9 màn**: Device Pill title bar, dòng 1 action bar, điều kiện bật nút Chạy, banner wizard (08) | Hai màn cùng ghi. Và thiết kế **đã mâu thuẫn ở 3 chỗ** — §5.3 |
| 2 | **Tuyến hiện hành** | `route_id` · waypoints · snap result · tóm tắt km/giờ/chặng biển · `current_index` | **01** | 02·03 (xem trước) · 04 (marker + độ cao) · 06 (panel + modal) · 07·09 (pill + "0 / 3.412 km") | 03 vẽ *xem trước mờ* của tour chưa nạp — phải là state **thứ hai**, không đè lên tuyến đang chạy. §5.2 |
| 3 | **Engine state + telemetry** | `EngineState` · fix · progress · packets · capabilities | **không màn nào** — engine sở hữu, UI chỉ nghe | **cả 9 màn** | Mỗi màn hiện tự suy luật enable/disable từ `EngineState`; cần `capabilities()` tập trung. §5.7 |
| 4 | **Tham số mô phỏng** | `speed_mode`/`speed_kmh` · `noise_m` · `rest_s` · `terrain`/nguồn độ cao | **04** | dòng chân HUD ở **01·02·03·04·05·06·07·09** (8/9 màn) · 09 (nguồn độ cao) | **05 cũng ghi** `noise_m` và `profile` → hai chủ sở hữu. Và 09 ghi nguồn độ cao mà 04 cũng ghi. §5.10 |
| 5 | **Cài đặt ứng dụng** | OSRM · tile · reconnect · quét TCP · nhớ thiết bị · theme · ngôn ngữ | **09** | 01 (reconnect 30 phút) · 02 (quét TCP, nhớ thiết bị) · 03/05 (tile layer) · 04 (nguồn độ cao) · mọi màn (theme, ngôn ngữ) | Một file `settings.json` ✅ đã có; nhưng **04, 05, 07, 08 mỗi màn tự khai một "settings store" riêng** trong spec. Phải là **một** kho |
| 6 | **Trạng thái bản đồ** | zoom · center · layer · **tool đang chọn** (`pick\|jump\|free`) · nhãn thước tỉ lệ | **không màn nào** — singleton cấp app | **01–07·09** đều vẽ y hệt 3 tab + 5 nút | Không spec nào nhận sở hữu. Nếu mỗi màn giữ tool riêng, chuyển màn sẽ reset con trỏ — gần như chắc chắn sai. Đề xuất: **state cấp shell** |
| 7 | **Banner/toast đã đóng** | tập `banner_id` đã dismiss | **09** (nằm trong settings) | 02·04·05·07 | 4 màn, 4 cơ chế trong spec (`cancel_scan`, `ui.dismiss_banner`, `ui.dismiss_toast`, `settings.set`). Gộp về `ui.dismiss_banner(id)` + khoá trong settings |
| 8 | **Thư viện** | 320 địa điểm · yêu thích · 12 tour + tour đã lưu · số đếm theo vùng | **03** | 01 (Select tuyến, "12 tuyến") · 05 (Lưu yêu thích) · 08 (đếm "320 địa điểm · 12 tuyến") | Số đếm phải đọc động (`get_boot_state().counts` ✅ đã có), 08 nêu rõ **không hardcode** |
| 9 | **Wizard** | `wizard_done` · `wizard_step` | **08** | 06 (điểm vào "mở lại") | Điểm vào ở 06 **chưa được vẽ** — §5.4 |
| 10 | **Kết quả doctor** | 11 check + tóm tắt | **06** | 02 (5 dòng readiness rút gọn) · 08 (3 chip prereq) | Ba hình chiếu khác nhau của **một** bộ dữ liệu. §5.6 |

---

## 4. Thứ tự dựng

Thứ tự dưới đây chọn theo *ai sở hữu state mà người khác cần*, không theo số thứ tự màn.
Bước 0 không phải là màn nào cả nhưng chiếm phần lớn pixel của 8/9 màn.

| # | Dựng cái gì | Lý do |
|---|---|---|
| **0** | **Shell**: title bar + Device Pill + rail 6 mục + action bar + khung bản đồ với 9 overlay chuẩn (công cụ · pill tuyến · tìm nhanh · điều khiển · HUD · chú giải · thước tỉ lệ · nguồn · banner) | 8/9 màn dùng lại y nguyên; và đây là chỗ **duy nhất** để sửa một lần các mâu thuẫn ở §5.3 (pill vs dòng trạng thái) thay vì lặp lại chín lần |
| **1** | **09 · Cài đặt** | Kho settings là tầng bền vững mà 04·05·07·08 đều dựa vào; đồng thời là màn **không phụ thuộc engine**, dựng được ngay với lõi hiện có (`get/set/reset_settings` ✅) |
| **2** | **02 · Thiết bị** | Không có thiết bị thì không có gì chạy. Sở hữu state mà Device Pill của **tám màn còn lại** đọc |
| **3** | **07 · Android** | Cùng bộ khung panel với 02, khác backend. Làm ngay sau 02 buộc việc chuyển nền tảng phải đúng từ đầu, thay vì gắn thêm sau khi 02 đã đóng cứng giả định iOS |
| **4** | **01 · Chạy tuyến** | Màn lớn nhất và là chủ sở hữu state tuyến. Cần 02 (thiết bị thật) và 09 (settings thật) đã xong mới kiểm chứng được |
| **5** | **04 · Mô phỏng** | Ghi tham số mà dòng chân HUD của **mọi màn đã dựng** đang đọc; rẻ khi tuyến + engine đã chạy, và biểu đồ nhịp gửi chỉ có ý nghĩa khi đo được gói thật |
| **6** | **03 · Thư viện** | Cấp tour/địa điểm cho 01, nhưng 01 đã tạm sống được bằng 12 tour dựng sẵn trong lõi → hoãn được mà không chặn ai |
| **7** | **05 · Tự do** | Màn **duy nhất đòi sửa máy trạng thái engine** (`mode_switch`, chế độ vector). Để sau khi engine đã ổn định qua 4 màn dùng thật |
| **8** | **06 · Chẩn đoán** | Là **modal phủ lên màn 01**, nên 01 phải có trước. Doctor đã có trong lõi — phần mới gần như thuần trình bày |
| **9** | **08 · Wizard** | Bố cục riêng (không rail, không bản đồ), chạy một lần, và nội dung của nó là **tóm tắt state của 02 + 06** → dựng cuối cùng, khi những thứ nó tóm tắt đã có thật |

> Hệ quả đáng lưu ý: **05 và 08 là hai màn duy nhất không nằm trong bộ khung chuẩn** —
> 05 dùng bản đồ đường phố thay vì bản đồ quốc gia và thêm joystick;
> 08 bỏ hẳn rail + bản đồ. Cả hai cần *layout mode* riêng trong web view, nên đặt cuối là hợp lý.

---

## 5. Mâu thuẫn & chỗ thiếu

Mỗi mục dưới đây là chỗ hai spec nói khác nhau, hoặc thiết kế im lặng và người code sẽ **buộc phải
tự quyết**. Ghi ra đây để quyết định nằm trong tài liệu, chứ không nằm lặng lẽ trong code.

### 5.1 Cùng một API, tám bộ tên — mâu thuẫn nghiêm trọng nhất

Không có spec nào sai; chúng chỉ chưa bao giờ được đọc cạnh nhau. Nhưng nếu dựng theo từng spec,
bridge sẽ có **~40 method trùng chức năng**.

| Việc | Các tên đã xuất hiện | Chốt đề xuất |
|---|---|---|
| Tìm địa điểm | `search_places` (01) · `search_place` (02) · `library.search_places` (03) · `places.search` (04·05·06·07·09) | **`places.search`** (khớp lõi `search_place`) |
| Telemetry | `subscribe_telemetry` (01) · `on_telemetry` (02) · `engine.state` (03·09) · `engine.subscribe_telemetry` (04) · `engine.telemetry` (05·07) · `playback.state` + `playback.live_fix` (06) | **sự kiện `fix` + `progress`** (đã có). 06 tách làm 2 call — bỏ |
| Trạng thái thiết bị | `get_device_status` (01) · `on_connection_state` (02) · `device.status` (03·05·09) · `device.get_status` (04) · `device.current` (06) · `device.get_current` (08) | **`device.status()` + sự kiện `device`** |
| Chế độ tự do | `enter_freewalk` (01) · `enter_free_mode` (02) · `freewalk.enter` (03) · `freemode.start` (04·05) · `freedrive.enter` (07) · `engine.start(mode="free")` (09) | **`engine.start_free()`** (khớp lõi) |
| Tool bản đồ | `"draw\|jump\|free"` (02) · `"route_pick\|jump\|freewalk"` (03) · `"route_pick\|jump_to\|free"` (04) · `"pin\|jump\|free"` (06) · `"draw\|jump\|freedrive"` (07) · `"pick\|jump\|free"` (09) | **`"pick\|jump\|free"`** — 6 bộ enum cho 3 nút |
| Tóm tắt sim (chân HUD) | `get_sim_summary` (02) · `sim.settings_summary` (03) · `sim.params` (06) · `sim.settings` (07) — **4 bộ tên trường khác nhau cho cùng 3 con số** | **`sim.summary()`** |
| Đơn vị đo khoảng cách | `{km}` (01) · `{distance_m, legs}` (03) · `{distance_m}` (05·07) · `{distance_km}` (06) | **mét** ở API, đổi đơn vị ở UI |
| Đóng banner | `cancel_scan` (02) · `ui.dismiss_banner` (04) · `ui.dismiss_toast` (07) · `settings.set` cờ (05) | **`ui.dismiss_banner(id)`** + lưu trong settings |
| Android transport id | `companion\|emu_geo\|cmd_location` (spec 07) vs **`companion\|emu\|cmd` (lõi hiện tại)** | **theo lõi**, sửa spec |
| Cửa sổ waypoint | `get_waypoints(center_idx, window)` (01) vs `route.waypoints(offset, limit)` (06) | **theo tâm** — panel luôn hiển thị quanh vị trí hiện tại, không phải phân trang |

### 5.2 "Chọn tour" nghĩa là gì — 03 và 01 hiểu khác nhau

Màn 03 gọi `library.select_tour()` để **vẽ xem trước mờ** (`opacity 0.28`) và cập nhật pill.
Màn 01 gọi `load_tour()` để **nạp thật** kèm tuỳ chọn OSRM, ghi đè tuyến đang có.
Thiết kế không nói bấm thẻ TourCard ở 03 sẽ làm cái nào.

**Chưa quyết. Đề xuất:** tách hẳn — `tours.preview(id)` (không đụng tuyến hiện hành) ở 03,
`tours.load(id, opts)` ở 01. Nếu người dùng đang chạy tuyến A rồi bấm xem trước tuyến B ở màn 03,
tuyến A **không được** mất.

### 5.3 Device Pill và dòng trạng thái nói ngược nhau — ở ba màn

Đây là mâu thuẫn được **chính spec 03, 05, 07 tự nêu**:

- **03:** pill vẽ `iPhone 15 Pro · iOS 18.2 · USB` với chấm `live` (đã nối), nhưng action bar ghi
  *"Chưa kết nối thiết bị — chọn iPhone rồi bấm Chạy."*
- **05:** dòng 2 action bar ghi `iPhone 15 Pro · USB · 0 lần rớt`, còn pill ghi
  *"Đang dò trên WiFi… / iOS · chưa nối"*.
- **07:** màn **Android** với thiết bị **đã nối** (LDPlayer 9, chấm `live`), nhưng action bar vẫn là
  chuỗi iOS nguyên văn: *"chọn iPhone rồi bấm Chạy"* và *"WiFi cần iOS 17+ và Python 3.13+ (TLS-PSK)"*.

Cùng hai dòng chữ đó bị **sao chép y hệt sang 04 và 09**. Nói thẳng: hai dòng này là **placeholder
chết** trong bản vẽ, không phải nội dung thật.

**Quyết định bắt buộc:** action bar sinh chuỗi từ `device.status()` + `route.summary()`, không bao giờ
hard-code. Dòng 2 phải đổi theo nền tảng (Android: *"cmd location cần Android 10+; giả lập cần bật ADB debugging"*).

### 5.4 Mô hình điều hướng chưa đóng — rail 6 mục cho 9 màn

- Rail có **6 mục** (Thiết bị · Tuyến · Mô phỏng · Thư viện · Hỗ trợ · Cài đặt) nhưng có **9 spec**.
- **05 (Tự do)** không có mục rail nào **active** — spec 05 tự đề xuất để "Tuyến" active và ghi *"hỏi lại designer"*. **Chưa quyết.**
- **06 (Chẩn đoán)** vẽ rail active = **Hỗ trợ** trong khi panel hiển thị nội dung **Tuyến**.
  Vậy "Hỗ trợ" là một màn riêng (chưa ai vẽ) hay chỉ là nút mở modal? **Chưa quyết.**
- **08 (Wizard)** không có rail. Vào bằng cách nào ngoài lần chạy đầu? Spec 08 nói *"Hỗ trợ → Thiết lập lần đầu"*,
  nhưng màn 06 (chính là "Hỗ trợ") **không vẽ mục đó**. Điểm vào bị treo.
- Nút `settings` ở title bar (có ở 01–07·09) — mở màn 09 hay hộp thoại khác? Lõi **không có** method tương ứng.
- **08 chỉ có 3 nút cửa sổ** (`minus`, `square`, `x`), thiếu `settings` so với mọi màn khác. Cố ý (không cho vào cài đặt khi chưa setup xong) hay sót?

### 5.5 Phạm vi Undo/Redo không xác định

01 và 06 đều vẽ `undo-2`/`redo-2` ở header panel Tuyến. Không spec nào nói history stack bao gồm gì:
chỉ thêm/xoá/đổi thứ tự waypoint, hay cả *nạp tour*, *xoá tuyến*, *import GPX*, *bám đường OSRM*?

Undo một lần bám đường 320 điểm ≠ undo một lần xoá waypoint. **Đề xuất chốt:** chỉ waypoint edits
(add/remove/move/paste), giới hạn 50 bước; nạp tour và clear là ranh giới **xoá sạch** history.

### 5.6 Ba API sức khoẻ chồng nhau trên cùng một bộ check

| màn | API | shape | quy mô |
|---|---|---|---|
| 06 | `doctor.run()` | 11 check `{id, name, status, detail}`, badge PASS/WARN/FAIL | đầy đủ, chậm (có gọi mạng) |
| 02 | `device.readiness()` | **5** dòng `{key, label, state, meta}`, meta ngắn (`ok`, `TLS-PSK`) | gọi **liên tục** khi cắm/rút |
| 08 | `ios.get_prereqs()` | **3** giá trị `dev_mode`/`ddi`/`trust` ∈ `done\|pending\|unknown` | polling để chip tự đổi |

Ba hình chiếu của cùng một sự thật, ba shape khác nhau, không spec nào nhận là nguồn.
**Đề xuất:** một `health.checks()` phân tầng (`tier: "fast"|"network"`), ba view chỉ là bộ lọc + ánh xạ nhãn.
Nếu không làm vậy, ba nơi sẽ trả lời khác nhau về việc DDI đã mount hay chưa.

### 5.7 Không ai định nghĩa luật bật/tắt nút

Cả 9 màn đều vẽ 4 nút action bar ở trạng thái enabled/disabled cụ thể, nhưng **chỉ spec 02** nói ra
rằng cần *"một `capabilities` map từ engine cho UI"*. Tám màn còn lại vẽ trạng thái mà không nêu luật.

Suy được từ bản vẽ: `Chạy` mờ khi chưa chọn thiết bị · `Tạm dừng`/`Dừng` mờ khi `idle`.
Nhưng: `Chạy` có mờ khi tuyến < 2 điểm không (lõi **có** ném lỗi này)? Khi `reconnecting` thì `Tạm dừng` ra sao?
Khi `stopping`? **Chưa vẽ, chưa nói.** Không có `engine.capabilities()`, chín màn sẽ tự suy chín kiểu.

### 5.8 Ba bộ đếm gói, không rõ là một hay ba

| màn | hiển thị | bản chất |
|---|---|---|
| 01·06 | `8 gói/giây · bước 11.9 m` | **tần suất tức thời** |
| 01·06 | `Đã gửi 12.480 gói · 0 lần rớt` | **tích luỹ toàn phiên** |
| 05 | `4 gói/giây · bước 0.4 m` | tần suất, chế độ tự do |
| 07 | `15/15 gói tới nơi` | **cửa sổ trượt có xác nhận (acked)** — chỉ Android có ack |

"Rớt" (01) và "tới nơi" (07) không đo cùng một thứ: iOS bơm một chiều, Android `cmd location` có thể
đọc lại provider để xác nhận. **Đề xuất:** một sự kiện `packets` với cả 5 trường, mỗi màn render phần
mình có; `acked/window` để `null` trên iOS thay vì giả vờ có.

### 5.9 `mode_switch` không nằm trong máy trạng thái hiện tại

Màn 05 vẽ nút *"Chuyển sang chạy tuyến"* và spec ghi rõ: **không** `stop` rồi `start` lại transport.
Nhưng `core/models.py` định nghĩa `can_transition` và **không có** đường đi `RUNNING → RUNNING` với
mode khác. Đây là **thay đổi lõi**, không phải thêm một method bridge.

Ngoài ra: `core/engine.py` đã có enum `Mode = ROUTE | STATIC | MANUAL`. **`MANUAL` rất có thể chính là
chế độ tự do**, và `joystick(heading, magnitude)` đã tồn tại trong bridge. Spec 05 liệt kê
`freemode.set_vector` là *"MỚI"* — **không hoàn toàn đúng**; phần thật sự mới chỉ là `boost` ×3,
`stop_moving`, breadcrumb, và việc chuyển mode nóng. Người dựng nên đọc `core/engine.py` trước khi viết mới.

### 5.10 Hai màn cùng ghi một state

- **`noise_m` và `profile`**: màn **04** sở hữu (slider + 5 segment), nhưng màn **05** cũng có slider nhiễu
  và 4 segment tốc độ ghi cùng khoá. Đổi ở 05 rồi quay lại 04 thì 04 phải cập nhật — cần sự kiện
  `settings_changed`, nếu không hai màn sẽ lệch nhau âm thầm.
- **Nguồn độ cao**: màn **04** (Select `OpenTopoData · SRTM 30 m`) và màn **09** (Select cùng nội dung)
  là **hai control cho cùng một khoá**. Không spec nào biết cái kia tồn tại.
- **Số segment tốc độ khác nhau**: 04 có **5** (thêm `Tự nhập`), 05 có **4**. Chế độ tự do không cho nhập
  tốc độ tuỳ ý — cố ý hay sót? **Chưa rõ.**

### 5.11 Giá trị mặc định: bản vẽ ≠ code

| tham số | thiết kế vẽ | `DEFAULT_SETTINGS` hiện tại | ghi chú |
|---|---|---|---|
| `rest_s` | **20 giây** (slider 04 + chân HUD **8/9 màn**) | **`0.0`** | Xung đột rõ. Chân HUD ghi "Nghỉ 20 s/điểm" ở mọi màn |
| `speed` | 40 km/h "Xe máy" (04) | `40.0` / `"Xe máy"` ✅ | khớp — nhưng **05 mặc định "Đi bộ" 5 km/h** |
| `theme` | 3 lựa chọn Tối/Sáng/Theo hệ thống (09) | `"dark"`, kèm comment *chỉ dark render đúng* | §5.13 |
| `snap_profile` | nhãn tiếng Việt `Đường ô tô` | `"driving"` | thiếu bảng ánh xạ nhãn → id OSRM |

### 5.12 Danh sách tuỳ chọn không khớp giữa hai màn

- **Profile OSRM:** màn 01 vẽ `Đường ô tô / Đi bộ / Xe đạp`; màn 06 vẽ `Đường ô tô / Xe máy / Đi bộ`.
  **OSRM công khai không có profile xe máy.** Nếu giữ "Xe máy" thì phải ánh xạ về `driving` — và nói rõ
  cho người dùng, hoặc bỏ khỏi danh sách.
- **Icon tab "Chấm tuyến"** khác nhau ở **năm** màn: `map-pin` (01·06) · `radar` (02·03·09) ·
  `mountain-snow` (04) · `keyboard` (05) · `terminal` (07). Spec 05 và 07 **tự nhận đây là lỗi vẽ**.
  Chốt: **`map-pin`**.
- **Node banner tái sử dụng:** frame tên *"Cảnh báo chặng biển"* với icon `ship` màu `warn` bị dùng lại làm
  banner quét LAN (02), thống kê độ cao (04), hướng dẫn phím (05), và toast Android **nền xanh lá** (07).
  Ba spec tự ghi chú *"dựng theo nội dung, không theo tên node"*. Icon phải theo ngữ nghĩa: `keyboard`, `info`, `check-circle`.

### 5.13 Hai tính năng được vẽ nhưng chưa có nền tảng

- **Theme Sáng / Theo hệ thống (09):** segment vẽ 3 lựa chọn, nhưng **toàn bộ design token chỉ có bảng màu tối**.
  Dựng theme sáng = phát minh một bảng màu mới cho ~19 token, không phải bật một cờ. Comment trong
  `DEFAULT_SETTINGS` đã ghi thẳng: *chỉ `"dark"` render đúng hôm nay*.
- **Đa ngôn ngữ (09):** Select "Ngôn ngữ" chỉ vẽ `Tiếng Việt`; **không có ngôn ngữ thứ hai nào được vẽ**,
  và toàn bộ chuỗi trong chín spec là tiếng Việt hard-code. `ui.set_language` sẽ là API rỗng cho tới khi có bảng chuỗi.

### 5.14 Định dạng số chưa có luật — và bản vẽ đang trộn hai kiểu

Trong **cùng một HUD** có: `16.06342, 108.22083` (dấu chấm thập phân, 5 chữ số) · `38.4 km/h` ·
`4.0 m` (chấm thập phân) — trong khi `3.412 km`, `12.480 gói`, `1.284 ô` dùng **dấu chấm ngăn nghìn kiểu VN**
và `0,26 s`, `2,1 s`, `0,039 s` dùng **dấu phẩy thập phân kiểu VN**.

Nghĩa là `3.412` là *ba nghìn bốn trăm mười hai* còn `38.4` là *ba tám phẩy bốn* — **trên cùng một màn hình**.
Không spec nào nêu luật. **Đề xuất:** toạ độ và tốc độ giữ định dạng máy (dấu chấm);
mọi đại lượng "đọc cho người" (km, số gói, số ô, giây) dùng định dạng VN. Phải viết thành hàm dùng chung,
nếu không chín màn sẽ format chín kiểu.

Tương tự với **thời lượng**: `~85 g 20′` (01·06) · `~85 giờ` (03) · `duration_h` (API 03) · `duration_s` (API 01).
Ba cách render, hai đơn vị API, một con số.

### 5.15 Chỗ thiếu nhỏ hơn nhưng vẫn phải quyết

| # | Chỗ thiếu | Ai chịu ảnh hưởng |
|---|---|---|
| 1 | **Bảy menu `ellipsis`** ở header panel (01·02·03·04·05·07·09) — **không màn nào vẽ nội dung**. Spec 03 và 09 tự ghi *"cần chốt trước khi code"* | 7 màn |
| 2 | **"Xem tất cả 320"** (01) và **"Xem cả 12"** (03) — màn/sheet đích chưa tồn tại | 01·03 |
| 3 | **min/max của 3 Stepper** (09) không được vẽ; spec tự đề xuất 0–120 s, 0–10 lần, 0–120 phút bước 5 — **toàn bộ là phỏng đoán** | 09 |
| 4 | **Thang slider nhiễu 0–20 m** được **suy ra từ hình học** (`65.6/328 = 20%`), không có nhãn min/max nào trên bản vẽ | 04·05 |
| 5 | **Bảng zoom → nhãn thước tỉ lệ** không tồn tại. 8 màn vẽ "200 km", màn 05 vẽ "200 m". Phải tính, không hard-code | mọi màn |
| 6 | **"Nghỉ 20 s/điểm" trong HUD chế độ tự do (05)** — vô nghĩa vì không có waypoint. Spec 05 đề xuất ẩn hoặc thay bằng "Đã đi 1.284 m". **Chưa quyết** | 05 |
| 7 | **Phạm vi tìm kiếm:** 01·02·04·05·07·09 mô tả Ctrl K là tìm trong **320 điểm nội bộ**; 06 nói *"320 điểm nội bộ **+ Nominatim**"*. Lõi **đã có** fallback Nominatim → mặc nhiên theo 06, nhưng cần nói rõ với người dùng khi kết quả đến từ mạng | 8 màn |
| 8 | **Số marker sai ở 06:** spec ghi *"16 marker"* rồi liệt kê 8 đã qua + 7 sắp tới = **15**. Mọi màn khác đều là 15 | 06 |
| 9 | **Chip vùng vs tiêu đề section (03):** chip đang chọn là "Tất cả (320)" nhưng tiêu đề ghi "ĐỊA ĐIỂM · VÙNG TRUNG · 98 điểm". Spec tự nêu: tiêu đề phải bám chip | 03 |
| 10 | **`Chip` thiếu slot số đếm (03):** 7 chip vùng cần thêm ô số `font-mono 9.5` mà component `Chip` không có → mở rộng component hay tạo class riêng. Chưa quyết | 03 |
| 11 | **`Stepper` và `Kbd` chưa là component** — Stepper lặp 3 lần (09), Kbd lặp 7 lần (05). Nên tách trước khi nhân bản | 05·09 |
| 12 | **Rate-limit reverse geocoding** (05): gọi mỗi khi dịch >50 m, nhưng Nominatim giới hạn 1 req/s và cấm dùng cho tracking. Chính sách chưa có | 05·03 |

---

## 6. Ba việc nên làm trước khi viết dòng code đầu tiên

1. **Chốt bảng tên §5.1** và viết nó thành một file `bridge_api.md` — nếu không, ~40 method trùng
   chức năng sẽ lọt vào `ui_bridge.py` và không ai gỡ ra được nữa.
2. **Trả lời 5 câu chưa quyết:** rail active của 05 · "Hỗ trợ" là màn hay modal · điểm vào wizard ·
   phạm vi undo · "Nghỉ 20 s/điểm" ở chế độ tự do.
3. **Đọc `core/engine.py` và `ui_bridge.py` trước khi tin cột "Việc mới" của từng spec.**
   Chín spec được viết độc lập với lõi; ít nhất `joystick()`, geocode Nominatim, `snap` progress,
   `wizard_step`, và `Mode.MANUAL` đã tồn tại nhưng bị liệt kê là "mới" ở một hoặc nhiều spec.
