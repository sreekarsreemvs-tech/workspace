#!/usr/bin/env python3
"""
MySQL to StarRocks Migration using Stream Load API (FAST).

This script uses StarRocks native Stream Load API which is 5-10x faster
than JDBC for bulk data loading.
"""

import os
import sys
import logging
import json
import csv
import tempfile
from datetime import datetime
from pathlib import Path
from io import StringIO

import requests
from dotenv import load_dotenv
from pyspark.sql import SparkSession
import pymysql

# Load environment variables
load_dotenv()

# Setup logging
LOG_DIR = Path(__file__).parent / 'logs'
LOG_DIR.mkdir(exist_ok=True)

timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
log_file = LOG_DIR / f'migration_streamload_{timestamp}.log'

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)

# Configuration
MYSQL_HOST = os.getenv('MYSQL_HOST')
MYSQL_PORT = os.getenv('MYSQL_PORT')
MYSQL_USERNAME = os.getenv('MYSQL_USERNAME')
MYSQL_PASSWORD = os.getenv('MYSQL_PASSWORD')
MYSQL_SCHEMA = os.getenv('MYSQL_SCHEMA')

STARROCKS_HOST = os.getenv('STARROCKS_HOST')
STARROCKS_PORT = os.getenv('STARROCKS_PORT')
STARROCKS_HTTP_PORT = os.getenv('STARROCKS_HTTP_PORT', '8030')
STARROCKS_USERNAME = os.getenv('STARROCKS_USERNAME')
STARROCKS_PASSWORD = os.getenv('STARROCKS_PASSWORD', '')
STARROCKS_DATABASE = os.getenv('STARROCKS_DATABASE')

# Stream Load settings
STREAM_LOAD_BATCH_SIZE = 50000  # Load 50k rows per batch
STREAM_LOAD_MAX_FILTER_RATIO = 0.1  # Allow 10% bad rows


def stream_load_data(table_name, csv_data, column_names):
    """Load data using StarRocks Stream Load API.

    Args:
        table_name: Target table name
        csv_data: CSV formatted data as string
        column_names: List of column names

    Returns:
        dict: Load result with status and metrics
    """
    url = (
        f"http://{STARROCKS_HOST}:{STARROCKS_HTTP_PORT}/api/"
        f"{STARROCKS_DATABASE}/{table_name}/_stream_load"
    )

    headers = {
        'Expect': '100-continue',
        'Content-Type': 'text/plain',
        'format': 'CSV',
        'column_separator': ',',
        'columns': ','.join([f'`{col}`' for col in column_names]),
        'max_filter_ratio': str(STREAM_LOAD_MAX_FILTER_RATIO),
        'timeout': '600'
    }

    auth = (STARROCKS_USERNAME, STARROCKS_PASSWORD)

    try:
        response = requests.put(
            url,
            headers=headers,
            auth=auth,
            data=csv_data.encode('utf-8'),
            timeout=600
        )

        result = response.json()
        return result

    except Exception as e:
        logger.error(f"Stream load error: {e}")
        return {'Status': 'Fail', 'Message': str(e)}


