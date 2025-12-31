#!/usr/bin/env python3
"""
Metadata-Driven Data Warehouse Catalog.

This is the SINGLE SOURCE OF TRUTH for all table definitions.
Add a table here → system auto-generates DDL, ETL, MVs, and refresh logic.

Designed for MILLIONS of tables in production environments.

Author: Production-Grade Architecture
Date: 2025-12-24
"""

from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
from enum import Enum


class TableType(Enum):
    """Table classification."""
    DIMENSION = "DIMENSION"
    FACT = "FACT"
    BRIDGE = "BRIDGE"
    AGGREGATE = "AGGREGATE"


class SCDType(Enum):
    """Slowly Changing Dimension types."""
    TYPE_0 = 0  # No changes tracked
    TYPE_1 = 1  # Overwrite
    TYPE_2 = 2  # Historical tracking with effective dates
    TYPE_3 = 3  # Previous value column


class RefreshStrategy(Enum):
    """Data refresh strategies."""
    FULL = "FULL"              # Complete reload
    INCREMENTAL = "INCREMENTAL"  # Only new/changed records
    CDC = "CDC"                # Change Data Capture
    MERGE = "MERGE"            # Upsert logic


@dataclass
class ColumnDef:
    """Column definition."""
    name: str
    data_type: str
    nullable: bool = True
    default: Optional[str] = None
    comment: Optional[str] = None


@dataclass
class JoinDef:
    """Join definition for fact tables."""
    dimension: str
    join_type: str  # INNER, LEFT, RIGHT
    on_conditions: List[str]


@dataclass
class MeasureDef:
    """Measure/metric definition."""
    name: str
    expression: str
    data_type: str = "DECIMAL(18,2)"


@dataclass
class TableMetadata:
    """
    Complete metadata for a single table.

    This is the configuration that drives EVERYTHING:
    - DDL generation
    - ETL generation
    - MV creation
    - Refresh scheduling
    """

    # Basic identification
    table_name: str
    table_type: TableType

    # Source configuration
    source_database: str
    source_table: str

    # Target configuration
    target_database: str
    target_table: str

    # Business logic
    business_keys: List[str]
    description: Optional[str] = None

    # For dimensions
    surrogate_key: Optional[str] = None
    attributes: List[ColumnDef] = field(default_factory=list)
    scd_type: SCDType = SCDType.TYPE_1

    # For facts
    grain: List[str] = field(default_factory=list)
    measures: List[MeasureDef] = field(default_factory=list)
    dimensions: List[str] = field(default_factory=list)
    joins: List[JoinDef] = field(default_factory=list)
    filters: List[str] = field(default_factory=list)

    # Partitioning
    partition_by: Optional[str] = None
    partition_type: str = "RANGE"  # RANGE or LIST

    # Multi-tenancy
    multi_tenant: bool = True
    tenant_keys: List[str] = field(default_factory=lambda: ["account_id", "workspace_id", "control_unit_id"])

    # Performance
    distribution_key: Optional[List[str]] = None
    buckets: int = 16

    # Refresh configuration
    refresh_strategy: RefreshStrategy = RefreshStrategy.FULL
    incremental_column: Optional[str] = None  # For incremental loads

    # Materialized view
    mv_enabled: bool = False
    mv_refresh_interval: str = "2 MINUTE"

    # Data quality
    null_handling: Dict[str, str] = field(default_factory=dict)  # column -> default value

    # Metadata
    owner: Optional[str] = None
    tags: List[str] = field(default_factory=list)


# =============================================================================
# PRODUCTION CATALOG - ADD ANY NUMBER OF TABLES HERE
# =============================================================================

