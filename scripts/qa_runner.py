"""TV4 nhanzza — SwiftletCare fixture-based SQL QA runner.

Run only against a dedicated database named *_QA or *_Test. No fixture is
committed: every automated test gets a fresh SQL transaction and rolls back.
Use the project's own stored procedures to test actual ingest/idempotency.
Missing manual two-session/API/role tests are NOT TESTED, never PASS.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import sys
import uuid
from collections import Counter
from datetime import datetime

try:
    import pyodbc
except ImportError:
    raise SystemExit("Install project requirements first: python -m pip install -r requirements.txt")

SQL_DIR = Path(__file__).resolve().parent


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def one(cursor, sql, *args):
    cursor.execute(sql, *args)
    row = cursor.fetchone()
    require(row is not None, "No row from SQL: " + sql[:80])
    return dict(zip((col[0] for col in cursor.description), row))


def scalar(cursor, sql, *args):
    cursor.execute(sql, *args)
    r = cursor.fetchone()
    return r[0] if r else None


def rows(cursor, sql, *args):
    cursor.execute(sql, *args)
    cols = [col[0] for col in cursor.description]
    return [dict(zip(cols, r)) for r in cursor.fetchall()]


def insert_id(cursor, sql, *args):
    return next(iter(one(cursor, sql, *args).values()))


def fixture(cursor, *, threshold=True, sensor=True):
    """Create a unique user/house/zone/(sensor)/threshold inside caller's txn."""
    username = "qa_" + uuid.uuid4().hex
    user_id = insert_id(cursor, """INSERT dbo.Users(UserName,PasswordHash,FullName,Role)
        OUTPUT inserted.UserID VALUES (?,N'TEST_ONLY',N'QA fixture','ADMIN')""", username)
    house_id = insert_id(cursor, """INSERT dbo.SwiftletHouses(HouseName,ManagerId)
        OUTPUT inserted.HouseId VALUES (N'QA isolated house',?)""", user_id)
    zone_id = insert_id(cursor, """INSERT dbo.Zones(HouseId,ZoneName)
        OUTPUT inserted.ZoneId VALUES (?,N'QA isolated zone')""", house_id)
    if threshold:
        cursor.execute("""INSERT dbo.EnvironmentThresholds
            (ZoneId,MinTemperature,MaxTemperature,MinHumidity,MaxHumidity)
            VALUES (?,25,33,65,95)""", zone_id)
    device_id = None
    if sensor:
        device_id = insert_id(cursor, """INSERT dbo.Devices(ZoneId,DeviceName,DeviceType)
            OUTPUT inserted.DeviceId VALUES (?,N'QA sensor','SENSOR')""", zone_id)
    return dict(user=user_id, house=house_id, zone=zone_id, device=device_id)


def reading(cursor, f, temp=28, hum=80, event=None, co2=None, light=None):
    return one(cursor, """EXEC dbo.sp_InsertSensorReading
        @DeviceId=?,@Temperature=?,@Humidity=?,@SourceEventId=?,@CO2Ppm=?,@LightLux=?""",
        f['device'], temp, hum, event, co2, light)


def bird(cursor, f, direction='IN', count=2, at='2026-01-15T10:00:00',
         source='SIMULATED', event=None, house=None):
    return one(cursor, """EXEC dbo.sp_InsertBirdMovement
        @HouseId=?,@Direction=?,@BirdCount=?,@ObservedAt=?,@SourceType=?,@SourceEventId=?""",
        f['house'] if house is None else house, direction, count, at, source, event)


def simulated(cursor, f, typ='PREDATOR_DETECTED', severity='WARNING',
              event=None, message='QA simulated event'):
    return one(cursor, """EXEC dbo.sp_InsertSimulatedSystemEvent
        @HouseId=?,@ZoneId=?,@EventType=?,@Severity=?,@EventAt=?,@Message=?,@SourceEventId=?""",
        f['house'], f['zone'], typ, severity, '2026-01-15T10:00:00', message, event)


def latest(cursor, f):
    return one(cursor, "SELECT * FROM dbo.fn_QALatestReadings(?,?,?,NULL,NULL)",
               f['house'], f['zone'], f['device'])


def test_01(c):
    db = scalar(c, 'SELECT DB_NAME()')
    require(db.lower().endswith(('_qa', '_test')), 'QA01: wrong DB ' + str(db))
    require(scalar(c,'SELECT 1') == 1,'QA01: lost SQL connection')


def test_02(c):
    expected = ('Users','SwiftletHouses','Zones','Devices','SensorReadings',
                'EnvironmentThresholds','Alerts','AlertActions','ControlLogs',
                'BirdMovementEvents','SimulatedSystemEvents','DeviceControlSettings')
    for table in expected:
        require(scalar(c,'SELECT OBJECT_ID(?,\'U\')', 'dbo.' + table) is not None,
                'QA02 missing ' + table)
    require(scalar(c,"SELECT COUNT(*) FROM sys.foreign_keys WHERE parent_object_id=OBJECT_ID('dbo.SensorReadings')")>=1,
            'QA02 missing reading FK')
    require(scalar(c,"SELECT COUNT(*) FROM sys.check_constraints WHERE parent_object_id=OBJECT_ID('dbo.SensorReadings')")>=2,
            'QA02 missing reading CHECK')
    require(scalar(c,"SELECT COUNT(*) FROM sys.key_constraints WHERE parent_object_id=OBJECT_ID('dbo.SensorReadings') AND type='PK'")==1,
            'QA02 missing PK')


def test_03(c):
    f = fixture(c)
    # XACT_ABORT OFF: constraint errors are statement-level and the enclosing
    # fixture transaction remains available for a COUNT assertion.
    for temperature, humidity in [(120,80),(28,120)]:
        rejected = False
        try:
            c.execute('INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity) VALUES (?,?,?)',
                      f['device'],temperature,humidity)
        except pyodbc.Error:
            rejected = True
        require(rejected, 'QA03 invalid reading accepted')
    require(scalar(c,'SELECT COUNT(*) FROM dbo.SensorReadings WHERE DeviceId=?',f['device'])==0,
            'QA03 invalid readings persisted')


def test_04(c):
    f = fixture(c)
    for t,h in ((25,65),(33,95)):
        out=reading(c,f,t,h,str(uuid.uuid4()))
        require(out['Code']=='OK' and out['AlertCount']==0, 'QA04 boundary alert: '+str(out))
    require(scalar(c,'SELECT COUNT(*) FROM dbo.Alerts WHERE ZoneId=?',f['zone'])==0,
            'QA04 alert persisted')


def test_05(c):
    f=fixture(c)
    for time,t in (('2026-01-15T09:00:00',27),('2026-01-15T10:00:00',28),('2026-01-15T10:00:00',29)):
        expect=insert_id(c,'INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity,RecordeAt) OUTPUT inserted.ReadingId VALUES (?,?,80,?)',f['device'],t,time)
    require(latest(c,f)['ReadingId']==expect,'QA05 latest ReadingId tie-break wrong')


def test_06(c):
    f=fixture(c)
    require(latest(c,f)['EnvironmentStatus']=='NO_DATA','QA06 no data marked NORMAL')


def test_07(c):
    f=fixture(c,threshold=False)
    out=reading(c,f,28,80,str(uuid.uuid4()))
    require(out['Code']=='OK' and out['ThresholdStatus']=='UNCONFIGURED','QA07 ingest without threshold wrong')
    require(latest(c,f)['EnvironmentStatus']=='UNCONFIGURED','QA07 analytics without threshold wrong')
    require(scalar(c,'SELECT COUNT(*) FROM dbo.Alerts WHERE ZoneId=?',f['zone'])==0,'QA07 false alert')


def test_08(c):
    f=fixture(c)
    for t,h in ((28,80),(40,80),(28,50)):
        c.execute('INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity) VALUES (?,?,?)',f['device'],t,h)
    res=rows(c,'SELECT EnvironmentStatus,IsHighTemp,IsLowHumidity FROM dbo.fn_QAReadings(?,?,?,NULL,NULL)',
             f['house'],f['zone'],f['device'])
    require(len(res)==3 and sum(r['EnvironmentStatus']=='WARNING' for r in res)==2,
            'QA08 incorrect abnormal CTE source')


def test_09(c):
    f=fixture(c)
    state=scalar(c,'SELECT EnvironmentStatus FROM dbo.fn_QAClassifyReading(NULL,80,25,33,65,95)')
    require(state=='NO_DATA','QA09 NULL incorrectly NORMAL')
    require(scalar(c,'SELECT dbo.fn_KiemTraMoiTruongTheoZone(?,NULL,80)',f['zone'])=='Chưa có dữ liệu',
            'QA09 scalar function incorrect')


