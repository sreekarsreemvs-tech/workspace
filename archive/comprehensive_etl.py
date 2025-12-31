#!/usr/bin/env python3
"""
Comprehensive StarRocks ETL with Auto Table Analysis.

Automatically analyzes source tables and creates/loads dimension and fact tables.
Follows PEP8 and Zen of Python principles.

Author: VoltusWave
Date: 2025-12-23
"""

import logging
import sys
from datetime import datetime
from typing import Dict, List, Tuple, Optional

import pymysql
from dotenv import load_dotenv
import os


# =============================================================================
# Configuration
# =============================================================================

load_dotenv()

STARROCKS_CONFIG = {
    'host': os.getenv('STARROCKS_HOST', '172.16.10.13'),
    'port': int(os.getenv('STARROCKS_PORT', 9030)),
    'user': os.getenv('STARROCKS_USERNAME', 'root'),
    'password': os.getenv('STARROCKS_PASSWORD', ''),
    'charset': 'utf8mb4',
    'cursorclass': pymysql.cursors.DictCursor
}

SOURCE_DB = 'c1s1_billing_crm_dev_starrocks'
TARGET_DB = 'c1s1_billing_analytics'


# =============================================================================
# Logging Setup
# =============================================================================

def setup_logging() -> logging.Logger:
    """Configure logging with timestamp and proper formatting."""
    log_format = '%(asctime)s - %(levelname)s - %(message)s'
    logging.basicConfig(
        level=logging.INFO,
        format=log_format,
        handlers=[
            logging.FileHandler(
                f'comprehensive_etl_{datetime.now():%Y%m%d_%H%M%S}.log'
            ),
            logging.StreamHandler(sys.stdout)
        ]
    )
    return logging.getLogger(__name__)


logger = setup_logging()


# =============================================================================
# Database Utilities
# =============================================================================

def get_connection() -> pymysql.connections.Connection:
    """Create and return StarRocks database connection."""
    try:
        conn = pymysql.connect(**STARROCKS_CONFIG)
        logger.info("✓ Connected to StarRocks successfully")
        return conn
    except pymysql.Error as err:
        logger.error(f"✗ Failed to connect to StarRocks: {err}")
        sys.exit(1)


def execute_sql(cursor, sql: str, description: str) -> int:
    """Execute SQL and return affected rows."""
    try:
        logger.info(f"Executing: {description}")
        cursor.execute(sql)
        affected_rows = cursor.rowcount
        logger.info(f"  → Affected {affected_rows:,} rows")
        return affected_rows
    except pymysql.Error as err:
        logger.error(f"  ✗ Error in {description}: {err}")
        raise


def get_row_count(cursor, table_name: str) -> int:
    """Get row count from a table."""
    cursor.execute(f"SELECT COUNT(*) AS cnt FROM {table_name}")
    return cursor.fetchone()['cnt']


def truncate_table(cursor, table_name: str) -> None:
    """Truncate a table."""
    execute_sql(cursor, f"TRUNCATE TABLE {table_name}",
                f"Truncating {table_name}")


def table_exists(cursor, database: str, table_name: str) -> bool:
    """Check if table exists."""
    cursor.execute(f"""
        SELECT COUNT(*) AS cnt
        FROM information_schema.TABLES
        WHERE TABLE_SCHEMA = '{database}'
          AND TABLE_NAME = '{table_name}'
    """)
    return cursor.fetchone()['cnt'] > 0


def get_table_row_count_from_source(cursor, table_name: str) -> int:
    """Get row count from source table."""
    try:
        cursor.execute(f"SELECT COUNT(*) AS cnt FROM {SOURCE_DB}.{table_name}")
        return cursor.fetchone()['cnt']
    except:
        return 0


# =============================================================================
# Date Dimension
# =============================================================================

