# SwiftletCare 🐦

## 1. Mục tiêu

- Xây dựng ứng dụng web quản lý thông tin nhà yến, khu vực, thiết bị và dữ liệu giám sát.
- Thiết kế cơ sở dữ liệu quan hệ trên **Microsoft SQL Server** với khóa chính, khóa ngoại và các ràng buộc toàn vẹn.
- Vận dụng **T-SQL**: truy vấn nhiều bảng, `VIEW`, `STORED PROCEDURE`, `FUNCTION`, `TRIGGER`, `TRANSACTION`, `INDEX` và phân quyền (theo yêu cầu giảng viên).
- Kết nối ứng dụng **Python Flask** với SQL Server, hiển thị và thao tác dữ liệu trên giao diện web.
- Kiểm thử, trình diễn quy trình nghiệp vụ và giải thích được cách hoạt động của cơ sở dữ liệu.

## 2. Công nghệ sử dụng

| Thành phần | Công nghệ | Vai trò |
| --- | --- | --- |
| Backend | Python 3, Flask | Xử lý yêu cầu, định tuyến và nghiệp vụ |
| Frontend | HTML5, CSS3, JavaScript | Giao diện người dùng |
| Template | Jinja2 (đi kèm Flask) | Hiển thị dữ liệu từ backend |
| Database | Microsoft SQL Server 2022 | Lưu trữ dữ liệu quan hệ |
| Ngôn ngữ DB | T-SQL | Truy vấn và xử lý nghiệp vụ tại CSDL |
| Kết nối DB | `pyodbc`, Microsoft ODBC Driver for SQL Server | Kết nối Python với SQL Server |
| Công cụ DB | SQL Server Management Studio (SSMS) | Tạo và kiểm thử database |
| Làm việc nhóm | Git, GitHub | Quản lý phiên bản và review code |
| Ảo hóa | Docker, Docker Compose | Khởi chạy SQL Server Container |

## 3. Phạm vi chức năng hệ thống

| Module | Chức năng | Hiện thực T-SQL & Database |
| --- | --- | --- |
| Tài khoản & nhà yến | Quản lý tài khoản, nhà yến và khu vực | PK/FK, `UNIQUE`, CRUD, phân quyền RBAC |
| Thiết bị | Quản lý thiết bị và trạng thái | Quan hệ 1-n, `CHECK`, `DEFAULT` |
| Giám sát môi trường | Lưu và xem nhiệt độ, độ ẩm, CO₂, ánh sáng | Stored Procedure, Latest Readings, CTE |
| Điều khiển mô phỏng | Cấu hình ngưỡng, lưu nhật ký điều khiển | Procedure, Transaction, Optimistic Locking (`rowversion`) |
| Theo dõi chim | Ghi nhận lượt vào/ra, tổng hợp theo ngày | `GROUP BY`, DATE aggregation, múi giờ Việt Nam |
| Cảnh báo | Phát hiện dữ liệu vượt ngưỡng, ghi nhận xử lý | Procedure (`sp_AcknowledgeAlert`, `sp_ResolveAlert`), Lock hàng |
| Kiểm toán & Báo cáo | Thống kê vi khí hậu và kiểm tra định kỳ | Stored Procedure với CURSOR, Window Function, Aggregate |

## 4. Kiến trúc tổng quan

Hệ thống được tổ chức theo kiến trúc 3 tầng (3-Tier Architecture) phân tách rõ ràng nhiệm vụ:
- **Tầng giao diện (Client):** Xây dựng bằng HTML5, CSS3 và Vanilla JavaScript, chịu trách nhiệm nhận tương tác từ người dùng và hiển thị biểu đồ vi khí hậu.
- **Tầng ứng dụng (Backend):** Sử dụng Python Flask xử lý định tuyến REST API, kiểm soát phiên đăng nhập, xác thực vai trò (ADMIN/STAFF) và bảo vệ chống CSRF.
- **Tầng cơ sở dữ liệu (Database):** Sử dụng Microsoft SQL Server 2022 kết nối qua `pyodbc`. Mọi nghiệp vụ cốt lõi, kiểm soát giao tác ACID, xử lý con trỏ (Cursor) và các kịch bản khóa tương tranh đều được thực thi trực tiếp tại cơ sở dữ liệu.

## 5. Cấu trúc thư mục dự án

