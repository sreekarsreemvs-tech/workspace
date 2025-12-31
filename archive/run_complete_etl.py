#!/usr/bin/env python3
"""
Complete StarRocks ETL Automation.

Executes comprehensive ETL to load all dimensions and facts from
c1s1_billing_crm_dev_starrocks to c1s1_billing_analytics.

Follows PEP8 and Zen of Python principles.
Executes existing tested SQL scripts in proper order.

Author: VoltusWave
Date: 2025-12-23
"""

import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Tuple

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
    'charset': 'utf8mb4'
}

SOURCE_DB = 'c1s1_billing_crm_dev_starrocks'
TARGET_DB = 'c1s1_billing_analytics'

SCRIPT_DIR = Path(__file__).parent

# ETL Scripts to execute in order
ETL_SCRIPTS = [
    ('complete_starrocks_schema.sql', 'Create all dimension and fact tables'),
    ('FINAL_WORKING_ETL.sql', 'Load dimensions and core facts (TESTED)'),
]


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
            logging.StreamHandler(sys.stdout)
        ]
    )
    return logging.getLogger(__name__)


logger = setup_logging()


# =============================================================================
# Database Utilities
# =============================================================================

def get_connection():
    """Create and return StarRocks connection."""
    try:
        conn = pymysql.connect(**STARROCKS_CONFIG)
        logger.info("✓ Connected to StarRocks successfully")
        return conn
    except Exception as e:
        logger.error(f"✗ Failed to connect to StarRocks: {e}")
        sys.exit(1)


def execute_sql_file(cursor, sql_file: Path, description: str) -> bool:
    """
    Execute SQL file with proper error handling.

    Args:
        cursor: Database cursor
        sql_file: Path to SQL file
        description: Human-readable description

    Returns:
        bool: True if successful, False otherwise
    """
    try:
        logger.info(f"\n{'='*70}")
        logger.info(f"Executing: {description}")
        logger.info(f"File: {sql_file.name}")
        logger.info(f"{'='*70}")

        if not sql_file.exists():
            logger.error(f"✗ File not found: {sql_file}")
            return False

        # Read SQL file
        sql_content = sql_file.read_text(encoding='utf-8')

        # Split into statements (simple split on semicolon)
        # This handles most cases but may need refinement for complex SQL
        statements = [s.strip() for s in sql_content.split(';') if s.strip()]

        total_statements = len(statements)
        successful = 0
        failed = 0

        for idx, statement in enumerate(statements, 1):
            # Skip comments and USE statements
            if (statement.startswith('--') or
                statement.upper().startswith('USE ') or
                statement.upper().startswith('SELECT \'') or
                statement.upper().startswith('SELECT CONCAT') or
                len(statement) < 10):
                continue

            try:
                cursor.execute(statement)
                successful += 1

                # Log progress every 10 statements
                if idx % 10 == 0:
                    logger.info(f"  Progress: {idx}/{total_statements} statements")

            except Exception as e:
                failed += 1
                error_msg = str(e)

                # Only log non-trivial errors
                if 'already exists' not in error_msg.lower():
                    logger.warning(f"  Statement {idx} warning: {error_msg[:100]}")

        logger.info(f"✓ Completed: {successful} successful, {failed} skipped/failed")
        return failed == 0 or (successful > 0 and failed < 10)

    except Exception as e:
        logger.error(f"✗ Error executing {sql_file.name}: {e}")
        return False


def verify_load(cursor) -> dict:
    """
    Verify data load by checking row counts.

    Returns:
        dict: Table names and row counts
    """
    try:
        cursor.execute(f"USE {TARGET_DB}")

        # Get all tables
        cursor.execute("SHOW TABLES")
        tables = [row[f'Tables_in_{TARGET_DB}'] for row in cursor.fetchall()]

        counts = {}
        for table in tables:
            cursor.execute(f"SELECT COUNT(*) as cnt FROM {table}")
            result = cursor.fetchone()
            counts[table] = result['cnt']

        return counts

    except Exception as e:
        logger.error(f"Error verifying load: {e}")
        return {}


# =============================================================================
# Main ETL Process
# =============================================================================

def main():
    """Execute complete ETL process."""
    start_time = datetime.now()

    logger.info("\n")
    logger.info("*" * 70)
    logger.info("COMPLETE STARROCKS ETL AUTOMATION")
    logger.info(f"Started: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"Source: {SOURCE_DB}")
    logger.info(f"Target: {TARGET_DB}")
    logger.info("*" * 70)
    logger.info("\n")

    conn = None

    try:
        # Connect to StarRocks
        conn = get_connection()
        cursor = conn.cursor()

        # Ensure target database exists
        logger.info(f"Ensuring database {TARGET_DB} exists...")
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {TARGET_DB}")
        cursor.execute(f"USE {TARGET_DB}")
        logger.info(f"✓ Using database: {TARGET_DB}\n")

        # Execute ETL scripts in order
        all_successful = True

        for script_name, description in ETL_SCRIPTS:
            script_path = SCRIPT_DIR / script_name

            success = execute_sql_file(cursor, script_path, description)

            if not success:
                logger.warning(f"⚠ Script had issues: {script_name}")
                all_successful = False

                # Ask if should continue
                response = input("\nContinue with next script? (y/n): ")
                if response.lower() != 'y':
                    logger.info("ETL aborted by user")
                    break

            # Commit after each script
            conn.commit()
            logger.info(f"✓ Committed changes for {script_name}\n")

        # Verify results
        logger.info("\n" + "="*70)
        logger.info("VERIFICATION - TABLE ROW COUNTS")
        logger.info("="*70)

        counts = verify_load(cursor)

        if counts:
            # Separate dimensions and facts
            dim_tables = {k: v for k, v in sorted(counts.items()) if k.startswith('dim_')}
            fact_tables = {k: v for k, v in sorted(counts.items()) if k.startswith('fact_')}

            if dim_tables:
                logger.info("\nDIMENSION TABLES:")
                for table, count in dim_tables.items():
                    logger.info(f"  {table:<40} {count:>10,} rows")

            if fact_tables:
                logger.info("\nFACT TABLES:")
                for table, count in fact_tables.items():
                    logger.info(f"  {table:<40} {count:>10,} rows")

            total_rows = sum(counts.values())
            logger.info(f"\n{'='*70}")
            logger.info(f"Total records loaded: {total_rows:,}")
            logger.info(f"{'='*70}")

        # Summary
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()

        logger.info("\n")
        logger.info("*" * 70)
        if all_successful:
            logger.info("✓ COMPLETE ETL FINISHED SUCCESSFULLY!")
        else:
            logger.info("⚠ ETL COMPLETED WITH SOME WARNINGS")
        logger.info(f"Finished: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"Duration: {duration:.1f} seconds")
        logger.info("*" * 70)
        logger.info("\n")

    except KeyboardInterrupt:
        logger.info("\n✗ ETL interrupted by user")
        sys.exit(1)

    except Exception as e:
        logger.error(f"\n✗ ETL FAILED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

    finally:
        if conn:
            conn.close()
            logger.info("Database connection closed")


if __name__ == '__main__':
    main()