def load_dim_date(cursor) -> int:
    """Load date dimension for 2025-2026 (730 days)."""
    logger.info("=" * 70)
    logger.info("LOADING dim_date")
    logger.info("=" * 70)

    if table_exists(cursor, TARGET_DB, 'dim_date'):
        truncate_table(cursor, f"{TARGET_DB}.dim_date")
    else:
        logger.warning(f"  ⚠ Table dim_date does not exist, skipping")
        return 0

    sql = f"""
    INSERT INTO {TARGET_DB}.dim_date (
        date_sk, full_date, day_of_week, day_of_week_name, day_of_month,
        day_of_year, is_weekend, is_weekday, week_of_year, week_start_date,
        week_end_date, year_week, month_number, month_name, month_short_name,
        year_month, quarter_number, quarter_name, year_quarter, year_number,
        is_current_day, is_current_week, is_current_month, is_current_quarter,
        is_current_year, days_from_today
    )
    SELECT
        CAST(DATE_FORMAT(date_value, '%Y%m%d') AS INT) AS date_sk,
        date_value AS full_date,
        DAYOFWEEK(date_value) AS day_of_week,
        DAYNAME(date_value) AS day_of_week_name,
        DAY(date_value) AS day_of_month,
        DAYOFYEAR(date_value) AS day_of_year,
        DAYOFWEEK(date_value) IN (1, 7) AS is_weekend,
        DAYOFWEEK(date_value) NOT IN (1, 7) AS is_weekday,
        WEEK(date_value, 3) AS week_of_year,
        DATE_SUB(date_value, INTERVAL DAYOFWEEK(date_value) - 1 DAY) AS week_start_date,
        DATE_ADD(date_value, INTERVAL 7 - DAYOFWEEK(date_value) DAY) AS week_end_date,
        CONCAT(YEAR(date_value), '-W', LPAD(WEEK(date_value, 3), 2, '0')) AS year_week,
        MONTH(date_value) AS month_number,
        MONTHNAME(date_value) AS month_name,
        DATE_FORMAT(date_value, '%b') AS month_short_name,
        DATE_FORMAT(date_value, '%Y-%m') AS year_month,
        QUARTER(date_value) AS quarter_number,
        CONCAT('Q', QUARTER(date_value)) AS quarter_name,
        CONCAT(YEAR(date_value), '-Q', QUARTER(date_value)) AS year_quarter,
        YEAR(date_value) AS year_number,
        date_value = CURRENT_DATE AS is_current_day,
        YEARWEEK(date_value, 3) = YEARWEEK(CURRENT_DATE, 3) AS is_current_week,
        DATE_FORMAT(date_value, '%Y%m') = DATE_FORMAT(CURRENT_DATE, '%Y%m') AS is_current_month,
        CONCAT(YEAR(date_value), '-Q', QUARTER(date_value)) =
            CONCAT(YEAR(CURRENT_DATE), '-Q', QUARTER(CURRENT_DATE)) AS is_current_quarter,
        YEAR(date_value) = YEAR(CURRENT_DATE) AS is_current_year,
        DATEDIFF(date_value, CURRENT_DATE) AS days_from_today
    FROM (
        SELECT DATE_ADD('2025-01-01', INTERVAL n DAY) AS date_value
        FROM (
            SELECT a.N + b.N * 10 + c.N * 100 AS n
            FROM
                (SELECT 0 AS N UNION SELECT 1 UNION SELECT 2 UNION SELECT 3 UNION SELECT 4
                 UNION SELECT 5 UNION SELECT 6 UNION SELECT 7 UNION SELECT 8 UNION SELECT 9) a,
                (SELECT 0 AS N UNION SELECT 1 UNION SELECT 2 UNION SELECT 3 UNION SELECT 4
                 UNION SELECT 5 UNION SELECT 6 UNION SELECT 7 UNION SELECT 8 UNION SELECT 9) b,
                (SELECT 0 AS N UNION SELECT 1 UNION SELECT 2 UNION SELECT 3 UNION SELECT 4
                 UNION SELECT 5 UNION SELECT 6 UNION SELECT 7) c
        ) numbers
        WHERE n < 730
    ) date_series
    """

    execute_sql(cursor, sql, "Inserting date dimension")
    row_count = get_row_count(cursor, f"{TARGET_DB}.dim_date")
    logger.info(f"✓ dim_date loaded: {row_count:,} rows\n")
    return row_count


# =============================================================================
# Dimension Loaders
# =============================================================================

