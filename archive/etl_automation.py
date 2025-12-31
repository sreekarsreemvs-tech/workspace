#!/usr/bin/env python3
"""
StarRocks ETL Automation Script.

Loads data from c1s1_billing_crm_dev_starrocks into c1s1_billing_analytics
dimension and fact tables.

Author: VoltusWave
Date: 2025-12-23
"""

import logging
import sys
from datetime import datetime
from typing import Dict, List, Tuple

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
            logging.FileHandler(f'etl_{datetime.now():%Y%m%d_%H%M%S}.log'),
            logging.StreamHandler(sys.stdout)
        ]
    )
    return logging.getLogger(__name__)


logger = setup_logging()


# =============================================================================
# Database Connection
# =============================================================================

def get_connection() -> pymysql.connections.Connection:
    """
    Create and return StarRocks database connection.

    Returns:
        pymysql connection object
    """
    try:
        conn = pymysql.connect(**STARROCKS_CONFIG)
        logger.info("✓ Connected to StarRocks successfully")
        return conn
    except pymysql.Error as e:
        logger.error(f"✗ Failed to connect to StarRocks: {e}")
        sys.exit(1)


# =============================================================================
# ETL Functions
# =============================================================================

def execute_sql(cursor, sql: str, description: str) -> int:
    """
    Execute SQL and return affected rows.

    Args:
        cursor: Database cursor
        sql: SQL query to execute
        description: Human-readable description of the operation

    Returns:
        Number of affected rows
    """
    try:
        logger.info(f"Executing: {description}")
        cursor.execute(sql)
        affected_rows = cursor.rowcount
        logger.info(f"  → Affected {affected_rows} rows")
        return affected_rows
    except pymysql.Error as e:
        logger.error(f"  ✗ Error in {description}: {e}")
        raise


def truncate_table(cursor, table_name: str) -> None:
    """Truncate a table."""
    execute_sql(cursor, f"TRUNCATE TABLE {table_name}",
               f"Truncating {table_name}")


def get_row_count(cursor, table_name: str) -> int:
    """Get row count from a table."""
    cursor.execute(f"SELECT COUNT(*) AS cnt FROM {table_name}")
    return cursor.fetchone()['cnt']


# =============================================================================
# Dimension Loaders
# =============================================================================

