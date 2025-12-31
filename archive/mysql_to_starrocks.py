#!/usr/bin/env python3
"""
MySQL to StarRocks Data Migration Script using PySpark.

This script migrates all tables from a MySQL database to StarRocks
using Apache Spark for distributed data processing.
"""

import os
import sys
import logging
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from pyspark.sql import SparkSession
import pymysql

# Load environment variables
load_dotenv()

# Setup logging
LOG_DIR = Path(__file__).parent / 'logs'
LOG_DIR.mkdir(exist_ok=True)

timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
log_file = LOG_DIR / f'migration_{timestamp}.log'

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)

# MySQL Configuration
MYSQL_HOST = os.getenv('MYSQL_HOST')
MYSQL_PORT = os.getenv('MYSQL_PORT')
MYSQL_USERNAME = os.getenv('MYSQL_USERNAME')
MYSQL_PASSWORD = os.getenv('MYSQL_PASSWORD')
MYSQL_SCHEMA = os.getenv('MYSQL_SCHEMA')

# StarRocks Configuration
STARROCKS_HOST = os.getenv('STARROCKS_HOST')
STARROCKS_PORT = os.getenv('STARROCKS_PORT')
STARROCKS_USERNAME = os.getenv('STARROCKS_USERNAME')
STARROCKS_PASSWORD = os.getenv('STARROCKS_PASSWORD', '')
STARROCKS_DATABASE = os.getenv('STARROCKS_DATABASE')

# JAR files directory
JARS_DIR = os.path.join(os.path.dirname(__file__), 'jars')

# MySQL to StarRocks data type mapping
MYSQL_TO_STARROCKS_TYPE_MAP = {
    'tinyint': 'TINYINT',
    'smallint': 'SMALLINT',
    'mediumint': 'INT',
    'int': 'INT',
    'integer': 'INT',
    'bigint': 'BIGINT',
    'float': 'FLOAT',
    'double': 'DOUBLE',
    'decimal': 'DECIMAL',
    'numeric': 'DECIMAL',
    'date': 'DATE',
    'datetime': 'DATETIME',
    'timestamp': 'DATETIME',
    'time': 'TIME',
    'year': 'SMALLINT',
    'char': 'CHAR',
    'varchar': 'VARCHAR',
    'text': 'STRING',
    'tinytext': 'STRING',
    'mediumtext': 'STRING',
    'longtext': 'STRING',
    'blob': 'STRING',
    'tinyblob': 'STRING',
    'mediumblob': 'STRING',
    'longblob': 'STRING',
    'binary': 'VARBINARY',
    'varbinary': 'VARBINARY',
    'enum': 'VARCHAR(255)',
    'set': 'VARCHAR(1000)',
    'json': 'JSON',
    'bit': 'BOOLEAN'
}