def load_dim_job_type(cursor) -> int:
    """Load job type dimension from crm_job_type_master."""
    logger.info("=" * 70)
    logger.info("LOADING dim_job_type")
    logger.info("=" * 70)

    source_count = get_table_row_count_from_source(cursor, 'crm_job_type_master')
    logger.info(f"  Source records: {source_count:,}")

    if not table_exists(cursor, TARGET_DB, 'dim_job_type'):
        logger.warning(f"  ⚠ Table dim_job_type does not exist, skipping")
        return 0

    truncate_table(cursor, f"{TARGET_DB}.dim_job_type")

    sql = f"""
    INSERT INTO {TARGET_DB}.dim_job_type (
        job_type_sk, job_type_id, job_type_name, job_type_code,
        job_category, direction, is_freight, is_value_added_service,
        category_sort_order, type_sort_order, display_color,
        is_active, created_at
    )
    SELECT
        ROW_NUMBER() OVER (ORDER BY job_type_id) AS job_type_sk,
        job_type_id,
        job_type_name,
        UPPER(REPLACE(job_type_name, ' ', '_')) AS job_type_code,
        TRIM(job_category) AS job_category,
        TRIM(direction) AS direction,
        CASE
            WHEN LOWER(job_category) IN ('sea', 'air', 'land') THEN TRUE
            ELSE FALSE
        END AS is_freight,
        CASE
            WHEN LOWER(job_category) = 'others' THEN TRUE
            ELSE FALSE
        END AS is_value_added_service,
        CASE
            WHEN TRIM(job_category) = 'Sea' THEN 1
            WHEN TRIM(job_category) = 'Air' THEN 2
            WHEN TRIM(job_category) = 'Land' THEN 3
            ELSE 99
        END AS category_sort_order,
        CASE
            WHEN TRIM(direction) = 'Import' THEN 1
            WHEN TRIM(direction) = 'Export' THEN 2
            WHEN TRIM(direction) = 'Cross Trade' THEN 3
            ELSE 99
        END AS type_sort_order,
        CASE
            WHEN TRIM(job_category) = 'Sea' THEN '#1E88E5'
            WHEN TRIM(job_category) = 'Air' THEN '#43A047'
            WHEN TRIM(job_category) = 'Land' THEN '#FB8C00'
            ELSE '#9E9E9E'
        END AS display_color,
        COALESCE(is_active, 1) AS is_active,
        COALESCE(created_at, NOW()) AS created_at
    FROM {SOURCE_DB}.crm_job_type_master
    WHERE is_active = 1
    ORDER BY job_type_id
    """

    execute_sql(cursor, sql, "Inserting job types")
    row_count = get_row_count(cursor, f"{TARGET_DB}.dim_job_type")
    logger.info(f"✓ dim_job_type loaded: {row_count:,} rows\n")
    return row_count


def load_dim_employee(cursor) -> int:
    """Load employee dimension."""
    logger.info("=" * 70)
    logger.info("LOADING dim_employee")
    logger.info("=" * 70)

    source_count = get_table_row_count_from_source(cursor, 'employee')
    logger.info(f"  Source records: {source_count:,}")

    if not table_exists(cursor, TARGET_DB, 'dim_employee'):
        logger.warning(f"  ⚠ Table dim_employee does not exist, skipping")
        return 0

    truncate_table(cursor, f"{TARGET_DB}.dim_employee")

    sql = f"""
    INSERT INTO {TARGET_DB}.dim_employee (
        account_id, workspace_id, control_unit_id, employee_sk,
        employee_id, account_user_id, employee_code, employee_name,
        first_name, middle_name, last_name, display_name, salutation,
        profile_photo_url, date_of_birth, gender_id, marital_status_id,
        nationality_id, department_id, department_name,
        designation_id, designation_name, is_active, created_at, updated_at
    )
    SELECT
        e.account_id,
        e.workspace_id,
        COALESCE(e.control_unit_id, 'UNKNOWN') AS control_unit_id,
        ROW_NUMBER() OVER (ORDER BY e.employee_id) AS employee_sk,
        e.employee_id,
        e.account_user_id,
        e.employee_code,
        TRIM(CONCAT(COALESCE(e.first_name, ''), ' ',
                    COALESCE(e.last_name, ''))) AS employee_name,
        e.first_name,
        e.middle_name,
        e.last_name,
        e.display_name,
        e.salutation,
        e.profile_photo_url,
        e.date_of_birth,
        e.gender_id,
        e.marital_status_id,
        e.nationality_id,
        e.department_id,
        d.department_name,
        e.designation_id,
        ds.designation_name,
        1 AS is_active,
        NOW() AS created_at,
        NOW() AS updated_at
    FROM {SOURCE_DB}.employee e
    LEFT JOIN {SOURCE_DB}.department d
        ON e.department_id = d.department_id
        AND e.account_id = d.account_id
        AND e.workspace_id = d.workspace_id
    LEFT JOIN {SOURCE_DB}.designation ds
        ON e.designation_id = ds.designation_id
        AND e.account_id = ds.account_id
        AND e.workspace_id = ds.workspace_id
    ORDER BY e.employee_id
    """

    execute_sql(cursor, sql, "Inserting employees")
    row_count = get_row_count(cursor, f"{TARGET_DB}.dim_employee")
    logger.info(f"✓ dim_employee loaded: {row_count:,} rows\n")
    return row_count