```text
Project-HQTCSDL/
├── compose.yaml                      # Cấu hình Docker SQL Server
├── requirements.txt                  # Danh sách thư viện Python
├── requirements-test.txt             # Thư viện cho kiểm thử
├── pytest.ini                        # Cấu hình pytest
├── .env.example                      # Mẫu biến môi trường kết nối
├── .env.application.example          # Mẫu biến môi trường cho ứng dụng
├── README.md                         # Tài liệu hướng dẫn dự án
│
├── .github/workflows/                # CI: chạy test tự động trên mỗi PR
│   └── application.yml
│
├── swiftletcare_backend/             # Ứng dụng Backend Flask
│   ├── run.py                        # Điểm khởi chạy server
│   ├── requirements.txt              # Thư viện của backend
│   ├── env.example.backend           # Mẫu biến môi trường backend
│   ├── app/
│   │   ├── __init__.py               # Khởi tạo Flask app
│   │   ├── db.py                     # Quản lý kết nối SQL Server (pyodbc)
│   │   ├── auth.py                   # Xác thực & Phân quyền (ADMIN/STAFF)
│   │   ├── repository.py             # Truy vấn dữ liệu
│   │   ├── responses.py              # Chuẩn hóa response API
│   │   ├── validation.py             # Kiểm tra dữ liệu đầu vào
│   │   ├── notifications.py          # Thông báo trong app + gửi email SMTP (P3)
│   │   ├── realtime.py               # Realtime SocketIO (P2)
│   │   └── routes/                   # Các route API và trang web
│   │       ├── application.py        # Route nghiệp vụ chính
│   │       ├── health.py             # Route kiểm tra trạng thái
│   │       └── simulator.py          # Route mô phỏng
│   ├── simulator/
│   │   └── run.py                    # Bộ mô phỏng sinh dữ liệu cảm biến
│   └── tests/                        # Unit test backend (86 test)
│       ├── test_api.py
│       ├── test_analytics.py         # Báo cáo tương quan (P4)
│       ├── test_audit_cursor.py      # Kiểm toán CURSOR (P7)
│       ├── test_house_scope.py       # Phân quyền theo nhà (P5)
│       ├── test_notifications.py     # Thông báo email (P3)
│       ├── test_realtime.py          # Realtime (P2)
│       └── test_search.py            # Tìm kiếm + validation (P6)
│
├── templates/                        # Giao diện HTML
│   └── application.html              # Giao diện một trang (SPA)
├── static/                           # Tài nguyên tĩnh
│   ├── css/application.css
│   └── js/application.js
│
├── database/                         # Kịch bản SQL và Database Migration
│   ├── create_tables.sql             # Tạo bảng và ràng buộc toàn vẹn
│   ├── application_extension.sql     # Bảng mở rộng (CO2, ánh sáng...)
│   ├── alter_table.sql               # Migration thay đổi bảng
│   ├── seed_data.sql                 # Dữ liệu mẫu ban đầu
│   ├── queries.sql                   # 30 câu truy vấn nghiệp vụ (Q01–Q30)
│   ├── security.sql                  # Phân quyền vai trò người dùng
│   ├── transaction.sql               # Kịch bản transaction (T01–T05)
│   ├── runtime_migration.sql         # Migration lúc chạy
│   ├── complete_database.py          # Script triển khai cơ sở dữ liệu
│   ├── verify_application.py         # Kiểm tra database sau triển khai
│   ├── verify_sql.ps1                # Kiểm tra SQL bằng PowerShell
│   ├── run_database_demo.py          # Chạy demo database
│   ├── concurrency_tests.sql         # Test tương tranh
│   ├── p7_view_trigger.sql           # VIEW + TRIGGER chặn xóa Alerts (P7)
│   ├── procedures/                   # Stored Procedure nghiệp vụ (16 SP)
│   │   ├── sp_audit_zone_sensors.sql # Kiểm toán CURSOR (P7)
│   │   ├── sp_get_environment_yield_correlation.sql # Tương quan (P4)
│   │   ├── sp_get_house_overview.sql # Tổng quan nhà (P5)
│   │   └── ... (13 SP khác)
│   ├── concurrency/                  # SP concurrency + test tương tranh
│   └── isolation_demos/              # Demo 5 hiện tượng tương tranh & Deadlock
│       ├── 01_dirty_read.sql … 04_lost_update.sql
│       ├── 05_deadlock.sql           # Demo Deadlock (P7)
│       └── setup.sql
│
├── scripts/                          # Bộ kiểm thử QA tự động
│   ├── qa_prepare_db.py              # Chuẩn bị database QA
│   ├── qa_runner.py                  # Chạy bộ QA (28 test, PASS=28)
│   ├── qa_tests.sql                  # Test case QA bằng SQL
│   └── analytics_qa.sql              # Function/CTE/Index cho analytics
│
├── tests/                            # Kiểm thử tích hợp
│   ├── conftest.py
│   ├── test_application_integration.py
│   ├── test_browser.py
│   └── test_database_regression.py
│
├── tools/                            # Công cụ hỗ trợ
│   ├── create_app_user.py            # Tạo và đổi mật khẩu người dùng
│   ├── prepare_application_tests.py  # Chuẩn bị test ứng dụng
│   └── seed_demo_readings.py         # Nạp dữ liệu demo
│
└── docs/                             # Tài liệu kỹ thuật, hướng dẫn & báo cáo
    ├── APPLICATION.md
    └── TEST-REPORT.md
```

