from src.parsers.ssis_parser import parse_ssis_text

SAMPLE_DTSX = """<?xml version="1.0"?>
<DTS:Executable xmlns:DTS="www.microsoft.com/SqlServer/Dts"
                 DTS:ObjectName="Test_Package" DTS:CreationName="Microsoft.Package" DTS:refId="Package">
  <DTS:ConnectionManagers>
    <DTS:ConnectionManager DTS:ObjectName="Src_Connection" DTS:CreationName="OLEDB" />
  </DTS:ConnectionManagers>
  <DTS:Executables>
    <DTS:Executable DTS:ObjectName="DFT Test" DTS:CreationName="Microsoft.Pipeline" DTS:refId="Package\\DFT Test">
      <DTS:ObjectData>
        <pipeline>
          <components>
            <component name="OLE SRC Orders" componentClassID="Microsoft.OLEDBSource">
              <properties>
                <property name="OpenRowset">dbo.Orders</property>
              </properties>
            </component>
            <component name="OLE DST OrdersStaging" componentClassID="Microsoft.OLEDBDestination">
              <properties>
                <property name="OpenRowset">staging.dbo.Orders</property>
              </properties>
            </component>
          </components>
        </pipeline>
      </DTS:ObjectData>
    </DTS:Executable>
    <DTS:Executable DTS:ObjectName="SQL Exec" DTS:CreationName="Microsoft.ExecuteSQLTask" DTS:refId="Package\\SQL Exec">
      <DTS:ObjectData>
        <SQLTask:SqlTaskData xmlns:SQLTask="www.microsoft.com/sqlserver/dts/tasks/sqltask"
            SQLTask:Connection="Src_Connection"
            SQLTask:SqlStatementSource="EXEC dbo.usp_ProcessOrders @BatchId = ?" />
      </DTS:ObjectData>
    </DTS:Executable>
  </DTS:Executables>
</DTS:Executable>
"""


def test_package_name_extracted():
    meta = parse_ssis_text(SAMPLE_DTSX)
    assert meta.name == "Test_Package"


def test_connection_managers_extracted():
    meta = parse_ssis_text(SAMPLE_DTSX)
    assert "Src_Connection" in meta.connection_managers


def test_source_and_destination_tables():
    meta = parse_ssis_text(SAMPLE_DTSX)
    assert "dbo.Orders" in meta.source_tables
    assert "staging.dbo.Orders" in meta.destination_tables


def test_execute_sql_task_proc_call_detected():
    meta = parse_ssis_text(SAMPLE_DTSX)
    assert "dbo.usp_ProcessOrders" in meta.procedures_called