def load_dim_organization(cursor) -> int:
    """Load organization dimension from crm_organization."""
    logger.info("=" * 70)
    logger.info("LOADING dim_organization")
    logger.info("=" * 70)

    source_count = get_table_row_count_from_source(cursor, 'crm_organization')
    logger.info(f"  Source records: {source_count:,}")

    # Check if table exists, if not create it
    if not table_exists(cursor, TARGET_DB, 'dim_organization'):
        logger.info("  Creating dim_organization table...")
        create_sql = f"""
        CREATE TABLE {TARGET_DB}.dim_organization (
            account_id VARCHAR(36) NOT NULL,
            workspace_id VARCHAR(36) NOT NULL,
            control_unit_id VARCHAR(36) NOT NULL,
            organization_sk BIGINT NOT NULL,
            organization_id VARCHAR(36) NOT NULL,
            organization_name VARCHAR(255),
            organization_code VARCHAR(50),
            is_active BOOLEAN,
            created_at DATETIME,
            updated_at DATETIME
        )
        PRIMARY KEY (account_id, workspace_id, control_unit_id, organization_sk)
        DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 16
        PROPERTIES ("replication_num" = "1")
        """
        execute_sql(cursor, create_sql, "Creating dim_organization")

    truncate_table(cursor, f"{TARGET_DB}.dim_organization")

    sql = f"""
    INSERT INTO {TARGET_DB}.dim_organization (
        account_id, workspace_id, control_unit_id, organization_sk,
        organization_id, organization_name, organization_code,
        is_active, created_at, updated_at
    )
    SELECT
        COALESCE(account_id, 'UNKNOWN') AS account_id,
        COALESCE(workspace_id, 'UNKNOWN') AS workspace_id,
        COALESCE(control_unit_id, 'UNKNOWN') AS control_unit_id,
        ROW_NUMBER() OVER (ORDER BY org_id) AS organization_sk,
        org_id AS organization_id,
        organization_name,
        org_code AS organization_code,
        CASE WHEN status_id = 1 THEN TRUE ELSE FALSE END AS is_active,
        NOW() AS created_at,
        NOW() AS updated_at
    FROM {SOURCE_DB}.crm_organization
    ORDER BY org_id
    """

    execute_sql(cursor, sql, "Inserting organizations")
    row_count = get_row_count(cursor, f"{TARGET_DB}.dim_organization")
    logger.info(f"✓ dim_organization loaded: {row_count:,} rows\n")
    return row_count