def create_spark_session():
    """Create and configure Spark session with optimized parallel processing.

    Returns:
        SparkSession: Configured Spark session instance

    Raises:
        SystemExit: If required JAR files are not found
    """
    logger.info("Creating Spark session with parallel processing...")

    # Get all JAR files
    jar_files = [
        os.path.join(JARS_DIR, 'mysql-connector-j-8.2.0.jar'),
        os.path.join(JARS_DIR, 'starrocks-spark-connector-3.2_2.12-1.1.0.jar')
    ]

    # Check if JAR files exist
    missing_jars = []
    for jar in jar_files:
        if not os.path.exists(jar):
            missing_jars.append(jar)
            logger.error(f"JAR file not found: {jar}")

    if missing_jars:
        logger.error(
            "Please run setup.sh first to download required JAR files"
        )
        sys.exit(1)

    # Detect CPU cores
    import multiprocessing
    cpu_cores = multiprocessing.cpu_count()

    # AGGRESSIVE: Use ALL cores for maximum speed
    executor_cores = cpu_cores
    shuffle_partitions = cpu_cores * 2  # 2x cores for I/O overlap

    logger.info(f"Detected {cpu_cores} CPU cores")
    logger.info(f"⚡ PERFORMANCE MODE: Using ALL {executor_cores} cores")
    logger.info(f"Setting shuffle partitions to {shuffle_partitions}")

    try:
        spark = SparkSession.builder \
            .appName("MySQL to StarRocks Migration") \
            .config("spark.jars", ",".join(jar_files)) \
            .config("spark.master", f"local[{cpu_cores}]") \
            .config("spark.driver.memory", "8g") \
            .config("spark.executor.memory", "8g") \
            .config("spark.memory.fraction", "0.8") \
            .config("spark.memory.storageFraction", "0.3") \
            .config("spark.executor.cores", str(executor_cores)) \
            .config("spark.sql.shuffle.partitions", str(shuffle_partitions)) \
            .config("spark.default.parallelism", str(shuffle_partitions)) \
            .config("spark.sql.adaptive.enabled", "true") \
            .config("spark.sql.adaptive.coalescePartitions.enabled", "true") \
            .config("spark.sql.adaptive.skewJoin.enabled", "true") \
            .config("spark.sql.files.maxPartitionBytes", "268435456") \
            .config("spark.sql.debug.maxToStringFields", "100") \
            .config("spark.driver.maxResultSize", "4g") \
            .config("spark.network.timeout", "800s") \
            .config("spark.sql.broadcastTimeout", "800") \
            .config("spark.serializer", "org.apache.spark.serializer.KryoSerializer") \
            .config("spark.kryoserializer.buffer.max", "512m") \
            .getOrCreate()

        # Set log level to WARN to reduce verbosity
        spark.sparkContext.setLogLevel("WARN")

        logger.info("✓ Spark session created successfully")
        logger.info(f"  Spark version: {spark.version}")
        logger.info(f"  Executor cores: {executor_cores}")
        logger.info(f"  Parallelism: {shuffle_partitions}")
        logger.info("  Adaptive Query Execution: Enabled")
        return spark

    except Exception as e:
        logger.error(f"Failed to create Spark session: {e}")
        raise


def get_mysql_tables():
    """Get list of all tables from MySQL database.

    Returns:
        list: List of table names

    Raises:
        pymysql.Error: If database connection or query fails
    """
    logger.info(f"Connecting to MySQL database: {MYSQL_SCHEMA}")
    logger.debug(f"MySQL Host: {MYSQL_HOST}:{MYSQL_PORT}")

    try:
        connection = pymysql.connect(
            host=MYSQL_HOST,
            port=int(MYSQL_PORT),
            user=MYSQL_USERNAME,
            password=MYSQL_PASSWORD,
            database=MYSQL_SCHEMA,
            connect_timeout=30
        )

        try:
            with connection.cursor() as cursor:
                cursor.execute("SHOW TABLES")
                tables = [row[0] for row in cursor.fetchall()]
            logger.info(f"Found {len(tables)} tables in MySQL database")
            logger.debug(f"Tables: {', '.join(tables)}")
            return tables
        finally:
            connection.close()

    except pymysql.Error as e:
        logger.error(f"MySQL connection error: {e}")
        raise


def get_mysql_table_schema(table_name):
    """Get table schema from MySQL.

    Args:
        table_name: Name of the table

    Returns:
        list: List of tuples (column_name, data_type, is_nullable, key_type)

    Raises:
        pymysql.Error: If database connection or query fails
    """
    logger.debug(f"Fetching schema for table: {table_name}")

    try:
        connection = pymysql.connect(
            host=MYSQL_HOST,
            port=int(MYSQL_PORT),
            user=MYSQL_USERNAME,
            password=MYSQL_PASSWORD,
            database=MYSQL_SCHEMA,
            connect_timeout=30
        )

        try:
            with connection.cursor() as cursor:
                cursor.execute(f"DESCRIBE `{table_name}`")
                columns = cursor.fetchall()

            schema = []
            for col in columns:
                col_name = col[0]
                col_type = col[1].decode() if isinstance(
                    col[1], bytes
                ) else col[1]
                is_nullable = col[2].decode() if isinstance(
                    col[2], bytes
                ) else col[2]
                key_type = col[3].decode() if isinstance(
                    col[3], bytes
                ) else col[3]

                schema.append((col_name, col_type, is_nullable, key_type))

            logger.debug(f"Schema for {table_name}: {len(schema)} columns")
            return schema

        finally:
            connection.close()

    except pymysql.Error as e:
        logger.error(f"Error fetching schema for {table_name}: {e}")
        raise


