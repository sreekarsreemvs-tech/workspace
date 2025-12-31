#!/usr/bin/env python3
"""
Retry migration for failed tables only.

This script reads the latest migration log, extracts failed tables,
and re-runs migration only for those tables.
"""

import os
import sys
import re
import logging
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

# Import from original migration script
import importlib.util
spec = importlib.util.spec_from_file_location(
    "migration",
    "/home/voltus-wave/starrocks/mysql_to_starrocks.py"
)
migration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migration)

# Load environment variables
load_dotenv()

# Setup logging
LOG_DIR = Path(__file__).parent / 'logs'
timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
log_file = LOG_DIR / f'retry_failed_{timestamp}.log'

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)


def get_latest_log_file():
    """Get the most recent COMPLETED migration log file."""
    # Only look for migration_*.log files, not retry_failed_*.log
    log_files = sorted(LOG_DIR.glob('migration_*.log'), reverse=True)
    if not log_files:
        logger.error("No migration log files found")
        return None

    # Find the first log file that has "Migration Summary" (completed)
    for log_file in log_files:
        with open(log_file, 'r') as f:
            content = f.read()
            if 'Migration Summary' in content and 'Failed tables:' in content:
                logger.info(f"Using completed migration log: {log_file}")
                return log_file

    # Fallback to most recent
    logger.warning(
        "No completed migration log found, using most recent: "
        f"{log_files[0]}"
    )
    return log_files[0]


def extract_failed_tables(log_file):
    """Extract list of failed tables from log file.

    Args:
        log_file: Path to log file

    Returns:
        list: List of failed table names
    """
    logger.info(f"Reading failed tables from: {log_file}")

    with open(log_file, 'r') as f:
        content = f.read()

    # Look for "Failed tables:" line
    match = re.search(r'Failed tables: (.+)', content)
    if not match:
        logger.warning("No 'Failed tables:' line found in log")
        return []

    # Parse comma-separated table names
    tables_str = match.group(1)
    tables = [t.strip() for t in tables_str.split(',')]

    logger.info(f"Found {len(tables)} failed tables")
    return tables


def fix_partition_column_selection(mysql_schema):
    """Select appropriate partition column, excluding BOOLEAN types.

    Args:
        mysql_schema: MySQL table schema

    Returns:
        str or None: Partition column name
    """
    # Strategy 1: Numeric primary key (excluding BOOLEAN/TINYINT(1))
    for col_name, col_type, _, key_type in mysql_schema:
        if key_type == 'PRI':
            col_type_lower = col_type.lower()
            # Skip boolean/tinyint(1)
            if 'tinyint(1)' in col_type_lower or 'boolean' in col_type_lower:
                continue
            if any(t in col_type_lower for t in [
                'int', 'bigint', 'smallint', 'mediumint'
            ]):
                return col_name

    # Strategy 2: Any numeric column (excluding BOOLEAN)
    for col_name, col_type, _, _ in mysql_schema:
        col_type_lower = col_type.lower()
        # Skip boolean/tinyint(1)
        if 'tinyint(1)' in col_type_lower or 'boolean' in col_type_lower:
            continue
        if any(t in col_type_lower for t in [
            'bigint', 'int', 'smallint', 'mediumint'
        ]):
            return col_name

    # No suitable column found
    return None