def load_dim_company_level(cursor) -> int:
    """Load company level dimension."""
    logger.info("=" * 70)
    logger.info("LOADING dim_company_level")
    logger.info("=" * 70)

    source_count = get_row_count(cursor, f"{SOURCE_DB}.company_level")
    logger.info(f"  Source records: {source_count:,}")

    # Create table if not exists
    if not table_exists(cursor, TARGET_DB, 'dim_company_level'):
        create_sql = f"""
        CREATE TABLE {TARGET_DB}.dim_company_level (
            account_id VARCHAR(36) NOT NULL,
            workspace_id VARCHAR(36) NOT NULL,
            company_level_sk INT NOT NULL,
            company_level_id VARCHAR(36) NOT NULL,
            company_id VARCHAR(36),
            company_level_code VARCHAR(50),
            company_level_name VARCHAR(255),
            company_level_description VARCHAR(255),
            company_level_type VARCHAR(50),
            order_id BIGINT,
            is_active BOOLEAN,
            created_at DATETIME,
            updated_at DATETIME
        )
        PRIMARY KEY (account_id, workspace_id, company_level_sk)
        DISTRIBUTED BY HASH(account_id, workspace_id) BUCKETS 16
        PROPERTIES ("replication_num" = "1")
        """
        execute_sql(cursor, create_sql, "Creating dim_company_level")

    truncate_table(cursor, f"{TARGET_DB}.dim_company_level")

    sql = f"""
    INSERT INTO {TARGET_DB}.dim_company_level (
        account_id, workspace_id, company_level_sk,
        company_level_id, company_id, company_level_code,
        company_level_name, company_level_description,
        company_level_type, order_id, is_active,
        created_at, updated_at
    )
    SELECT
        COALESCE(account_id, 'UNKNOWN') AS account_id,
        COALESCE(workspace_id, 'UNKNOWN') AS workspace_id,
        ROW_NUMBER() OVER (ORDER BY company_level_id) AS company_level_sk,
        company_level_id,
        company_id,
        company_level_code,
        company_level_name,
        company_level_description,
        company_level_type,
        order_id,
        TRUE AS is_active,
        NOW() AS created_at,
        NOW() AS updated_at
    FROM {SOURCE_DB}.company_level
    ORDER BY company_level_id
    """

    execute_sql(cursor, sql, "Inserting company levels")
    row_count = get_row_count(cursor, f"{TARGET_DB}.dim_company_level")
    logger.info(f"✓ dim_company_level loaded: {row_count:,} rows\n")
    return row_count


def load_dim_department(cursor) -> int:
    """Load department dimension."""
    logger.info("=" * 70)
    logger.info("LOADING dim_department")
    logger.info("=" * 70)

    source_count = get_row_count(cursor, f"{SOURCE_DB}.department")
    logger.info(f"  Source records: {source_count:,}")

    # Create table if not exists
    if not table_exists(cursor, TARGET_DB, 'dim_department'):
        create_sql = f"""
        CREATE TABLE {TARGET_DB}.dim_department (
            account_id VARCHAR(36) NOT NULL,
            workspace_id VARCHAR(36) NOT NULL,
            department_sk INT NOT NULL,
            department_id VARCHAR(36) NOT NULL,
            department_name VARCHAR(255),
            department_code VARCHAR(50),
            description VARCHAR(500),
            is_active BOOLEAN,
            created_at DATETIME,
            updated_at DATETIME
        )
        PRIMARY KEY (account_id, workspace_id, department_sk)
        DISTRIBUTED BY HASH(account_id, workspace_id) BUCKETS 16
        PROPERTIES ("replication_num" = "1")
        """
        execute_sql(cursor, create_sql, "Creating dim_department")

    truncate_table(cursor, f"{TARGET_DB}.dim_department")

    sql = f"""
    INSERT INTO {TARGET_DB}.dim_department (
        account_id, workspace_id, department_sk,
        department_id, department_name, department_code,
        description, is_active, created_at, updated_at
    )
    SELECT
        COALESCE(account_id, 'UNKNOWN') AS account_id,
        COALESCE(workspace_id, 'UNKNOWN') AS workspace_id,
        ROW_NUMBER() OVER (ORDER BY department_id) AS department_sk,
        department_id,
        department_name,
        department_code,
        department_description AS description,
        TRUE AS is_active,
        NOW() AS created_at,
        NOW() AS updated_at
    FROM {SOURCE_DB}.department
    ORDER BY department_id
    """

    execute_sql(cursor, sql, "Inserting departments")
    row_count = get_row_count(cursor, f"{TARGET_DB}.dim_department")
    logger.info(f"✓ dim_department loaded: {row_count:,} rows\n")
    return row_count


