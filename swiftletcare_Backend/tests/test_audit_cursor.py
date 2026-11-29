"""P7: test don vi cho API /api/audit/cursor (CURSOR audit, DB03).

Chay (tu thu muc swiftletcare_backend):
    python -m unittest discover -s tests -v
(khong can SQL Server: app.db.query va app.db.call_proc duoc mock).

Contract P7 duoc kiem tra (viet theo contract da chot, khong tu bia):
- GET /api/audit/cursor, @login_required: chua dang nhap -> 401.
- house_id = query_id("house_id"): khong phai so nguyen
  (?house_id=abc) -> 400 INVALID_INPUT, SP khong duoc goi.
- Neu co house_id thi require_house_access(house_id):
  nha khong ton tai -> 404 HOUSE_NOT_FOUND, SP khong duoc goi;
  STAFF xin nha cua manager khac -> 403, SP khong duoc goi.
- Route goi rows_proc("sp_AuditZoneSensorsWithCursor",
  {"HouseId": house_id,
   "ManagerId": None neu ADMIN, UserID neu STAFF});
  rows_proc goi db.call_proc("dbo.sp_AuditZoneSensorsWithCursor", ...)
  va lay result set dau tien.
- Route tra {"source": "T-SQL_CURSOR", "results": raw,
  "total": len(raw)} trong envelope ok(): data.source /
  data.results / data.total.
"""

import unittest
from unittest.mock import patch

from app import create_app

TOKEN = "test-token-123"
CSRF = "csrf-test"

ADMIN = {"UserID": 1, "UserName": "admin", "Role": "ADMIN", "IsActive": True}
STAFF = {"UserID": 6002, "UserName": "staff", "Role": "STAFF", "IsActive": True}
USERS = {u["UserID"]: u for u in (ADMIN, STAFF)}

# Nha 1 do STAFF (6002) quan ly; nha 2 do manager khac (99) quan ly;
# nha 999 khong ton tai.
HOUSES = {
    1: {"HouseId": 1, "HouseName": "Nha yen 1", "ManagerId": 6002},
    2: {"HouseId": 2, "HouseName": "Nha yen 2", "ManagerId": 99},
}

# Dong mau SP tra ve: 1 dong = 1 khu duoc audit bang CURSOR.
AUDIT_ROWS = [
    {
        "ZoneId": 2,
        "ZoneName": "Khu A",
        "HouseName": "Nha yen 1",
        "CurrentTemperature": 30.5,
        "CurrentHumidity": 82.0,
        "TemperatureRange": "26-32",
        "HumidityRange": "70-90",
        "AuditStatus": "OUT_OF_RANGE",
        "ActionTaken": "ALERT_CREATED",
    },
    {
        "ZoneId": 3,
        "ZoneName": "Khu B",
        "HouseName": "Nha yen 1",
        "CurrentTemperature": 29.0,
        "CurrentHumidity": 85.0,
        "TemperatureRange": "26-32",
        "HumidityRange": "70-90",
        "AuditStatus": "IN_RANGE",
        "ActionTaken": "NONE",
    },
]


def make_app(**cfg):
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "k",
            "SIMULATOR_TOKEN": TOKEN,
            "DB_TIMEZONE": "Asia/Ho_Chi_Minh",
            **cfg,
        }
    )