def test_10(c):
    r=one(c,'SELECT * FROM dbo.fn_QAClassifyReading(20,100,25,33,65,95)')
    require(r['EnvironmentStatus']=='WARNING' and r['IsLowTemp']==1 and r['IsHighHumidity']==1,
            'QA10 lost simultaneous temperature/humidity flags')


def test_11(c):
    f=fixture(c)
    require(reading(c,f,40,100,str(uuid.uuid4()))['Code']=='OK','QA11 ingest failed')
    found=rows(c,'SELECT AlertType,Status,IncidentCount FROM dbo.fn_QAAlertSummary(?,?,NULL,NULL)',f['house'],f['zone'])
    types={(r['AlertType'],r['Status']):r['IncidentCount'] for r in found}
    require(types=={('HIGH_TEMP','PENDING'):1,('HIGH_HUMIDITY','PENDING'):1},
            'QA11 alert type/status summary mismatch: '+str(types))


def test_12(c):
    f=fixture(c)
    for _ in range(3):
        require(reading(c,f,40,80,str(uuid.uuid4()))['Code']=='OK','QA12 ingest failed')
    require(scalar(c,'SELECT COUNT(*) FROM dbo.SensorReadings WHERE DeviceId=?',f['device'])==3,
            'QA12 expected three readings')
    require(scalar(c,"SELECT COUNT(*) FROM dbo.Alerts WHERE ZoneId=? AND AlertType='HIGH_TEMP' AND Status IN ('PENDING','ACKNOWLEDGED')",f['zone'])==1,
            'QA12 duplicate open incidents')


def test_13(c):
    f=fixture(c)
    event=str(uuid.uuid4())
    first=reading(c,f,29,80,event)
    again=reading(c,f,29,80,event)
    conflict=reading(c,f,31,80,event)
    require(first['Code']=='OK' and first['Duplicate']==0,'QA13 first submit')
    require(again['Code']=='OK' and again['Duplicate']==1 and first['ReadingId']==again['ReadingId'],
            'QA13 exact retry duplicated')
    require(conflict['Code']=='IDEMPOTENCY_CONFLICT','QA13 conflicting retry accepted')
    require(scalar(c,'SELECT COUNT(*) FROM dbo.SensorReadings WHERE SourceEventId=CONVERT(uniqueidentifier,?)',event)==1,
            'QA13 database contains duplicates')


def test_14(c):
    f=fixture(c,sensor=False)
    for direction,count,at in (('IN',5,'2026-01-15T12:00:00'),('OUT',2,'2026-01-15T13:00:00'),('IN',3,'2026-01-15T23:59:59')):
        require(bird(c,f,direction,count,at,event=str(uuid.uuid4()))['Code']=='OK','QA14 bird ingest')
    daily=rows(c,'SELECT * FROM dbo.fn_QABirdDaily(?,?,?,?) ORDER BY ObservedDate',f['house'],'2026-01-15','2026-01-17','SIMULATED')
    require(len(daily)==2,'QA14 must include empty day')
    require((daily[0]['InCount'],daily[0]['OutCount'],daily[0]['NetMovement'])==(8,2,6),
            'QA14 incorrect IN/OUT')
    require(daily[1]['InCount']==0 and daily[1]['EventCount']==0,'QA14 empty day not zero')


def test_15(c):
    f=fixture(c,sensor=False)
    bad=[('IN',0,f['house']),('DOWN',2,f['house']),('OUT',-2,f['house']),('IN',2,2147483647)]
    for direction,count,house in bad:
        out=bird(c,f,direction,count,house=house)
        require(out['Code'] in ('VALIDATION_ERROR','HOUSE_NOT_FOUND'),
                'QA15 invalid bird accepted: '+str(out))
    require(scalar(c,'SELECT COUNT(*) FROM dbo.BirdMovementEvents WHERE HouseId=?',f['house'])==0,
            'QA15 invalid events stored')


def test_16(c):
    f=fixture(c,sensor=False)
    key=str(uuid.uuid4())
    first=bird(c,f,'IN',4,event=key)
    again=bird(c,f,'IN',4,event=key)
    conflict=bird(c,f,'IN',7,event=key)
    require(first['Code']=='OK' and again['Code']=='OK' and again['Duplicate']==1,
            'QA16 bird retry not idempotent')
    require(conflict['Code']=='IDEMPOTENCY_CONFLICT','QA16 bird conflict not blocked')
    daily=rows(c,'SELECT * FROM dbo.fn_QABirdDaily(?,?,?,?)',f['house'],'2026-01-15','2026-01-16','SIMULATED')
    require(len(daily)==1 and daily[0]['InCount']==4 and daily[0]['EventCount']==1,
            'QA16 double-counted retry')


def test_17(c):
    f=fixture(c)
    for co2,light in ((None,None),(0,0),(100000,200000)):
        require(reading(c,f,28,80,str(uuid.uuid4()),co2,light)['Code']=='OK',
                'QA17 valid boundary rejected')
    for co2,light in ((-1,5),(5,-1),(100001,5),(5,200001)):
        require(reading(c,f,28,80,str(uuid.uuid4()),co2,light)['Code']=='VALIDATION_ERROR',
                'QA17 invalid CO2/light accepted')
    rec=one(c,'SELECT COUNT(*) AS Total,COUNT(CO2Ppm) AS CO2NotNull,COUNT(LightLux) AS LuxNotNull FROM dbo.SensorReadings WHERE DeviceId=?',f['device'])
    require((rec['Total'],rec['CO2NotNull'],rec['LuxNotNull'])==(3,2,2),
            'QA17 NULL/co2/light aggregation wrong')


def test_18(c):
    f=fixture(c,sensor=False)
    key=str(uuid.uuid4())
    a=simulated(c,f,event=key)
    b=simulated(c,f,event=key)
    conflict=simulated(c,f,typ='SPEAKER_FAILURE',event=key)
    require(a['Code']=='OK' and b['Code']=='OK' and b['Duplicate']==1,
            'QA18 retry did not work')
    require(conflict['Code']=='IDEMPOTENCY_CONFLICT','QA18 conflicting retry accepted')
    records=rows(c,'SELECT EventType,EventCount FROM dbo.fn_QASimulatedEventSummary(?,?,?,?)',
                 f['house'],f['zone'],'2026-01-15','2026-01-16')
    require(len(records)==1 and records[0]['EventType']=='PREDATOR_DETECTED' and records[0]['EventCount']==1,
            'QA18 source/event double counted')
    require(scalar(c,'SELECT COUNT(*) FROM dbo.SimulatedSystemEvents WHERE HouseId=? AND SourceType=\'SIMULATED\'',f['house'])==1,
            'QA18 missing SIMULATED label')


def test_19(c):
    # P0 (nhanh update_application): audit mode-only thanh test tu dong.
    # Doi ControlMode (SET_MODE) khi IsOn khong doi thi KHONG duoc ghi log
    # TURN_ON/TURN_OFF gia vao dbo.ControlLogs. Chi khi trang thai ON/OFF
    # thuc su doi (MANUAL/AUTO) thi moi ghi log. Fixture rieng, rollback
    # sau khi kiem tra (runner rollback moi test).
    f = fixture(c, sensor=False)
    dev = insert_id(c, "INSERT dbo.Devices(ZoneId,DeviceName,DeviceType) OUTPUT inserted.DeviceId VALUES (?,N'QA19 fan','FAN')", f['zone'])
    # SP yeu cau zone/device ACTIVE; dat ro de khong phu thuoc gia tri mac dinh.
    c.execute("UPDATE dbo.Zones SET Status='ACTIVE' WHERE ZoneId=?", f['zone'])
    c.execute("UPDATE dbo.Devices SET Status='ACTIVE' WHERE DeviceId=?", dev)
    # Trang thai ban dau: MANUAL, OFF.
    c.execute("INSERT dbo.DeviceControlSettings(DeviceId,DeviceType,ControlMode,IsOn) VALUES (?,N'FAN',N'MANUAL',0)", dev)
    before = scalar(c, 'SELECT COUNT(*) FROM dbo.ControlLogs WHERE DeviceId=?', dev)
    # 1. Doi mode MANUAL -> AUTO, IsOn khong doi (van OFF).
    out = one(c, """EXEC dbo.sp_SimulateDeviceControl
        @DeviceId=?,@UserId=?,@Action='SET_MODE',@ControlMode='AUTO'""",
        dev, f['user'])
    require(out['Success'] == 1 and out['Code'] == 'OK'
            and out['ModeChanged'] == 1 and out['StateChanged'] == 0,
            'QA19 SET_MODE must report ModeChanged=1/StateChanged=0: ' + str(out))
    require(scalar(c, 'SELECT COUNT(*) FROM dbo.ControlLogs WHERE DeviceId=?', dev) == before,
            'QA19 mode-only change wrote a fake TURN_ON/TURN_OFF log')
    row = one(c, 'SELECT ControlMode,IsOn FROM dbo.DeviceControlSettings WHERE DeviceId=?', dev)
    require(row['ControlMode'] == 'AUTO' and row['IsOn'] == 0,
            'QA19 settings not AUTO/OFF: ' + str(row))
    # 2. Kiem chung duong: MANUAL bat len thi PHAI ghi dung 1 log TURN_ON.
    out = one(c, """EXEC dbo.sp_SimulateDeviceControl
        @DeviceId=?,@UserId=?,@Action='MANUAL',@IsOn=1""",
        dev, f['user'])
    require(out['Success'] == 1 and out['Code'] == 'OK' and out['StateChanged'] == 1,
            'QA19 MANUAL ON must report StateChanged=1: ' + str(out))
    require(scalar(c, 'SELECT COUNT(*) FROM dbo.ControlLogs WHERE DeviceId=?', dev) == before + 1,
            'QA19 MANUAL ON did not write exactly one log')
    require(scalar(c, "SELECT COUNT(*) FROM dbo.ControlLogs WHERE DeviceId=? AND Command='TURN_ON'", dev) == 1,
            'QA19 TURN_ON log missing')