def load_dim_designation(cursor) -> int:
    """Load designation dimension."""
    logger.info("=" * 70)
    logger.info("LOADING dim_designation")
    logger.info("=" * 70)

    source_count = get_row_count(cursor, f"{SOURCE_DB}.designation")
    logger.info(f"  Source records: {source_count:,}")

    # Create table if not exists
    if not table_exists(cursor, TARGET_DB, 'dim_designation'):
        create_sql = f"""
        CREATE TABLE {TARGET_DB}.dim_designation (
            account_id VARCHAR(36) NOT NULL,
            workspace_id VARCHAR(36) NOT NULL,
            designation_sk INT NOT NULL,
            designation_id VARCHAR(36) NOT NULL,
            designation_name VARCHAR(255),
            designation_code VARCHAR(50),
            description VARCHAR(500),
            is_active BOOLEAN,
            created_at DATETIME,
            updated_at DATETIME
        )
        PRIMARY KEY (account_id, workspace_id, designation_sk)
        DISTRIBUTED BY HASH(account_id, workspace_id) BUCKETS 16
        PROPERTIES ("replication_num" = "1")
        """
        execute_sql(cursor, create_sql, "Creating dim_designation")

    truncate_table(cursor, f"{TARGET_DB}.dim_designation")

    sql = f"""
    INSERT INTO {TARGET_DB}.dim_designation (
        account_id, workspace_id, designation_sk,
        designation_id, designation_name, designation_code,
        description, is_active, created_at, updated_at
    )
    SELECT
        COALESCE(account_id, 'UNKNOWN') AS account_id,
        COALESCE(workspace_id, 'UNKNOWN') AS workspace_id,
        ROW_NUMBER() OVER (ORDER BY designation_id) AS designation_sk,
        designation_id,
        designation_name,
        designation_code,
        designation_description AS description,
        TRUE AS is_active,
        NOW() AS created_at,
        NOW() AS updated_at
    FROM {SOURCE_DB}.designation
    ORDER BY designation_id
    """

    execute_sql(cursor, sql, "Inserting designations")
    row_count = get_row_count(cursor, f"{TARGET_DB}.dim_designation")
    logger.info(f"✓ dim_designation loaded: {row_count:,} rows\n")
    return row_count


def load_dim_sales_activity_type(cursor) -> int:
    """Load sales activity type dimension."""
    logger.info("=" * 70)
    logger.info("LOADING dim_sales_activity_type")
    logger.info("=" * 70)

    source_count = get_row_count(cursor, f"{SOURCE_DB}.crm_sales_activity_type")
    logger.info(f"  Source records: {source_count:,}")

    # Create table if not exists
    if not table_exists(cursor, TARGET_DB, 'dim_sales_activity_type'):
        create_sql = f"""
        CREATE TABLE {TARGET_DB}.dim_sales_activity_type (
            sales_activity_type_sk INT NOT NULL,
            sales_activity_type_id INT NOT NULL,
            activity_type_name VARCHAR(255),
            activity_type_code VARCHAR(50),
            description VARCHAR(500),
            is_active BOOLEAN,
            created_at DATETIME,
            updated_at DATETIME
        )
        PRIMARY KEY (sales_activity_type_sk)
        DISTRIBUTED BY HASH(sales_activity_type_sk) BUCKETS 1
        PROPERTIES ("replication_num" = "1")
        """
        execute_sql(cursor, create_sql, "Creating dim_sales_activity_type")

    truncate_table(cursor, f"{TARGET_DB}.dim_sales_activity_type")

    sql = f"""
    INSERT INTO {TARGET_DB}.dim_sales_activity_type (
        sales_activity_type_sk, sales_activity_type_id,
        activity_type_name, activity_type_code,
        description, is_active, created_at, updated_at
    )
    SELECT
        ROW_NUMBER() OVER (ORDER BY sales_activity_type_id) AS sales_activity_type_sk,
        sales_activity_type_id,
        sales_activity_type_name AS activity_type_name,
        NULL AS activity_type_code,
        NULL AS description,
        TRUE AS is_active,
        NOW() AS created_at,
        NOW() AS updated_at
    FROM {SOURCE_DB}.crm_sales_activity_type
    ORDER BY sales_activity_type_id
    """

    execute_sql(cursor, sql, "Inserting sales activity types")
    row_count = get_row_count(cursor, f"{TARGET_DB}.dim_sales_activity_type")
    logger.info(f"✓ dim_sales_activity_type loaded: {row_count:,} rows\n")
    return row_count


