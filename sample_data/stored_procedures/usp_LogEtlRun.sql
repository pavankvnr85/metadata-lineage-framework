CREATE PROCEDURE dbo.usp_LogEtlRun
    @ProcedureName VARCHAR(200),
    @BatchId INT
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO DWH.dbo.EtlRunLog (ProcedureName, BatchId, RunDate, Status)
    VALUES (@ProcedureName, @BatchId, GETDATE(), 'SUCCESS');
END