def test_23(c):
    content=(SQL_DIR/'qa_tests.sql').read_text(encoding='utf-8-sig')
    batches=re.split(r'(?im)^\s*GO\s*(?:--[^\n]*)?$',content)
    for batch in batches:
        if not batch.strip():
            continue
        c.execute(batch)
        # THROW can be deferred until nextset() for multi-result batches.
        while True:
            if c.description:
                c.fetchall()
            if not c.nextset():
                break


def test_25(c):
    f=fixture(c,sensor=False)
    dev=insert_id(c,"INSERT dbo.Devices(ZoneId,DeviceName,DeviceType) OUTPUT inserted.DeviceId VALUES (?,N'QA25 sensor','SENSOR')",f['zone'])
    for at in ('2026-01-15T09:59:59','2026-01-15T10:00:00','2026-01-15T11:00:00'):
        c.execute('INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity,RecordeAt) VALUES (?,28,80,?)',dev,at)
    total=scalar(c,'SELECT COUNT(*) FROM dbo.fn_QAReadings(?,?,?, ?, ?)',
                 f['house'],f['zone'],dev,'2026-01-15T10:00:00','2026-01-15T11:00:00')
    require(total==1,'QA25 [Start,End) read window wrong')
    # End midnight is exclusive; a day without events must still be reported.
    require(bird(c,f,'IN',1,'2026-01-16T00:00:00')['Code']=='OK','QA25 bird insert')
    before=rows(c,'SELECT * FROM dbo.fn_QABirdDaily(?,?,?,?)',f['house'],'2026-01-15T00:00:00','2026-01-16T00:00:00','SIMULATED')
    require(len(before)==1 and before[0]['EventCount']==0,
            'QA25 included event at exclusive End')


def test_26(c):
    # P1: LIGHT AUTO theo nguong anh sang (MinLightLux/MaxLightLux).
    # Fixture rieng + rollback nhu moi test khac.
    columns=['MinLightLux','MaxLightLux']
    missing=[col for col in columns
             if scalar(c,"SELECT COL_LENGTH('dbo.EnvironmentThresholds',?)",col) is None]
    require(not missing,'QA26: thieu cot '+','.join(missing)+
            ' trong dbo.EnvironmentThresholds - hay chay database/alter_table.sql '
            '(migration P1) truoc khi test')
    f=fixture(c)
    c.execute("UPDATE dbo.Zones SET Status='ACTIVE' WHERE ZoneId=?",f['zone'])
    c.execute("UPDATE dbo.Devices SET Status='ACTIVE' WHERE DeviceId=?",f['device'])
    light=insert_id(c,"INSERT dbo.Devices(ZoneId,DeviceName,DeviceType) OUTPUT inserted.DeviceId VALUES (?,N'QA26 light','LIGHT')",f['zone'])
    c.execute("UPDATE dbo.Devices SET Status='ACTIVE' WHERE DeviceId=?",light)

    # 1. Nguong sang luu/doc lai dung qua 2 procedure nguong.
    token=scalar(c,'SELECT RowVer FROM dbo.EnvironmentThresholds WHERE ZoneId=?',f['zone'])
    updated=one(c,"""EXEC dbo.sp_UpdateEnvironmentThreshold
        @ZoneId=?,@MinTemperature=25,@MaxTemperature=33,@MinHumidity=65,@MaxHumidity=95,
        @ExpectedRowVer=?,@UserId=?,@MinLightLux=100,@MaxLightLux=500""",
        f['zone'],token,f['user'])
    require(updated['Success']==1 and updated['Code']=='OK',
            'QA26 cap nhat nguong sang that bai: '+str(updated))
    stored=one(c,'SELECT MinLightLux,MaxLightLux FROM dbo.EnvironmentThresholds WHERE ZoneId=?',f['zone'])
    require((float(stored['MinLightLux']),float(stored['MaxLightLux']))==(100.0,500.0),
            'QA26 nguong sang khong duoc luu: '+str(stored))
    got=one(c,'EXEC dbo.sp_GetEnvironmentThreshold @ZoneId=?',f['zone'])
    require(got['Code']=='OK' and (float(got['MinLightLux']),float(got['MaxLightLux']))==(100.0,500.0),
            'QA26 getter khong tra nguong sang: '+str(got))

    c.execute("INSERT dbo.DeviceControlSettings(DeviceId,DeviceType,ControlMode,IsOn) VALUES (?,N'LIGHT',N'AUTO',0)",light)

    def auto(lux):
        rid=reading(c,f,28,80,str(uuid.uuid4()),None,lux)['ReadingId']
        return one(c,"""EXEC dbo.sp_SimulateDeviceControl
            @DeviceId=?,@UserId=?,@Action='AUTO',@ReadingId=?""",light,f['user'],rid)

    def logs():
        return scalar(c,'SELECT COUNT(*) FROM dbo.ControlLogs WHERE DeviceId=?',light)

    # 2. Toi (lux < Min): bat den va ghi dung 1 log TURN_ON.
    dark=auto(50)
    require(dark['Success']==1 and dark['Code']=='OK' and dark['IsOn']==1
            and dark['StateChanged']==1 and dark['Changed']==1,
            'QA26 lux=50 phai bat den: '+str(dark))
    require(logs()==1 and scalar(c,"SELECT COUNT(*) FROM dbo.ControlLogs WHERE DeviceId=? AND Command='TURN_ON'",light)==1,
            'QA26 TURN_ON phai duoc ghi dung 1 lan')

    # 3. Trong khoang (Min < lux < Max): giu ON, khong ghi them log.
    middle=auto(300)
    require(middle['Code']=='OK' and middle['IsOn']==1
            and middle['StateChanged']==0 and middle['Changed']==0,
            'QA26 lux=300 phai giu ON (hysteresis): '+str(middle))
    require(logs()==1,'QA26 hysteresis khong duoc ghi them log')

    # 4. Sang (lux > Max): tat den va ghi dung 1 log TURN_OFF.
    bright=auto(800)
    require(bright['Code']=='OK' and bright['IsOn']==0
            and bright['StateChanged']==1 and bright['Changed']==1,
            'QA26 lux=800 phai tat den: '+str(bright))
    require(logs()==2 and scalar(c,"SELECT COUNT(*) FROM dbo.ControlLogs WHERE DeviceId=? AND Command='TURN_OFF'",light)==1,
            'QA26 TURN_OFF phai duoc ghi dung 1 lan')

    # 5. Bang nguong thi giu nguyen trang thai.
    require(auto(50)['IsOn']==1,'QA26 chuan bi ON truoc khi test bien')
    at_max=auto(500)
    require(at_max['IsOn']==1 and at_max['StateChanged']==0,
            'QA26 lux=Max khi dang ON phai giu ON: '+str(at_max))
    require(auto(800)['IsOn']==0,'QA26 chuan bi OFF truoc khi test bien')
    at_min=auto(100)
    require(at_min['IsOn']==0 and at_min['StateChanged']==0,
            'QA26 lux=Min khi dang OFF phai giu OFF: '+str(at_min))
    require(logs()==4,'QA26 chi 4 lan doi trang thai duoc ghi log')
    after_thresholds=logs()

    # 6. Moi lan AUTO phai dung reading moi nhat (chong STALE_READING).
    old=reading(c,f,28,80,str(uuid.uuid4()),None,800)['ReadingId']
    fresh=reading(c,f,28,80,str(uuid.uuid4()),None,50)['ReadingId']
    stale=one(c,"""EXEC dbo.sp_SimulateDeviceControl
        @DeviceId=?,@UserId=?,@Action='AUTO',@ReadingId=?""",light,f['user'],old)
    require(stale['Code']=='STALE_READING',
            'QA26 reading cu phai bi tu choi STALE_READING: '+str(stale))
    applied=one(c,"""EXEC dbo.sp_SimulateDeviceControl
        @DeviceId=?,@UserId=?,@Action='AUTO',@ReadingId=?""",light,f['user'],fresh)
    require(applied['Code']=='OK' and applied['IsOn']==1,
            'QA26 phai dung reading moi nhat: '+str(applied))
    require(logs()==after_thresholds+1,'QA26 reading moi nhat phai ghi dung 1 log')

    # Thieu so do anh sang (NULL) la READING_UNAVAILABLE, khong phai 0 lux.
    no_lux=auto(None)
    require(no_lux['Code']=='READING_UNAVAILABLE' and no_lux['Success']==0,
            'QA26 NULL lux phai la READING_UNAVAILABLE: '+str(no_lux))