## 6. Hướng dẫn thiết lập môi trường với Docker

### 6.1. Yêu cầu phần mềm

Mỗi thành viên cần cài đặt:

- Docker Desktop (Linux containers, WSL2 trên Windows).
- SQL Server Management Studio (SSMS) hoặc Azure Data Studio.
- Python 3.
- Microsoft ODBC Driver 18 for SQL Server.
- Git và VS Code.

**Lưu ý:** Không cần cài SQL Server Database Engine trực tiếp trên Windows. SQL Server sẽ chạy trong Docker Container.

### 6.2. Clone repository

```bash
git clone https://github.com/HoangKhanh1904/Project-HQTCSDL.git
cd Project-HQTCSDL
```

### 6.3. Cấu hình Docker Compose

File `compose.yaml` tại thư mục gốc:

```yaml
services:
  sqlserver:
    image: mcr.microsoft.com/mssql/server:2022-latest
    container_name: swiftletcare-sqlserver
    restart: unless-stopped
    environment:
      ACCEPT_EULA: "Y"
      MSSQL_PID: "Developer"
      MSSQL_SA_PASSWORD: ${MSSQL_SA_PASSWORD}
    ports:
      - "127.0.0.1:14330:1433"
    volumes:
      - sqlserver_data:/var/opt/mssql

volumes:
  sqlserver_data:
```

### 6.4. Thiết lập biến môi trường

Tạo file `.env` tại thư mục chứa `compose.yaml`:

```dotenv
MSSQL_SA_PASSWORD=ThayBangMatKhauManh_2026!
```

Đảm bảo `.gitignore` chứa:

```gitignore
.env
.venv/
__pycache__/
*.pyc
```

Không commit `.env` lên GitHub.

### 6.5. Khởi động SQL Server

Mở Docker Desktop và đảm bảo Docker Engine đang chạy. Chạy lệnh:

```powershell
docker compose up -d
docker compose ps
docker compose logs --tail=50 sqlserver
```

### 6.6. Kết nối SQL Server bằng SSMS

Sử dụng các thông số:

| Trường | Giá trị |
| --- | --- |
| Server name | `127.0.0.1,14330` |
| Authentication | SQL Server Authentication |
| Login | `sa` |
| Password | Mật khẩu trong `.env` |
| Trust server certificate | Bật cho môi trường local |

### 6.7. Thiết lập môi trường Python

Tạo môi trường ảo và cài đặt thư viện:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 6.8. Triển khai Database & Nạp Stored Procedures

Chạy script tự động thiết lập toàn bộ bảng, dữ liệu mẫu, quyền và thủ tục:

```powershell
.\.venv\Scripts\python.exe database/complete_database.py deploy
```

### 6.9. Các lệnh Docker thường dùng

| Mục đích | Lệnh |
| --- | --- |
| Khởi động | `docker compose up -d` |
| Xem trạng thái | `docker compose ps` |
| Xem log | `docker compose logs -f sqlserver` |
| Dừng | `docker compose stop` |
| Khởi động lại | `docker compose start` |
| Xóa container, giữ volume | `docker compose down` |

**Cảnh báo:** Không dùng `docker compose down -v` nếu muốn giữ dữ liệu trong Docker Volume.

### 6.10. Đồng bộ Database giữa các thành viên

