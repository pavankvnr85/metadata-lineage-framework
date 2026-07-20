CREATE PROCEDURE dbo.usp_ApplyDataMasking
    @BatchId INT
AS
BEGIN
    SET NOCOUNT ON;

    -- Mask SSN and DOB for non-production visible staging rows
    UPDATE #StagingCustomerAccount
    SET SSN = CONCAT('XXX-XX-', RIGHT(SSN, 4)),
        DateOfBirth = DATEFROMPARTS(YEAR(DateOfBirth), 1, 1)
    WHERE 1 = 1;

    INSERT INTO DWH.dbo.MaskingAuditLog (BatchId, MaskedColumns, RunDate)
    VALUES (@BatchId, 'SSN,DateOfBirth', GETDATE());
END