class AuditCursorTests(unittest.TestCase):
    def setUp(self):
        self.app = make_app()
        self.client = self.app.test_client()
        self.queries = []  # moi (sql, params) da goi qua db.query
        self.procs = []  # moi (name, params) da goi qua db.call_proc

    # DB gia lap: phan nhanh theo noi dung SQL, ghi lai moi loi goi.
    def fake_query(self, sql, params=(), timezone=None):
        params = list(params)
        self.queries.append((sql, params))
        flat = "".join(sql.split())
        if "dbo.Users" in sql:
            user = USERS.get(params[0]) if params else None
            return [dict(user)] if user else []
        if "dbo.SwiftletHouses" in sql and "ManagerId=?" in flat:
            # managed_house_ids(): cac nha user hien tai quan ly.
            manager_id = params[0] if params else None
            return [
                {"HouseId": h["HouseId"]}
                for h in HOUSES.values()
                if h["ManagerId"] == manager_id
            ]
        if "dbo.SwiftletHouses" in sql and "HouseId=?" in flat:
            house_id = params[0] if params else None
            house = HOUSES.get(house_id)
            return [dict(house)] if house else []
        if "dbo.SwiftletHouses" in sql:
            return [dict(h) for h in HOUSES.values()]
        return []

    def fake_call_proc(self, name, params=None, timezone=None):
        params = dict(params or {})
        self.procs.append((name, params))
        if name.endswith("sp_AuditZoneSensorsWithCursor"):
            return [[dict(r) for r in AUDIT_ROWS]]
        return [[]]

    def login(self, user_id=1, role="ADMIN"):
        with self.client.session_transaction() as s:
            s.update(user_id=user_id, role=role, csrf_token=CSRF)

    def get(self, url):
        with patch("app.db.query", side_effect=self.fake_query), patch(
            "app.db.call_proc", side_effect=self.fake_call_proc
        ):
            return self.client.get(url)

    def audit_proc_calls(self):
        return [
            (name, params)
            for name, params in self.procs
            if "sp_AuditZoneSensorsWithCursor" in name
        ]

    def test_admin_without_params_returns_cursor_results_and_manager_none(self):
        self.login(user_id=1, role="ADMIN")
        r = self.get("/api/audit/cursor")
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertTrue(body["success"])
        data = body["data"]
        self.assertEqual(data["source"], "T-SQL_CURSOR")
        self.assertEqual(data["results"], AUDIT_ROWS)
        self.assertEqual(data["total"], len(AUDIT_ROWS))
        self.assertEqual(data["total"], len(data["results"]))
        calls = self.audit_proc_calls()
        self.assertEqual(len(calls), 1)
        name, params = calls[0]
        self.assertEqual(name, "dbo.sp_AuditZoneSensorsWithCursor")
        self.assertIsNone(params["ManagerId"])
        self.assertIsNone(params["HouseId"])

    def test_admin_with_house_id_passes_house_id_to_proc(self):
        self.login(user_id=1, role="ADMIN")
        r = self.get("/api/audit/cursor?house_id=1")
        self.assertEqual(r.status_code, 200)
        calls = self.audit_proc_calls()
        self.assertEqual(len(calls), 1)
        _, params = calls[0]
        self.assertEqual(params["HouseId"], 1)
        self.assertIsNone(params["ManagerId"])

    def test_house_not_found_returns_404_and_proc_not_called(self):
        self.login(user_id=1, role="ADMIN")
        r = self.get("/api/audit/cursor?house_id=999")
        self.assertEqual(r.status_code, 404)
        body = r.get_json()
        self.assertFalse(body["success"])
        self.assertEqual(body["code"], "HOUSE_NOT_FOUND")
        self.assertEqual(self.audit_proc_calls(), [])
        self.assertEqual(self.procs, [])

    def test_staff_without_params_passes_own_manager_id_and_house_none(self):
        self.login(user_id=6002, role="STAFF")
        r = self.get("/api/audit/cursor")
        self.assertEqual(r.status_code, 200)
        body = r.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(body["data"]["source"], "T-SQL_CURSOR")
        self.assertEqual(body["data"]["total"], len(AUDIT_ROWS))
        calls = self.audit_proc_calls()
        self.assertEqual(len(calls), 1)
        _, params = calls[0]
        self.assertEqual(params["ManagerId"], 6002)
        self.assertIsNone(params["HouseId"])

    def test_staff_other_house_returns_403_and_proc_not_called(self):
        # Nha 2 thuoc manager 99, STAFF 6002 chi quan ly nha 1.
        self.login(user_id=6002, role="STAFF")
        r = self.get("/api/audit/cursor?house_id=2")
        self.assertEqual(r.status_code, 403)
        body = r.get_json()
        self.assertFalse(body["success"])
        self.assertEqual(body["code"], "HOUSE_FORBIDDEN")
        self.assertEqual(self.audit_proc_calls(), [])
        self.assertEqual(self.procs, [])

    def test_unauthenticated_returns_401_and_proc_not_called(self):
        r = self.get("/api/audit/cursor")
        self.assertEqual(r.status_code, 401)
        body = r.get_json()
        self.assertFalse(body["success"])
        self.assertEqual(self.audit_proc_calls(), [])
        self.assertEqual(self.procs, [])

    def test_invalid_house_id_returns_400_invalid_input_and_proc_not_called(self):
        self.login(user_id=1, role="ADMIN")
        r = self.get("/api/audit/cursor?house_id=abc")
        self.assertEqual(r.status_code, 400)
        body = r.get_json()
        self.assertFalse(body["success"])
        self.assertEqual(body["code"], "INVALID_INPUT")
        self.assertEqual(self.audit_proc_calls(), [])
        self.assertEqual(self.procs, [])


if __name__ == "__main__":
    unittest.main()
