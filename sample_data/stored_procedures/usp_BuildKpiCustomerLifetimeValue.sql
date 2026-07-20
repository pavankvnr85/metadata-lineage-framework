CREATE PROCEDURE dbo.usp_BuildKpiCustomerLifetimeValue
    @LoadDate DATETIME
AS
BEGIN
    SET NOCOUNT ON;

    TRUNCATE TABLE KPI.dbo.CustomerLifetimeValue;

    INSERT INTO KPI.dbo.CustomerLifetimeValue
        (CustomerId, TotalClaimAmount, ClaimCount, AccountType, CalculatedDate)
    SELECT
        f.CustomerId,
        SUM(f.ClaimAmount) AS TotalClaimAmount,
        COUNT(*) AS ClaimCount,
        d.AccountType,
        @LoadDate
    FROM DWH.dbo.FactClaims f
    INNER JOIN DWH.dbo.DimCustomer d ON d.CustomerId = f.CustomerId
    GROUP BY f.CustomerId, d.AccountType;
END
