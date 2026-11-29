USE SwiftletCare;
GO
-- P7 (DB07): VIEW một dòng cho mỗi khu vực với số đo mới nhất.
-- Khu vực chưa có số đo vẫn xuất hiện, các cột số đo là NULL.
-- Deploy sau database/application_extension.sql: các cột CO2Ppm/LightLux
-- của SensorReadings được thêm ở đó, mà CREATE VIEW kiểm tra cột ngay lúc tạo
-- nên đặt VIEW trong alter_table.sql (chạy trước) sẽ lỗi 207.
CREATE OR ALTER VIEW dbo.vw_ZoneLatestReading
AS
SELECT
    z.ZoneId,
    z.ZoneName,
    z.HouseId,
    h.HouseName,
    r.ReadingId,
    r.Temperature,
    r.Humidity,
    r.CO2Ppm,
    r.LightLux,
    r.RecordeAt
FROM dbo.Zones z
INNER JOIN dbo.SwiftletHouses h
    ON h.HouseId = z.HouseId
OUTER APPLY (
    SELECT TOP (1)
        sr.ReadingId,
        sr.Temperature,
        sr.Humidity,
        sr.CO2Ppm,
        sr.LightLux,
        sr.RecordeAt
    FROM dbo.SensorReadings sr
    INNER JOIN dbo.Devices d
        ON d.DeviceId = sr.DeviceId
    WHERE d.ZoneId = z.ZoneId
      AND d.DeviceType = 'SENSOR'
      AND d.Status = 'ACTIVE'
    ORDER BY sr.RecordeAt DESC, sr.ReadingId DESC
) r;
GO

-- P7 (DB07): chặn xóa lịch sử cảnh báo. Alerts là lịch sử kiểm toán, không được xóa tay.
-- App chỉ đổi Status của alert, không bao giờ DELETE nên trigger không ảnh hưởng luồng app.
CREATE OR ALTER TRIGGER dbo.trg_Alerts_BlockDelete
ON dbo.Alerts
INSTEAD OF DELETE
AS
BEGIN
    SET NOCOUNT ON;
    THROW 50001, N'Alerts là lịch sử kiểm toán, không được xóa.', 1;
END;
GO