def migrate_table_fixed(spark, table_name):
    """Migrate a single table with fixed partition logic.

    Args:
        spark: SparkSession
        table_name: Table name to migrate

    Returns:
        tuple: (success, row_count, error_message)
    """
    logger.info(f"\n{'='*60}")
    logger.info(f"Retrying table: {table_name}")
    logger.info(f"{'='*60}")

    try:
        # Get schema
        mysql_schema = migration.get_mysql_table_schema(table_name)
        if not mysql_schema:
            return False, 0, "Failed to fetch schema"

        # Create table if not exists
        if not migration.create_starrocks_table(table_name, mysql_schema):
            return False, 0, "Failed to create StarRocks table"

        # Build MySQL JDBC URL with zero date handling
        mysql_url = (
            f"jdbc:mysql://{migration.MYSQL_HOST}:"
            f"{migration.MYSQL_PORT}/{migration.MYSQL_SCHEMA}"
            f"?useSSL=false&allowPublicKeyRetrieval=true"
            f"&zeroDateTimeBehavior=convertToNull"
            f"&useUnicode=true&characterEncoding=UTF-8"
        )

        # Determine partition column (FIXED LOGIC)
        partition_column = fix_partition_column_selection(mysql_schema)
        num_partitions = 8

        logger.info(f"Reading data from MySQL table: {table_name}")

        if partition_column:
            # Get bounds
            try:
                bounds_query = (
                    f"(SELECT MIN(`{partition_column}`) as min_val, "
                    f"MAX(`{partition_column}`) as max_val "
                    f"FROM `{table_name}`) as bounds"
                )

                bounds_df = spark.read \
                    .format("jdbc") \
                    .option("url", mysql_url) \
                    .option("dbtable", bounds_query) \
                    .option("user", migration.MYSQL_USERNAME) \
                    .option("password", migration.MYSQL_PASSWORD) \
                    .option("driver", "com.mysql.cj.jdbc.Driver") \
                    .load()

                bounds_row = bounds_df.first()
                lower_bound = bounds_row['min_val']
                upper_bound = bounds_row['max_val']

                if (lower_bound is None or upper_bound is None or
                        lower_bound == upper_bound):
                    logger.warning(
                        f"Invalid bounds for '{partition_column}', "
                        f"using single partition"
                    )
                    partition_column = None
                else:
                    logger.info(
                        f"Using partition column: {partition_column} "
                        f"[{lower_bound}, {upper_bound}]"
                    )

                    df = spark.read \
                        .format("jdbc") \
                        .option("url", mysql_url) \
                        .option("dbtable", table_name) \
                        .option("user", migration.MYSQL_USERNAME) \
                        .option("password", migration.MYSQL_PASSWORD) \
                        .option("driver", "com.mysql.cj.jdbc.Driver") \
                        .option("partitionColumn", partition_column) \
                        .option("lowerBound", str(lower_bound)) \
                        .option("upperBound", str(upper_bound)) \
                        .option("numPartitions", str(num_partitions)) \
                        .option("fetchsize", "50000") \
                        .load()

            except Exception as e:
                logger.warning(
                    f"Error with partitioning on '{partition_column}': {e}"
                )
                partition_column = None

        if not partition_column:
            logger.info("Using single-partition read")
            df = spark.read \
                .format("jdbc") \
                .option("url", mysql_url) \
                .option("dbtable", table_name) \
                .option("user", migration.MYSQL_USERNAME) \
                .option("password", migration.MYSQL_PASSWORD) \
                .option("driver", "com.mysql.cj.jdbc.Driver") \
                .option("fetchsize", "50000") \
                .load()

        row_count = df.count()
        logger.info(f"Read {row_count:,} rows from {table_name}")

        if row_count == 0:
            logger.warning(f"Table {table_name} is empty")
            return True, 0, None

        # Repartition for write
        optimal_partitions = 8
        current_partitions = df.rdd.getNumPartitions()

        if current_partitions != optimal_partitions:
            if current_partitions > optimal_partitions:
                df = df.coalesce(optimal_partitions)
            else:
                df = df.repartition(optimal_partitions)

        # Write to StarRocks
        logger.info(
            f"Writing {row_count:,} rows to StarRocks "
            f"in {df.rdd.getNumPartitions()} parallel streams..."
        )

        starrocks_url = (
            f"jdbc:mysql://{migration.STARROCKS_HOST}:"
            f"{migration.STARROCKS_PORT}/{migration.STARROCKS_DATABASE}"
        )

        batch_size = 10000

        df.write \
            .format("jdbc") \
            .option("url", starrocks_url) \
            .option("dbtable", table_name) \
            .option("user", migration.STARROCKS_USERNAME) \
            .option("password", migration.STARROCKS_PASSWORD or '') \
            .option("driver", "com.mysql.cj.jdbc.Driver") \
            .option("batchsize", str(batch_size)) \
            .option("isolationLevel", "NONE") \
            .option("truncate", "false") \
            .option("numPartitions", str(df.rdd.getNumPartitions())) \
            .mode("append") \
            .save()

        logger.info(
            f"✓ Successfully migrated {table_name} ({row_count:,} rows)"
        )
        return True, row_count, None

    except Exception as e:
        error_msg = f"{type(e).__name__}: {str(e)}"
        logger.error(f"✗ Error: {error_msg}")
        logger.exception("Full traceback:")
        return False, 0, error_msg


def main():
    """Main retry process."""
    logger.info("\n" + "="*60)
    logger.info("Retry Failed Tables Migration")
    logger.info("="*60 + "\n")
    logger.info(f"Log file: {log_file}")

    # Get latest log and extract failed tables
    latest_log = get_latest_log_file()
    if not latest_log:
        sys.exit(1)

    failed_tables = extract_failed_tables(latest_log)
    if not failed_tables:
        logger.info("No failed tables to retry")
        return

    logger.info(f"\nRetrying {len(failed_tables)} failed tables...\n")

    # Create Spark session
    spark = None
    try:
        spark = migration.create_spark_session()

        success_count = 0
        still_failed = []
        migration_results = []
        total_rows_migrated = 0
        start_time = datetime.now()

        for i, table in enumerate(failed_tables, 1):
            logger.info(f"\nProgress: {i}/{len(failed_tables)}")

            success, row_count, error = migrate_table_fixed(spark, table)

            migration_results.append({
                'table': table,
                'success': success,
                'rows': row_count,
                'error': error
            })

            if success:
                success_count += 1
                total_rows_migrated += row_count
            else:
                still_failed.append(table)

        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()

        # Summary
        logger.info("\n" + "="*60)
        logger.info("Retry Summary")
        logger.info("="*60)
        logger.info(f"Total retried: {len(failed_tables)}")
        logger.info(f"Now successful: {success_count}")
        logger.info(f"Still failing: {len(still_failed)}")
        logger.info(f"Total rows migrated: {total_rows_migrated:,}")
        logger.info(f"Duration: {duration:.2f} seconds")

        if still_failed:
            logger.error(f"\nStill failing: {', '.join(still_failed)}")
            logger.info("\nStill failing table details:")
            for result in migration_results:
                if not result['success']:
                    logger.error(
                        f"  - {result['table']}: {result['error']}"
                    )

        logger.info(f"\n✓ Retry process completed!")
        logger.info(f"Success rate: {success_count}/{len(failed_tables)}")

        if still_failed:
            sys.exit(1)

    except Exception as e:
        logger.error(f"\n✗ Retry process failed: {e}")
        logger.exception("Full traceback:")
        sys.exit(1)

    finally:
        if spark is not None:
            spark.stop()


if __name__ == "__main__":
    main()
