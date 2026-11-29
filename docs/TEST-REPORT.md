# Báo cáo kiểm thử SwiftletCare — 29/11/2026

Nhánh `update_application` @ dfdd478 (12 commit trước `main` edcff74).
Bản này thay thế báo cáo cũ 08/11/2026 (60 PASS, 1 XFAIL).

## Kết quả cuối — chạy ngày 29/11/2026

- **Unit test: 86 test OK** (79 sau P6 + 7 test P7 `test_audit_cursor.py`).
- **QA SQL: TOTAL PASS=29 FAIL=0 NOT TESTED=5** (`scripts/qa_runner.py`, 992 dòng).
  Lần chạy 29/11/2026 trước P8 là PASS=28 (28 test); P8 thêm QA34 (retention)
  nên tổng là 29 test — chạy lại sau khi áp dụng P8 để xác nhận PASS=29.
- Chạy trên database QA riêng `SwiftletCare_QA` (drop + tạo lại rỗng trước khi chạy
  `scripts/qa_prepare_db.py`, 19 file deploy, `p7_view_trigger.sql` cuối cùng).

## Kết quả theo gói P0–P7

| Gói | Nội dung | QA sau gói | Unit test sau gói |
|---|---|---|---|
| P0 | Sửa lỗi audit + bộ QA | PASS=21 | — |
| P1 | LIGHT AUTO (ngưỡng ánh sáng) | PASS=22 (QA26 PASS) | — |
| P2 | Dashboard realtime ≤ 2s | — | 21 test OK (17 cũ + 4 realtime) |
| P3 | Thông báo email (SMTP Gmail) + chuông in-app | — | 29 test OK (21 + 8 mới); email low_humidity và high_temperature đã xác nhận nhận được bằng tay |
| P4 | Báo cáo tương quan môi trường – chim | PASS=23 (QA27 PASS) | 42 test OK |
| P5 | Quản lý đa nhà yến, phân quyền theo nhà | PASS=24 (QA28 PASS) | 61 test OK |
| P6 | Tìm kiếm server-side + validation | PASS=25 (QA29 PASS) | 79 test OK |
| P7 | CURSOR audit, deadlock, VIEW/TRIGGER | PASS=28 (QA30–32 PASS) | 86 test OK |

## 29 test QA tự động (PASS)

- QA01–QA18: schema, CRUD, phân quyền, concurrency cơ bản, rollback, simulator.
- QA19: đổi mode MANUAL → AUTO khi `IsOn` không đổi thì **không** ghi log
  TURN_ON/TURN_OFF giả (xem mục XFAIL bên dưới).
- QA23, QA25: index báo cáo, kiểm thử tích hợp.
- QA26 (P1): ngưỡng LIGHT AUTO. QA27 (P4): báo cáo tương quan, Pearson cần ≥ 3 ngày.
- QA28 (P5): phân quyền theo nhà (`@ManagerId`). QA29 (P6): tìm kiếm `LIKE` + escape
  ký tự đặc biệt + phân quyền STAFF.
- QA30 (P7): SP CURSOR `sp_AuditZoneSensorsWithCursor` (NORMAL/WARNING/NO_DATA, dedup
  PENDING + ACKNOWLEDGED, `@ManagerId`).
- QA31 (P7): VIEW `vw_ZoneLatestReading` + TRIGGER `trg_Alerts_BlockDelete`
  (DELETE alert bị chặn, lỗi 50001, dữ liệu còn nguyên).
- QA32 (P7): demo deadlock tự chạy `@Fix=1` (hai session đều SUCCESS).
- QA34 (P8): retention — gom số đo cũ (> 90 ngày) theo giờ/ngày, xóa raw,
  chạy lại trả 0/0/0 (idempotent).

## 5 mục NOT TESTED — kiểm tay, không tính PASS

| Mã | Cần kiểm bằng tay |
|---|---|
| QA20 | Dùng login STAFF/ADMIN/Ingest riêng để kiểm quyền; không mô phỏng quyền bằng kết nối admin |
| QA21 | Hai session SQL cùng ACK một incident đã commit |
| QA22 | Hai session độc lập chứng minh RowVer cũ → `CONCURRENCY_CONFLICT` |
| QA24 | Chuỗi live simulator → API → database → UI, kèm screenshot/kết quả HTTP |
| QA33 | Hai session SSMS chạy `sp_deadlock_T1/T2` với `@Fix=0` (một bên lỗi 1205), rồi `@Fix=1` (cả hai thành công); xem `database/isolation_demos/05_deadlock.sql` |

Chưa làm xong trong 5 mục này còn có các kiểm tay theo gói: P2 dashboard đổi giá trị
trong 2s, P5 đăng nhập STAFF `staff_p5` chỉ thấy nhà được giao (đang kẹt ở bước reset
mật khẩu), P6 thử ô tìm kiếm và validation trên UI.

## XFAIL cũ đã sửa — trả lời câu hỏi từ 24/11

Báo cáo 08/11 ghi XFAIL: `sp_simulate_device_control.sql` ghi TURN_ON/TURN_OFF vào
`ControlLogs` khi chỉ đổi `ControlMode` mà `IsOn` giữ nguyên. Lỗi này **đã sửa ở P0**,
và nay được bắt bằng test tự động QA19 (chạy PASS ngày 29/11). Không còn XFAIL nào
trong bộ QA; chuỗi XFAIL cũ đã gỡ khỏi `qa_runner.py`.

## Cách chạy lại

```powershell
# Trong PowerShell, QA_CONN_STR chỉ tồn tại trong session terminal hiện tại — mở
# terminal mới là phải set lại.
$env:QA_CONN_STR = "DRIVER={ODBC Driver 17 for SQL Server};SERVER=127.0.0.1,14330;DATABASE=SwiftletCare_QA;UID=sa;PWD=<mat-khau-sa>"
# 1. Drop DATABASE SwiftletCare_QA rồi tạo lại rỗng (không động vào database SwiftletCare chính).
# 2. Deploy:
python scripts/qa_prepare_db.py
# 3. Chạy QA:
python scripts/qa_runner.py
# 4. Unit test (từ thư mục gốc của repo, chỉ chạy 86 unit test):
python -m pytest -q swiftletcare_backend/tests
```

Kết quả kỳ vọng: `TOTAL: PASS=29 FAIL=0 NOT TESTED=5` và `86 passed`.

## Giới hạn

- Kết quả trên là chạy local trên máy của TV1 (SQL Server 2022 trong Docker
  `127.0.0.1:14330`, backend chạy trực tiếp `python swiftletcare_backend/run.py`).
  CI (`.github/workflows/application.yml`) hiện chỉ chạy pytest trên PR vào `test`,
  chưa chạy `qa_runner.py` — xem P8.
- 5 mục NOT TESTED chưa phải PASS. Chỉ khi QA20–22, QA24, QA33 và các kiểm tay
  P2/P5/P6 xong thì checklist mới lên 100% (hiện 96,8%: 11/17 đầy đủ, 6/17 một phần).