Mỗi thành viên chạy một SQL Server Container trên máy cá nhân:
1. Lưu các thay đổi schema, Stored Procedure, Function, Trigger và View thành SQL scripts trong `database/`.
2. Commit các script lên GitHub qua Pull Request.
3. Pull thay đổi mới trước khi chạy script.
4. Chạy các script theo đúng thứ tự.

### 6.11. Xử lý lỗi thường gặp

- **Docker daemon không hoạt động:** Mở Docker Desktop, kiểm tra Linux Engine.
- **Không kết nối được SSMS:** Kiểm tra cổng `14330`, tài khoản `sa` và mật khẩu.
- **Python báo thiếu ODBC Driver:** Cài Microsoft ODBC Driver 18 for SQL Server.
- **Container tự thoát:** Kiểm tra RAM khả dụng và mật khẩu `MSSQL_SA_PASSWORD`.

### 6.12. Chạy ứng dụng Flask

Khởi chạy server ứng dụng:

```powershell
.\.venv\Scripts\python.exe swiftletcare_backend/run.py
```

Truy cập `http://127.0.0.1:5000`.

## 7. Phân công nhóm 4 người

| Thành viên | Vai trò chính | Công việc và sản phẩm bàn giao |
| --- | --- | --- |
| **TV1 – Database Lead** | Thiết kế dữ liệu | ERD, chuẩn hóa, bảng, PK/FK, constraints, seed data, tài liệu cấu trúc DB |
| **TV2 – Backend Lead** | Python Flask | Kết nối `pyodbc`, route/API, CRUD, Stored Procedure, Transaction |
| **TV3 – Frontend Lead** | HTML/CSS/JS | Layout, form, bảng dữ liệu, dashboard, tích hợp route; hỗ trợ View/truy vấn |
| **TV4 – Analytics & QA** | Mô phỏng và kiểm thử | Sinh dữ liệu, thống kê chim, cảnh báo, Function/CTE/Index, test case, báo cáo |

## 8. Quy trình làm việc trên GitHub

1. Cập nhật nhánh tích hợp `test`:
   ```bash
   git checkout test
   git pull origin test
   ```
2. Tạo nhánh mới theo công việc:
   ```bash
   git checkout -b feature/farm-management
   ```
3. Commit và push nhánh:
   ```bash
   git add .
   git commit -m "feat: add farm management"
   git push -u origin feature/farm-management
   ```
4. Trên GitHub, tạo Pull Request vào `test`, review và kiểm thử trước khi merge vào `main`.

## 9. Quy ước SQL Server và T-SQL

- Tên bảng, cột và khóa nhất quán; định dạng chữ hoa/thường chuẩn.
- Mỗi bảng có khóa chính; khai báo đầy đủ các ràng buộc `NOT NULL`, `UNIQUE`, `CHECK`, `DEFAULT`.
- Sử dụng kiểu dữ liệu tối ưu: `DATETIME2` cho thời gian, `DECIMAL` cho các chỉ số đo vi khí hậu.
- Dùng tham số khi truy vấn từ Python; tuyệt đối không ghép chuỗi SQL.
- Dùng `STORED PROCEDURE` cho các luồng nghiệp vụ phức tạp; bao bọc `TRANSACTION` và xử lý lỗi `TRY...CATCH`.
- Tạo `INDEX` hỗ trợ tăng tốc các truy vấn thống kê lớn.
- Băm mật khẩu người dùng trước khi lưu trữ, không lưu plaintext.

## 10. Checklist trước khi nộp

### Database & T-SQL
- [x] Lược đồ quan hệ bảng, ràng buộc PK, FK, UNIQUE, CHECK, DEFAULT.
- [x] Bộ Stored Procedure hoàn chỉnh và xử lý Transaction an toàn.
- [x] Đã áp dụng Stored Procedure dùng **CURSOR** duyệt danh sách khu vực.
- [x] Đầy đủ 30 câu truy vấn nghiệp vụ nhiều bảng (JOIN, GROUP BY, CTE, Window Function).
- [x] Kịch bản demo 5 hiện tượng điều khiển tương tranh và Deadlock.
- [x] Phân quyền vai trò người dùng (Roles: SwiftletAdmin, SwiftletStaff).