def load_dim_date(cursor) -> int:
    """
    Load date dimension for 2025-2026 (730 days).

    Returns:
        Number of rows loaded
    """
    logger.info("=" * 60)
    logger.info("STEP 1: Loading dim_date")
    logger.info("=" * 60)

    truncate_table(cursor, f"{TARGET_DB}.dim_date")

    sql = f"""
    INSERT INTO {TARGET_DB}.dim_date (
        date_sk, full_date,
        day_of_week, day_of_week_name, day_of_month, day_of_year,
        is_weekend, is_weekday,
        week_of_year, week_start_date, week_end_date, year_week,
        month_number, month_name, month_short_name, year_month,
        quarter_number, quarter_name, year_quarter,
        year_number,
        is_current_day, is_current_week, is_current_month,
        is_current_quarter, is_current_year,
        days_from_today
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
    logger.info(f"✓ dim_date loaded: {row_count} rows")
    return row_count


def load_dim_employee(cursor) -> int:
    """
    Load employee dimension from source.

    Returns:
        Number of rows loaded
    """
    logger.info("=" * 60)
    logger.info("STEP 2: Loading dim_employee")
    logger.info("=" * 60)

    truncate_table(cursor, f"{TARGET_DB}.dim_employee")

    sql = f"""
    INSERT INTO {TARGET_DB}.dim_employee (
        account_id, workspace_id, control_unit_id, employee_sk,
        employee_id, account_user_id, employee_code,
        employee_name, first_name, middle_name, last_name,
        display_name, salutation, profile_photo_url,
        date_of_birth, gender_id, marital_status_id, nationality_id,
        department_id, department_name,
        designation_id, designation_name,
        is_active, created_at, updated_at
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
    """

    execute_sql(cursor, sql, "Inserting employees")
    row_count = get_row_count(cursor, f"{TARGET_DB}.dim_employee")
    logger.info(f"✓ dim_employee loaded: {row_count} rows")
    return row_count


# =============================================================================
# Fact Loaders
# =============================================================================

def load_fact_employee_daily(cursor) -> int:
    """
    Load daily employee performance facts.

    Returns:
        Number of rows loaded
    """
    logger.info("=" * 60)
    logger.info("STEP 3: Loading fact_employee_daily")
    logger.info("=" * 60)

    truncate_table(cursor, f"{TARGET_DB}.fact_employee_daily")

    sql = f"""
    INSERT INTO {TARGET_DB}.fact_employee_daily (
        account_id, workspace_id, control_unit_id,
        date_sk, employee_sk,
        total_enquiries, quoted_count, won_count, lost_count,
        total_revenue, gross_profit,
        created_at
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
    logger.info(f"✓ fact_employee_daily loaded: {row_count} rows")
    return row_count


def load_fact_employee_job_type_daily(cursor) -> int:
    """
    Load daily employee job type breakdown.

    Returns:
        Number of rows loaded
    """
    logger.info("=" * 60)
    logger.info("STEP 4: Loading fact_employee_job_type_daily")
    logger.info("=" * 60)

    truncate_table(cursor, f"{TARGET_DB}.fact_employee_job_type_daily")

    sql = f"""
    INSERT INTO {TARGET_DB}.fact_employee_job_type_daily (
        account_id, workspace_id, control_unit_id,
        date_sk, employee_sk, job_type_sk,
        enquiry_count, won_count, revenue,
        created_at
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
    logger.info(f"✓ fact_employee_job_type_daily loaded: {row_count} rows")
    return row_count


# =============================================================================
# Main ETL Orchestration
# =============================================================================

def print_summary(cursor, row_counts: Dict[str, int]) -> None:
    """Print ETL summary statistics."""
    logger.info("=" * 60)
    logger.info("ETL SUMMARY")
    logger.info("=" * 60)

    for table_name, count in row_counts.items():
        logger.info(f"  {table_name:<35} {count:>10,} rows")

    logger.info("=" * 60)
    logger.info(f"Total records loaded: {sum(row_counts.values()):,}")
    logger.info("=" * 60)


def run_etl() -> bool:
    """
    Run complete ETL process.

    Returns:
        True if successful, False otherwise
    """
    conn = None
    cursor = None

    try:
        # Connect to database
        conn = get_connection()
        cursor = conn.cursor()

        # Use target database
        cursor.execute(f"USE {TARGET_DB}")

        # Track row counts
        row_counts = {}

        # Execute ETL steps
        logger.info("\n")
        logger.info("*" * 60)
        logger.info("Starting ETL Process")
        logger.info(f"Time: {datetime.now():%Y-%m-%d %H:%M:%S}")
        logger.info("*" * 60)
        logger.info("\n")

        # Load dimensions
        row_counts['dim_date'] = load_dim_date(cursor)
        conn.commit()

        row_counts['dim_employee'] = load_dim_employee(cursor)
        conn.commit()

        # Load facts
        row_counts['fact_employee_daily'] = load_fact_employee_daily(cursor)
        conn.commit()

        row_counts['fact_employee_job_type_daily'] = (
            load_fact_employee_job_type_daily(cursor)
        )
        conn.commit()

        # Print summary
        print_summary(cursor, row_counts)

        logger.info("\n")
        logger.info("*" * 60)
        logger.info("✓ ETL COMPLETED SUCCESSFULLY!")
        logger.info(f"Time: {datetime.now():%Y-%m-%d %H:%M:%S}")
        logger.info("*" * 60)

        return True

    except Exception as e:
        logger.error(f"\n✗ ETL FAILED: {e}")
        if conn:
            conn.rollback()
        return False

    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()
            logger.info("Database connection closed")


# =============================================================================
# Entry Point
# =============================================================================

def main():
    """Main entry point."""
    success = run_etl()
    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()
