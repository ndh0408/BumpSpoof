# Đóng góp cho BumpSpoof

## Cài môi trường

```bash
git clone https://github.com/ndh0408/BumpSpoof.git
cd BumpSpoof
py -3.13 -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
```

**Phải là Python 3.13+** nếu bạn định đụng vào đường WiFi của iOS — tunnel dùng
TLS-PSK, mà `ssl.set_psk_client_callback` chỉ có từ 3.13. Python 3.12 chạy được
mọi thứ còn lại.

Chạy thử:

```bash
py -3.13 main.py --doctor     # tự kiểm tra môi trường
py -3.13 main.py              # mở app
```

## Trước khi gửi PR

Bốn lệnh này phải xanh:

```bash
py -3.13 -m ruff check .
py -3.13 -m mypy core/
py -3.13 -m pytest --timeout=300
py -3.13 main.py --version
```

## Cách viết test

- **Đừng xoá hay nới lỏng test để CI xanh.** Test đỏ nghĩa là hoặc code sai,
  hoặc test sai — sửa cái sai, đừng bỏ assertion. Nếu buộc phải `skip`, ghi rõ
  lý do trong `reason=`.
- **Assertion phải nói được điều gì đó.** Repo này từng có
  `assert k_shell_false(fake_run) or True` trong đúng cái test chống shell
  injection — nó không kiểm gì cả, và không ai nhận ra suốt nhiều tháng. Nếu
  test của bạn pass dù code đúng hay sai, nó chưa phải test.
- **Thay đổi đường đa luồng thì phải thêm test đa luồng.** Xem
  `tests/test_engine_concurrency.py` để biết cách viết.
- Toán GPS thì thêm property test (`hypothesis`) chứ không chỉ vài ví dụ —
  chính hypothesis tìm ra bug kinh tuyến 180 mà 15 test ví dụ bỏ lọt.

Đánh dấu test theo lớp:

```python
pytestmark = pytest.mark.ui          # hoặc .unit / .integration
```

## Luật đa luồng

Đây là chỗ dễ hỏng nhất trong dự án. Hai luật, không có ngoại lệ:

1. **Chỉ luồng Tk được chạm widget.** Worker không gọi `.get()` trên biến Tk,
   không `configure()`. Cần giá trị thì chụp trước bằng `_snapshot_settings()`.
2. **Worker không gọi `self.after`.** Dùng `self.dispatch.post(fn)`, hoặc
   `post_latest(key, fn)` cho luồng cập nhật dày.

Có test tĩnh chặn hồi quy: `tests/test_ui_threading.py` đọc source của
`_begin_worker` và fail nếu thấy `self.cp.`.

Trong engine: **không dùng `time.sleep()`**. Mọi lần chờ đi qua `_sleep()` để
`stop()` cắt ngang được. `tests/test_architecture.py` kiểm bằng AST.

## Kiểu code

`ruff` quyết định, cấu hình ở `pyproject.toml`. Ngoài ra:

- **Comment giải thích TẠI SAO, không phải CÁI GÌ.** Code đã nói cái gì rồi.
  Comment tốt nhất trong repo này là loại kể lại một bug đã xảy ra — vì nó
  ngăn người sau "dọn dẹp" đúng cái dòng đang giữ cho mọi thứ chạy.
- **Chuỗi cho người dùng viết tiếng Việt. Comment và docstring viết tiếng Anh.**
- Type hint bắt buộc cho API công khai của `core/`, `transport/`, `storage`.
- Không `except Exception: pass` trần. Bắt hẹp, hoặc log. Nếu thật sự phải nuốt
  thì viết một câu nói rõ vì sao im lặng là đúng.

## Trung thực về mức kiểm chứng

Đây là quy tắc riêng của dự án này, và nó có lý do.

Dùng đúng bốn nhãn:

| Nhãn | Nghĩa |
|---|---|
| `hardware-tested` | Đã chạy trên thiết bị thật, có số đo |
| `integration-tested` | End-to-end với mock/giả lập |
| `unit-tested` | Chỉ test đơn vị |
| `untested` | Chưa có test |

**Không viết "tested on iPhone" nếu bạn không cắm iPhone.** Không viết
"production-ready" hay "100% working". Nếu bạn đo được số nào, ghi kèm: ngày,
thiết bị, phiên bản OS, công cụ đo.

Việc này quan trọng vì repo từng có một mục README mở đầu bằng "Đo thật, không
suy đoán" — trong khi tài liệu audit ngay bên cạnh ghi thiết bị iOS là
`BLOCKED`. Hai câu không thể cùng đúng, và người đọc không có cách nào biết
câu nào sai.

Sửa được thì sửa. Chưa sửa được thì ghi vào `KNOWN_LIMITATIONS.md` — đừng giấu.

## Nhánh & commit

```
fix/…      sửa lỗi
feat/…     tính năng mới
docs/…     tài liệu
refactor/… đổi cấu trúc, không đổi hành vi
test/…     chỉ thêm test
```

Commit theo Conventional Commits:

```
fix(engine): chặn worker thứ hai khi stop() hết timeout join

stop() join có timeout rồi gán _thread = None, nên worker đang kẹt trong
một lời gọi transport chậm vẫn sống và start() kế tiếp sinh worker thứ hai —
hai luồng fix mâu thuẫn cùng đổ vào một máy.

Thêm generation stamp: stop() tăng generation, worker kiểm tra trước mỗi
lần gửi nên worker cũ tự vô hiệu.
```

Thân commit trả lời **tại sao**, không phải **cái gì**.

## Phát hành

Version chỉ nằm ở **một chỗ**: `core/__init__.py`. `pyproject.toml` đọc từ đó;
`packaging/installer.iss` có test kiểm tra khớp (`tests/test_release_metadata.py`).

```
sửa core/__init__.py  →  cập nhật CHANGELOG.md  →  git tag vX.Y.Z  →  CI  →  build
```

Trước khi phát hành phải chạy `HARDWARE_TEST_PLAN.md` — CI không có điện thoại.

## Bảo mật

Lỗ hổng thì đừng mở issue công khai; nhắn riêng cho maintainer.

Đừng commit: pair record thật, UDID thật, IP nhà bạn, token, khoá riêng. Log đã
tự che UDID/PSK (`core/logging_setup.py`) nhưng đừng dựa vào đó.

## Điều dự án này không làm

Đề xuất giúp **né cơ chế phát hiện vị trí giả của ứng dụng khác** sẽ bị từ chối.
Cụ thể là các thay đổi nhằm làm cho vị trí giả lọt qua kiểm tra
`isFromMockProvider` của app chia sẻ vị trí, app ngân hàng, hay game.

Không phải vì khó, mà vì những kiểm tra đó tồn tại để người dùng khác tin được
vị trí bạn chia sẻ. Vượt qua chúng là lừa người, không phải lừa máy.

Giả lập GPS cho thiết bị **của chính bạn** — thử app đang phát triển, quay
video demo, kiểm tra tính năng theo vùng — thì hoàn toàn nằm trong phạm vi.