WAREHOUSE_CATALOG: Dict[str, TableMetadata] = {

    # =========================================================================
    # DIMENSION: DATE
    # =========================================================================
    "dim_date": TableMetadata(
        table_name="dim_date",
        table_type=TableType.DIMENSION,
        source_database="GENERATED",
        source_table="GENERATED",
        target_database="c1s1_billing_analytics",
        target_table="dim_date",
        business_keys=["date_actual"],
        surrogate_key="date_sk",
        attributes=[
            ColumnDef("date_actual", "DATE", nullable=False),
            ColumnDef("year", "INT"),
            ColumnDef("quarter", "INT"),
            ColumnDef("month", "INT"),
            ColumnDef("day_of_month", "INT"),
            ColumnDef("day_of_week", "INT"),
            ColumnDef("week_of_year", "INT"),
            ColumnDef("month_name", "VARCHAR(20)"),
            ColumnDef("day_name", "VARCHAR(20)"),
            ColumnDef("is_weekend", "BOOLEAN"),
            ColumnDef("is_holiday", "BOOLEAN"),
        ],
        multi_tenant=False,
        refresh_strategy=RefreshStrategy.FULL,
        description="Calendar dimension for date-based analysis",
    ),

    # =========================================================================
    # DIMENSION: JOB TYPE
    # =========================================================================
    "dim_job_type": TableMetadata(
        table_name="dim_job_type",
        table_type=TableType.DIMENSION,
        source_database="c1s1_billing_crm_dev_starrocks",
        source_table="crm_job_type_master",
        target_database="c1s1_billing_analytics",
        target_table="dim_job_type",
        business_keys=["job_type_id"],
        surrogate_key="job_type_sk",
        attributes=[
            ColumnDef("job_type_id", "INT", nullable=False),
            ColumnDef("job_type_name", "VARCHAR(255)"),
            ColumnDef("job_type_code", "VARCHAR(50)"),
            ColumnDef("description", "VARCHAR(500)"),
            ColumnDef("is_active", "BOOLEAN"),
        ],
        multi_tenant=False,
        scd_type=SCDType.TYPE_1,
        refresh_strategy=RefreshStrategy.FULL,
        description="Job type classification (SEA, AIR, ROAD export/import)",
    ),

    # =========================================================================
    # DIMENSION: EMPLOYEE
    # =========================================================================
    "dim_employee": TableMetadata(
        table_name="dim_employee",
        table_type=TableType.DIMENSION,
        source_database="c1s1_billing_crm_dev_starrocks",
        source_table="employee",
        target_database="c1s1_billing_analytics",
        target_table="dim_employee",
        business_keys=["account_id", "workspace_id", "employee_id"],
        surrogate_key="employee_sk",
        attributes=[
            ColumnDef("employee_id", "VARCHAR(36)", nullable=False),
            ColumnDef("account_user_id", "VARCHAR(36)"),
            ColumnDef("employee_name", "VARCHAR(255)"),
            ColumnDef("employee_code", "VARCHAR(50)"),
            ColumnDef("email", "VARCHAR(255)"),
            ColumnDef("phone", "VARCHAR(50)"),
            ColumnDef("department_id", "VARCHAR(36)"),
            ColumnDef("designation_id", "VARCHAR(36)"),
            ColumnDef("reporting_manager_id", "VARCHAR(36)"),
            ColumnDef("is_active", "BOOLEAN"),
            ColumnDef("hire_date", "DATE"),
        ],
        multi_tenant=True,
        scd_type=SCDType.TYPE_2,  # Track employee changes
        refresh_strategy=RefreshStrategy.INCREMENTAL,
        incremental_column="updated_at",
        null_handling={
            "account_id": "UNKNOWN",
            "workspace_id": "UNKNOWN",
            "control_unit_id": "UNKNOWN",
        },
        description="Employee master dimension with SCD Type 2",
    ),

    # =========================================================================
    # DIMENSION: ORGANIZATION
    # =========================================================================
    "dim_organization": TableMetadata(
        table_name="dim_organization",
        table_type=TableType.DIMENSION,
        source_database="c1s1_billing_crm_dev_starrocks",
        source_table="crm_organization",
        target_database="c1s1_billing_analytics",
        target_table="dim_organization",
        business_keys=["account_id", "workspace_id", "control_unit_id", "org_id"],
        surrogate_key="organization_sk",
        attributes=[
            ColumnDef("organization_id", "VARCHAR(36)", nullable=False, comment="org_id from source"),
            ColumnDef("organization_name", "VARCHAR(255)"),
            ColumnDef("organization_code", "VARCHAR(50)", comment="org_code from source"),
            ColumnDef("is_active", "BOOLEAN"),
        ],
        multi_tenant=True,
        scd_type=SCDType.TYPE_1,
        refresh_strategy=RefreshStrategy.FULL,
        null_handling={
            "account_id": "UNKNOWN",
            "workspace_id": "UNKNOWN",
            "control_unit_id": "UNKNOWN",
        },
        description="Organization/customer master",
    ),

    # =========================================================================
    # DIMENSION: COMPANY LEVEL
    # =========================================================================
    "dim_company_level": TableMetadata(
        table_name="dim_company_level",
        table_type=TableType.DIMENSION,
        source_database="c1s1_billing_crm_dev_starrocks",
        source_table="company_level",
        target_database="c1s1_billing_analytics",
        target_table="dim_company_level",
        business_keys=["account_id", "workspace_id", "company_level_id"],
        surrogate_key="company_level_sk",
        attributes=[
            ColumnDef("company_level_id", "VARCHAR(36)", nullable=False),
            ColumnDef("company_id", "VARCHAR(36)"),
            ColumnDef("company_level_code", "VARCHAR(50)"),
            ColumnDef("company_level_name", "VARCHAR(255)"),
            ColumnDef("company_level_description", "VARCHAR(255)"),
            ColumnDef("company_level_type", "VARCHAR(50)"),
            ColumnDef("order_id", "BIGINT"),
            ColumnDef("is_active", "BOOLEAN"),
        ],
        multi_tenant=True,
        refresh_strategy=RefreshStrategy.FULL,
        null_handling={"account_id": "UNKNOWN", "workspace_id": "UNKNOWN"},
        description="Company organizational hierarchy",
    ),

    # =========================================================================
    # DIMENSION: DEPARTMENT
    # =========================================================================
    "dim_department": TableMetadata(
        table_name="dim_department",
        table_type=TableType.DIMENSION,
        source_database="c1s1_billing_crm_dev_starrocks",
        source_table="department",
        target_database="c1s1_billing_analytics",
        target_table="dim_department",
        business_keys=["account_id", "workspace_id", "department_id"],
        surrogate_key="department_sk",
        attributes=[
            ColumnDef("department_id", "VARCHAR(36)", nullable=False),
            ColumnDef("department_name", "VARCHAR(255)"),
            ColumnDef("department_code", "VARCHAR(50)"),
            ColumnDef("description", "VARCHAR(500)", comment="department_description from source"),
            ColumnDef("is_active", "BOOLEAN"),
        ],
        multi_tenant=True,
        refresh_strategy=RefreshStrategy.FULL,
        null_handling={"account_id": "UNKNOWN", "workspace_id": "UNKNOWN"},
    ),

    # =========================================================================
    # DIMENSION: DESIGNATION
    # =========================================================================
    "dim_designation": TableMetadata(
        table_name="dim_designation",
        table_type=TableType.DIMENSION,
        source_database="c1s1_billing_crm_dev_starrocks",
        source_table="designation",
        target_database="c1s1_billing_analytics",
        target_table="dim_designation",
        business_keys=["account_id", "workspace_id", "designation_id"],
        surrogate_key="designation_sk",
        attributes=[
            ColumnDef("designation_id", "VARCHAR(36)", nullable=False),
            ColumnDef("designation_name", "VARCHAR(255)"),
            ColumnDef("designation_code", "VARCHAR(50)"),
            ColumnDef("description", "VARCHAR(500)", comment="designation_description from source"),
            ColumnDef("is_active", "BOOLEAN"),
        ],
        multi_tenant=True,
        refresh_strategy=RefreshStrategy.FULL,
        null_handling={"account_id": "UNKNOWN", "workspace_id": "UNKNOWN"},
    ),

    # =========================================================================
    # DIMENSION: SALES ACTIVITY TYPE
    # =========================================================================
    "dim_sales_activity_type": TableMetadata(
        table_name="dim_sales_activity_type",
        table_type=TableType.DIMENSION,
        source_database="c1s1_billing_crm_dev_starrocks",
        source_table="crm_sales_activity_type",
        target_database="c1s1_billing_analytics",
        target_table="dim_sales_activity_type",
        business_keys=["sales_activity_type_id"],
        surrogate_key="sales_activity_type_sk",
        attributes=[
            ColumnDef("sales_activity_type_id", "INT", nullable=False),
            ColumnDef("activity_type_name", "VARCHAR(255)", comment="sales_activity_type_name from source"),
            ColumnDef("activity_type_code", "VARCHAR(50)"),
            ColumnDef("description", "VARCHAR(500)"),
            ColumnDef("is_active", "BOOLEAN"),
        ],
        multi_tenant=False,
        refresh_strategy=RefreshStrategy.FULL,
    ),

    # =========================================================================
    # FACT: EMPLOYEE DAILY PERFORMANCE
    # =========================================================================
    "fact_employee_daily": TableMetadata(
        table_name="fact_employee_daily",
        table_type=TableType.FACT,
        source_database="c1s1_billing_crm_dev_starrocks",
        source_table="crm_enquiry",
        target_database="c1s1_billing_analytics",
        target_table="fact_employee_daily",
        business_keys=["account_id", "workspace_id", "control_unit_id", "date_sk", "employee_sk"],
        grain=["date_sk", "employee_sk"],
        measures=[
            MeasureDef("total_enquiries", "COUNT(DISTINCT e.enquiry_id)", "INT"),
            MeasureDef("quoted_count", "SUM(CASE WHEN ps.price_sheet_id IS NOT NULL THEN 1 ELSE 0 END)", "INT"),
            MeasureDef("won_count", "0", "INT"),
            MeasureDef("lost_count", "0", "INT"),
            MeasureDef("total_revenue", "0.00", "DECIMAL(18,2)"),
            MeasureDef("gross_profit", "0.00", "DECIMAL(18,2)"),
        ],
        dimensions=["dim_employee", "dim_date"],
        joins=[
            JoinDef(
                dimension="dim_employee",
                join_type="INNER",
                on_conditions=[
                    "e.created_by = dim_employee.account_user_id",
                    "e.account_id = dim_employee.account_id",
                    "e.workspace_id = dim_employee.workspace_id",
                ]
            ),
        ],
        filters=[
            "e.created_at IS NOT NULL",
            "e.created_by IS NOT NULL",
        ],
        partition_by="date_sk",
        multi_tenant=True,
        distribution_key=["account_id", "workspace_id", "control_unit_id", "date_sk"],
        refresh_strategy=RefreshStrategy.INCREMENTAL,
        incremental_column="created_at",
        mv_enabled=True,
        mv_refresh_interval="2 MINUTE",
        description="Daily employee performance metrics",
    ),

    # =========================================================================
    # FACT: EMPLOYEE JOB TYPE DAILY
    # =========================================================================
    "fact_employee_job_type_daily": TableMetadata(
        table_name="fact_employee_job_type_daily",
        table_type=TableType.FACT,
        source_database="c1s1_billing_crm_dev_starrocks",
        source_table="crm_enquiry",
        target_database="c1s1_billing_analytics",
        target_table="fact_employee_job_type_daily",
        business_keys=["account_id", "workspace_id", "control_unit_id", "date_sk", "employee_sk", "job_type_sk"],
        grain=["date_sk", "employee_sk", "job_type_sk"],
        measures=[
            MeasureDef("enquiry_count", "COUNT(DISTINCT e.enquiry_id)", "INT"),
            MeasureDef("won_count", "0", "INT"),
            MeasureDef("revenue", "0.00", "DECIMAL(18,2)"),
        ],
        dimensions=["dim_employee", "dim_job_type", "dim_date"],
        joins=[
            JoinDef(
                dimension="dim_employee",
                join_type="INNER",
                on_conditions=[
                    "e.created_by = dim_employee.account_user_id",
                    "e.account_id = dim_employee.account_id",
                    "e.workspace_id = dim_employee.workspace_id",
                ]
            ),
            JoinDef(
                dimension="dim_job_type",
                join_type="INNER",
                on_conditions=["e.job_type_id = dim_job_type.job_type_id"]
            ),
        ],
        filters=[
            "e.created_at IS NOT NULL",
            "e.created_by IS NOT NULL",
            "e.job_type_id IS NOT NULL",
        ],
        partition_by="date_sk",
        multi_tenant=True,
        distribution_key=["account_id", "workspace_id", "control_unit_id", "date_sk"],
        refresh_strategy=RefreshStrategy.INCREMENTAL,
        mv_enabled=True,
        mv_refresh_interval="2 MINUTE",
        description="Daily employee performance by job type",
    ),
}