def migrate_table_streamload(spark, table_name, mysql_schema):
    """Migrate table using Stream Load API.

    Args:
        spark: SparkSession instance
        table_name: Name of table to migrate
        mysql_schema: Table schema from MySQL

    Returns:
        tuple: (success, row_count, error_message)
    """
    logger.info(f"\n{'='*60}")
    logger.info(f"Migrating table: {table_name} (Stream Load)")
    logger.info(f"{'='*60}")

    try:
        # Build MySQL JDBC URL
        mysql_url = (
            f"jdbc:mysql://{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_SCHEMA}"
            f"?useSSL=false&allowPublicKeyRetrieval=true"
        )

        # Determine partition strategy
        partition_column = None
        num_partitions = 8

        # Find numeric column for partitioning
        for col_name, col_type, _, key_type in mysql_schema:
            if key_type == 'PRI' and any(
                t in col_type.lower() for t in [
                    'int', 'bigint', 'smallint', 'mediumint'
                ]
            ):
                partition_column = col_name
                logger.info(
                    f"Using numeric PK '{col_name}' for partitioning"
                )
                break

        if not partition_column:
            for col_name, col_type, _, _ in mysql_schema:
                if any(
                    t in col_type.lower() for t in [
                        'int', 'bigint', 'smallint', 'mediumint'
                    ]
                ):
                    partition_column = col_name
                    logger.info(
                        f"Using numeric column '{col_name}' "
                        f"for partitioning"
                    )
                    break

        # Read data from MySQL
        logger.info(f"Reading data from MySQL: {table_name}")

        if partition_column:
            # Get bounds
            bounds_query = (
                f"(SELECT MIN(`{partition_column}`) as min_val, "
                f"MAX(`{partition_column}`) as max_val "
                f"FROM `{table_name}`) as bounds"
            )

            bounds_df = spark.read \
                .format("jdbc") \
                .option("url", mysql_url) \
                .option("dbtable", bounds_query) \
                .option("user", MYSQL_USERNAME) \
                .option("password", MYSQL_PASSWORD) \
                .option("driver", "com.mysql.cj.jdbc.Driver") \
                .load()

            bounds_row = bounds_df.first()
            lower_bound = bounds_row['min_val']
            upper_bound = bounds_row['max_val']

            if (lower_bound is not None and upper_bound is not None
                    and lower_bound != upper_bound):
                logger.info(f"Bounds: [{lower_bound}, {upper_bound}]")

                df = spark.read \
                    .format("jdbc") \
                    .option("url", mysql_url) \
                    .option("dbtable", table_name) \
                    .option("user", MYSQL_USERNAME) \
                    .option("password", MYSQL_PASSWORD) \
                    .option("driver", "com.mysql.cj.jdbc.Driver") \
                    .option("partitionColumn", partition_column) \
                    .option("lowerBound", str(lower_bound)) \
                    .option("upperBound", str(upper_bound)) \
                    .option("numPartitions", str(num_partitions)) \
                    .option("fetchsize", "50000") \
                    .load()
            else:
                partition_column = None

        if not partition_column:
            logger.info("Using single-partition read")
            df = spark.read \
                .format("jdbc") \
                .option("url", mysql_url) \
                .option("dbtable", table_name) \
                .option("user", MYSQL_USERNAME) \
                .option("password", MYSQL_PASSWORD) \
                .option("driver", "com.mysql.cj.jdbc.Driver") \
                .option("fetchsize", "50000") \
                .load()

        row_count = df.count()
        logger.info(f"Read {row_count:,} rows from MySQL")

        if row_count == 0:
            logger.warning(f"Table {table_name} is empty")
            return True, 0, None

        # Get column names
        column_names = df.columns

        # Process in batches for Stream Load
        batch_size = STREAM_LOAD_BATCH_SIZE
        total_loaded = 0
        batch_num = 0

        logger.info(
            f"Loading data to StarRocks using Stream Load API "
            f"(batch_size={batch_size:,})..."
        )

        # Collect data in batches
        rows = df.collect()

        for i in range(0, len(rows), batch_size):
            batch_num += 1
            batch = rows[i:i + batch_size]

            # Convert batch to CSV
            csv_buffer = StringIO()
            csv_writer = csv.writer(csv_buffer, quoting=csv.QUOTE_MINIMAL)

            for row in batch:
                # Convert row to list, handle None values
                row_data = [
                    '' if val is None else str(val) for val in row
                ]
                csv_writer.writerow(row_data)

            csv_data = csv_buffer.getvalue()

            # Stream load
            logger.info(
                f"Batch {batch_num}: Loading {len(batch):,} rows..."
            )

            result = stream_load_data(table_name, csv_data, column_names)

            if result.get('Status') == 'Success':
                loaded = result.get('NumberLoadedRows', len(batch))
                total_loaded += loaded
                logger.info(
                    f"✓ Batch {batch_num} loaded: {loaded:,} rows "
                    f"(Total: {total_loaded:,}/{row_count:,})"
                )
            else:
                error_msg = result.get('Message', 'Unknown error')
                logger.error(
                    f"✗ Batch {batch_num} failed: {error_msg}"
                )
                return False, total_loaded, error_msg

        logger.info(
            f"✓ Successfully migrated {table_name} "
            f"({total_loaded:,} rows via Stream Load)"
        )
        return True, total_loaded, None

    except Exception as e:
        error_msg = f"{type(e).__name__}: {str(e)}"
        logger.error(f"✗ Error: {error_msg}")
        logger.exception("Full traceback:")
        return False, 0, error_msg


# Import schema functions from original script
import importlib.util
spec = importlib.util.spec_from_file_location(
    "original",
    "/home/voltus-wave/starrocks/mysql_to_starrocks.py"
)
original = importlib.util.module_from_spec(spec)
spec.loader.exec_module(original)

get_mysql_table_schema = original.get_mysql_table_schema
create_starrocks_table = original.create_starrocks_table
create_starrocks_database = original.create_starrocks_database
get_mysql_tables = original.get_mysql_tables
create_spark_session = original.create_spark_session


def main():
    """Main migration process using Stream Load."""
    logger.info("\n" + "="*60)
    logger.info("MySQL to StarRocks Migration (Stream Load API)")
    logger.info("="*60 + "\n")
    logger.info(f"Log file: {log_file}")
    logger.info(
        f"Stream Load endpoint: http://{STARROCKS_HOST}:"
        f"{STARROCKS_HTTP_PORT}"
    )

    spark = None
    try:
        spark = create_spark_session()
        create_starrocks_database()
        tables = get_mysql_tables()

        if not tables:
            logger.warning("No tables found")
            return

        logger.info(f"\nMigrating {len(tables)} tables...\n")

        success_count = 0
        failed_tables = []
        migration_results = []
        total_rows_migrated = 0
        start_time = datetime.now()

        for i, table in enumerate(tables, 1):
            logger.info(f"\nProgress: {i}/{len(tables)}")

            # Get schema and create table
            mysql_schema = get_mysql_table_schema(table)
            if not mysql_schema:
                failed_tables.append(table)
                continue

            if not create_starrocks_table(table, mysql_schema):
                failed_tables.append(table)
                continue

            # Migrate using Stream Load
            success, row_count, error = migrate_table_streamload(
                spark, table, mysql_schema
            )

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
                failed_tables.append(table)

        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()

        # Summary
        logger.info("\n" + "="*60)
        logger.info("Migration Summary (Stream Load)")
        logger.info("="*60)
        logger.info(f"Total tables: {len(tables)}")
        logger.info(f"Successfully migrated: {success_count}")
        logger.info(f"Failed: {len(failed_tables)}")
        logger.info(f"Total rows migrated: {total_rows_migrated:,}")
        logger.info(f"Duration: {duration:.2f} seconds")
        logger.info(
            f"Throughput: {total_rows_migrated/duration:.0f} rows/sec"
        )

        if failed_tables:
            logger.error(f"\nFailed tables: {', '.join(failed_tables)}")

        if failed_tables:
            sys.exit(1)

    except Exception as e:
        logger.error(f"\n✗ Migration failed: {e}")
        logger.exception("Full traceback:")
        sys.exit(1)

    finally:
        if spark is not None:
            spark.stop()


if __name__ == "__main__":
    main()