# =============================================================================
# Fact Loaders
# =============================================================================

def load_fact_employee_daily(cursor) -> int:
    """Load daily employee performance facts."""
    logger.info("=" * 70)
    logger.info("LOADING fact_employee_daily")
    logger.info("=" * 70)

    if not table_exists(cursor, TARGET_DB, 'fact_employee_daily'):
        logger.warning(f"  ⚠ Table fact_employee_daily does not exist, skipping")
        return 0

    truncate_table(cursor, f"{TARGET_DB}.fact_employee_daily")

    sql = f"""
    INSERT INTO {TARGET_DB}.fact_employee_daily (
        account_id, workspace_id, control_unit_id, date_sk, employee_sk,
        total_enquiries, quoted_count, won_count, lost_count,
        total_revenue, gross_profit, created_at
    )
    SELECT
        de.account_id,
        de.workspace_id,
        de.control_unit_id,
        CAST(DATE_FORMAT(e.created_at, '%Y%m%d') AS INT) AS date_sk,
        de.employee_sk,
        COUNT(DISTINCT e.enquiry_id) AS total_enquiries,
        SUM(CASE WHEN ps.price_sheet_id IS NOT NULL THEN 1 ELSE 0 END) AS quoted_count,
        0 AS won_count,
        0 AS lost_count,
        0.00 AS total_revenue,
        0.00 AS gross_profit,
        NOW() AS created_at
    FROM {SOURCE_DB}.crm_enquiry e
    INNER JOIN {TARGET_DB}.dim_employee de
        ON e.created_by = de.account_user_id
        AND e.account_id = de.account_id
        AND e.workspace_id = de.workspace_id
    LEFT JOIN {SOURCE_DB}.re_price_sheet ps
        ON e.enquiry_id = ps.enquiry_id
    WHERE e.created_at IS NOT NULL
      AND e.created_by IS NOT NULL
    GROUP BY
        de.account_id, de.workspace_id, de.control_unit_id,
        CAST(DATE_FORMAT(e.created_at, '%Y%m%d') AS INT),
        de.employee_sk
    """

    execute_sql(cursor, sql, "Inserting daily employee facts")
    row_count = get_row_count(cursor, f"{TARGET_DB}.fact_employee_daily")
    logger.info(f"✓ fact_employee_daily loaded: {row_count:,} rows\n")
    return row_count


def load_fact_employee_job_type_daily(cursor) -> int:
    """Load daily employee job type breakdown."""
    logger.info("=" * 70)
    logger.info("LOADING fact_employee_job_type_daily")
    logger.info("=" * 70)

    if not table_exists(cursor, TARGET_DB, 'fact_employee_job_type_daily'):
        logger.warning(f"  ⚠ Table fact_employee_job_type_daily does not exist, skipping")
        return 0

    truncate_table(cursor, f"{TARGET_DB}.fact_employee_job_type_daily")

    sql = f"""
    INSERT INTO {TARGET_DB}.fact_employee_job_type_daily (
        account_id, workspace_id, control_unit_id, date_sk,
        employee_sk, job_type_sk, enquiry_count, won_count, revenue, created_at
    )
    SELECT
        de.account_id,
        de.workspace_id,
        de.control_unit_id,
        CAST(DATE_FORMAT(e.created_at, '%Y%m%d') AS INT) AS date_sk,
        de.employee_sk,
        djt.job_type_sk,
        COUNT(DISTINCT e.enquiry_id) AS enquiry_count,
        0 AS won_count,
        0.00 AS revenue,
        NOW() AS created_at
    FROM {SOURCE_DB}.crm_enquiry e
    INNER JOIN {TARGET_DB}.dim_employee de
        ON e.created_by = de.account_user_id
        AND e.account_id = de.account_id
        AND e.workspace_id = de.workspace_id
    INNER JOIN {TARGET_DB}.dim_job_type djt
        ON e.job_type_id = djt.job_type_id
    WHERE e.created_at IS NOT NULL
      AND e.created_by IS NOT NULL
      AND e.job_type_id IS NOT NULL
    GROUP BY
        de.account_id, de.workspace_id, de.control_unit_id,
        CAST(DATE_FORMAT(e.created_at, '%Y%m%d') AS INT),
        de.employee_sk, djt.job_type_sk
    """

    execute_sql(cursor, sql, "Inserting job type breakdown")
    row_count = get_row_count(cursor, f"{TARGET_DB}.fact_employee_job_type_daily")
    logger.info(f"✓ fact_employee_job_type_daily loaded: {row_count:,} rows\n")
    return row_count


