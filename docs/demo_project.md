# Hướng dẫn demo SwiftletCare

Dùng để luyện tập demo ứng dụng trước khi trình bày. App là **web app** (Flask + SQL Server 2022), mở bằng trình duyệt tại `http://127.0.0.1:5000` — không phải app desktop/mobile.

Quy ước trong file này:

- **PowerShell** = lệnh chạy trong terminal PowerShell (Python, docker, git).
- **SSMS** = lệnh SQL chạy trong SQL Server Management Studio.
- **Trình duyệt** = thao tác trên giao diện web tại `http://127.0.0.1:5000`.
- `<...>` là chỗ cần thay bằng giá trị thật. **Không bao giờ gõ nguyên cả `<...>` vào lệnh** — ví dụ `<mat-khau-sa>` phải thay bằng mật khẩu sa thật của bạn.
- File này không chứa mật khẩu hay thông tin đăng nhập thật nào.

## Chuẩn bị trước khi demo

Làm đủ các bước này trước buổi demo, theo thứ tự.

### 1. Kiểm tra code đang ở nhánh nào

- [ ] Repo local `C:\SwiftletCare\Project-HQTCSDL` đang ở nhánh `main` (đã merge `test` vào `main`, PR #14 đã xong) và đã pull mới nhất.
- [ ] Backend chạy từ code trên `main`, không chạy từ code cũ trên nhánh khác.

### 2. Khởi động SQL Server (PowerShell)

```powershell
docker compose up -d
docker ps
```

- [ ] Thấy container `swiftletcare-sqlserver` đang chạy (STATUS là `Up`).
- [ ] Đợi SQL Server khởi động xong (khoảng 30–60 giây sau khi container lên). Kiểm tra bằng SSMS: kết nối tới `127.0.0.1,14330` bằng tài khoản `sa` — kết nối được là xong. Nếu báo lỗi prelogin/timeout thì SQL Server còn đang khởi động, đợi thêm rồi thử lại.

### 3. Dùng database MAIN, không dùng database QA

- [ ] Demo dùng database **`SwiftletCare`** (database chính, có dữ liệu thật từ ~15/10/2026, 5 nhà yến).
- [ ] **Không bao giờ demo trên `SwiftletCare_QA`** — đó là database test, dữ liệu là fixture, chạy lại QA sẽ ghi đè/xóa.
- [ ] File `.env` ở gốc repo phải có `MSSQL_DATABASE=SwiftletCare` (không phải `SwiftletCare_QA`).

### 4. Kiểm tra file `.env` ở gốc repo

- [ ] `MSSQL_HOST=127.0.0.1`, `MSSQL_PORT=14330`, `MSSQL_DATABASE=SwiftletCare`.
- [ ] `SIMULATOR_TOKEN` đã có giá trị (simulator cần token này, nếu thiếu sẽ báo `Thiếu biến môi trường SIMULATOR_TOKEN`).
- [ ] `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` đã cấu hình (Gmail) — nếu không có thì email cảnh báo sẽ chỉ ghi `EMAIL SKIPPED`, chỉ còn chuông trong app. Muốn demo email thì bắt buộc phải có SMTP.

### 5. Tạo tài khoản đăng nhập thật

Tài khoản seed trong database (`admin`, `staff01`, `staff02`) **không đăng nhập được** — mật khẩu của chúng là `DEMO_HASH_NOT_FOR_LOGIN`. Tạo tài khoản thật trước buổi demo (PowerShell, tại gốc repo, `.venv` đang bật):

```powershell
python tools/create_app_user.py <ten-dang-nhap-admin> --role ADMIN
python tools/create_app_user.py <ten-dang-nhap-staff> --role STAFF
```

- [ ] Đã tạo 1 tài khoản ADMIN (dùng để demo toàn bộ tính năng).
- [ ] Đã tạo 1 tài khoản STAFF và đã gán nhà cho tài khoản đó (xem mục 11, phần 1) — dùng để demo phân quyền.
- [ ] Đã đăng nhập thử cả 2 tài khoản trước buổi demo (mật khẩu nhập qua prompt `getpass`, tối thiểu 12 ký tự; chú ý Caps Lock và bộ gõ tiếng Việt).

### 6. Khởi động backend (PowerShell)

```powershell
python swiftletcare_backend/run.py
```

- [ ] Terminal báo backend đang chạy tại `http://127.0.0.1:5000`, không có lỗi.
- [ ] Mở trình duyệt tới `http://127.0.0.1:5000`, trang đăng nhập hiện ra.
- [ ] Đăng nhập bằng tài khoản ADMIN vừa tạo — vào được trang chính.

### 7. Kiểm tra dữ liệu demo có sẵn

- [ ] Trang Dashboard hiện đủ nhà yến/khu vực (database chính có 5 nhà yến).
- [ ] Có ít nhất 1 khu vực đã cấu hình ngưỡng (bảng `EnvironmentThresholds`) — nếu chưa có, cấu hình ngưỡng trước (xem mục 5, phần 1).
- [ ] Gmail nhận được email: mở hộp thư sẽ dùng để nhận cảnh báo, chắc chắn nó nhận được mail từ địa chỉ SMTP đã cấu hình.

---

# Phần 1 — Demo từng tính năng của app (theo thứ tự)

Thứ tự demo: khởi động → dashboard → số liệu cảm biến → ngưỡng → cảnh báo + email → xử lý cảnh báo → tìm kiếm → điều khiển → phân quyền → chim/sự kiện → báo cáo tương quan → CURSOR audit → VIEW/TRIGGER → deadlock → retention/backup.

Mỗi mục gồm: **Hiển thị** (cho người xem thấy cái gì), **Các bước** (làm gì), **Kết quả mong đợi** (để tự kiểm tra demo có chạy đúng không), **Khái niệm môn học** (nói 1–2 câu khi demo tới đó).

## 1. Khởi động hệ thống

- **Hiển thị:** Toàn bộ hệ thống chạy từ 2 lệnh: SQL Server trong Docker + backend Flask.
- **Các bước (PowerShell):**
  1. `docker compose up -d` rồi `docker ps` — kiểm tra container `swiftletcare-sqlserver` đang chạy.
  2. `python swiftletcare_backend/run.py` — khởi động backend.
  3. Mở trình duyệt `http://127.0.0.1:5000` — trang đăng nhập hiện ra.
- **Kết quả mong đợi:** Backend không báo lỗi, trang đăng nhập hiện ra, đăng nhập ADMIN vào được trang chính.
- **Khái niệm môn học:** Kiến trúc 3 tầng: trình duyệt (tầng trình bày) → Flask (tầng ứng dụng) → SQL Server (tầng dữ liệu).

## 2. Dashboard — tổng quan nhà yến (P2)

- **Hiển thị:** Trang Dashboard: danh sách nhà yến/khu vực, nhiệt độ, độ ẩm, CO₂, ánh sáng mới nhất của từng khu vực.
- **Các bước (trình duyệt):**
  1. Đăng nhập ADMIN, ở trang Dashboard.
  2. Bấm **Làm mới** — dữ liệu cập nhật lại.
  3. Để yên trang 5–10 giây, quan sát số liệu tự cập nhật (không cần bấm gì).
- **Kết quả mong đợi:** Số liệu các khu vực hiển thị đầy đủ; trang tự làm mới khoảng mỗi 2 giây (SocketIO đẩy dữ liệu mới, có polling 2 giây làm dự phòng). Route phía sau: `GET /api/dashboard/zones` (stored procedure `sp_GetZoneDashboard`).
- **Khái niệm môn học:** Đọc dữ liệu qua stored procedure thay vì SELECT trực tiếp từ bảng; dữ liệu realtime (đẩy từ server thay vì chỉ kéo khi bấm làm mới).

## 3. Simulator đẩy số liệu cảm biến (P1)

- **Hiển thị:** Số liệu cảm biến mới xuất hiện trên Dashboard mà không cần cảm biến thật — dữ liệu mô phỏng.
- **Các bước (PowerShell, mở terminal thứ 2, tại thư mục `swiftletcare_backend`, `.venv` đang bật, biến `SIMULATOR_TOKEN` đã đặt):**
  1. `python simulator/run.py --scenario normal --device 1 --interval 3 --duration 15`
  2. Quay lại trình duyệt, xem trang Dashboard và trang **Cảm biến** (sensors).
- **Kết quả mong đợi:** Simulator báo HTTP 201 cho mỗi lần ghi (201 = đã lưu số liệu). Trên Dashboard xuất hiện số liệu mới của thiết bị 1. Route phía sau: `POST /api/simulator/readings` → stored procedure `sp_InsertSensorReading`.
- **Khái niệm môn học:** Tách tầng mô phỏng khỏi tầng ứng dụng: simulator chỉ gọi API như một client, không ghi thẳng vào database.

## 4. Lịch sử môi trường của một khu vực (P1/P2)

- **Hiển thị:** Biểu đồ/bảng lịch sử nhiệt độ, độ ẩm, CO₂, ánh sáng theo thời gian của một khu vực.
- **Các bước (trình duyệt):**
  1. Mở trang **Cảm biến** (sensors).
  2. Chọn một khu vực, đặt khoảng thời gian (mặc định 24 giờ gần nhất).
  3. Bấm **Làm mới**.
- **Kết quả mong đợi:** Bảng/biểu đồ hiện đúng khoảng thời gian đã chọn; khoảng mặc định đúng 24 giờ (86.400 giây). Route phía sau: `GET /api/metrics` (stored procedure `sp_GetEnvironmentMetrics`).
- **Khái niệm môn học:** Truy vấn theo khoảng thời gian; dùng index `IX_Readings_Device_Time` để đọc lịch sử nhanh (xem thêm mục 16).

## 5. Ngưỡng môi trường (P2/P6)

- **Hiển thị:** Ngưỡng nhiệt độ/độ ẩm cho từng khu vực, và form sửa ngưỡng có kiểm tra dữ liệu nhập.
- **Các bước (trình duyệt):**
  1. Mở trang **Ngưỡng môi trường** (hoặc phần ngưỡng của một khu vực).
  2. Sửa ngưỡng: nhập nhiệt độ tối đa thấp hơn nhiệt độ tối thiểu (cố tình nhập sai) → bấm lưu.
  3. Nhập lại đúng (tối thiểu < tối đa) → bấm lưu.
- **Kết quả mong đợi:** Lần nhập sai bị chặn ngay trên form (kiểm tra phía client); lần nhập đúng được lưu (route `POST /api/thresholds/<zone_id>`). Ngưỡng này là căn cứ để sinh cảnh báo ở mục 6.
- **Khái niệm môn học:** Ràng buộc dữ liệu (CHECK) và kiểm tra dữ liệu nhập trước khi ghi; ngưỡng lưu trong bảng `EnvironmentThresholds`.

## 6. Cảnh báo + email Gmail (P1 + P3)

- **Hiển thị:** Cảnh báo sinh ra tự động khi số liệu vượt ngưỡng, chuông trong app báo, và email gửi tới Gmail.
- **Các bước:**
  1. **(PowerShell)** Chạy simulator vượt ngưỡng nhiệt độ: `python simulator/run.py --scenario high_temperature --device 1 --interval 3 --duration 15`
  2. **(Trình duyệt)** Xem trang **Cảnh báo** (alerts) — cảnh báo mới loại `HIGH_TEMP` xuất hiện với trạng thái `PENDING`.
  3. **(Trình duyệt)** Bấm vào biểu tượng chuông — thông báo mới hiện trong app.
  4. **(Gmail)** Mở hộp thư — có email cảnh báo nhiệt độ cao.
- **Kết quả mong đợi:** Cảnh báo `HIGH_TEMP` xuất hiện trong app và email tới Gmail. Chuỗi xử lý: `sp_InsertSensorReading` tạo cảnh báo → dispatcher gửi email qua Gmail SMTP và ghi vào `NotificationLogs`. Nếu SMTP chưa cấu hình thì chỉ có chuông trong app, email ghi `EMAIL SKIPPED`.
- **Khái niệm môn học:** Trigger theo nghĩa logic nghiệp vụ: vượt ngưỡng → sinh cảnh báo → thông báo; lưu vết thông báo trong bảng `NotificationLogs`.
- **Lưu ý:** Cùng một khu vực + cùng một loại cảnh báo đang ở trạng thái `PENDING` hoặc `ACKNOWLEDGED` thì cảnh báo mới cùng loại sẽ **không** được tạo (chống trùng). Muốn demo lại từ đầu thì phải RESOLVE cảnh báo cũ trước (xem mục 7).

## 7. Xử lý cảnh báo: ACK / RESOLVE / REOPEN (P1)

- **Hiển thị:** Đổi trạng thái cảnh báo và xem trạng thái đổi ngay trên giao diện.
- **Các bước (trình duyệt, trang Cảnh báo):**
  1. Chọn cảnh báo `HIGH_TEMP` vừa tạo ở mục 6, bấm **ACK** (xác nhận) → trạng thái thành `ACKNOWLEDGED`.
  2. Bấm **RESOLVE** (xử lý xong) → trạng thái thành `RESOLVED`.
  3. Bấm **REOPEN** (mở lại) → trạng thái quay lại `PENDING`.
- **Kết quả mong đợi:** Trạng thái đổi đúng sau mỗi thao tác. Route phía sau: `POST /api/alerts/<id>/acknowledge|resolve|reopen` → các stored procedure `sp_AcknowledgeAlert`, `sp_ResolveAlert`, `sp_ReopenAlert`.
- **Khái niệm môn học:** Máy trạng thái (state machine) của cảnh báo: chỉ cho phép chuyển trạng thái hợp lệ; lịch sử chuyển trạng thái được lưu vết.

## 8. Tìm kiếm và lọc phía server (P6)

- **Hiển thị:** Tìm kiếm cảnh báo/thiết bị được xử lý ở phía server, không phải lọc trên trình duyệt.
- **Các bước (trình duyệt, trang Cảnh báo hoặc Điều khiển):**
  1. Gõ từ khóa vào ô tìm kiếm → kết quả lọc lại (có độ trễ ngắn ~300ms sau khi ngừng gõ).
  2. Chọn lọc theo trạng thái (ví dụ chỉ `PENDING`) → danh sách chỉ còn cảnh báo `PENDING`.
  3. Xóa ô tìm kiếm → danh sách trở lại đầy đủ.
- **Kết quả mong đợi:** Kết quả trả về đúng từ khóa và đúng trạng thái đã chọn; trang tự quay về trang 1 khi đổi từ khóa. Tham số phía sau: `q` (tối đa 100 ký tự) và `status` trên route `GET /api/<entity>`.
- **Khái niệm môn học:** Tìm kiếm phía server với `LIKE` (có escape ký tự đặc biệt) và phân trang — tránh tải toàn bộ bảng về trình duyệt rồi mới lọc.

## 9. Điều khiển thiết bị AUTO / MANUAL (P1/P6)

- **Hiển thị:** Bật/tắt thiết bị bằng tay và chế độ AUTO, xem lịch sử điều khiển.
- **Các bước (trình duyệt, trang Điều khiển — controls):**
  1. Chọn một thiết bị, bấm **MANUAL ON** (hoặc **MANUAL OFF**) → thiết bị đổi trạng thái.
  2. Bấm **Áp dụng AUTO** — app sẽ hỏi mã số liệu đọc (`ReadingId`); nhập mã của một số liệu vừa ghi (lấy ở trang Cảm biến) → thiết bị tự quyết định theo số liệu.
  3. Bấm nút **Lịch sử** của thiết bị → bảng lịch sử hiện ra (cột "Mã nhật ký", nhãn `SIMULATED: "Mô phỏng"`).
- **Kết quả mong đợi:** Lệnh điều khiển được ghi vào `ControlLogs`; lịch sử hiện đúng thứ tự mới nhất trước. Route phía sau: `POST /api/controls/<device_id>` (stored procedure `sp_SimulateDeviceControl`), `GET /api/controls?view=history&device_id=<id>`.
- **Khái niệm môn học:** Ghi nhật ký mọi thao tác điều khiển (audit log); chế độ AUTO ra quyết định dựa trên dữ liệu cảm biến thay vì người bấm tay.

## 10. Sự kiện chim và sự kiện hệ thống (P1)

- **Hiển thị:** Chim ra/vào nhà yến và các sự kiện bất thường (mồi nhử, loa hỏng, âm thanh lạ, thiết bị offline).
- **Các bước (PowerShell, tại `swiftletcare_backend`):**
  1. `python simulator/run.py --scenario birds --house 1 --duration 120`
  2. `python simulator/run.py --scenario predator --zone 1 --duration 15`
  3. **(Trình duyệt)** Mở trang **Chim** (birds) và trang **Sự kiện** (events) để xem.
- **Kết quả mong đợi:** Lượt chim ra/vào và sự kiện `PREDATOR_DETECTED` xuất hiện trên giao diện. Route phía sau: `POST /api/simulator/bird-movements`, `POST /api/simulator/events`, `GET /api/birds`, `GET /api/events`.
- **Khái niệm môn học:** Phân loại sự kiện và lưu vết sự kiện trong bảng riêng, tách khỏi số liệu cảm biến.

## 11. Phân quyền theo nhà — ADMIN thấy tất cả, STAFF chỉ thấy nhà được giao (P5)

- **Hiển thị:** Cùng một app, đăng nhập bằng 2 tài khoản thì thấy dữ liệu khác nhau.
- **Các bước:**
  1. **(SSMS, database `SwiftletCare`)** Gán 1 nhà yến cho tài khoản STAFF đã tạo ở phần chuẩn bị (ví dụ nhà 1, tài khoản STAFF có `UserID` là `<staff-user-id>`):
     ```sql
     UPDATE dbo.SwiftletHouses SET ManagerId = <staff-user-id> WHERE HouseId = 1;
     ```
     Kiểm tra lại: `SELECT HouseId, HouseName, ManagerId FROM dbo.SwiftletHouses;`
  2. **(Trình duyệt)** Đăng nhập bằng tài khoản ADMIN → trang Dashboard và trang Nhà yến (farms) hiện đủ 5 nhà yến.
  3. **(Trình duyệt)** Đăng xuất, đăng nhập bằng tài khoản STAFF → Dashboard và trang Nhà yến chỉ hiện nhà 1.
- **Kết quả mong đợi:** STAFF chỉ thấy nhà được gán; ADMIN thấy tất cả. Route phía sau: `GET /api/farms/overview` (stored procedure `sp_GetHouseOverview`); các stored procedure đọc dữ liệu đều nhận `@ManagerId` để lọc theo nhà.
- **Khái niệm môn học:** Phân quyền theo hàng dữ liệu (row-level): cùng một câu truy vấn nhưng mỗi vai trò chỉ thấy đúng phần dữ liệu của mình; kiểm tra quyền ở tầng ứng dụng (`require_house_access`) và ở tầng stored procedure (`@ManagerId`).
- **Lưu ý:** Sau khi demo xong, nếu muốn trả nhà 1 về cho ADMIN thì chạy lại `UPDATE` với `ManagerId` ban đầu.

## 12. Báo cáo tương quan môi trường – sản lượng (P4)

- **Hiển thị:** Hệ số tương quan Pearson giữa môi trường (nhiệt độ/độ ẩm) và sản lượng (chim ra/vào) theo từng nhà yến.
- **Các bước (trình duyệt):**
  1. Mở trang **Phân tích** (analytics).
  2. Chọn một nhà yến và khoảng thời gian đủ dài (database chính có dữ liệu từ ~15/10/2026 nên chọn khoảng ít nhất 3 ngày, ví dụ 1 tuần gần nhất).
  3. Xem bảng tương quan và các thẻ tóm tắt.
- **Kết quả mong đợi:** Hệ số Pearson hiện ra (từ -1 tới 1) kèm số ngày tính toán. Nếu khoảng thời gian có dưới 3 ngày dữ liệu thì hệ số là `NULL` và ghi chú `INSUFFICIENT_DATA` — đó là hành vi đúng, không phải lỗi. Route phía sau: `GET /api/analytics/correlation` (stored procedure `sp_GetEnvironmentYieldCorrelation` với tham số `@HouseId`, `@From`, `@To`, `@ManagerId`).
- **Khái niệm môn học:** Hàm tổng hợp (aggregate) và tính toán thống kê ngay trong SQL; điều kiện tiên quyết của hệ số Pearson (cần tối thiểu 3 điểm dữ liệu).

## 13. Kiểm tra cảm biến bằng CURSOR (P7)

- **Hiển thị:** Stored procedure duyệt từng khu vực bằng CURSOR và trả về kết quả kiểm tra.
- **Các bước:**
  1. **(Trình duyệt)** Mở route kiểm tra CURSOR: vào trang kiểm tra hoặc gọi trực tiếp `GET /api/audit/cursor` (mở trên trình duyệt khi đã đăng nhập, hoặc dùng cùng tab) — kết quả trả về danh sách khu vực đã kiểm tra.
  2. **(SSMS, database `SwiftletCare`)** Mở file `database/procedures/sp_audit_zone_sensors.sql`, chỉ vào 4 bước của CURSOR trong code:
     ```sql
     EXEC dbo.sp_AuditZoneSensorsWithCursor @HouseId = NULL;
     ```
     (`@HouseId = NULL` = kiểm tra toàn bộ các nhà yến; thay bằng số nhà cụ thể để chỉ kiểm tra nhà đó.)
- **Kết quả mong đợi:** Procedure chạy xong và trả về kết quả kiểm tra từng khu vực; trên giao diện cũng thấy kết quả tương ứng.
- **Khái niệm môn học:** CURSOR trong T-SQL: `DECLARE ... CURSOR FOR` → `OPEN` → `FETCH NEXT ... INTO` trong vòng lặp `WHILE @@FETCH_STATUS = 0` → `CLOSE` → `DEALLOCATE` (đúng 4 bước trong chương 1).

## 14. VIEW và TRIGGER chống xóa cảnh báo (P7)

- **Hiển thị:** VIEW lấy số liệu mới nhất của từng khu vực; TRIGGER chặn xóa cảnh báo.
- **Các bước (SSMS, database `SwiftletCare`):**
  1. Mở file `database/p7_view_trigger.sql`, chỉ vào 2 đối tượng: VIEW `dbo.vw_ZoneLatestReading` và TRIGGER `dbo.trg_Alerts_BlockDelete`.
  2. Chạy thử VIEW:
     ```sql
     SELECT TOP 5 * FROM dbo.vw_ZoneLatestReading;
     ```
  3. Thử xóa một cảnh báo (dùng mã cảnh báo đã RESOLVED, không xóa cảnh báo đang dùng demo):
     ```sql
     DELETE FROM dbo.Alerts WHERE AlertId = <alert-id-da-resolve>;
     ```
- **Kết quả mong đợi:** VIEW trả về 1 dòng cho mỗi khu vực với số liệu mới nhất. Lệnh DELETE bị chặn — SQL Server báo lỗi do TRIGGER `trg_Alerts_BlockDelete` ném ra (đây là hành vi đúng, không phải lỗi demo).
- **Khái niệm môn học:** VIEW (bảng ảo, không lưu dữ liệu, tính lại mỗi lần truy vấn) và TRIGGER (tự chạy khi có thao tác INSERT/UPDATE/DELETE, dùng để bảo vệ dữ liệu).

## 15. Demo deadlock và cách sửa (P7 — QA32/QA33)

- **Hiển thị:** Hai giao tác khóa chéo nhau gây deadlock (lỗi 1205), rồi chạy lại theo thứ tự khóa cố định thì hết deadlock.
- **Chuẩn bị (SSMS, database `SwiftletCare_QA` — riêng mục này dùng database QA để không làm bẩn database chính):**
  1. Mở và chạy file `database/isolation_demos/setup.sql` (tạo schema `sc_isolation` và bảng `sc_isolation.TaiKhoan`).
  2. Mở và chạy file `database/isolation_demos/05_deadlock.sql` (tạo `sp_deadlock_T1`, `sp_deadlock_T2`, `sp_Fixture`).
  3. Chuẩn bị dữ liệu mẫu (tag demo dùng một lần):
     ```sql
     EXEC sc_isolation.sp_Fixture @RunTag = N'demo_dl_01', @Mode = N'RESET';
     ```
- **Các bước — phần 1: chạy đúng (QA32, @Fix=1):**
  1. **(SSMS, 1 cửa sổ)** Chạy lần lượt:
     ```sql
     EXEC sc_isolation.sp_deadlock_T1 @RunTag = N'demo_dl_01', @Fix = 1;
     EXEC sc_isolation.sp_deadlock_T2 @RunTag = N'demo_dl_01', @Fix = 1;
     ```
  2. **Kết quả mong đợi:** Cả hai đều trả về `T1_SUCCESS` / `T2_SUCCESS` — vì `@Fix = 1` bắt cả hai giao tác khóa theo cùng một thứ tự (matk=1 trước, matk=2 sau) nên không deadlock.
- **Các bước — phần 2: gây deadlock thật (QA33, @Fix=0, cần 2 cửa sổ SSMS):**
  1. **(SSMS, cửa sổ 1)** Chạy: `EXEC sc_isolation.sp_deadlock_T1 @RunTag = N'demo_dl_01', @Fix = 0;`
  2. **(SSMS, cửa sổ 2)** Chạy ngay sau đó (trong lúc cửa sổ 1 còn đang chạy, có `WAITFOR DELAY '00:00:03'`): `EXEC sc_isolation.sp_deadlock_T2 @RunTag = N'demo_dl_01', @Fix = 0;`
  3. **Kết quả mong đợi:** Một trong hai cửa sổ báo lỗi **1205 (deadlock victim)** — SQL Server tự chọn một giao tác làm "nạn nhân" và hủy nó để gỡ tắc. Đây là hành vi đúng.
- **Dọn dẹp sau demo (SSMS):**
  ```sql
  EXEC sc_isolation.sp_Fixture @RunTag = N'demo_dl_01', @Mode = N'CLEANUP';
  ```
- **Khái niệm môn học:** Deadlock = hai giao tác chờ khóa của nhau; cách tránh = luôn khóa các đơn vị dữ liệu theo cùng một thứ tự (cố định), hoặc để SQL Server phát hiện và hủy một giao tác (lỗi 1205).

## 16. Retention và backup (P8)

- **Hiển thị:** Số liệu cũ được gom theo giờ/ngày và xóa sau 90 ngày; backup database và kiểm tra khôi phục được.
- **Các bước (SSMS, database `SwiftletCare`):**
  1. Chạy stored procedure retention và xem kết quả trả về:
     ```sql
     EXEC dbo.sp_AggregateSensorReadings @RetentionDays = 90;
     ```
  2. Kiểm tra bảng tổng hợp:
     ```sql
     SELECT TOP 5 * FROM dbo.SensorReadingsHourly ORDER BY HourBucket DESC;
     SELECT TOP 5 * FROM dbo.SensorReadingsDaily ORDER BY DayBucket DESC;
     ```
  3. **(PowerShell, tại gốc repo)** Chạy kiểm tra backup + khôi phục:
     ```powershell
     python tools/backup_database.py --restore-test
     ```
- **Kết quả mong đợi:** Retention trả về số dòng đã gom theo giờ/ngày và số dòng raw đã xóa (nếu không có số liệu nào quá 90 ngày thì cả 3 con số đều là 0 — đó là kết quả đúng). Lệnh backup báo `BACKUP OK`, `RESTORE VERIFYONLY OK`, restore test OK (bảng kiểm tra có đúng số dòng Users/SensorReadings/Alerts rồi tự xóa database test).
- **Khái niệm môn học:** Lưu trữ phân tầng (dữ liệu thô giữ 90 ngày, dữ liệu tổng hợp giữ lâu hơn); backup và kiểm tra khôi phục là một phần của quản trị CSDL, không chỉ backup cho có.

---

# Phần 2 — Demo kiến thức môn học từ 6 file lý thuyết

Mỗi file có: **chủ đề chính**, **demo cụ thể** (chạy trên app hoặc trong SSMS), và **đối tượng thật trong project** để chỉ vào khi trình bày.

## File 1 — `Chuong_1_T-SQL.pptx` (30 slides): T-SQL

**Chủ đề chính:** Transaction (`BEGIN TRAN` / `COMMIT` / `ROLLBACK`); biến cục bộ `@...` và biến hệ thống `@@error`, `@@rowcount`, `@@trancount`; toán tử; cấu trúc điều khiển `IF...ELSE`, `CASE`, `WHILE` (`BREAK`/`CONTINUE`); CURSOR (`DECLARE` / `OPEN` / `FETCH NEXT` / `@@FETCH_STATUS` / `CLOSE` / `DEALLOCATE`).

**Demo 1 — CURSOR (nên demo nhất):** dùng lại mục 13 phần 1. Mở `database/procedures/sp_audit_zone_sensors.sql` trong SSMS, chỉ đúng 4 bước CURSOR trong code (`DECLARE zone_cursor CURSOR`, `OPEN`, `FETCH NEXT ... INTO` trong `WHILE @@FETCH_STATUS = 0`, `CLOSE`/`DEALLOCATE`), rồi chạy:
```sql
EXEC dbo.sp_AuditZoneSensorsWithCursor @HouseId = NULL;
```
Đối tượng thật: `dbo.sp_AuditZoneSensorsWithCursor`, route `GET /api/audit/cursor`.

**Demo 2 — Transaction:** trong SSMS, mở một transaction sửa rồi hủy để chứng minh tính nguyên tố (atomicity):
```sql
BEGIN TRANSACTION;
UPDATE dbo.SwiftletHouses SET HouseName = N'Tên thử' WHERE HouseId = 1;
SELECT HouseId, HouseName FROM dbo.SwiftletHouses WHERE HouseId = 1;
ROLLBACK TRANSACTION;
SELECT HouseId, HouseName FROM dbo.SwiftletHouses WHERE HouseId = 1;
```
Kết quả mong đợi: sau `ROLLBACK`, tên nhà trở lại như cũ — toàn bộ transaction bị hủy, không có thay đổi nào được giữ lại. (Chạy trên database `SwiftletCare_QA` nếu không muốn động vào dữ liệu chính.)

**Demo 3 — Biến và `CASE`:** chạy truy vấn dùng biến hệ thống và `CASE` để phân loại khu vực theo nhiệt độ mới nhất:
```sql
DECLARE @NguongNong DECIMAL(5,2) = 33;
SELECT ZoneId, Temperature,
       CASE WHEN Temperature > @NguongNong THEN N'Nóng'
            WHEN Temperature IS NULL THEN N'Chưa có số liệu'
            ELSE N'Bình thường' END AS TrangThai
FROM dbo.vw_ZoneLatestReading;
SELECT @@ROWCOUNT AS SoDongVuaDoc;
```
Đối tượng thật: VIEW `dbo.vw_ZoneLatestReading` (mục 14 phần 1).

## File 2 — `Chuong_2.pptx` (65 slides): Quản lý giao tác

**Chủ đề chính:** Giao tác là gì; tính chất ACID (nguyên tố, nhất quán, cô lập, bền vững); đơn vị dữ liệu; trạng thái giao tác; 4 vấn đề truy xuất đồng thời (mất cập nhật, dirty read, unrepeatable read, phantom); lịch giao tác (tuần tự, đồng thời, khả tuần tự); khả tuần tự xung đột và khả tuần tự view; thuật toán đồ thị trình tự (Precedence Graph — không có chu trình thì khả tuần tự xung đột).

**Demo 1 — 4 vấn đề (nên demo nhất):** dùng 4 file trong `database/isolation_demos/` (xem chi tiết ở File 4 bên dưới): `01_dirty_read.sql`, `02_nonrepeatable_read.sql`, `03_phantom_read.sql`, `04_lost_update.sql`. Mỗi file có 2 stored procedure T1/T2 với tham số `@Fix`: `@Fix = 0` cho thấy lỗi xảy ra, `@Fix = 1` cho thấy cách khắc phục.

**Demo 2 — Đồ thị trình tự (Precedence Graph):** vẽ lên bảng/trình chiếu đồ thị cho 2 giao tác deadlock ở mục 15 phần 1: T1 khóa matk=1 rồi xin matk=2, T2 khóa matk=2 rồi xin matk=1 → vẽ cung T1 → T2 và T2 → T1 → đồ thị có chu trình → lịch không khả tuần tự xung đột. Khi cả hai khóa theo cùng thứ tự (`@Fix = 1`) thì chỉ còn một chiều cung → không có chu trình → khả tuần tự xung đột. Đối tượng thật: `sc_isolation.sp_deadlock_T1`, `sc_isolation.sp_deadlock_T2` trong `database/isolation_demos/05_deadlock.sql`.

**Demo 3 — ACID trên app:** dùng lại mục 6–7 phần 1: một lần ghi số liệu (`sp_InsertSensorReading`) vừa ghi `SensorReadings` vừa sinh `Alerts` trong cùng một transaction — hoặc cả hai cùng được ghi, hoặc không ghi gì cả (tính nguyên tố); sau đó ACK/RESOLVE vẫn giữ lịch sử chuyển trạng thái (tính bền vững).

## File 3 — `Chuong_3__2.pptx` (82 slides): Điều khiển tương tranh

**Chủ đề chính:** Đơn vị dữ liệu và kích thước đơn vị dữ liệu; khóa (lock) và Lock Manager; khóa nhị phân; khóa đọc/ghi (Shared S / Exclusive X, nâng cấp/hạ cấp khóa); livelock và giải pháp hàng đợi FIFO; deadlock và 3 cách giải quyết (xin tất cả khóa cùng lúc, cấp khóa theo thứ tự, phát hiện và phục hồi); giao thức khóa 2 giai đoạn (2PL: Growing/Shrinking, các biến thể bảo toàn/chặt chẽ/nghiêm ngặt); giao thức nhãn thời gian (Timestamp Ordering, luật ghi Thomas); kỹ thuật xác nhận tính hợp lệ (validation, read_set/write_set); sơ đồ đa phiên bản (multiversion); giao thức khóa dựa trên đồ thị.

**Demo 1 — Deadlock và cách sửa bằng thứ tự khóa (nên demo nhất):** dùng lại mục 15 phần 1. Nói 1 câu khi demo: "`@Fix = 1` chính là cách 'cấp khóa theo thứ tự' trong slide — cả hai giao tác khóa matk=1 trước rồi mới khóa matk=2, nên không bao giờ chờ vòng tròn nhau." Đối tượng thật: `database/isolation_demos/05_deadlock.sql`.

**Demo 2 — Khóa đọc/ghi (S/X):** trong SSMS, mở 2 cửa sổ trên database `SwiftletCare_QA` (sau khi chạy `database/isolation_demos/setup.sql`): cửa sổ 1 chạy `SELECT` giữ khóa chia sẻ, cửa sổ 2 chạy `UPDATE` cùng dòng và phải chờ — minh họa nhiều giao tác cùng đọc được nhưng chỉ một giao tác được ghi. (Đây là hành vi mặc định của SQL Server ở mức Read Committed; không cần procedure riêng.)

**Demo 3 — Nâng cấp khóa `UPDLOCK`:** chỉ vào dòng `WITH (UPDLOCK, HOLDLOCK)` trong `sc_isolation.sp_Fixture` (`database/isolation_demos/setup.sql`): khi reset fixture, câu `SELECT` xin luôn khóa cập nhật (U lock) để giao tác khác không đọc rồi ghi đè lên cùng một dòng — chính là kỹ thuật chống mất cập nhật trong tài liệu mức cô lập (File 6).

## File 4 — `DIEN_GIAI_CHI_TIET_BON_VAN_DE_TRUY_XUAT_DU_LIEU_DONG_THOI.pdf`: Bốn vấn đề truy xuất đồng thời

**Chủ đề chính:** Diễn giải chi tiết 4 vấn đề bằng ví dụ tài khoản ngân hàng và bảng `Products`/`Employees`: (1) mất dữ liệu cập nhật — T1 gửi 10 đồng, T2 gửi 20 đồng, cuối cùng tài khoản chỉ tăng 20 đồng thay vì 30; (2) không đọc lại được dữ liệu — cùng một giao tác đọc 2 lần cho 2 kết quả khác nhau; (3) bóng ma — giao tác đang xử lý cả tập dữ liệu thì giao tác khác thêm/xóa dòng; (4) đọc dữ liệu rác — đọc giá trị chưa commit rồi giao tác kia rollback. Phân biệt bóng ma (tác động lên tập dữ liệu) với không đọc lại được (tác động lên một đơn vị dữ liệu).

**Demo — chạy cả 4 vấn đề thật trong SSMS (nên demo nhất):** chuẩn bị như mục 15 phần 1 (chạy `setup.sql` trên database `SwiftletCare_QA`, rồi chạy file demo cần dùng). Mỗi file có cặp T1/T2 với `@Fix`: `@Fix = 0` tái hiện lỗi, `@Fix = 1` khắc phục. Dùng chung một tag, ví dụ `N'demo_4vd_01'`:

| Vấn đề | File | Procedure T1/T2 | `@Fix = 1` khắc phục bằng |
|---|---|---|---|
| Dirty read | `database/isolation_demos/01_dirty_read.sql` | `sp_dirty_read_error_T1/T2` | T2 không đọc dữ liệu chưa commit (Read Committed) |
| Non-repeatable read | `database/isolation_demos/02_nonrepeatable_read.sql` | `sp_unrepeatable_read_T1/T2` | T1 đặt `REPEATABLE READ` |
| Phantom | `database/isolation_demos/03_phantom_read.sql` | `sp_phantom_error_T1/T2` | T1 đặt `SERIALIZABLE` |
| Lost update | `database/isolation_demos/04_lost_update.sql` | `sp_chuyentien1/2` | Khóa cập nhật `UPDLOCK` |

Cách chạy mỗi cặp (ví dụ dirty read, 2 cửa sổ SSMS):
```sql
-- Cửa sổ 1 (chạy trước): T1 cập nhật rồi ROLLBACK sau 4 giây
EXEC sc_isolation.sp_dirty_read_error_T1 @RunTag = N'demo_4vd_01', @Fix = 0;
-- Cửa sổ 2 (chạy ngay khi cửa sổ 1 đang chờ): T2 đọc
EXEC sc_isolation.sp_dirty_read_error_T2 @RunTag = N'demo_4vd_01', @Fix = 0;
```
Kết quả mong đợi với `@Fix = 0`: T2 đọc được giá trị rác (số tiền đã bị T1 cập nhật nhưng sau đó rollback). Chạy lại cả hai với `@Fix = 1` thì T2 phải chờ T1 xong mới đọc và đọc đúng giá trị đã commit. Dọn dẹp sau mỗi cặp: `EXEC sc_isolation.sp_Fixture @RunTag = N'demo_4vd_01', @Mode = N'CLEANUP';` rồi `RESET` lại trước cặp tiếp theo.

## File 5 — `O_N_TA__P_LI_CH_KHA__TUA__N_TU___XUNG__O__T.pdf`: Ôn tập lịch khả tuần tự xung đột

**Chủ đề chính:** Đơn vị dữ liệu là gì và vì sao chọn đúng đơn vị dữ liệu giúp tránh khóa thừa (ví dụ: chỉ khóa dòng `matk=1` thay vì khóa cả bảng `TaiKhoan`); 3 cách biểu diễn lịch giao tác (đầy đủ / chỉ đọc-ghi / dãy thứ tự); lịch khả tuần tự là gì và vì sao lịch đồng thời khả tuần tự tiết kiệm thời gian hơn lịch tuần tự; thuật toán kiểm tra khả tuần tự xung đột bằng đồ thị trình tự (4 bước: biểu diễn lịch → xác định đỉnh → vẽ cung theo 3 tình huống xung đột R-W, W-R, W-W → đồ thị không chu trình thì khả tuần tự); ví dụ S10 (khả tuần tự, thứ tự T1;T2;T3) và S11 (không khả tuần tự, có chu trình 1↔2).

**Demo 1 — Chọn đúng đơn vị dữ liệu (nên demo nhất):** mở `database/isolation_demos/05_deadlock.sql` trong SSMS và chỉ ra: T1/T2 chỉ khóa 2 dòng (`matk=1`, `matk=2`) trong bảng `sc_isolation.TaiKhoan`, không khóa cả bảng — nên các giao tác khác vẫn xử lý được các dòng khác trong lúc demo chạy. Đối chiếu với ví dụ trong file: `UPDATE TaiKhoan SET sodu = sodu + 100000 WHERE matk = 1` chỉ xung đột với giao tác nào đụng đúng dòng `matk=1`.

**Demo 2 — Kiểm tra một lịch bằng đồ thị trình tự:** lấy lịch của 2 giao tác deadlock ở mục 15 phần 1 làm ví dụ sống: ghi 2 lịch ra giấy/bảng (lịch `@Fix = 0` có chu trình → không khả tuần tự; lịch `@Fix = 1` không có chu trình → khả tuần tự, thứ tự tương đương là T1 rồi T2). Đây là cách trình bày đúng dạng bài tập S10/S11 trong file ôn tập.

**Demo 3 — Vì sao cần lịch đồng thời:** dùng lại mục 2 phần 1 (dashboard tự làm mới mỗi 2 giây trong khi simulator vẫn ghi số liệu): nếu bắt mọi thao tác chạy tuần tự thì dashboard phải chờ simulator ghi xong mới đọc được — lịch đồng thời khả tuần tự cho phép đọc/ghi xen kẽ mà dữ liệu vẫn nhất quán.

## File 6 — `Tai_lieu_cac_muc_co_lap_sql_server_-_chiennv.pdf`: Các mức cô lập trong SQL Server

**Chủ đề chính:** 4 mức cô lập theo thứ tự tăng dần: Read Uncommitted → Read Committed (mặc định của SQL Server) → Repeatable Read → Serializable; nguyên tắc khóa của từng mức; mức nào sửa được vấn đề nào; kỹ thuật khóa cập nhật `WITH (UPDLOCK)` để sửa mất cập nhật. Bảng tóm tắt:

| Mức cô lập | Sửa được | Vẫn còn lỗi |
|---|---|---|
| Read Uncommitted | (không sửa được gì — đọc không cần khóa) | Dirty read, non-repeatable read, phantom, lost update |
| Read Committed (mặc định) | Dirty read | Non-repeatable read, phantom, lost update |
| Repeatable Read | Dirty read, non-repeatable read | Phantom, lost update |
| Serializable | Dirty read, non-repeatable read, phantom | (mức cao nhất; mất cập nhật xử lý bằng UPDLOCK) |

**Demo 1 — Chuyển mức cô lập và xem lỗi biến mất (nên demo nhất):** dùng đúng các file demo ở File 4, nhưng lần này tập trung nói về *mức cô lập* thay vì *vấn đề*: `02_nonrepeatable_read.sql` (`@Fix = 1` đặt `REPEATABLE READ`), `03_phantom_read.sql` (`@Fix = 1` đặt `SERIALIZABLE`), `01_dirty_read.sql` (`@Fix = 1` dùng Read Committed). Chạy từng cặp với `@Fix = 0` rồi `@Fix = 1` và đối chiếu với bảng trên.

**Demo 2 — Mức mặc định của SQL Server:** trong SSMS, kiểm tra mức mặc định và chứng minh nó là Read Committed:
```sql
DBCC USEROPTIONS;
```
Kết quả mong đợi: trong danh sách có dòng `isolation level read committed`. Nói 1 câu: "App chạy ở mức mặc định này — đủ để tránh đọc dữ liệu rác, còn các lỗi khác thì app tránh bằng cách khóa theo thứ tự (mục 15) và khóa cập nhật."

**Demo 3 — `UPDLOCK` sửa mất cập nhật:** dùng file `04_lost_update.sql` (`sp_chuyentien1/2`): chạy với `@Fix = 0` thì số dư cuối sai (mất một lần chuyển tiền); chạy với `@Fix = 1` thì `SELECT ... WITH (UPDLOCK)` giữ khóa cập nhật từ lúc đọc tới lúc ghi nên hai lần chuyển tiền đều được tính đủ. Đối tượng thật: cùng kỹ thuật `WITH (UPDLOCK, HOLDLOCK)` trong `sc_isolation.sp_Fixture`.

---

## Ghi chú cuối

- **Thời lượng gợi ý:** Phần 1 khoảng 25–30 phút (mỗi mục 1–3 phút, mục 6 và mục 15 nên dành nhiều thời gian nhất vì đó là 2 demo "thấy được" rõ nhất). Phần 2 khoảng 15–20 phút (mỗi file 2–4 phút, ưu tiên File 4 và File 6 vì có demo chạy thật). Tổng cộng khoảng 45–50 phút; nếu thời gian ít thì chỉ demo các mục 1, 2, 6, 11, 12, 15 ở phần 1 và File 4 ở phần 2.
- **Nếu demo bị lỗi giữa chừng:** đừng sửa code ngay trên sân khấu. Nói 1 câu ("chỗ này đang lỗi X, để mình kiểm tra sau"), chuyển sang mục tiếp theo, và ghi lại lỗi để sửa sau buổi demo.
- **Không demo trên database QA:** mọi mục phần 1 dùng database `SwiftletCare`, trừ mục 15 và phần 2 (demo cô lập/deadlock) dùng database `SwiftletCare_QA` để không làm bẩn dữ liệu chính — và luôn chạy `sp_Fixture ... CLEANUP` sau mỗi demo cô lập.
- **Không để lộ mật khẩu:** mật khẩu `sa`, mật khẩu tài khoản demo, App Password Gmail không bao giờ hiện trên màn hình. Khi gõ mật khẩu trong PowerShell thì nó không hiện ký tự nào — đó là bình thường.

## Những điểm chưa xác minh được

- Nhãn nút bấm chính xác trên từng trang web (ví dụ nút lưu ngưỡng, nút ACK/RESOLVE) — trong hướng dẫn chỉ ghi tên thao tác chung (mở trang nào, bấm nút nào theo nghĩa), không ghi nguyên văn nhãn nút, vì nhãn có thể khác với tên trong code. Khi luyện tập, đối chiếu với giao diện thật và sửa lại từ ngữ trong file này cho khớp.
- Số liệu cụ thể trên database chính (số nhà yến, số khu vực, số thiết bị) — hướng dẫn ghi "5 nhà yến" theo dữ liệu đã kiểm tra trước đây; nếu dữ liệu chính đã đổi thì con số khi demo sẽ khác, không ảnh hưởng các bước.
- Email Gmail: hướng dẫn giả định SMTP đã cấu hình và hộp thư nhận được mail (đã xác minh nhận được ở lần kiểm tra P3). Nếu đổi tài khoản Gmail hoặc App Password thì phải cập nhật lại `.env` và thử gửi lại trước buổi demo.
