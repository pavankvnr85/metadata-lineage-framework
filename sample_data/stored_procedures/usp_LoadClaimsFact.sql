CREATE PROCEDURE dbo.usp_LoadClaimsFact
    @BatchId INT,
    @LoadDate DATETIME
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        cl.ClaimId,
        cl.CustomerId,
        cl.PolicyNumber,
        cl.ClaimAmount,
        cl.CreditCardNumber,
        cl.ClaimStatus,
        cl.ClaimDate,
        cust.AccountNumber
    INTO #StagingClaims
    FROM ODS.dbo.Claims cl
    INNER JOIN DWH.dbo.DimCustomer cust ON cust.CustomerId = cl.CustomerId
    WHERE cl.ModifiedDate >= @LoadDate;

    INSERT INTO DWH.dbo.FactClaims
        (ClaimId, CustomerId, PolicyNumber, ClaimAmount, CreditCardNumber,
         ClaimStatus, ClaimDate, AccountNumber, LoadDate)
    SELECT
        ClaimId, CustomerId, PolicyNumber, ClaimAmount, CreditCardNumber,
        ClaimStatus, ClaimDate, AccountNumber, @LoadDate
    FROM #StagingClaims;

    EXEC dbo.usp_LogEtlRun @ProcedureName = 'usp_LoadClaimsFact', @BatchId = @BatchId;

    DROP TABLE #StagingClaims;
END
