"""P8: backup database SwiftletCare + tuy chon restore test.

Chay tu goc repo (venv da kich hoat, pyodbc da cai):

    python tools/backup_database.py
    python tools/backup_database.py --restore-test
    python tools/backup_database.py --database SwiftletCare --server 127.0.0.1,14330

Ket noi: bien moi truong MSSQL_CONN_STR (chuoi ODBC day du, tro toi master),
hoac --server/--user/--password (mat khau hoi qua getpass neu khong truyen).

Luu y duong dan: BACKUP ghi file TREN SERVER SQL (container Docker), khong
phai tren may host. Mac dinh ghi vao /var/opt/mssql/backup/ trong container;
sau khi backup xong, script in lenh `docker cp` de copy file .bak ra may host.
Ten container mac dinh la swiftletcare-sqlserver (theo compose.yaml); neu
khac thi sua --container.

--restore-test: restore ban backup vao database tam SwiftletCare_RestoreTest,
kiem tra so dong o vai bang chinh, roi DROP database tam. Khong dong vao
database SwiftletCare chinh.
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from datetime import datetime

try:
    import pyodbc
except ImportError:
    raise SystemExit("Install project requirements first: python -m pip install -r requirements.txt")


def sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def backup_path(container_backup_dir: str, database: str) -> str:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{container_backup_dir}/{database}_{stamp}.bak"


def drain(cur):
    """Doc het cac result set cua lenh BACKUP/RESTORE.

    BACKUP/RESTORE (dac biet voi STATS) gui nhieu result set (thong bao
    tien trinh). Neu khong doc het, pyodbc tra ve som va lenh SQL tiep theo
    tren cung connection se huy lenh truoc khi no ghi xong file -> file .bak
    khong duoc tao (du script van in "Backup xong."). Doc het de dam bao
    lenh chay xong han truoc khi chay lenh tiep theo.
    """
    while True:
        try:
            cur.fetchall()
        except Exception:
            pass
        if not cur.nextset():
            break


def filelist(conn, backup_file: str):
    cur = conn.execute(f"RESTORE FILELISTONLY FROM DISK = {sql_literal(backup_file)}")
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def main() -> int:
    p = argparse.ArgumentParser(description="Backup SwiftletCare (+ optional restore test).")
    p.add_argument("--server", default="127.0.0.1,14330", help="SQL Server, vd 127.0.0.1,14330")
    p.add_argument("--database", default="SwiftletCare", help="Database can backup")
    p.add_argument("--user", default="sa")
    p.add_argument("--password", default=None, help="Mat khau sa (khong truyen thi hoi)")
    p.add_argument("--conn-str", default=os.environ.get("MSSQL_CONN_STR"),
                   help="Chuoi ODBC day du (uu tien hon --server/--user/--password)")
    p.add_argument("--container-backup-dir", default="/var/opt/mssql/backup",
                   help="Thu muc backup TREN SERVER (trong container)")
    p.add_argument("--container", default="swiftletcare-sqlserver",
                   help="Ten container Docker de in lenh docker cp")
    p.add_argument("--restore-test", action="store_true",
                   help="Restore ban backup vao database tam va kiem tra roi xoa")
    args = p.parse_args()

    if args.conn_str:
        conn_str = args.conn_str
    else:
        password = args.password or getpass.getpass("Mat khau sa: ")
        conn_str = (
            "DRIVER={ODBC Driver 17 for SQL Server};"
            f"SERVER={args.server};DATABASE=master;UID={args.user};PWD={password};"
        )

    bak = backup_path(args.container_backup_dir, args.database)
    print(f"Backup {args.database} -> {bak}")

    with pyodbc.connect(conn_str, autocommit=True) as conn:
        drain(conn.execute(
            f"BACKUP DATABASE [{args.database}] TO DISK = {sql_literal(bak)}"
            " WITH INIT, COMPRESSION, STATS=10"
        ))
        print("Backup xong.")
        drain(conn.execute(f"RESTORE VERIFYONLY FROM DISK = {sql_literal(bak)}"))
        print("RESTORE VERIFYONLY: OK (file backup hop le).")

        if args.restore_test:
            test_db = f"{args.database}_RestoreTest"
            files = filelist(conn, bak)
            moves = []
            for f in files:
                logical = f["LogicalName"]
                typ = f["Type"]  # D = data, L = log
                ext = "mdf" if typ == "D" else "ldf"
                physical = f"/var/opt/mssql/data/{test_db}.{ext}"
                moves.append(f"MOVE {sql_literal(logical)} TO {sql_literal(physical)}")
            move_sql = ", ".join(moves)
            print(f"Restore test vao {test_db} ...")
            drain(conn.execute(
                f"RESTORE DATABASE [{test_db}] FROM DISK = {sql_literal(bak)}"
                f" WITH {move_sql}, RECOVERY"
            ))
            for table in ("dbo.Users", "dbo.SensorReadings", "dbo.Alerts"):
                n = conn.execute(f"SELECT COUNT(*) FROM {test_db}.{table}").fetchone()[0]
                print(f"  {test_db}.{table}: {n} dong")
            conn.execute(f"DROP DATABASE [{test_db}]")
            print(f"Restore test OK; da xoa {test_db}.")

    print()
    print("Copy file backup ra may host:")
    print(f"  docker cp {args.container}:{bak} .")
    return 0


if __name__ == "__main__":
    sys.exit(main())