def test_27(c):
    # P4: bao cao tuong quan on dinh moi truong vs chim ra/vao.
    # SP sp_GetEnvironmentYieldCorrelation, 1 dong = 1 nha x 1 ngay.
    # Pearson chi tinh khi co toi thieu 3 ngay co InRangePct; 2 ngay thi
    # Pearson NULL + CorrelationStrength = 'INSUFFICIENT_DATA'.
    f = fixture(c)
    dev = f['device']
    # Ngay 15/01: 3/4 so do trong nguong -> 75%; ngay 16/01: 4/4 -> 100%.
    for at, t in (('2026-01-15T09:00:00',28),('2026-01-15T10:00:00',30),
                  ('2026-01-15T11:00:00',28),('2026-01-15T12:00:00',40)):
        c.execute('INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity,RecordeAt) VALUES (?,?,80,?)',dev,t,at)
    for at, t in (('2026-01-16T09:00:00',28),('2026-01-16T10:00:00',29),
                  ('2026-01-16T11:00:00',27),('2026-01-16T12:00:00',28)):
        c.execute('INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity,RecordeAt) VALUES (?,?,80,?)',dev,t,at)
    # Chim: 15/01 IN 5 / OUT 3 (rong +2); 16/01 IN 12 / OUT 2 (rong +10).
    for direction,count,at in (('IN',5,'2026-01-15T10:00:00'),('OUT',3,'2026-01-15T11:00:00'),
                               ('IN',12,'2026-01-16T10:00:00'),('OUT',2,'2026-01-16T11:00:00')):
        require(bird(c,f,direction,count,at,event=str(uuid.uuid4()))['Code']=='OK','QA27 bird ingest')

    def report(house, zone, start, end):
        return rows(c, """EXEC dbo.sp_GetEnvironmentYieldCorrelation
            @HouseId=?,@ZoneId=?,@From=?,@To=?""", house, zone, start, end)

    def by_date(rs):
        return {str(r['ReportDate'])[:10]: r for r in rs}

    # (a) Khoang 2 ngay: Pearson phai NULL, INSUFFICIENT_DATA.
    two = by_date(report(f['house'], f['zone'], '2026-01-15', '2026-01-17'))
    require(len(two) == 2, 'QA27 khoang 2 ngay phai tra 2 dong ngay: ' + str(sorted(two)))
    d15, d16 = two['2026-01-15'], two['2026-01-16']
    require(d15['ReadingCount'] == 4 and d16['ReadingCount'] == 4,
            'QA27 moi ngay phai co 4 so do')
    require(abs(float(d15['AvgTemperature']) - 31.5) < 0.01 and abs(float(d16['AvgTemperature']) - 28.0) < 0.01,
            'QA27 AvgTemperature sai: ' + str((d15['AvgTemperature'], d16['AvgTemperature'])))
    require(float(d15['AvgHumidity']) == 80 and float(d16['AvgHumidity']) == 80,
            'QA27 AvgHumidity sai')
    require(float(d15['InRangePct']) == 75 and float(d16['InRangePct']) == 100,
            'QA27 InRangePct phai 75/100: ' + str((d15['InRangePct'], d16['InRangePct'])))
    require((d15['BirdInCount'], d15['BirdOutCount'], d15['NetMovement']) == (5, 3, 2),
            'QA27 chim ngay 15/01 sai: ' + str(d15))
    require((d16['BirdInCount'], d16['BirdOutCount'], d16['NetMovement']) == (12, 2, 10),
            'QA27 chim ngay 16/01 sai: ' + str(d16))
    require(d15['PearsonInRangeVsNet'] is None and d16['PearsonInRangeVsNet'] is None,
            'QA27 Pearson phai NULL khi chi co 2 ngay')
    require(d15['CorrelationStrength'] == 'INSUFFICIENT_DATA' and d16['CorrelationStrength'] == 'INSUFFICIENT_DATA',
            'QA27 CorrelationStrength phai INSUFFICIENT_DATA khi chi co 2 ngay')

    # (b) Them ngay 17/01: 2/4 trong nguong -> 50%; chim OUT 6 -> rong -6.
    # 3 diem (75,+2),(100,+10),(50,-6) thang hang (he so goc 0.32) nen r = 1.0.
    for at, t in (('2026-01-17T09:00:00',28),('2026-01-17T10:00:00',30),
                  ('2026-01-17T11:00:00',40),('2026-01-17T12:00:00',20)):
        c.execute('INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity,RecordeAt) VALUES (?,?,80,?)',dev,t,at)
    require(bird(c,f,'OUT',6,'2026-01-17T10:00:00',event=str(uuid.uuid4()))['Code']=='OK','QA27 bird ngay 17/01')
    three = by_date(report(f['house'], f['zone'], '2026-01-15', '2026-01-18'))
    require(len(three) == 3, 'QA27 khoang 3 ngay phai tra 3 dong ngay')
    d17 = three['2026-01-17']
    require(float(d17['InRangePct']) == 50, 'QA27 InRangePct ngay 17/01 phai 50')
    require((d17['BirdInCount'], d17['BirdOutCount'], d17['NetMovement']) == (0, 6, -6),
            'QA27 chim ngay 17/01 sai: ' + str(d17))
    for day, r in three.items():
        require(r['PearsonInRangeVsNet'] is not None and abs(float(r['PearsonInRangeVsNet']) - 1.0) < 0.001,
                'QA27 Pearson phai = 1.0 voi 3 ngay thang hang, ngay ' + day + ': ' + str(r['PearsonInRangeVsNet']))
        require(r['CorrelationStrength'] == 'STRONG_POSITIVE',
                'QA27 CorrelationStrength phai STRONG_POSITIVE, ngay ' + day)
    hours = [float(three[d]['EstimatedHoursInRange']) for d in ('2026-01-17','2026-01-15','2026-01-16')]
    require(all(0 <= h <= 24 for h in hours) and hours == sorted(hours),
            'QA27 EstimatedHoursInRange phai trong [0,24] va tang theo %: ' + str(hours))

    # (c) Khu chua cau hinh nguong: % phai NULL (khong phai 0 hay 100 gia).
    g = fixture(c, threshold=False, sensor=True)
    c.execute('INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity,RecordeAt) VALUES (?,?,80,?)',
              g['device'], 28, '2026-01-15T10:00:00')
    unc = by_date(report(g['house'], g['zone'], '2026-01-15', '2026-01-17'))
    require(len(unc) >= 1 and all(r['InRangePct'] is None for r in unc.values()),
            'QA27 khu chua cau hinh nguong phai cho InRangePct NULL')

    # (d) Khoang ngay nguoc phai THROW hoac tra khong co dong.
    try:
        bad = report(f['house'], f['zone'], '2026-01-17', '2026-01-15')
        require(len(bad) == 0, 'QA27 khoang ngay nguoc phai THROW hoac khong co dong')
    except pyodbc.Error:
        pass


