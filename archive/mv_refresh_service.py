#!/usr/bin/env python3
"""
Materialized View Auto-Refresh Service for StarRocks.

Monitors source tables (employee, crm_enquiry, etc.) for changes and
automatically refreshes materialized views when data updates are detected.

Follows PEP8 and Zen of Python principles.

Author: VoltusWave
Date: 2025-12-24
"""

import time
import logging
import sys
from datetime import datetime
from typing import Dict, Set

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

# Tables to monitor for changes
MONITORED_TABLES = {
    f'{SOURCE_DB}.employee': ['mv_fact_employee_daily', 'mv_fact_employee_job_type_daily'],
    f'{SOURCE_DB}.crm_enquiry': ['mv_fact_employee_daily', 'mv_fact_employee_job_type_daily'],
    f'{SOURCE_DB}.re_price_sheet': ['mv_fact_employee_daily'],
    f'{TARGET_DB}.dim_employee': ['mv_fact_employee_daily', 'mv_fact_employee_job_type_daily'],
    f'{TARGET_DB}.dim_job_type': ['mv_fact_employee_job_type_daily'],
}

# Check interval in seconds
CHECK_INTERVAL = 10

# =============================================================================
# Logging Setup
# =============================================================================

def setup_logging() -> logging.Logger:
    """Configure logging with timestamp."""
    log_format = '%(asctime)s - %(levelname)s - %(message)s'
    logging.basicConfig(
        level=logging.INFO,
        format=log_format,
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler('/home/voltus-wave/starrocks/mv_refresh_service.log')
        ]
    )
    return logging.getLogger(__name__)


logger = setup_logging()


# =============================================================================
# Database Functions
# =============================================================================

def get_connection():
    """Create and return StarRocks connection."""
    return pymysql.connect(**STARROCKS_CONFIG)


def get_table_checksum(cursor, table_name: str) -> int:
    """
    Get a checksum representing current state of table.
    Uses row count + max updated_at timestamp as simple checksum.
    """
    try:
        # Parse database and table
        if '.' in table_name:
            db, tbl = table_name.split('.')
        else:
            db = SOURCE_DB
            tbl = table_name

        # Get row count
        cursor.execute(f"SELECT COUNT(*) as cnt FROM {db}.{tbl}")
        count = cursor.fetchone()['cnt']

        # Try to get max timestamp if updated_at column exists
        try:
            cursor.execute(f"""
                SELECT UNIX_TIMESTAMP(MAX(updated_at)) as max_ts
                FROM {db}.{tbl}
            """)
            result = cursor.fetchone()
            max_ts = result['max_ts'] if result['max_ts'] else 0
        except:
            # If updated_at doesn't exist, try created_at
            try:
                cursor.execute(f"""
                    SELECT UNIX_TIMESTAMP(MAX(created_at)) as max_ts
                    FROM {db}.{tbl}
                """)
                result = cursor.fetchone()
                max_ts = result['max_ts'] if result['max_ts'] else 0
            except:
                # No timestamp column, just use count
                max_ts = 0

        # Combine count and timestamp as checksum
        checksum = count * 1000000 + int(max_ts)
        return checksum

    except Exception as e:
        logger.error(f"Error getting checksum for {table_name}: {e}")
        return 0


def refresh_materialized_view(cursor, mv_name: str) -> bool:
    """Refresh a materialized view."""
    try:
        logger.info(f"  Refreshing {mv_name}...")
        cursor.execute(f"REFRESH MATERIALIZED VIEW {TARGET_DB}.{mv_name}")
        logger.info(f"  ✓ {mv_name} refreshed successfully")
        return True
    except Exception as e:
        logger.error(f"  ✗ Error refreshing {mv_name}: {e}")
        return False


def get_mv_row_count(cursor, mv_name: str) -> int:
    """Get current row count of materialized view."""
    try:
        cursor.execute(f"SELECT COUNT(*) as cnt FROM {TARGET_DB}.{mv_name}")
        return cursor.fetchone()['cnt']
    except:
        return 0


# =============================================================================
# Main Monitoring Loop
# =============================================================================

def monitor_and_refresh():
    """
    Main monitoring loop.

    Continuously monitors source tables for changes and refreshes
    materialized views when changes are detected.
    """
    logger.info("=" * 70)
    logger.info("MATERIALIZED VIEW AUTO-REFRESH SERVICE")
    logger.info(f"Started: {datetime.now():%Y-%m-%d %H:%M:%S}")
    logger.info(f"Check interval: {CHECK_INTERVAL} seconds")
    logger.info(f"Monitoring {len(MONITORED_TABLES)} tables")
    logger.info("=" * 70)

    # Initialize checksums
    last_checksums: Dict[str, int] = {}

    conn = None
    iteration = 0

    try:
        while True:
            iteration += 1

            try:
                # Get fresh connection each iteration
                if conn:
                    conn.close()
                conn = get_connection()
                cursor = conn.cursor()

                logger.info(f"\n[Iteration #{iteration}] Checking for changes...")

                # Track which MVs need refresh
                mvs_to_refresh: Set[str] = set()

                # Check each monitored table
                for table_name, dependent_mvs in MONITORED_TABLES.items():
                    current_checksum = get_table_checksum(cursor, table_name)

                    # First run - just record checksums
                    if table_name not in last_checksums:
                        last_checksums[table_name] = current_checksum
                        logger.info(f"  {table_name}: Initialized (checksum: {current_checksum})")
                        continue

                    # Check if changed
                    if current_checksum != last_checksums[table_name]:
                        logger.info(f"  ⚡ {table_name}: CHANGED (was: {last_checksums[table_name]}, now: {current_checksum})")
                        last_checksums[table_name] = current_checksum

                        # Mark dependent MVs for refresh
                        for mv in dependent_mvs:
                            mvs_to_refresh.add(mv)
                    else:
                        logger.debug(f"  {table_name}: No change")

                # Refresh MVs if needed
                if mvs_to_refresh:
                    logger.info(f"\n  Refreshing {len(mvs_to_refresh)} materialized views...")

                    for mv_name in mvs_to_refresh:
                        before_count = get_mv_row_count(cursor, mv_name)
                        refresh_materialized_view(cursor, mv_name)
                        after_count = get_mv_row_count(cursor, mv_name)
                        logger.info(f"  {mv_name}: {before_count} → {after_count} rows")

                    logger.info(f"  ✓ All MVs refreshed at {datetime.now():%H:%M:%S}")
                else:
                    logger.info(f"  No changes detected - MVs are up to date")

            except Exception as e:
                logger.error(f"Error in monitoring iteration: {e}")
                # Don't exit, just wait and retry

            # Wait before next check
            time.sleep(CHECK_INTERVAL)

    except KeyboardInterrupt:
        logger.info("\n\nShutdown requested by user (Ctrl+C)")
        logger.info("Stopping auto-refresh service...")

    finally:
        if conn:
            conn.close()
        logger.info("Service stopped")
        logger.info("=" * 70)


# =============================================================================
# Entry Point
# =============================================================================

def main():
    """Main entry point."""
    try:
        monitor_and_refresh()
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
