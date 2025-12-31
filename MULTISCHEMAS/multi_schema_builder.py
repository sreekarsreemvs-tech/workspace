#!/usr/bin/env python3
"""
Multi-Schema Warehouse Builder - POC

Builds warehouse objects from multiple schemas with schema prefixes.
Extends single-schema pattern with automated metadata tracking.

Author: Multi-Schema POC
Date: 2025-12-30
"""

import pymysql
import json
import os
import sys
import logging
from typing import Dict, List
from dotenv import load_dotenv
from datetime import datetime

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('logs/multi_schema_builder.log')
    ]
)
logger = logging.getLogger(__name__)


class MultiSchemaBuilder:
    """
    Builds warehouse from multiple schemas with prefixes.

    Key Features:
    - Schema prefix in table names (dim_crm_customers, fact_billing_invoices)
    - Automated classification from discovery
    - Enhanced metadata tracking
    - Independent schema processing
    """

    def __init__(self, discovery_file: str = "results/multi_schema_discovery.json"):
        if not os.path.exists(discovery_file):
            raise FileNotFoundError(
                f"{discovery_file} not found. Run multi_schema_discovery.py first."
            )

        with open(discovery_file) as f:
            self.discovery = json.load(f)

        self.conn = self._get_connection()
        self.warehouse_db = self.discovery['warehouse_db']
        self.metadata_db = self.discovery['metadata_db']

        self._ensure_databases()
        self._ensure_metadata_tables()

    def _get_connection(self):
        """Create StarRocks connection."""
        return pymysql.connect(
            host=os.getenv('STARROCKS_HOST', '172.16.10.13'),
            port=int(os.getenv('STARROCKS_PORT', 9030)),
            user=os.getenv('STARROCKS_USER', 'root'),
            password=os.getenv('STARROCKS_PASSWORD', ''),
            charset='utf8mb4',
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False
        )

    def _ensure_databases(self):
        """Create warehouse and metadata databases."""
        cursor = self.conn.cursor()

        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {self.warehouse_db}")
        logger.info(f"✓ Warehouse database ready: {self.warehouse_db}")

        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {self.metadata_db}")
        logger.info(f"✓ Metadata database ready: {self.metadata_db}")

        cursor.close()

    def _ensure_metadata_tables(self):
        """Create enhanced metadata tables for multi-schema tracking."""
        cursor = self.conn.cursor()

        # Enhanced schema_snapshots with source schema tracking
        create_snapshots = f"""
        CREATE TABLE IF NOT EXISTS {self.metadata_db}.schema_snapshots (
            snapshot_id BIGINT,
            snapshot_timestamp DATETIME,
            source_schema VARCHAR(100),      -- NEW: Which source schema
            schema_prefix VARCHAR(50),       -- NEW: Schema prefix (crm, billing, etc)
            source_table VARCHAR(200),       -- Original table name
            target_table VARCHAR(200),       -- Warehouse table name (dim_crm_customers)
            column_name VARCHAR(200),
            column_type VARCHAR(100),
            column_order INT,
            is_nullable VARCHAR(10),
            table_row_count BIGINT,
            table_classification VARCHAR(20)
        ) ENGINE=OLAP
        DUPLICATE KEY(snapshot_id, snapshot_timestamp, source_schema, source_table)
        DISTRIBUTED BY HASH(source_schema, source_table) BUCKETS 16
        PROPERTIES ("replication_num" = "1")
        """

        # Schema mapping table
        create_mapping = f"""
        CREATE TABLE IF NOT EXISTS {self.metadata_db}.schema_table_mapping (
            source_schema VARCHAR(100),
            source_table VARCHAR(200),
            schema_prefix VARCHAR(50),
            target_schema VARCHAR(100),
            target_table VARCHAR(200),
            table_classification VARCHAR(20),
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=OLAP
        DUPLICATE KEY(source_schema, source_table)
        DISTRIBUTED BY HASH(source_schema, source_table) BUCKETS 16
        PROPERTIES ("replication_num" = "1")
        """

        cursor.execute(create_snapshots)
        logger.info(f"✓ Metadata table ready: schema_snapshots")

        cursor.execute(create_mapping)
        logger.info(f"✓ Metadata table ready: schema_table_mapping")

        self.conn.commit()
        cursor.close()

    def _get_columns(self, source_schema: str, table_name: str) -> List[Dict]:
        """Get column metadata from source table."""
        cursor = self.conn.cursor()
        cursor.execute(f"DESCRIBE {source_schema}.`{table_name}`")
        return cursor.fetchall()

    def _execute_sql(self, sql: str, description: str = ""):
        """Execute SQL with logging."""
        cursor = self.conn.cursor()
        try:
            if description:
                logger.info(f"  {description}")
            cursor.execute(sql)
            self.conn.commit()
            return cursor
        except Exception as e:
            logger.error(f"  ERROR: {e}")
            logger.error(f"  SQL: {sql[:200]}...")
            self.conn.rollback()
            raise

    def build_dimension(self, table_profile: Dict, source_schema: str):
        """Build dimension table with schema prefix."""
        source_table = table_profile['table_name']
        target_table = table_profile['target_table_name']

        logger.info(f"\n{'='*70}")
        logger.info(f"BUILDING DIMENSION: {target_table}")
        logger.info(f"Source: {source_schema}.{source_table}")
        logger.info(f"{'='*70}")

        # Get source columns
        columns = self._get_columns(source_schema, source_table)
        col_names = [c['Field'] for c in columns]

        # Build DDL
        has_tenant = all(k in col_names for k in ['account_id', 'workspace_id'])

        ddl_cols = []

        if has_tenant:
            ddl_cols.extend([
                "    account_id VARCHAR(36) NOT NULL,",
                "    workspace_id VARCHAR(36) NOT NULL,",
            ])
            if 'control_unit_id' in col_names:
                ddl_cols.append("    control_unit_id VARCHAR(36) NOT NULL,")

        # Generate SK name from target table
        sk_field = target_table.replace('dim_', '') + '_sk'
        ddl_cols.append(f"    {sk_field} BIGINT NOT NULL,")

        for col in columns:
            col_name = col['Field']
            col_type = col['Type']

            if col_name in ['account_id', 'workspace_id', 'control_unit_id']:
                continue

            nullable = "" if col['Null'] == 'NO' else ""
            ddl_cols.append(f"    {col_name} {col_type}{nullable},")

        ddl_cols.extend([
            "    starrocks_created_at DATETIME DEFAULT CURRENT_TIMESTAMP,",
            "    starrocks_updated_at DATETIME DEFAULT CURRENT_TIMESTAMP"
        ])

        # Primary key
        if has_tenant:
            pk_fields = ["account_id", "workspace_id"]
            if 'control_unit_id' in col_names:
                pk_fields.append("control_unit_id")
            pk_fields.append(sk_field)
        else:
            pk_fields = [sk_field]

        # Distribution key
        if has_tenant:
            dist_key = ["account_id", "workspace_id"]
        else:
            dist_key = [sk_field]

        ddl = f"""
        CREATE TABLE IF NOT EXISTS {self.warehouse_db}.{target_table} (
{chr(10).join(ddl_cols)}
        )
        PRIMARY KEY ({', '.join(pk_fields)})
        DISTRIBUTED BY HASH({', '.join(dist_key)}) BUCKETS 16
        PROPERTIES ("replication_num" = "1")
        """

        self._execute_sql(ddl, f"Creating {target_table}")

        # Load data
        self._load_dimension_data(source_schema, source_table, target_table, columns, sk_field, has_tenant)

        # Record in metadata
        self._record_table_mapping(table_profile, source_schema)

        logger.info(f"✓ {target_table} complete\n")

    def _load_dimension_data(self, source_schema: str, source_table: str, target_table: str,
                            columns: List[Dict], sk_field: str, has_tenant: bool):
        """Load data into dimension table."""
        col_names = [c['Field'] for c in columns]

        select_list = []
        if has_tenant:
            select_list.append("COALESCE(account_id, 'UNKNOWN') AS account_id")
            select_list.append("COALESCE(workspace_id, 'UNKNOWN') AS workspace_id")
            if 'control_unit_id' in col_names:
                select_list.append("COALESCE(control_unit_id, 'UNKNOWN') AS control_unit_id")

        id_col = next((c['Field'] for c in columns if c['Field'].endswith('_id') or c['Field'] == 'id'), columns[0]['Field'])
        select_list.append(f"ROW_NUMBER() OVER (ORDER BY {id_col}) AS {sk_field}")

        for col in columns:
            col_name = col['Field']
            if col_name not in ['account_id', 'workspace_id', 'control_unit_id']:
                select_list.append(col_name)

        select_list.extend([
            "NOW() AS starrocks_created_at",
            "NOW() AS starrocks_updated_at"
        ])

        insert_cols = []
        if has_tenant:
            insert_cols.extend(["account_id", "workspace_id"])
            if 'control_unit_id' in col_names:
                insert_cols.append("control_unit_id")

        insert_cols.append(sk_field)
        insert_cols.extend([c['Field'] for c in columns if c['Field'] not in ['account_id', 'workspace_id', 'control_unit_id']])
        insert_cols.extend(["starrocks_created_at", "starrocks_updated_at"])

        formatted_select = ',\n            '.join(select_list)

        sql = f"""
        INSERT INTO {self.warehouse_db}.{target_table} (
            {', '.join(insert_cols)}
        )
        SELECT
            {formatted_select}
        FROM {source_schema}.`{source_table}`
        ORDER BY {id_col}
        """

        cursor = self._execute_sql(sql, f"Loading data into {target_table}")
        logger.info(f"  Loaded {cursor.rowcount:,} rows")

    def build_fact_table(self, table_profile: Dict, source_schema: str):
        """Build fact table with schema prefix."""
        source_table = table_profile['table_name']
        target_table = table_profile['target_table_name']

        logger.info(f"\n{'='*70}")
        logger.info(f"BUILDING FACT TABLE: {target_table}")
        logger.info(f"Source: {source_schema}.{source_table}")
        logger.info(f"{'='*70}")

        columns = self._get_columns(source_schema, source_table)
        col_names = [c['Field'] for c in columns]

        has_tenant = all(k in col_names for k in ['account_id', 'workspace_id'])

        # Detect date column
        date_col = next((c['Field'] for c in columns if 'created_at' in c['Field'].lower()), None)
        if not date_col:
            date_col = next((c['Field'] for c in columns if 'date' in c['Field'].lower() and 'date' in c['Type'].lower()), None)

        use_synthetic_date = (date_col is None)
        if use_synthetic_date:
            date_col = 'synthetic_date'

        # Generate FK name from target table
        fk_field = target_table.replace('fact_', '') + '_fk'

        ddl_cols = []

        if has_tenant:
            ddl_cols.extend([
                "    account_id VARCHAR(36) NOT NULL,",
                "    workspace_id VARCHAR(36) NOT NULL,",
            ])
            if 'control_unit_id' in col_names:
                ddl_cols.append("    control_unit_id VARCHAR(36) NOT NULL,")

        if date_col:
            ddl_cols.append("    date_sk INT NOT NULL,")

        ddl_cols.append(f"    {fk_field} BIGINT NOT NULL,")

        if date_col:
            ddl_cols.append("    time_sk INT,")

        for col in columns:
            col_name = col['Field']
            col_type = col['Type']

            if col_name in ['account_id', 'workspace_id', 'control_unit_id']:
                continue

            nullable = "" if col['Null'] == 'NO' else ""
            ddl_cols.append(f"    {col_name} {col_type}{nullable},")

        ddl_cols.extend([
            "    starrocks_created_at DATETIME DEFAULT CURRENT_TIMESTAMP,",
            "    starrocks_updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,",
            "    starrocks_loaded_at DATETIME DEFAULT CURRENT_TIMESTAMP"
        ])

        # Primary key
        if has_tenant:
            pk_fields = ["account_id", "workspace_id"]
            if 'control_unit_id' in col_names:
                pk_fields.append("control_unit_id")
            if date_col:
                pk_fields.append("date_sk")
            pk_fields.append(fk_field)
        else:
            if date_col:
                pk_fields = ["date_sk", fk_field]
            else:
                pk_fields = [fk_field]

        # Distribution key
        if has_tenant and date_col:
            dist_key = ["account_id", "workspace_id", "date_sk"]
        elif has_tenant:
            dist_key = ["account_id", "workspace_id"]
        elif date_col:
            dist_key = ["date_sk"]
        else:
            dist_key = [fk_field]

        ddl = f"""
        CREATE TABLE IF NOT EXISTS {self.warehouse_db}.{target_table} (
{chr(10).join(ddl_cols)}
        )
        PRIMARY KEY ({', '.join(pk_fields)})
        DISTRIBUTED BY HASH({', '.join(dist_key)}) BUCKETS 32
        PROPERTIES ("replication_num" = "1")
        """

        self._execute_sql(ddl, f"Creating {target_table}")

        # Load data
        self._load_fact_data(source_schema, source_table, target_table, columns, fk_field, has_tenant, date_col)

        # Record in metadata
        self._record_table_mapping(table_profile, source_schema)

        logger.info(f"✓ {target_table} complete\n")

    def _load_fact_data(self, source_schema: str, source_table: str, target_table: str,
                       columns: List[Dict], fk_field: str, has_tenant: bool, date_col: str):
        """Load full transactional data into fact table."""
        col_names = [c['Field'] for c in columns]

        use_synthetic_date = (date_col == 'synthetic_date')

        select_list = []

        if has_tenant:
            select_list.append("COALESCE(account_id, 'UNKNOWN') AS account_id")
            select_list.append("COALESCE(workspace_id, 'UNKNOWN') AS workspace_id")
            if 'control_unit_id' in col_names:
                select_list.append("COALESCE(control_unit_id, 'UNKNOWN') AS control_unit_id")

        id_col = next((c['Field'] for c in columns if c['Field'].endswith('_id') or c['Field'] == 'id'), columns[0]['Field'])
        select_list.append(f"ROW_NUMBER() OVER (ORDER BY {id_col}) AS {fk_field}")

        if use_synthetic_date:
            select_list.append("CAST(DATE_FORMAT(NOW(), '%Y%m%d') AS INT) AS date_sk")
            select_list.append("CAST(DATE_FORMAT(NOW(), '%H%i%s') AS INT) AS time_sk")
        else:
            select_list.append(f"CAST(DATE_FORMAT({date_col}, '%Y%m%d') AS INT) AS date_sk")
            select_list.append(f"CAST(DATE_FORMAT({date_col}, '%H%i%s') AS INT) AS time_sk")

        for col in columns:
            col_name = col['Field']
            if col_name not in ['account_id', 'workspace_id', 'control_unit_id']:
                select_list.append(col_name)

        select_list.extend([
            "NOW() AS starrocks_created_at",
            "NOW() AS starrocks_updated_at",
            "NOW() AS starrocks_loaded_at"
        ])

        insert_cols = []
        if has_tenant:
            insert_cols.extend(["account_id", "workspace_id"])
            if 'control_unit_id' in col_names:
                insert_cols.append("control_unit_id")

        insert_cols.append(fk_field)

        if date_col:
            insert_cols.extend(["date_sk", "time_sk"])

        insert_cols.extend([c['Field'] for c in columns if c['Field'] not in ['account_id', 'workspace_id', 'control_unit_id']])
        insert_cols.extend(["starrocks_created_at", "starrocks_updated_at", "starrocks_loaded_at"])

        formatted_select = ',\n            '.join(select_list)

        sql = f"""
        INSERT INTO {self.warehouse_db}.{target_table} (
            {', '.join(insert_cols)}
        )
        SELECT
            {formatted_select}
        FROM {source_schema}.`{source_table}`
        ORDER BY {id_col}
        """

        cursor = self._execute_sql(sql, f"Loading data into {target_table}")
        logger.info(f"  Loaded {cursor.rowcount:,} rows")

    def _record_table_mapping(self, table_profile: Dict, source_schema: str):
        """Record table mapping in metadata."""
        cursor = self.conn.cursor()

        sql = f"""
        INSERT INTO {self.metadata_db}.schema_table_mapping
        (source_schema, source_table, schema_prefix, target_schema, target_table, table_classification)
        VALUES (
            '{source_schema}',
            '{table_profile['table_name']}',
            '{table_profile['schema_prefix']}',
            '{self.warehouse_db}',
            '{table_profile['target_table_name']}',
            '{table_profile['table_classification']}'
        )
        """

        cursor.execute(sql)
        self.conn.commit()
        cursor.close()

    def build_all(self):
        """Build entire multi-schema warehouse."""
        logger.info(f"\n{'='*70}")
        logger.info("MULTI-SCHEMA WAREHOUSE BUILDER - STARTING")
        logger.info(f"{'='*70}")
        logger.info(f"Warehouse DB: {self.warehouse_db}")
        logger.info(f"Metadata DB: {self.metadata_db}")
        logger.info(f"Schemas: {len(self.discovery['schemas'])}")
        logger.info(f"{'='*70}\n")

        os.makedirs("logs", exist_ok=True)

        total_dims = 0
        total_facts = 0
        total_success = 0
        total_failed = 0

        for schema_data in self.discovery['schemas']:
            source_schema = schema_data['source_db']
            schema_prefix = schema_data['schema_prefix']

            logger.info(f"\n{'='*70}")
            logger.info(f"PROCESSING SCHEMA: {source_schema} (prefix: {schema_prefix})")
            logger.info(f"{'='*70}\n")

            # Build dimensions
            logger.info("PHASE 1: Building Dimensions")
            for dim in schema_data['dimensions']:
                try:
                    self.build_dimension(dim, source_schema)
                    total_dims += 1
                    total_success += 1
                except Exception as e:
                    logger.error(f"Failed to build dimension {dim['table_name']}: {e}")
                    total_failed += 1

            # Build facts
            logger.info("\nPHASE 2: Building Fact Tables")
            for fact in schema_data['facts']:
                try:
                    self.build_fact_table(fact, source_schema)
                    total_facts += 1
                    total_success += 1
                except Exception as e:
                    logger.error(f"Failed to build fact {fact['table_name']}: {e}")
                    total_failed += 1

        # Summary
        logger.info(f"\n{'='*70}")
        logger.info("MULTI-SCHEMA BUILD COMPLETE")
        logger.info(f"{'='*70}")
        logger.info(f"Total dimensions created: {total_dims}")
        logger.info(f"Total facts created: {total_facts}")
        logger.info(f"Total successful: {total_success}")
        logger.info(f"Total failed: {total_failed}")
        logger.info(f"{'='*70}\n")


def main():
    """Main entry point."""
    builder = MultiSchemaBuilder()
    builder.build_all()

    print("\nNext step: Run multi_schema_sync.py for ongoing data sync")


if __name__ == "__main__":
    main()