def test_28(c):
    # P5: phan quyen theo nha (ManagerId) + tong quan nha.
    # Nha A: fixture (user ADMIN lam quan ly). Nha B: user STAFF lam quan ly.
    f = fixture(c)
    user_b = insert_id(c, """INSERT dbo.Users(UserName,PasswordHash,FullName,Role)
        OUTPUT inserted.UserID VALUES (?,N'TEST_ONLY',N'QA manager B','STAFF')""", "qa_" + uuid.uuid4().hex)
    house_b = insert_id(c, """INSERT dbo.SwiftletHouses(HouseName,ManagerId)
        OUTPUT inserted.HouseId VALUES (N'QA house B',?)""", user_b)
    zone_b = insert_id(c, """INSERT dbo.Zones(HouseId,ZoneName)
        OUTPUT inserted.ZoneId VALUES (?,N'QA zone B')""", house_b)
    c.execute("""INSERT dbo.EnvironmentThresholds
        (ZoneId,MinTemperature,MaxTemperature,MinHumidity,MaxHumidity)
        VALUES (?,25,33,65,95)""", zone_b)
    dev_b = insert_id(c, """INSERT dbo.Devices(ZoneId,DeviceName,DeviceType)
        OUTPUT inserted.DeviceId VALUES (?,N'QA sensor B','SENSOR')""", zone_b)
    # Nha A: 2 so do trong nguong, sau do 1 so do vuot nhiet qua SP (tao alert).
    for at, t in (('2026-01-15T09:00:00',28),('2026-01-15T10:00:00',30)):
        c.execute('INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity,RecordeAt) VALUES (?,?,80,?)', f['device'], t, at)
    breach = reading(c, f, 40, 80, str(uuid.uuid4()))
    require(breach['Code'] == 'OK' and breach['AlertCount'] == 1,
            'QA28 breach reading must create one HIGH_TEMP alert: ' + str(breach))
    # Nha B: chi so do trong nguong, khong co alert.
    for at, t in (('2026-01-15T09:00:00',28),('2026-01-15T10:00:00',29)):
        c.execute('INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity,RecordeAt) VALUES (?,?,80,?)', dev_b, t, at)

    def dashboard(zone=None, house=None, manager=None):
        return rows(c, """EXEC dbo.sp_GetZoneDashboard
            @ZoneId=?,@HouseId=?,@ManagerId=?""", zone, house, manager)

    def overview(manager=None):
        return rows(c, "EXEC dbo.sp_GetHouseOverview @ManagerId=?", manager)

    # (a) Dashboard: loc theo HouseId va ManagerId; cot HouseId phai co.
    only_a = dashboard(house=f['house'])
    require(len(only_a) == 1 and only_a[0]['HouseId'] == f['house']
            and only_a[0]['ZoneId'] == f['zone'],
            'QA28 dashboard @HouseId=A must return only zone A')
    require(only_a[0]['EnvironmentStatus'] == 'WARNING',
            'QA28 zone A must be WARNING (latest reading 40C): ' + str(only_a[0]))
    only_b = dashboard(house=house_b)
    require(len(only_b) == 1 and only_b[0]['HouseId'] == house_b,
            'QA28 dashboard @HouseId=B must return only zone B')
    require(only_b[0]['EnvironmentStatus'] == 'NORMAL',
            'QA28 zone B must be NORMAL')
    mgr_b = dashboard(manager=user_b)
    require(len(mgr_b) == 1 and mgr_b[0]['HouseId'] == house_b,
            'QA28 dashboard @ManagerId=B must return only house B zones')
    mgr_a = dashboard(manager=f['user'])
    require(len(mgr_a) == 1 and mgr_a[0]['HouseId'] == f['house'],
            'QA28 dashboard @ManagerId=A must return only house A zones')

    # (b) Overview: 2 nha; A WARNING (1 khu vuot + 1 alert mo), B NORMAL.
    all_houses = {r['HouseId']: r for r in overview()}
    require(len(all_houses) == 2, 'QA28 overview must return 2 houses')
    row_a, row_b = all_houses[f['house']], all_houses[house_b]
    require(row_a['ManagerName'] is not None and row_b['ManagerName'] == 'QA manager B',
            'QA28 overview ManagerName wrong')
    require((row_a['ZoneCount'], row_a['DeviceCount'], row_a['OpenAlertCount'],
             row_a['WarningZoneCount'], row_a['OverallStatus']) == (1, 1, 1, 1, 'WARNING'),
            'QA28 overview house A wrong: ' + str(row_a))
    require((row_b['ZoneCount'], row_b['DeviceCount'], row_b['OpenAlertCount'],
             row_b['WarningZoneCount'], row_b['OverallStatus']) == (1, 1, 0, 0, 'NORMAL'),
            'QA28 overview house B wrong: ' + str(row_b))

    # (c) Overview theo ManagerId=B: chi 1 dong, dung nha B.
    only_b_over = overview(user_b)
    require(len(only_b_over) == 1 and only_b_over[0]['HouseId'] == house_b,
            'QA28 overview @ManagerId=B must return only house B')

    # (d) Tham so khong hop le phai THROW.
    for sql, args in (
        ("EXEC dbo.sp_GetZoneDashboard @ZoneId=?,@HouseId=?,@ManagerId=?", (None, -1, None)),
        ("EXEC dbo.sp_GetZoneDashboard @ZoneId=?,@HouseId=?,@ManagerId=?", (None, None, 0)),
        ("EXEC dbo.sp_GetHouseOverview @ManagerId=?", (0,)),
    ):
        threw = False
        try:
            rows(c, sql, *args)
        except Exception:
            threw = True
        require(threw, 'QA28 invalid params must THROW: ' + sql + ' ' + str(args))


def test_29(c):
    # P6: tim kiem phia server — LIKE co escape ky tu dac biet + ket hop phan quyen STAFF.
    # Cung mau SQL ma route list dung (list_entity / alerts / controls).
    f = fixture(c)
    user_b = insert_id(c, """INSERT dbo.Users(UserName,PasswordHash,FullName,Role)
        OUTPUT inserted.UserID VALUES (?,N'TEST_ONLY',N'QA manager B','STAFF')""", "qa_" + uuid.uuid4().hex)
    house_b = insert_id(c, """INSERT dbo.SwiftletHouses(HouseName,ManagerId)
        OUTPUT inserted.HouseId VALUES (N'QA Tim Kiem house B',?)""", user_b)
    zone_b1 = insert_id(c, """INSERT dbo.Zones(HouseId,ZoneName)
        OUTPUT inserted.ZoneId VALUES (?,N'QA Tim Kiem Alpha')""", house_b)
    zone_pct = insert_id(c, """INSERT dbo.Zones(HouseId,ZoneName)
        OUTPUT inserted.ZoneId VALUES (?,N'QA 100% Zone')""", house_b)
    zone_us = insert_id(c, """INSERT dbo.Zones(HouseId,ZoneName)
        OUTPUT inserted.ZoneId VALUES (?,N'QA Zone_X')""", house_b)
    zone_sp = insert_id(c, """INSERT dbo.Zones(HouseId,ZoneName)
        OUTPUT inserted.ZoneId VALUES (?,N'QA Zone X')""", house_b)
    zone_a2 = insert_id(c, """INSERT dbo.Zones(HouseId,ZoneName)
        OUTPUT inserted.ZoneId VALUES (?,N'QA Tim Kiem Gamma')""", f['house'])
    zone_off = insert_id(c, """INSERT dbo.Zones(HouseId,ZoneName,Status)
        OUTPUT inserted.ZoneId VALUES (?,N'QA Tim Kiem Nghi',N'INACTIVE')""", f['house'])
    dev_b = insert_id(c, """INSERT dbo.Devices(ZoneId,DeviceName,DeviceType)
        OUTPUT inserted.DeviceId VALUES (?,N'QA Tim Kiem sensor','SENSOR')""", zone_b1)
    # 1 so do de co ReadingId cho bang Alerts (FK ReadingId NOT NULL).
    reading_id = insert_id(c, """INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity,RecordeAt)
        OUTPUT inserted.ReadingId VALUES (?,?,80,'2026-01-15T09:00:00')""", f['device'], 28)
    c.execute("""INSERT dbo.Alerts(ZoneId,ReadingId,AlertType,Message,Status)
        VALUES (?,?,N'HIGH_TEMP',N'QA canh bao TIM KIEM mot',N'PENDING')""", zone_a2, reading_id)
    c.execute("""INSERT dbo.Alerts(ZoneId,ReadingId,AlertType,Message,Status)
        VALUES (?,?,N'LOW_HUMIDITY',N'QA canh bao khac',N'PENDING')""", zone_a2, reading_id)

    def zone_ids(sql, *args):
        return {r['ZoneId'] for r in rows(c, sql, *args)}

    # (a) Tim theo ten: 'Tim Kiem' tra ve dung 3 khu (Alpha, Gamma, Nghi).
    found = zone_ids("SELECT ZoneId FROM dbo.Zones WHERE ZoneName LIKE ?", "%Tim Kiem%")
    require(found == {zone_b1, zone_a2, zone_off},
            'QA29 zone search Tim Kiem wrong: ' + str(found))
    # (b) Escape %: pattern %100[%]% chi lay khu 'QA 100% Zone'.
    found = zone_ids("SELECT ZoneId FROM dbo.Zones WHERE ZoneName LIKE ?", "%100[%]%")
    require(found == {zone_pct}, 'QA29 escaped % must match only the percent zone: ' + str(found))
    # (c) Escape _: pattern %Zone[_]X% chi lay 'QA Zone_X', khong lay 'QA Zone X'.
    found = zone_ids("SELECT ZoneId FROM dbo.Zones WHERE ZoneName LIKE ?", "%Zone[_]X%")
    require(found == {zone_us}, 'QA29 escaped _ must match only the underscore zone: ' + str(found))
    # (d) Tim + phan quyen STAFF: quan ly B chi thay khu cua nha B; quan ly A chi thay khu cua nha A.
    scoped_b = zone_ids("""SELECT ZoneId FROM dbo.Zones WHERE ZoneName LIKE ?
        AND HouseId IN (SELECT HouseId FROM dbo.SwiftletHouses WHERE ManagerId=?)""", "%Tim Kiem%", user_b)
    require(scoped_b == {zone_b1}, 'QA29 STAFF B search must return only house B zones: ' + str(scoped_b))
    scoped_a = zone_ids("""SELECT ZoneId FROM dbo.Zones WHERE ZoneName LIKE ?
        AND HouseId IN (SELECT HouseId FROM dbo.SwiftletHouses WHERE ManagerId=?)""", "%Tim Kiem%", f['user'])
    require(scoped_a == {zone_a2, zone_off}, 'QA29 STAFF A search must return only house A zones: ' + str(scoped_a))
    # (e) Tim + loc Status: ACTIVE loai khu INACTIVE.
    found = zone_ids("SELECT ZoneId FROM dbo.Zones WHERE ZoneName LIKE ? AND Status=?", "%Tim Kiem%", "ACTIVE")
    require(found == {zone_b1, zone_a2}, 'QA29 search + ACTIVE must exclude INACTIVE zone: ' + str(found))
    # (f) Tim canh bao theo noi dung: 'TIM KIEM' 1 dong, 'canh bao' 2 dong.
    msgs = rows(c, "SELECT AlertId FROM dbo.Alerts WHERE Message LIKE ?", "%TIM KIEM%")
    require(len(msgs) == 1, 'QA29 alert search TIM KIEM must return 1 row')
    msgs = rows(c, "SELECT AlertId FROM dbo.Alerts WHERE Message LIKE ?", "%canh bao%")
    require(len(msgs) == 2, 'QA29 alert search canh bao must return 2 rows')
    # (g) Tim thiet bi theo ten: 'Tim Kiem' chi lay sensor cua nha B.
    devs = rows(c, "SELECT DeviceId FROM dbo.Devices WHERE DeviceName LIKE ?", "%Tim Kiem%")
    require(len(devs) == 1 and devs[0]['DeviceId'] == dev_b,
            'QA29 device search must return only the B sensor: ' + str(devs))


