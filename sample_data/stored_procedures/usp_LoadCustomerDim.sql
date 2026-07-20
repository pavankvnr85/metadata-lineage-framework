CREATE PROCEDURE dbo.usp_LoadCustomerDim
    @BatchId INT,
    @LoadDate DATETIME
AS
BEGIN
    SET NOCOUNT ON;

    -- Stage raw customer data coming from the ODS
    SELECT
        c.CustomerId,
        c.FirstName,
        c.LastName,
        c.Email,
        c.PhoneNumber,
        c.SSN,
        c.DateOfBirth,
        c.Address,
        c.CreatedDate
    INTO #StagingCustomer
    FROM ODS.dbo.Customer c
    WHERE c.ModifiedDate >= @LoadDate;

    -- Enrich with account information
    SELECT
        s.CustomerId,
        s.FirstName,
        s.LastName,
        s.Email,
        s.PhoneNumber,
        s.SSN,
        s.DateOfBirth,
        s.Address,
        a.AccountNumber,
        a.AccountType
    INTO #StagingCustomerAccount
    FROM #StagingCustomer s
    INNER JOIN ODS.dbo.Account a ON a.CustomerId = s.CustomerId;

    -- Apply masking rules before loading to warehouse
    EXEC dbo.usp_ApplyDataMasking @BatchId = @BatchId;

    MERGE DWH.dbo.DimCustomer AS tgt
    USING #StagingCustomerAccount AS src
    ON tgt.CustomerId = src.CustomerId
    WHEN MATCHED THEN
        UPDATE SET
            tgt.FirstName = src.FirstName,
            tgt.LastName = src.LastName,
            tgt.Email = src.Email,
            tgt.PhoneNumber = src.PhoneNumber,
            tgt.SSN = src.SSN,
            tgt.DateOfBirth = src.DateOfBirth,
            tgt.Address = src.Address,
            tgt.AccountNumber = src.AccountNumber,
            tgt.AccountType = src.AccountType,
            tgt.ModifiedDate = @LoadDate
    WHEN NOT MATCHED THEN
        INSERT (CustomerId, FirstName, LastName, Email, PhoneNumber, SSN, DateOfBirth,
                Address, AccountNumber, AccountType, CreatedDate, ModifiedDate)
        VALUES (src.CustomerId, src.FirstName, src.LastName, src.Email, src.PhoneNumber,
                src.SSN, src.DateOfBirth, src.Address, src.AccountNumber, src.AccountType,
                @LoadDate, @LoadDate);

    EXEC dbo.usp_LogEtlRun @ProcedureName = 'usp_LoadCustomerDim', @BatchId = @BatchId;

    DROP TABLE #StagingCustomer;
    DROP TABLE #StagingCustomerAccount;
END