# =============================================================================
# Main ETL Orchestration
# =============================================================================

def print_summary(row_counts: Dict[str, int]) -> None:
    """Print ETL summary statistics."""
    logger.info("\n")
    logger.info("=" * 70)
    logger.info("ETL SUMMARY")
    logger.info("=" * 70)

    # Separate dimensions and facts
    dimensions = {k: v for k, v in row_counts.items() if k.startswith('dim_')}
    facts = {k: v for k, v in row_counts.items() if k.startswith('fact_')}

    logger.info("\nDIMENSION TABLES:")
    for table_name, count in sorted(dimensions.items()):
        logger.info(f"  {table_name:<40} {count:>10,} rows")

    logger.info("\nFACT TABLES:")
    for table_name, count in sorted(facts.items()):
        logger.info(f"  {table_name:<40} {count:>10,} rows")

    logger.info("\n" + "=" * 70)
    logger.info(f"Total records loaded: {sum(row_counts.values()):,}")
    logger.info("=" * 70)


def run_comprehensive_etl() -> bool:
    """Run complete comprehensive ETL process."""
    conn = None
    cursor = None

    try:
        # Connect to database
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute(f"USE {TARGET_DB}")

        # Track row counts
        row_counts = {}

        # Print header
        logger.info("\n")
        logger.info("*" * 70)
        logger.info("COMPREHENSIVE ETL PROCESS")
        logger.info(f"Started: {datetime.now():%Y-%m-%d %H:%M:%S}")
        logger.info(f"Source: {SOURCE_DB}")
        logger.info(f"Target: {TARGET_DB}")
        logger.info("*" * 70)
        logger.info("\n")

        # =================================================================
        # PHASE 1: LOAD DIMENSIONS
        # =================================================================
        logger.info("PHASE 1: LOADING DIMENSIONS\n")

        row_counts['dim_date'] = load_dim_date(cursor)
        conn.commit()

        row_counts['dim_job_type'] = load_dim_job_type(cursor)
        conn.commit()

        row_counts['dim_employee'] = load_dim_employee(cursor)
        conn.commit()

        row_counts['dim_organization'] = load_dim_organization(cursor)
        conn.commit()

        row_counts['dim_company_level'] = load_dim_company_level(cursor)
        conn.commit()

        row_counts['dim_department'] = load_dim_department(cursor)
        conn.commit()

        row_counts['dim_designation'] = load_dim_designation(cursor)
        conn.commit()

        row_counts['dim_sales_activity_type'] = load_dim_sales_activity_type(cursor)
        conn.commit()

        # =================================================================
        # PHASE 2: LOAD FACTS
        # =================================================================
        logger.info("\nPHASE 2: LOADING FACTS\n")

        row_counts['fact_employee_daily'] = load_fact_employee_daily(cursor)
        conn.commit()

        row_counts['fact_employee_job_type_daily'] = (
            load_fact_employee_job_type_daily(cursor)
        )
        conn.commit()

        # Print summary
        print_summary(row_counts)

        logger.info("\n")
        logger.info("*" * 70)
        logger.info("✓ COMPREHENSIVE ETL COMPLETED SUCCESSFULLY!")
        logger.info(f"Finished: {datetime.now():%Y-%m-%d %H:%M:%S}")
        logger.info("*" * 70)

        return True

    except Exception as err:
        logger.error(f"\n✗ ETL FAILED: {err}")
        if conn:
            conn.rollback()
        return False

    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()
            logger.info("\nDatabase connection closed")


# =============================================================================
# Entry Point
# =============================================================================

def main():
    """Main entry point."""
    success = run_comprehensive_etl()
    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()
