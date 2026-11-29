-- P8: ra lai index cho truy van bao cao (ket qua index review).
-- Phat hien: IX_Readings_Device_Time chi INCLUDE (Temperature, Humidity).
-- Bao cao tuong quan (sp_GetEnvironmentYieldCorrelation, QA27) tinh AVG(CO2Ppm)
-- va AVG(LightLux) tren khoang ngay rong (toi da 366 ngay) nen phai lookup
-- lai bang goc cho moi dong. Mo rong INCLUDE them CO2Ppm, LightLux de truy
-- van chay hoan toan tren index (covering).
-- Key, thu tu, unique, filter giu nguyen; QA23 (scripts/qa_tests.sql) da
-- cap nhat ky vong INCLUDE moi: 'CO2Ppm,Humidity,LightLux,Temperature'.
-- Cac index bao cao khac da du (QA23 PASS 4/4): IX_Alerts_Zone_Status,
-- IX_AlertActions_Alert_Time, UX_Readings_Device_Event, IX_Birds_House_Time,
-- IX_SystemEvents_House_Time. Khong them index moi.
-- Deploy: file nay deploy CUOI trong scripts/qa_prepare_db.py (sau p8_retention.sql).
-- Tren database da deploy (main): chay file nay mot lan bang tay (DROP + CREATE
-- lai index, co khoa ngan tren bang SensorReadings trong luc chay).

IF EXISTS (
    SELECT 1 FROM sys.indexes
    WHERE name = 'IX_Readings_Device_Time'
      AND object_id = OBJECT_ID('dbo.SensorReadings')
)
    DROP INDEX IX_Readings_Device_Time ON dbo.SensorReadings;
GO

CREATE INDEX IX_Readings_Device_Time
ON dbo.SensorReadings(DeviceId, RecordeAt DESC, ReadingId DESC)
INCLUDE (Temperature, Humidity, CO2Ppm, LightLux);
GO
