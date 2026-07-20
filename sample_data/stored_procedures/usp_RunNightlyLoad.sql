CREATE PROCEDURE dbo.usp_RunNightlyLoad
    @BatchId INT
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @LoadDate DATETIME = GETDATE();

    EXEC dbo.usp_LoadCustomerDim @BatchId = @BatchId, @LoadDate = @LoadDate;
    EXEC dbo.usp_LoadClaimsFact @BatchId = @BatchId, @LoadDate = @LoadDate;
    EXEC dbo.usp_BuildKpiCustomerLifetimeValue @LoadDate = @LoadDate;
END