# =============================================================================
# CATALOG UTILITIES
# =============================================================================

def get_all_tables() -> Dict[str, TableMetadata]:
    """Get all tables from catalog."""
    return WAREHOUSE_CATALOG


def get_dimensions() -> Dict[str, TableMetadata]:
    """Get only dimension tables."""
    return {k: v for k, v in WAREHOUSE_CATALOG.items() if v.table_type == TableType.DIMENSION}


def get_facts() -> Dict[str, TableMetadata]:
    """Get only fact tables."""
    return {k: v for k, v in WAREHOUSE_CATALOG.items() if v.table_type == TableType.FACT}


def get_table(table_name: str) -> Optional[TableMetadata]:
    """Get specific table metadata."""
    return WAREHOUSE_CATALOG.get(table_name)


def add_table(table_name: str, metadata: TableMetadata) -> None:
    """
    Dynamically add a new table to catalog.

    In production, this would read from a database/config management system.
    """
    WAREHOUSE_CATALOG[table_name] = metadata


def validate_catalog() -> List[str]:
    """Validate catalog for consistency."""
    errors = []

    for table_name, meta in WAREHOUSE_CATALOG.items():
        # Check fact table dependencies
        if meta.table_type == TableType.FACT:
            for dim in meta.dimensions:
                if dim not in WAREHOUSE_CATALOG:
                    errors.append(f"{table_name}: Missing dimension {dim}")

    return errors


if __name__ == "__main__":
    print(f"Warehouse Catalog: {len(WAREHOUSE_CATALOG)} tables defined")
    print(f"  Dimensions: {len(get_dimensions())}")
    print(f"  Facts: {len(get_facts())}")

    errors = validate_catalog()
    if errors:
        print("\nValidation Errors:")
        for err in errors:
            print(f"  - {err}")
    else:
        print("\nCatalog validation: PASSED")