### Ứng dụng & Bàn giao
- [x] Flask kết nối SQL Server ổn định qua pyodbc.
- [x] Các chức năng quản lý, dashboard và điều khiển hoạt động tốt.
- [x] Xử lý lỗi đầu vào và thông báo thân thiện.
- [x] Bộ kiểm thử tự động (Unit Test / Integration Test) hoàn thành.
- [x] Không đưa mật khẩu, `.env`, `.venv` vào Git.

## 11. Lưu ý bảo mật và làm việc nhóm

- Thêm `.env`, `.venv/`, `__pycache__/`, `*.pyc` và các file bí mật vào `.gitignore`.
- Không chia sẻ tài khoản SQL Server có quyền quản trị cho mọi tác vụ của ứng dụng.
- Kiểm tra dữ liệu đầu vào ở cả backend và database.
- Thống nhất cách đặt tên, tránh sửa trực tiếp cùng một file trên `main`.
- Thường xuyên cập nhật tài liệu khi có thay đổi nghiệp vụ.

---

**Repository:** <https://github.com/HoangKhanh1904/Project-HQTCSDL>  
**Trạng thái:** Đã hoàn thiện mã nguồn và kiểm thử.

---

## 12. Checklist nghiệm thu

*Ngày kiểm tra: 29/11/2026 — nhánh update_application @ dfdd478 (12 commit trên main edcff74, tổng 61 commit). Đối chiếu code trên nhánh với README và docs/TEST-REPORT.md. Chi tiết đầy đủ: [HQTCSDL Checklist](https://docs.google.com/spreadsheets/d/1Wkusr5N_USIrA_AgHOkktAknMYhR-Iy96tguFZk-lUc/edit).*

*Cách đánh giá: requirement đếm theo chức năng (hoàn thành đủ / một phần / chưa làm); thành viên chỉ tính commit thực sự có ích — loại merge, revert, commit tạo file 1 dòng, commit xóa thuần, commit tạo lại trùng lặp.*

### 12.1. Requirement — nhóm hoàn thành 11/17 chức năng đầy đủ, 6/17 một phần, 0/17 chưa làm (trung bình 96,8%)

| Mã | Requirement | % | Stage | Bằng chứng |
| --- | --- | --- | --- | --- |
| DB01 | Lược đồ + PK/FK/UNIQUE/CHECK/DEFAULT | 100% | PASSED | `database/create_tables.sql` (9 bảng) + `database/application_extension.sql` (3 bảng) |
| DB02 | Stored Procedure + Transaction an toàn | 100% | PASSED | 13 SP + 3 SP concurrency + `database/transaction.sql` (T01–T05); lỗi audit mode-only đã sửa (P0, commit 9f9ebee) |
| DB03 | SP dùng CURSOR + API `/api/audit/cursor` | 100% | PASSED | `database/procedures/sp_audit_zone_sensors.sql` + `GET /api/audit/cursor`; QA30 PASS, 7 unit test |
| DB04 | 30 câu truy vấn Q01–Q30 | 100% | PASSED | `database/queries.sql` (đủ Q01–Q30, CTE, `ROW_NUMBER()`) |
| DB05 | Demo 5 hiện tượng tương tranh + Deadlock | 90% | PARTIAL | `database/isolation_demos` đủ 5 file demo (01–04 + `05_deadlock.sql`); QA32 PASS; demo tay 2 session (QA33) chưa chạy |
| DB06 | Phân quyền SwiftletAdmin / SwiftletStaff | 100% | PASSED | `database/security.sql` (+ role SwiftletIngest); GRANT/DENY gồm SP mới P5/P7 |
| DB07 | Function / CTE / Index / Window Function | 100% | PASSED | `scripts/analytics_qa.sql` (2 function, CTE, `DENSE_RANK`), 4 index QA23 PASS; VIEW `vw_ZoneLatestReading` + TRIGGER `trg_Alerts_BlockDelete` đã xác minh (QA31 PASS) |
| APP01 | Flask + pyodbc kết nối SQL Server | 100% | PASSED | `swiftletcare_backend/app/db.py`; lỗi kết nối DB trả 503 |
| APP02 | CRUD + Dashboard + Điều khiển | 95% | PARTIAL | `swiftletcare_backend/app/routes/application.py`, `templates/application.html`; multi-house (P5) + tìm kiếm (P6); kiểm tay UI chưa xác nhận |
| APP03 | Ngưỡng + OCC rowversion | 95% | PARTIAL | `sp_UpdateEnvironmentThreshold`, xung đột trả 409 |
| APP04 | Cảnh báo ACK / RESOLVE / REOPEN | 100% | PASSED | `sp_AcknowledgeAlert`, `sp_ResolveAlert`, `sp_ReopenAlert`, `sp_TransitionAlert` |
| APP05 | Chim IN/OUT + Sự kiện mô phỏng | 100% | PASSED | `sp_BirdMovements`, `sp_SimulatedSystemEvents` |
| APP06 | Xử lý lỗi đầu vào | 90% | PARTIAL | `swiftletcare_backend/app/validation.py`; lỗi 400/409/503, không lộ traceback; validation P6 |
| QA01 | Bộ kiểm thử tự động | 100% | PASSED | 86 unit test OK; QA `scripts/qa_runner.py` TOTAL PASS=28 FAIL=0 NOT TESTED=5 (29/11/2026) |
| QA02 | Seed data + dữ liệu mô phỏng | 90% | PARTIAL | `database/seed_data.sql`, simulator (11 scenario) |
| QA03 | Không đưa .env / .venv / mật khẩu vào Git | 100% | PASSED | Chỉ có `.env.example`; kiểm tra trên GitHub 29/11: không có file nhạy cảm được track |
| QA04 | Tài liệu + README + kịch bản demo | 85% | PARTIAL | `README.md`, `docs/APPLICATION.md`, `docs/TEST-REPORT.md` (bản 08/11, chưa cập nhật kết quả P1–P7 — chờ P8); checklist §10 đã đúng sau P7 (CURSOR, Deadlock); mục Kịch bản demo (§12 cũ) đã bỏ |

- Hoàn thành đầy đủ (100%): 11 chức năng — DB01, DB02, DB03, DB04, DB06, DB07, APP01, APP04, APP05, QA01, QA03.
- Hoàn thành một phần (85–95%): 6 chức năng — DB05, APP02, APP03, APP06, QA02, QA04.
- Chưa làm (0%): 0 chức năng.

### 12.2. Phân công — theo mức độ hoàn thành nhiệm vụ được giao

| Thành viên | Nhiệm vụ | % | Stage | Bằng chứng |
| --- | --- | --- | --- | --- |
| TV1 — Nguyễn Hoàng Khánh (@HoangKhanh1904) | Database Lead (DB01–DB07) | 95% | PARTIAL | 22 commit hữu ích (+20.894/−632); database hoàn chỉnh, hệ thống SwiftletCare (2385fb0); chỉ còn demo tay QA33 |
| TV2 — Hưng Thịnh (@DariusFoxHighTech) | Backend Lead (Flask) | 60% | PARTIAL | 5 commit hữu ích (+820/−820, net 0); toàn bộ backend đã tự xóa (4a7dc11), TV1 viết lại ở 2385fb0 |
| TV3 — Trần An (@antrn789) | Frontend Lead | 80% | PARTIAL | 1 commit hữu ích (+1.628/−0); frontend đã làm xong (6 file, a369d5c), TV1 lấy code viết tiếp thành SPA (693846d) |
| TV4 — Thanh Nhân (@nhanzza) | Analytics & QA | 60% | PARTIAL | 4 commit hữu ích (+5.491/−2.325); bộ QA + analytics còn (PR #12, cbb3a38); QA đã chạy 29/11: PASS=28 FAIL=0 |

- Hoàn thành đầy đủ (100%): không có thành viên nào.
- Hoàn thành một phần: TV1 (95%), TV3 (80%), TV4 (60%).
- Chưa hoàn thành (0%): TV2.

*% tính theo mức độ hoàn thành nhiệm vụ được giao (nhiệm vụ còn hoàn thành trong app hiện tại). TV1 95% (đủ 7 yêu cầu DB, chỉ còn demo tay QA33); TV2 60% — đã viết khung backend (~820 dòng, PR #4, 31/10) rồi tự xóa nhầm thư mục (4a7dc11, 02/11); khung sườn vẫn còn trên nhánh Python-FL, nhưng không còn trong app; TV3 80% (frontend đã làm xong, TV1 lấy code viết tiếp thành SPA — việc viết lại là quyết định kiến trúc của TV1, không phải lỗi của TV3); TV4 60% (bộ QA + analytics còn, nhưng QA02/QA04 chủ yếu TV1 làm, CI chưa xong). Phần TV1 làm thêm (P1–P7, viết lại backend/frontend, mở rộng QA) không tính cho ai, kể cả TV1.*
