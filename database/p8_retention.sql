-- P8: luu tru so do cam bien (retention).
-- Giu so do raw N ngay (mac dinh 90), gom so do cu hon thanh bang tong hop
-- theo gio va theo ngay, roi xoa raw. Chay bang tay, khong co scheduler cho
-- do an (co the chay dinh ky bang SQL Server Agent hoac Task Scheduler).
-- Chay: EXEC dbo.sp_AggregateSensorReadings @RetentionDays = 90;
-- Chay lai an toan (idempotent): chi gom bucket chua co, chi xoa raw chua gom.
-- Han che: so do cu den muon (backfill) sau khi bucket da gom thi khong duoc
-- gom lai; muon gom lai thi xoa dong tong hop cua bucket do roi chay lai SP.
-- Quyen: ADMIN only (SP xoa du lieu raw) - xem database/security.sql.
-- Deploy: file nay deploy CUOI trong scripts/qa_prepare_db.py (sau p7_view_trigger.sql).

IF OBJECT_ID('dbo.SensorReadingsHourly', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.SensorReadingsHourly (
        DeviceId INT NOT NULL,
        HourBucket DATETIME2 NOT NULL,
        ReadingCount INT NOT NULL,
        AvgTemperature DECIMAL(5,2) NULL,
        MinTemperature DECIMAL(5,2) NULL,
        MaxTemperature DECIMAL(5,2) NULL,
        AvgHumidity DECIMAL(5,2) NULL,
        MinHumidity DECIMAL(5,2) NULL,
        MaxHumidity DECIMAL(5,2) NULL,
        AvgCO2Ppm DECIMAL(8,2) NULL,
        AvgLightLux DECIMAL(9,2) NULL,
        CONSTRAINT PK_SensorReadingsHourly PRIMARY KEY (DeviceId, HourBucket),
        CONSTRAINT FK_Hourly_Devices FOREIGN KEY (DeviceId) REFERENCES dbo.Devices(DeviceId)
    );
END;
GO

IF OBJECT_ID('dbo.SensorReadingsDaily', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.SensorReadingsDaily (
        DeviceId INT NOT NULL,
        DayBucket DATE NOT NULL,
        ReadingCount INT NOT NULL,
        AvgTemperature DECIMAL(5,2) NULL,
        MinTemperature DECIMAL(5,2) NULL,
        MaxTemperature DECIMAL(5,2) NULL,
        AvgHumidity DECIMAL(5,2) NULL,
        MinHumidity DECIMAL(5,2) NULL,
        MaxHumidity DECIMAL(5,2) NULL,
        AvgCO2Ppm DECIMAL(8,2) NULL,
        AvgLightLux DECIMAL(9,2) NULL,
        CONSTRAINT PK_SensorReadingsDaily PRIMARY KEY (DeviceId, DayBucket),
        CONSTRAINT FK_Daily_Devices FOREIGN KEY (DeviceId) REFERENCES dbo.Devices(DeviceId)
    );
END;
GO

CREATE OR ALTER PROCEDURE dbo.sp_AggregateSensorReadings
    @RetentionDays INT = 90
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF @RetentionDays < 1
        THROW 52730, N'@RetentionDays phai >= 1.', 1;

    DECLARE @Cutoff DATETIME2 = DATEADD(DAY, -@RetentionDays, SYSDATETIME());
    DECLARE @HourlyAdded INT = 0, @DailyAdded INT = 0, @RawDeleted INT = 0;

    BEGIN TRY
        BEGIN TRANSACTION;

        -- 1. Gom theo gio tu so do raw cu hon @Cutoff (chi bucket chua co).
        ;WITH Hourly AS (
            SELECT DeviceId,
                   DATEADD(HOUR, DATEDIFF(HOUR, 0, RecordeAt), 0) AS HourBucket,
                   COUNT(*) AS ReadingCount,
                   CAST(AVG(Temperature) AS DECIMAL(5,2)) AS AvgTemperature,
                   MIN(Temperature) AS MinTemperature,
                   MAX(Temperature) AS MaxTemperature,
                   CAST(AVG(Humidity) AS DECIMAL(5,2)) AS AvgHumidity,
                   MIN(Humidity) AS MinHumidity,
                   MAX(Humidity) AS MaxHumidity,
                   CAST(AVG(CO2Ppm) AS DECIMAL(8,2)) AS AvgCO2Ppm,
                   CAST(AVG(LightLux) AS DECIMAL(9,2)) AS AvgLightLux
            FROM dbo.SensorReadings
            WHERE RecordeAt < @Cutoff
            GROUP BY DeviceId, DATEADD(HOUR, DATEDIFF(HOUR, 0, RecordeAt), 0)
        )
        INSERT INTO dbo.SensorReadingsHourly
            (DeviceId, HourBucket, ReadingCount,
             AvgTemperature, MinTemperature, MaxTemperature,
             AvgHumidity, MinHumidity, MaxHumidity, AvgCO2Ppm, AvgLightLux)
        SELECT DeviceId, HourBucket, ReadingCount,
               AvgTemperature, MinTemperature, MaxTemperature,
               AvgHumidity, MinHumidity, MaxHumidity, AvgCO2Ppm, AvgLightLux
        FROM Hourly h
        WHERE NOT EXISTS (
            SELECT 1 FROM dbo.SensorReadingsHourly x
            WHERE x.DeviceId = h.DeviceId AND x.HourBucket = h.HourBucket
        );
        SET @HourlyAdded = @@ROWCOUNT;

        -- 2. Gom theo ngay tu so do raw (khong gom tu bang gio, de trung binh dung).
        ;WITH Daily AS (
            SELECT DeviceId,
                   CONVERT(DATE, RecordeAt) AS DayBucket,
                   COUNT(*) AS ReadingCount,
                   CAST(AVG(Temperature) AS DECIMAL(5,2)) AS AvgTemperature,
                   MIN(Temperature) AS MinTemperature,
                   MAX(Temperature) AS MaxTemperature,
                   CAST(AVG(Humidity) AS DECIMAL(5,2)) AS AvgHumidity,
                   MIN(Humidity) AS MinHumidity,
                   MAX(Humidity) AS MaxHumidity,
                   CAST(AVG(CO2Ppm) AS DECIMAL(8,2)) AS AvgCO2Ppm,
                   CAST(AVG(LightLux) AS DECIMAL(9,2)) AS AvgLightLux
            FROM dbo.SensorReadings
            WHERE RecordeAt < @Cutoff
            GROUP BY DeviceId, CONVERT(DATE, RecordeAt)
        )
        INSERT INTO dbo.SensorReadingsDaily
            (DeviceId, DayBucket, ReadingCount,
             AvgTemperature, MinTemperature, MaxTemperature,
             AvgHumidity, MinHumidity, MaxHumidity, AvgCO2Ppm, AvgLightLux)
        SELECT DeviceId, DayBucket, ReadingCount,
               AvgTemperature, MinTemperature, MaxTemperature,
               AvgHumidity, MinHumidity, MaxHumidity, AvgCO2Ppm, AvgLightLux
        FROM Daily d
        WHERE NOT EXISTS (
            SELECT 1 FROM dbo.SensorReadingsDaily x
            WHERE x.DeviceId = d.DeviceId AND x.DayBucket = d.DayBucket
        );
        SET @DailyAdded = @@ROWCOUNT;

        -- 3. Xoa so do raw da gom.
        DELETE FROM dbo.SensorReadings WHERE RecordeAt < @Cutoff;
        SET @RawDeleted = @@ROWCOUNT;

        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH;

    SELECT @HourlyAdded AS HourlyRowsAdded,
           @DailyAdded AS DailyRowsAdded,
           @RawDeleted AS RawRowsDeleted;
END;
GO