def test_30(c):
    # P7 DB03: SP CURSOR kiem toan cam bien theo khu (sp_AuditZoneSensorsWithCursor).
    f = fixture(c)
    user_b = insert_id(c, """INSERT dbo.Users(UserName,PasswordHash,FullName,Role)
        OUTPUT inserted.UserID VALUES (?,N'TEST_ONLY',N'QA manager B','STAFF')""", "qa_" + uuid.uuid4().hex)
    house_b = insert_id(c, """INSERT dbo.SwiftletHouses(HouseName,ManagerId)
        OUTPUT inserted.HouseId VALUES (N'QA house B',?)""", user_b)
    zone_b = insert_id(c, """INSERT dbo.Zones(HouseId,ZoneName)
        OUTPUT inserted.ZoneId VALUES (?,N'QA zone B')""", house_b)
    c.execute("""INSERT dbo.EnvironmentThresholds
        (ZoneId,MinTemperature,MaxTemperature,MinHumidity,MaxHumidity)
        VALUES (?,25,33,65,95)""", zone_b)
    dev_b = insert_id(c, """INSERT dbo.Devices(ZoneId,DeviceName,DeviceType)
        OUTPUT inserted.DeviceId VALUES (?,N'QA sensor B','SENSOR')""", zone_b)

    def audit(house=None, manager=None):
        return rows(c, "EXEC dbo.sp_AuditZoneSensorsWithCursor @HouseId=?,@ManagerId=?",
                    house, manager)

    # (a) Khu A: 1 so do trong nguong -> 1 dong NORMAL, khong co alert.
    c.execute('INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity,RecordeAt) VALUES (?,?,80,?)', f['device'], 28, '2026-01-15T09:00:00')
    rows_a = audit(f['house'], None)
    require(len(rows_a) == 1 and rows_a[0]['ZoneId'] == f['zone']
            and rows_a[0]['AuditStatus'] == 'NORMAL',
            'QA30 zone A in range must be NORMAL: ' + str(rows_a))
    require(len(rows(c, "SELECT AlertId FROM dbo.Alerts WHERE ZoneId=?", f['zone'])) == 0,
            'QA30 zone A must have no alert')

    # (b) Khu B: so do vuot nhiet 40C -> 1 dong WARNING + 1 alert HIGH_TEMP PENDING.
    c.execute('INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity,RecordeAt) VALUES (?,?,80,?)', dev_b, 40, '2026-01-15T09:00:00')
    rows_b = audit(house_b, None)
    require(len(rows_b) == 1 and rows_b[0]['ZoneId'] == zone_b
            and rows_b[0]['AuditStatus'] == 'WARNING',
            'QA30 zone B breach must be WARNING: ' + str(rows_b))
    alerts = rows(c, "SELECT AlertId,AlertType,Status FROM dbo.Alerts WHERE ZoneId=?", zone_b)
    require(len(alerts) == 1 and alerts[0]['AlertType'] == 'HIGH_TEMP'
            and alerts[0]['Status'] == 'PENDING',
            'QA30 breach must create one HIGH_TEMP PENDING alert: ' + str(alerts))

    # (c) Chay lai -> khong tao alert trung (dedup PENDING).
    audit(house_b, None)
    require(len(rows(c, "SELECT AlertId FROM dbo.Alerts WHERE ZoneId=?", zone_b)) == 1,
            'QA30 cursor must not duplicate the PENDING alert on re-run')

    # (d) Alert da ACKNOWLEDGED -> chay lai van khong tao moi (dedup nhu sp_InsertSensorReading).
    c.execute("UPDATE dbo.Alerts SET Status='ACKNOWLEDGED' WHERE ZoneId=?", zone_b)
    audit(house_b, None)
    require(len(rows(c, "SELECT AlertId FROM dbo.Alerts WHERE ZoneId=?", zone_b)) == 1,
            'QA30 cursor must not duplicate the ACKNOWLEDGED alert on re-run')

    # (e) Khu khong co so do -> NO_DATA.
    zone_c = insert_id(c, """INSERT dbo.Zones(HouseId,ZoneName)
        OUTPUT inserted.ZoneId VALUES (?,N'QA zone no data')""", f['house'])
    c.execute("""INSERT dbo.EnvironmentThresholds
        (ZoneId,MinTemperature,MaxTemperature,MinHumidity,MaxHumidity)
        VALUES (?,25,33,65,95)""", zone_c)
    rows_a2 = audit(f['house'], None)
    by_zone = {r['ZoneId']: r for r in rows_a2}
    require(len(rows_a2) == 2 and by_zone[f['zone']]['AuditStatus'] == 'NORMAL'
            and by_zone[zone_c]['AuditStatus'] == 'NO_DATA',
            'QA30 house A must return NORMAL + NO_DATA rows: ' + str(rows_a2))

    # (f) Phan quyen theo ManagerId: B chi thay khu B, A chi thay cac khu nha A.
    rows_mgr_b = audit(None, user_b)
    require({r['ZoneId'] for r in rows_mgr_b} == {zone_b},
            'QA30 @ManagerId=B must return only house B zones: ' + str(rows_mgr_b))
    rows_mgr_a = audit(None, f['user'])
    require({r['ZoneId'] for r in rows_mgr_a} == {f['zone'], zone_c},
            'QA30 @ManagerId=A must return only house A zones: ' + str(rows_mgr_a))