def map_mysql_type_to_starrocks(mysql_type):
    """Map MySQL data type to StarRocks data type.

    Args:
        mysql_type: MySQL column type string

    Returns:
        str: StarRocks column type
    """
    # Extract base type and parameters
    import re
    match = re.match(r'(\w+)(\(.*\))?', mysql_type.lower())
    if not match:
        logger.warning(f"Unknown MySQL type: {mysql_type}, using STRING")
        return 'STRING'

    base_type = match.group(1)
    params = match.group(2) if match.group(2) else ''

    # Map to StarRocks type
    starrocks_type = MYSQL_TO_STARROCKS_TYPE_MAP.get(base_type, 'STRING')

    # Preserve parameters for certain types
    if base_type in ['varchar', 'char', 'decimal', 'numeric']:
        starrocks_type = starrocks_type + params
    elif base_type in ['varbinary', 'binary'] and params:
        starrocks_type = f'VARBINARY{params}'

    return starrocks_type


def create_starrocks_table(table_name, schema):
    """Create table in StarRocks based on MySQL schema.

    Args:
        table_name: Name of the table
        schema: List of tuples (column_name, data_type, is_nullable,
                                key_type)

    Returns:
        bool: True if successful, False otherwise
    """
    logger.info(f"Creating StarRocks table: {table_name}")

    try:
        connection = pymysql.connect(
            host=STARROCKS_HOST,
            port=int(STARROCKS_PORT),
            user=STARROCKS_USERNAME,
            password=STARROCKS_PASSWORD or '',
            database=STARROCKS_DATABASE,
            connect_timeout=30
        )

        try:
            # Separate key and non-key columns
            key_column_defs = []
            non_key_column_defs = []
            key_column_names = []

            # First pass: collect key columns
            for col_name, col_type, is_nullable, key_type in schema:
                if key_type == 'PRI':
                    sr_type = map_mysql_type_to_starrocks(col_type)
                    nullable = (
                        "NULL" if is_nullable.upper() == "YES" else "NOT NULL"
                    )
                    key_column_defs.append(
                        f"`{col_name}` {sr_type} {nullable}"
                    )
                    key_column_names.append(f"`{col_name}`")

            # Second pass: collect non-key columns
            for col_name, col_type, is_nullable, key_type in schema:
                if key_type != 'PRI':
                    sr_type = map_mysql_type_to_starrocks(col_type)
                    nullable = (
                        "NULL" if is_nullable.upper() == "YES" else "NOT NULL"
                    )
                    non_key_column_defs.append(
                        f"`{col_name}` {sr_type} {nullable}"
                    )

            # If no primary key, use first column as key
            if not key_column_names:
                first_col = schema[0][0]
                first_type = map_mysql_type_to_starrocks(schema[0][1])
                first_nullable = (
                    "NULL" if schema[0][2].upper() == "YES" else "NOT NULL"
                )
                key_column_defs = [
                    f"`{first_col}` {first_type} {first_nullable}"
                ]
                key_column_names = [f"`{first_col}`"]
                # Remove from non-key if it was added
                non_key_column_defs = non_key_column_defs[1:]

            # Build CREATE TABLE statement
            # KEY COLUMNS MUST BE FIRST in StarRocks
            all_columns = key_column_defs + non_key_column_defs
            columns_def = ",\n    ".join(all_columns)
            key_def = ", ".join(key_column_names)

            create_sql = f"""
CREATE TABLE IF NOT EXISTS `{table_name}` (
    {columns_def}
)
ENGINE=OLAP
DUPLICATE KEY({key_def})
DISTRIBUTED BY HASH({key_def}) BUCKETS 10
PROPERTIES (
    "replication_num" = "1"
)
"""

            with connection.cursor() as cursor:
                logger.debug(f"Executing: {create_sql}")
                cursor.execute(create_sql)
                connection.commit()

            logger.info(f"✓ Table {table_name} created successfully")
            return True

        finally:
            connection.close()

    except pymysql.Error as e:
        logger.error(f"Error creating table {table_name}: {e}")
        return False


