from src.parsers.sql_parser import parse_procedure_text

SIMPLE_PROC = """
CREATE PROCEDURE dbo.usp_TestLoad
    @BatchId INT,
    @LoadDate DATETIME
AS
BEGIN
    SELECT c.Id, c.Email, c.SSN
    INTO #Staging
    FROM ODS.dbo.Customer c
    WHERE c.ModifiedDate >= @LoadDate;

    INSERT INTO DWH.dbo.DimCustomer (Id, Email, SSN)
    SELECT Id, Email, SSN FROM #Staging;

    EXEC dbo.usp_LogEtlRun @ProcedureName = 'usp_TestLoad', @BatchId = @BatchId;
END
"""


def test_procedure_name_extracted():
    meta = parse_procedure_text(SIMPLE_PROC)
    assert meta.name == "dbo.usp_TestLoad"


def test_parameters_extracted():
    meta = parse_procedure_text(SIMPLE_PROC)
    assert "@BatchId" in meta.parameters
    assert "@LoadDate" in meta.parameters


def test_tables_read_and_written():
    meta = parse_procedure_text(SIMPLE_PROC)
    assert "ODS.dbo.Customer" in meta.tables_read
    assert "#Staging" in meta.tables_written
    assert "DWH.dbo.DimCustomer" in meta.tables_written
    # a table that is written to should not also appear as a read
    assert "DWH.dbo.DimCustomer" not in meta.tables_read


def test_procedure_calls_detected():
    meta = parse_procedure_text(SIMPLE_PROC)
    assert "dbo.usp_LogEtlRun" in meta.procedures_called


def test_column_extraction():
    meta = parse_procedure_text(SIMPLE_PROC)
    assert "Email" in meta.columns_by_table.get("#Staging", set())
    assert "SSN" in meta.columns_by_table.get("#Staging", set())


def test_merge_target_not_misparsed_as_set():
    merge_sql = """
    CREATE PROCEDURE dbo.usp_MergeTest AS
    BEGIN
        MERGE DWH.dbo.DimCustomer AS tgt
        USING #Staging AS src
        ON tgt.Id = src.Id
        WHEN MATCHED THEN UPDATE SET tgt.Email = src.Email
        WHEN NOT MATCHED THEN INSERT (Id, Email) VALUES (src.Id, src.Email);
    END
    """
    meta = parse_procedure_text(merge_sql)
    assert "DWH.dbo.DimCustomer" in meta.tables_written
    assert "SET" not in meta.tables_written