def test_31(c):
    # P7 DB07: VIEW so do moi nhat theo khu + TRIGGER bao ve lich su canh bao.
    f = fixture(c)
    # (a) View: khu chua co so do -> 1 dong, cac cot so do NULL.
    v = rows(c, "SELECT * FROM dbo.vw_ZoneLatestReading WHERE ZoneId=?", f['zone'])
    require(len(v) == 1 and v[0]['ZoneName'] == 'QA isolated zone'
            and v[0]['ReadingId'] is None and v[0]['Temperature'] is None,
            'QA31 view must return the zone with NULL reading: ' + str(v))
    # (b) 2 so do -> view tra so do moi nhat (RecordeAt DESC, ReadingId DESC).
    c.execute('INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity,RecordeAt) VALUES (?,?,80,?)', f['device'], 28, '2026-01-15T09:00:00')
    c.execute('INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity,RecordeAt) VALUES (?,?,80,?)', f['device'], 30, '2026-01-15T10:00:00')
    v = rows(c, "SELECT * FROM dbo.vw_ZoneLatestReading WHERE ZoneId=?", f['zone'])
    require(len(v) == 1 and v[0]['Temperature'] == 30,
            'QA31 view must return the latest reading (30C): ' + str(v))
    # (c) Trigger: DELETE FROM dbo.Alerts phai loi 50001, dong van con.
    # Luu y: trigger chay voi XACT_ABORT ON mac dinh nen THROW se lam
    # transaction hien tai doomed (XACT_STATE=-1) va mat du lieu chua commit;
    # vi vay phan nay chay tren connection rieng (autocommit) voi du lieu
    # da commit, de kiem tra duoc dong van con sau khi DELETE bi chan.
    conn2 = pyodbc.connect(os.getenv('QA_CONN_STR'), autocommit=True, timeout=20)
    f2 = None
    reading2 = None
    alert2 = None
    try:
        cur2 = conn2.cursor()
        f2 = fixture(cur2)
        reading2 = insert_id(cur2, """INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity,RecordeAt)
            OUTPUT inserted.ReadingId VALUES (?,?,80,'2026-01-15T09:00:00')""", f2['device'], 28)
        alert2 = insert_id(cur2, """INSERT dbo.Alerts(ZoneId,ReadingId,AlertType,Message,Status)
            OUTPUT inserted.AlertId VALUES (?,?,N'HIGH_TEMP',N'QA trigger test',N'PENDING')""", f2['zone'], reading2)
        threw = False
        err_text = ''
        try:
            cur2.execute("DELETE FROM dbo.Alerts WHERE AlertId=?", alert2)
        except Exception as exc:
            threw = True
            err_text = str(exc)
        require(threw and '50001' in err_text,
                'QA31 DELETE FROM dbo.Alerts must fail with error 50001 (trg_Alerts_BlockDelete): ' + err_text)
        left = rows(cur2, "SELECT AlertId FROM dbo.Alerts WHERE AlertId=?", alert2)
        require(len(left) == 1, 'QA31 alert must still exist after blocked DELETE')
    finally:
        # Don dep: chi xoa duoc alert khi trigger tam tat; bat lai trigger
        # trong moi truong hop (best-effort, khong lam sai ket qua test).
        try:
            cur2 = conn2.cursor()
            cur2.execute("DISABLE TRIGGER dbo.trg_Alerts_BlockDelete ON dbo.Alerts;")
            try:
                if alert2 is not None:
                    cur2.execute("DELETE FROM dbo.Alerts WHERE AlertId=?", alert2)
                if reading2 is not None:
                    cur2.execute("DELETE FROM dbo.SensorReadings WHERE ReadingId=?", reading2)
                if f2 is not None:
                    cur2.execute("DELETE FROM dbo.Devices WHERE DeviceId=?", f2['device'])
                    cur2.execute("DELETE FROM dbo.Zones WHERE ZoneId=?", f2['zone'])
                    cur2.execute("DELETE FROM dbo.SwiftletHouses WHERE HouseId=?", f2['house'])
                    cur2.execute("DELETE FROM dbo.Users WHERE UserID=?", f2['user'])
            except Exception:
                pass
            try:
                cur2.execute("ENABLE TRIGGER dbo.trg_Alerts_BlockDelete ON dbo.Alerts;")
            except Exception:
                pass
        except Exception:
            pass
        finally:
            conn2.close()


def test_32(c):
    # P7 DB05: demo Deadlock — tu deploy setup.sql + 05_deadlock.sql tren
    # connection rieng (autocommit) vi SP deadlock yeu cau @@TRANCOUNT=0,
    # chay T1/T2 solo @Fix=1, roi don sach. Deadlock that (loi 1205) can 2
    # session nen la QA33 MANUAL.
    # Ghi chu (theo Copilot + thuc te CI): ROLLBACK sau deploy se huy DDL
    # (bang sc_isolation.TaiKhoan bien mat, loi 208 "Invalid object name")
    # nen phai COMMIT de DDL ton tai, roi kiem tra object day du truoc khi
    # chay fixture. Khong dung sp_Fixture (guard 52603) — reset truc tiep
    # bang SQL; muc dich cua QA32 la deadlock T1/T2.
    root = Path(__file__).resolve().parents[1]

    def run_noresult(cur, sql, *args):
        # Chi DELETE/INSERT, khong tra result set: rows() doi
        # cursor.description nen se loi TypeError 'NoneType'.
        cur.execute(sql, *args)
        while True:
            if cur.description:
                cur.fetchall()
            if not cur.nextset():
                break

    conn2 = pyodbc.connect(os.getenv('QA_CONN_STR'), autocommit=True, timeout=20)
    # Tren CI (Driver 18/Linux) connection vua mo da co @@TRANCOUNT=1
    # (giao tac thua ke tu luc connect, truoc moi cau lenh) — ep lai
    # autocommit bang attribute roi ROLLBACK ngay de dong no, truoc deploy.
    conn2.autocommit = True
    try:
        cur2 = conn2.cursor()
        run_noresult(cur2, "WHILE @@TRANCOUNT > 0 ROLLBACK;")
        def diag(label):
            # In so lieu that cua session len log CI thay vi doan.
            # @@OPTIONS & 2 = IMPLICIT_TRANSACTIONS bat (1) hay tat (0).
            try:
                d = one(cur2, "SELECT @@TRANCOUNT AS tc, (@@OPTIONS & 2) AS impl, @@SPID AS spid")
                print("QA32 DIAG %s: tc=%s impl=%s spid=%s pyodbc_autocommit=%s" % (
                    label, d['tc'], d['impl'], d['spid'], conn2.autocommit))
            except Exception as e:
                print("QA32 DIAG %s: ERROR %s" % (label, e))
        diag("after_connect")
        # Tren CI (ODBC Driver 18/Linux) IMPLICIT_TRANSACTIONS co the bat,
        # khien moi SELECT tu mo giao tac — pre-check SELECT @@TRANCOUNT
        # tu lam @@TRANCOUNT=1. Tat no ngay khi mo connection.
        run_noresult(cur2, "SET IMPLICIT_TRANSACTIONS OFF;")
        for name in ('database/isolation_demos/setup.sql',
                     'database/isolation_demos/05_deadlock.sql'):
            text2 = (root / name).read_text(encoding='utf-8-sig')
            text2 = re.sub(r'(?im)^\s*USE\s+(?:\[SwiftletCare\]|SwiftletCare)\s*;\s*$', '', text2)
            for chunk in re.split(r'(?im)^\s*GO\s*(?:--[^\n]*)?$', text2):
                if chunk.strip():
                    cur2.execute(chunk)
                    while True:
                        if cur2.description:
                            cur2.fetchall()
                        if not cur2.nextset():
                            break
        # Hoan tat deploy: COMMIT de DDL ton tai, @@TRANCOUNT ve 0.
        # (ROLLBACK se huy bang vua deploy.)
        run_noresult(cur2, "WHILE @@TRANCOUNT > 0 COMMIT;")
        diag("after_deploy_commit")
        # Kiem tra object da deploy day du chua — fail som neu thieu.
        object_check = one(cur2, """
            SELECT
                OBJECT_ID(N'sc_isolation.TaiKhoan', N'U') AS TableId,
                OBJECT_ID(N'sc_isolation.sp_Fixture', N'P') AS FixtureId,
                OBJECT_ID(N'sc_isolation.sp_deadlock_T1', N'P') AS T1Id,
                OBJECT_ID(N'sc_isolation.sp_deadlock_T2', N'P') AS T2Id
        """)
        require(
            all(object_check[name] is not None
                for name in ('TableId', 'FixtureId', 'T1Id', 'T2Id')),
            "QA32 isolation setup incomplete: " + str(object_check),
        )
        tag = 'qa_dl_' + uuid.uuid4().hex[:16]
        # Reset fixture truc tiep bang SQL.
        run_noresult(cur2,
                     "DELETE FROM sc_isolation.TaiKhoan WHERE RunTag=?; "
                     "INSERT sc_isolation.TaiKhoan(RunTag,matk,tentk,sotien) "
                     "VALUES(?,1,N'SC_ISOLATION_FIXTURE_V1',1000),"
                     "(?,2,N'SC_ISOLATION_FIXTURE_V1',2000);",
                     tag, tag, tag)
        diag("after_fixture_reset")
        # Dam bao khong con giao tac mo truoc khi chay T1/T2. COMMIT ngay
        # truoc pre-check (khong phai chi sau deploy): fixture reset
        # DELETE+INSERT cung mo giao tac neu autocommit khong tac dung
        # (ODBC Driver 18), va giao tac do con mo toi luc pre-check.
        # Commit bang ca pyodbc conn.commit() (cap ODBC) lan SQL COMMIT,
        # vi chi SQL COMMIT khong du tren Driver 18/Linux.
        try:
            conn2.commit()
        except Exception:
            pass
        run_noresult(cur2, "WHILE @@TRANCOUNT > 0 COMMIT;")
        run_noresult(cur2, "SET IMPLICIT_TRANSACTIONS OFF;")
        diag("before_precheck")
        tc = scalar(cur2, "SELECT @@TRANCOUNT")
        require(tc == 0, 'QA32 pre-check: @@TRANCOUNT=%s (must be 0)' % (tc,))
        r1 = one(cur2, "EXEC sc_isolation.sp_deadlock_T1 @RunTag=?,@Fix=1", tag)
        require(r1['Result'] == 'T1_SUCCESS',
                'QA32 deadlock T1 solo @Fix=1 must succeed: ' + str(r1))
        r2 = one(cur2, "EXEC sc_isolation.sp_deadlock_T2 @RunTag=?,@Fix=1", tag)
        require(r2['Result'] == 'T2_SUCCESS',
                'QA32 deadlock T2 solo @Fix=1 must succeed: ' + str(r2))
        # Don fixture; giu lai object de debug neu can (khong DROP SCHEMA).
        run_noresult(cur2,
                     "DELETE FROM sc_isolation.TaiKhoan WHERE RunTag=?;", tag)
    finally:
        try:
            cur2 = conn2.cursor()
            # Chi don cac dong fixture con sot (qa_dl_%), giu object.
            run_noresult(cur2, "DELETE FROM sc_isolation.TaiKhoan WHERE RunTag LIKE N'qa_dl_%';")
        except Exception:
            pass
        finally:
            conn2.close()