def create_starrocks_database():
    """Create StarRocks database if it doesn't exist.

    Raises:
        pymysql.Error: If database connection or query fails
    """
    logger.info(f"Creating StarRocks database: {STARROCKS_DATABASE}")
    logger.debug(f"StarRocks Host: {STARROCKS_HOST}:{STARROCKS_PORT}")

    try:
        connection = pymysql.connect(
            host=STARROCKS_HOST,
            port=int(STARROCKS_PORT),
            user=STARROCKS_USERNAME,
            password=STARROCKS_PASSWORD or '',
            connect_timeout=30
        )

        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"CREATE DATABASE IF NOT EXISTS {STARROCKS_DATABASE}"
                )
                connection.commit()
            logger.info(f"Database {STARROCKS_DATABASE} is ready")
        finally:
            connection.close()

    except pymysql.Error as e:
        logger.error(f"StarRocks connection error: {e}")
        raise


def migrate_table(spark, table_name):
    """Migrate a single table from MySQL to StarRocks.

    Args:
        spark: SparkSession instance
        table_name: Name of the table to migrate

    Returns:
        tuple: (success: bool, row_count: int, error_message: str or None)
    """
    logger.info(f"\n{'='*60}")
    logger.info(f"Migrating table: {table_name}")
    logger.info(f"{'='*60}")

    try:
        # Step 1: Get MySQL table schema
        mysql_schema = get_mysql_table_schema(table_name)
        if not mysql_schema:
            error_msg = "Failed to fetch MySQL schema"
            logger.error(f"✗ {error_msg}")
            return False, 0, error_msg

        # Step 2: Create table in StarRocks
        if not create_starrocks_table(table_name, mysql_schema):
            error_msg = "Failed to create table in StarRocks"
            logger.error(f"✗ {error_msg}")
            return False, 0, error_msg

    except Exception as e:
        error_msg = f"Schema setup failed: {type(e).__name__}: {str(e)}"
        logger.error(f"✗ {error_msg}")
        logger.exception("Full traceback:")
        return False, 0, error_msg

    # Build MySQL JDBC URL with zero date handling
    mysql_url = (
        f"jdbc:mysql://{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_SCHEMA}"
        f"?useSSL=false&allowPublicKeyRetrieval=true"
        f"&zeroDateTimeBehavior=convertToNull"
        f"&useUnicode=true&characterEncoding=UTF-8"
    )

    try:
        # Determine partition strategy for parallel reads
        partition_column = None
        # Use 8 partitions for maximum parallelism on 8-core system
        num_partitions = 8

        # Strategy 1: Prefer numeric primary key for partitioning
        # Exclude BOOLEAN (tinyint(1)) and STRING types
        for col_name, col_type, _, key_type in mysql_schema:
            if key_type == 'PRI':
                col_type_lower = col_type.lower()
                # Skip boolean/tinyint(1) and non-numeric types
                if ('tinyint(1)' in col_type_lower or
                        'boolean' in col_type_lower or
                        'char' in col_type_lower or
                        'text' in col_type_lower):
                    continue
                if any(
                    t in col_type_lower for t in [
                        'int', 'bigint', 'smallint', 'mediumint'
                    ]
                ):
                    partition_column = col_name
                    logger.info(
                        f"Strategy 1: Using numeric PK '{col_name}' "
                        f"for partitioning"
                    )
                    break

        # Strategy 2: If no numeric PK, use ANY numeric column
        # Critical for large tables without numeric PKs
        # Exclude BOOLEAN and STRING types
        if not partition_column:
            for col_name, col_type, _, _ in mysql_schema:
                col_type_lower = col_type.lower()
                # Skip boolean/tinyint(1) and non-numeric types
                if ('tinyint(1)' in col_type_lower or
                        'boolean' in col_type_lower or
                        'char' in col_type_lower or
                        'text' in col_type_lower):
                    continue
                if any(
                    t in col_type_lower for t in [
                        'bigint', 'int', 'smallint', 'mediumint'
                    ]
                ):
                    partition_column = col_name
                    logger.info(
                        f"Strategy 2: Using numeric column '{col_name}' "
                        f"for partitioning (no numeric PK found)"
                    )
                    break

        # Read data from MySQL with parallel partitioning
        logger.info(f"Reading data from MySQL table: {table_name}")

        if partition_column:
            # Get bounds for parallel partitioning
            try:
                logger.info(
                    f"Getting min/max values for partition column "
                    f"'{partition_column}'"
                )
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

                if lower_bound is None or upper_bound is None:
                    logger.warning(
                        f"Unable to determine bounds for '{partition_column}'"
                        f" (NULL values), falling back to single partition"
                    )
                    partition_column = None
                elif lower_bound == upper_bound:
                    logger.warning(
                        f"Column '{partition_column}' has only one value "
                        f"({lower_bound}), falling back to single partition"
                    )
                    partition_column = None
                else:
                    logger.info(
                        f"Bounds: [{lower_bound}, {upper_bound}]"
                    )

            except Exception as e:
                logger.warning(
                    f"Error determining bounds for '{partition_column}': {e}"
                )
                logger.warning("Falling back to single-partition read")
                partition_column = None

        if partition_column:
            logger.info(
                f"Using parallel read: {num_partitions} partitions on "
                f"column '{partition_column}'"
            )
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
            logger.info(
                "Using single-partition read (no numeric column found)"
            )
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
        logger.info(f"Read {row_count:,} rows from {table_name}")

        if row_count == 0:
            logger.warning(f"Table {table_name} is empty, skipping...")
            return True, 0, None

        # Show schema
        logger.info(f"Schema for {table_name}:")
        schema_str = df._jdf.schema().treeString()
        for line in schema_str.split('\n'):
            logger.info(f"  {line}")

        # Optimize partitions for write
        # Keep 8 partitions for parallel writes (one per core)
        optimal_partitions = 8
        current_partitions = df.rdd.getNumPartitions()

        logger.info(f"Current partitions: {current_partitions}")
        logger.info(f"Target write partitions: {optimal_partitions}")

        if current_partitions != optimal_partitions:
            if current_partitions > optimal_partitions:
                logger.info(
                    f"Coalescing to {optimal_partitions} partitions"
                )
                df = df.coalesce(optimal_partitions)
            else:
                logger.info(
                    f"Repartitioning to {optimal_partitions} partitions"
                )
                df = df.repartition(optimal_partitions)

        # Write data to StarRocks using JDBC with parallelism
        logger.info(
            f"Writing {row_count:,} rows to StarRocks in "
            f"{df.rdd.getNumPartitions()} parallel streams..."
        )

        starrocks_url = (
            f"jdbc:mysql://{STARROCKS_HOST}:{STARROCKS_PORT}"
            f"/{STARROCKS_DATABASE}"
        )

        # Use fixed 10000 batch size for optimal performance
        batch_size = 10000

        df.write \
            .format("jdbc") \
            .option("url", starrocks_url) \
            .option("dbtable", table_name) \
            .option("user", STARROCKS_USERNAME) \
            .option("password", STARROCKS_PASSWORD or '') \
            .option("driver", "com.mysql.cj.jdbc.Driver") \
            .option("batchsize", str(batch_size)) \
            .option("isolationLevel", "NONE") \
            .option("truncate", "false") \
            .option("numPartitions", str(df.rdd.getNumPartitions())) \
            .mode("append") \
            .save()

        logger.info(
            f"✓ Successfully migrated {table_name} "
            f"({row_count:,} rows, batch_size={batch_size})"
        )
        return True, row_count, None

    except Exception as e:
        error_msg = f"{type(e).__name__}: {str(e)}"
        logger.error(f"✗ Error migrating table {table_name}: {error_msg}")
        logger.exception("Full traceback:")
        return False, 0, error_msg


def main():
    """Main migration process.

    Orchestrates the complete migration from MySQL to StarRocks.
    """
    logger.info("\n" + "="*60)
    logger.info("MySQL to StarRocks Data Migration")
    logger.info("="*60 + "\n")
    logger.info(f"Log file: {log_file}")

    # Validate environment variables
    required_vars = [
        'MYSQL_HOST', 'MYSQL_PORT', 'MYSQL_USERNAME',
        'MYSQL_PASSWORD', 'MYSQL_SCHEMA',
        'STARROCKS_HOST', 'STARROCKS_PORT',
        'STARROCKS_USERNAME', 'STARROCKS_DATABASE'
    ]

    missing_vars = [var for var in required_vars if not os.getenv(var)]
    if missing_vars:
        logger.error(
            f"Missing required environment variables: "
            f"{', '.join(missing_vars)}"
        )
        logger.error("Please check your .env file")
        sys.exit(1)

    logger.info("Environment variables validated successfully")

    # Create Spark session
    spark = None
    try:
        spark = create_spark_session()

        # Create StarRocks database
        create_starrocks_database()

        # Get list of tables
        tables = get_mysql_tables()

        if not tables:
            logger.warning("No tables found in MySQL database")
            return

        # Migrate each table
        logger.info(f"\nStarting migration of {len(tables)} tables...\n")

        success_count = 0
        failed_tables = []
        migration_results = []
        total_rows_migrated = 0

        start_time = datetime.now()

        for i, table in enumerate(tables, 1):
            logger.info(f"\nProgress: {i}/{len(tables)}")

            success, row_count, error = migrate_table(spark, table)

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
        logger.info("Migration Summary")
        logger.info("="*60)
        logger.info(f"Total tables: {len(tables)}")
        logger.info(f"Successfully migrated: {success_count}")
        logger.info(f"Failed: {len(failed_tables)}")
        logger.info(f"Total rows migrated: {total_rows_migrated:,}")
        logger.info(f"Duration: {duration:.2f} seconds")

        if failed_tables:
            logger.error(f"\nFailed tables: {', '.join(failed_tables)}")
            logger.info("\nFailed table details:")
            for result in migration_results:
                if not result['success']:
                    logger.error(
                        f"  - {result['table']}: {result['error']}"
                    )

        # Write summary to file
        summary_file = LOG_DIR / f'summary_{timestamp}.txt'
        with open(summary_file, 'w') as f:
            f.write("MySQL to StarRocks Migration Summary\n")
            f.write("="*60 + "\n\n")
            f.write(f"Date: {datetime.now()}\n")
            f.write(f"Duration: {duration:.2f} seconds\n\n")
            f.write(f"Total tables: {len(tables)}\n")
            f.write(f"Successfully migrated: {success_count}\n")
            f.write(f"Failed: {len(failed_tables)}\n")
            f.write(f"Total rows migrated: {total_rows_migrated:,}\n\n")

            f.write("Detailed Results:\n")
            f.write("-"*60 + "\n")
            for result in migration_results:
                status = "✓" if result['success'] else "✗"
                f.write(
                    f"{status} {result['table']}: "
                    f"{result['rows']:,} rows"
                )
                if result['error']:
                    f.write(f" - ERROR: {result['error']}")
                f.write("\n")

        logger.info(f"\nSummary written to: {summary_file}")
        logger.info("\n✓ Migration process completed!")

        if failed_tables:
            sys.exit(1)

    except Exception as e:
        logger.error(f"\n✗ Migration failed with error: {e}")
        logger.exception("Full traceback:")
        sys.exit(1)

    finally:
        if spark is not None:
            logger.info("Stopping Spark session...")
            spark.stop()
            logger.info("Spark session stopped")


if __name__ == "__main__":
    main()