def test_34(c):
    # P8: retention - gom so do cu theo gio/ngay, xoa raw, chay lai idempotent.
    f = fixture(c)
    # (a) 2 so do cu (100 ngay truoc, cung gio, cung lenh INSERT de cung timestamp)
    # + 1 so do moi.
    c.execute(
        "INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity,CO2Ppm,LightLux,RecordeAt)"
        " VALUES (?,28,80,400,1000,DATEADD(DAY,-100,SYSDATETIME())),"
        " (?,30,84,600,2000,DATEADD(DAY,-100,SYSDATETIME()))",
        f['device'], f['device'])
    c.execute(
        "INSERT dbo.SensorReadings(DeviceId,Temperature,Humidity,CO2Ppm,LightLux,RecordeAt)"
        " VALUES (?,28,80,400,1000,SYSDATETIME())",
        f['device'])
    # (b) Chay SP retention (giu 90 ngay).
    res = rows(c, "EXEC dbo.sp_AggregateSensorReadings @RetentionDays=?", 90)
    require(len(res) == 1 and res[0]['HourlyRowsAdded'] == 1
            and res[0]['DailyRowsAdded'] == 1 and res[0]['RawRowsDeleted'] == 2,
            'QA34 retention must aggregate 1 hourly + 1 daily row and delete 2 raw rows: ' + str(res))
    # (c) Bang tong hop co dung gia tri.
    h = rows(c, "SELECT * FROM dbo.SensorReadingsHourly WHERE DeviceId=?", f['device'])
    require(len(h) == 1 and h[0]['ReadingCount'] == 2
            and float(h[0]['AvgTemperature']) == 29.0
            and float(h[0]['AvgHumidity']) == 82.0
            and float(h[0]['AvgCO2Ppm']) == 500.0
            and float(h[0]['AvgLightLux']) == 1500.0,
            'QA34 hourly aggregate values wrong: ' + str(h))
    d = rows(c, "SELECT * FROM dbo.SensorReadingsDaily WHERE DeviceId=?", f['device'])
    require(len(d) == 1 and d[0]['ReadingCount'] == 2
            and float(d[0]['AvgTemperature']) == 29.0,
            'QA34 daily aggregate values wrong: ' + str(d))
    # (d) So do cu da xoa, so do moi con nguyen.
    require(len(rows(c, "SELECT ReadingId FROM dbo.SensorReadings WHERE DeviceId=? AND RecordeAt < DATEADD(DAY,-90,SYSDATETIME())", f['device'])) == 0,
            'QA34 old raw readings must be deleted')
    require(len(rows(c, "SELECT ReadingId FROM dbo.SensorReadings WHERE DeviceId=? AND RecordeAt >= DATEADD(DAY,-90,SYSDATETIME())", f['device'])) == 1,
            'QA34 recent raw reading must survive')
    # (e) Chay lai -> 0/0/0 (idempotent).
    res2 = rows(c, "EXEC dbo.sp_AggregateSensorReadings @RetentionDays=?", 90)
    require(len(res2) == 1 and res2[0]['HourlyRowsAdded'] == 0
            and res2[0]['DailyRowsAdded'] == 0 and res2[0]['RawRowsDeleted'] == 0,
            'QA34 retention re-run must be a no-op: ' + str(res2))


AUTOMATED={
    1:test_01,2:test_02,3:test_03,4:test_04,5:test_05,6:test_06,
    7:test_07,8:test_08,9:test_09,10:test_10,11:test_11,12:test_12,
    13:test_13,14:test_14,15:test_15,16:test_16,17:test_17,18:test_18,
    19:test_19,
    23:test_23,25:test_25,26:test_26,27:test_27,28:test_28,29:test_29,30:test_30,31:test_31,32:test_32,34:test_34,
}
MANUAL={
    20:'Use separate STAFF/ADMIN/Ingest logins; never simulate permissions with an admin connection',
    21:'Two simultaneous SQL sessions must race to ACK a committed QA incident',
    22:'Two independent sessions must demonstrate stale RowVer (CONCURRENCY_CONFLICT)',
    24:'Requires live simulator -> API -> database -> UI and screenshots/HTTP outcomes',
    33:'Two SSMS sessions run sp_deadlock_T1/T2 with @Fix=0 (one session gets error 1205), then @Fix=1 (both succeed); see database/isolation_demos/05_deadlock.sql',
}


def main():
    p=argparse.ArgumentParser(description='TV4 SQL QA (29 automated + 5 NOT TESTED/manual)')
    p.add_argument('--strict',action='store_true',help='non-zero if any NOT TESTED')
    args=p.parse_args()
    connection_string=os.getenv('QA_CONN_STR')
    if not connection_string:
        print('Set QA_CONN_STR to a SQL Server ODBC connection string to your *_QA or *_Test database.',file=sys.stderr)
        return 2
    summary=Counter()
    print('TV4 QA | started at',datetime.now().isoformat(timespec='seconds'))
    try:
        guard=pyodbc.connect(connection_string,autocommit=False,timeout=10)
        try:
            db=scalar(guard.cursor(),'SELECT DB_NAME()')
            if not db.lower().endswith(('_qa','_test')):
                raise ValueError('Refusing to run on '+db+'; use a separate *_QA or *_Test database')
            print('Database:',db,'| code tests use per-test ROLLBACK')
        finally:
            guard.rollback()
            guard.close()
    except Exception as e:
        print('PREFLIGHT FAIL:',type(e).__name__,e,file=sys.stderr)
        return 2
    for number in range(1,35):
        name=f'QA{number:02d}'
        if number in MANUAL:
            summary['NOT TESTED']+=1
            print(name,'NOT TESTED —',MANUAL[number]); continue
        conn=None
        try:
            conn=pyodbc.connect(connection_string,autocommit=False,timeout=20)
            cur=conn.cursor()
            cur.execute('SET XACT_ABORT OFF; SET NOCOUNT ON; SET LOCK_TIMEOUT 15000;')
            AUTOMATED[number](cur)
            summary['PASS']+=1
            print(name,'PASS')
        except Exception as e:
            summary['FAIL']+=1
            print(name,'FAIL —',type(e).__name__,str(e).replace('\n',' ')[:400])
        finally:
            if conn is not None:
                try:
                    conn.rollback()
                finally:
                    conn.close()
    print(f"TOTAL: PASS={summary['PASS']} FAIL={summary['FAIL']} NOT TESTED={summary['NOT TESTED']}")
    print('This is code-prepared QA; actual PASS is only established by running in your environment.')
    if summary['FAIL']:
        return 1
    if args.strict and summary['NOT TESTED']:
        return 2
    return 0


if __name__=='__main__':
    sys.exit(main())
