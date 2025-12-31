#!/usr/bin/env python3
"""
Production-Grade Automated Data Warehouse Builder with Fact Tables

Creates:
1. Dimension tables with surrogate keys
2. Fact tables (BASE TABLES) with full transactional data
3. Materialized views for aggregations on top of fact tables

Author: Production Data Warehouse Automation
Date: 2025-12-24
"""

import pymysql
import json
import logging
from typing import Dict, List, Tuple
from dotenv import load_dotenv
import os
import sys

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('/home/voltus-wave/starrocks/auto_warehouse.log')
    ]
)
logger = logging.getLogger(__name__)


class AutoWarehouseBuilder:
    """Production-grade automated warehouse builder with proper fact tables."""

    def __init__(self, discovery_file: str):
        self.discovery_file = discovery_file
        self.conn = self._get_connection()
        self.discovery_data = self._load_discovery()
        self.source_db = self.discovery_data['source_database']
        self.target_db = self.discovery_data['target_database']

    def _get_connection(self):
        """Create StarRocks connection."""
        return pymysql.connect(
            host=os.getenv('STARROCKS_HOST', '172.16.10.13'),
            port=int(os.getenv('STARROCKS_PORT', 9030)),
            user=os.getenv('STARROCKS_USERNAME', 'root'),
            password=os.getenv('STARROCKS_PASSWORD', ''),
            charset='utf8mb4',
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False
        )

    def _load_discovery(self) -> Dict:
        """Load discovery results."""
        with open(self.discovery_file) as f:
            return json.load(f)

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

    def _get_columns(self, table_name: str) -> List[Dict]:
        """Get column metadata from source table."""
        cursor = self.conn.cursor()
        cursor.execute(f"DESCRIBE {self.source_db}.`{table_name}`")
        return cursor.fetchall()

    def _generate_sk_name(self, table_name: str) -> str:
        """Generate surrogate key name."""
        base_name = table_name.replace('crm_', '').replace('_master', '').replace('_type', '')
        return f"{base_name}_sk"
    
    def _generate_fk_name(self, table_name: str) -> str:
        """Generate fact surrogate key name."""
        base_name = table_name.replace('crm_', '').replace('_master', '').replace('_type', '')
        return f"{base_name}_fk"

    def _classify_column(self, col_name: str, col_type: str) -> str:
        """Classify column type for fact tables."""
        col_name_lower = col_name.lower()
        col_type_lower = col_type.lower()
        
        # Dimension Foreign Keys
        if col_name.endswith('_id') and col_name not in ['account_id', 'workspace_id', 'control_unit_id']:
            return 'DIMENSION_FK'
        
        # Measures (numeric facts)
        if any(x in col_type_lower for x in ['int', 'decimal', 'float', 'double', 'numeric']):
            if not col_name.endswith('_id'):
                # Known measure patterns
                if any(x in col_name_lower for x in ['amount', 'quantity', 'price', 'total', 
                                                       'count', 'weight', 'volume', 'value',
                                                       'rate', 'number', 'qty']):
                    return 'MEASURE'
        
        # Date/Time
        if any(x in col_type_lower for x in ['date', 'timestamp', 'datetime']):
            return 'DATE_TIME'
        
        # Default: include as attribute
        return 'ATTRIBUTE'

    def build_dimension(self, dim_profile: Dict):
        """Auto-build a dimension table."""
        table_name = dim_profile['table_name']
        target_table = f"dim_{table_name.replace('crm_', '').replace('_master', '').replace('_type', '')}"

        logger.info(f"\n{'='*70}")
        logger.info(f"BUILDING DIMENSION: {target_table}")
        logger.info(f"{'='*70}")

        # Get source columns
        columns = self._get_columns(table_name)

        # Build DDL
        sk_field = self._generate_sk_name(table_name)

        # Detect tenant keys
        col_names = [c['Field'] for c in columns]
        has_tenant = all(k in col_names for k in ['account_id', 'workspace_id'])

        # Build column definitions
        ddl_cols = []

        if has_tenant:
            ddl_cols.extend([
                "    account_id VARCHAR(36) NOT NULL,",
                "    workspace_id VARCHAR(36) NOT NULL,",
            ])
            if 'control_unit_id' in col_names:
                ddl_cols.append("    control_unit_id VARCHAR(36) NOT NULL,")

        ddl_cols.append(f"    {sk_field} BIGINT NOT NULL,")

        for col in columns:
            col_name = col['Field']
            col_type = col['Type']

            # Skip tenant keys (already added) and audit columns (will add fresh ones)
            # Skip only tenant keys (keep source created_at/updated_at if they exist)
            if col_name in ['account_id', 'workspace_id', 'control_unit_id']:
                continue

            # Add column
            nullable = "" if col['Null'] == 'NO' else ""
            ddl_cols.append(f"    {col_name} {col_type}{nullable},")

        # Always add StarRocks audit columns
        ddl_cols.extend([
            "    starrocks_created_at DATETIME DEFAULT CURRENT_TIMESTAMP,",
            "    starrocks_updated_at DATETIME DEFAULT CURRENT_TIMESTAMP"  # Last one, no comma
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

        # Create table
        ddl = f"""
        CREATE TABLE IF NOT EXISTS {self.target_db}.{target_table} (
{chr(10).join(ddl_cols)}
        )
        PRIMARY KEY ({', '.join(pk_fields)})
        DISTRIBUTED BY HASH({', '.join(dist_key)}) BUCKETS 16
        PROPERTIES ("replication_num" = "1")
        """

        self._execute_sql(ddl, f"Creating {target_table}")

        # Load data
        self._load_dimension_data(table_name, target_table, columns, sk_field, has_tenant)

        logger.info(f"✓ {target_table} complete\n")

    def _load_dimension_data(self, source_table: str, target_table: str, columns: List[Dict], sk_field: str, has_tenant: bool):
        """Load data into dimension table."""

        # Build column lists
        col_names = [c['Field'] for c in columns]
        
        # Build SELECT fields
        select_list = []
        if has_tenant:
            select_list.append("COALESCE(account_id, 'UNKNOWN') AS account_id")
            select_list.append("COALESCE(workspace_id, 'UNKNOWN') AS workspace_id")
            if 'control_unit_id' in col_names:
                select_list.append("COALESCE(control_unit_id, 'UNKNOWN') AS control_unit_id")

        # Find primary ID column for ordering
        id_col = next((c['Field'] for c in columns if c['Field'].endswith('_id') or c['Field'] == 'id'), columns[0]['Field'])
        select_list.append(f"ROW_NUMBER() OVER (ORDER BY {id_col}) AS {sk_field}")

        # All source columns (including their created_at/updated_at if present)
        for col in columns:
            col_name = col['Field']
            # Only skip tenant keys that we already added
            if col_name not in ['account_id', 'workspace_id', 'control_unit_id']:
                select_list.append(col_name)

        # Add StarRocks audit columns (in addition to source columns)
        select_list.append("NOW() AS starrocks_created_at")
        select_list.append("NOW() AS starrocks_updated_at")

        # Build INSERT columns
        insert_cols = []
        if has_tenant:
            insert_cols.extend(["account_id", "workspace_id"])
            if 'control_unit_id' in col_names:
                insert_cols.append("control_unit_id")

        insert_cols.append(sk_field)
        insert_cols.extend([c['Field'] for c in columns if c['Field'] not in ['account_id', 'workspace_id', 'control_unit_id']])
        insert_cols.extend(["starrocks_created_at", "starrocks_updated_at"])

        # Format SELECT with proper commas
        formatted_select = ',\n            '.join(select_list)

        sql = f"""
        INSERT INTO {self.target_db}.{target_table} (
            {', '.join(insert_cols)}
        )
        SELECT
            {formatted_select}
        FROM {self.source_db}.`{source_table}`
        ORDER BY {id_col}
        """

        cursor = self._execute_sql(sql, f"Loading data into {target_table}")
        row_count = cursor.rowcount
        logger.info(f"  Loaded {row_count:,} rows")

    def build_fact_table(self, fact_profile: Dict):
        """Build fact table as BASE TABLE with full transactional data."""
        table_name = fact_profile['table_name']
        target_table = f"fact_{table_name.replace('crm_', '')}"

        logger.info(f"\n{'='*70}")
        logger.info(f"BUILDING FACT TABLE: {target_table}")
        logger.info(f"{'='*70}")

        # Get source columns
        columns = self._get_columns(table_name)
        col_names = [c['Field'] for c in columns]

        # Fact surrogate key
        fk_field = self._generate_fk_name(table_name)

        # Detect tenant keys
        has_tenant = all(k in col_names for k in ['account_id', 'workspace_id'])

        # Detect date/time column for date_sk (ALWAYS required for facts)
        date_col = next((c['Field'] for c in columns if 'created_at' in c['Field'].lower()), None)
        if not date_col:
            date_col = next((c['Field'] for c in columns if 'date' in c['Field'].lower() and 'date' in c['Type'].lower()), None)
        
        # If no date column, use NOW() - every fact MUST have date_sk
        use_synthetic_date = (date_col is None)
        if use_synthetic_date:
            date_col = 'synthetic_date'  # Placeholder for NOW()

        # Build column definitions
        # CRITICAL: Primary key columns MUST come first in exact PK order
        ddl_cols = []

        # 1. Tenant keys (first in PK)
        if has_tenant:
            ddl_cols.extend([
                "    account_id VARCHAR(36) NOT NULL,",
                "    workspace_id VARCHAR(36) NOT NULL,",
            ])
            if 'control_unit_id' in col_names:
                ddl_cols.append("    control_unit_id VARCHAR(36) NOT NULL,")

        # 2. date_sk (second in PK, if exists)
        if date_col:
            ddl_cols.append("    date_sk INT NOT NULL,")

        # 3. Fact surrogate key (last in PK)
        ddl_cols.append(f"    {fk_field} BIGINT NOT NULL,")

        # 4. time_sk (NOT in PK)
        if date_col:
            ddl_cols.append("    time_sk INT,")

        # 5. All source columns
        for col in columns:
            col_name = col['Field']
            col_type = col['Type']

            # Skip already added columns
            # Skip only tenant keys (keep source created_at/updated_at)
            if col_name in ['account_id', 'workspace_id', 'control_unit_id']:
                continue

            nullable = "" if col['Null'] == 'NO' else ""
            ddl_cols.append(f"    {col_name} {col_type}{nullable},")

        # 6. StarRocks audit columns
        ddl_cols.extend([
            "    starrocks_created_at DATETIME DEFAULT CURRENT_TIMESTAMP,",
            "    starrocks_updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,",
            "    starrocks_loaded_at DATETIME DEFAULT CURRENT_TIMESTAMP"
        ])

        # Primary key (must include all distribution columns in StarRocks)
        if has_tenant:
            pk_fields = ["account_id", "workspace_id"]
            if 'control_unit_id' in col_names:
                pk_fields.append("control_unit_id")
            if date_col:  # If we'll use date_sk in distribution, add to PK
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

        # Create table
        ddl = f"""
        CREATE TABLE IF NOT EXISTS {self.target_db}.{target_table} (
{chr(10).join(ddl_cols)}
        )
        PRIMARY KEY ({', '.join(pk_fields)})
        DISTRIBUTED BY HASH({', '.join(dist_key)}) BUCKETS 32
        PROPERTIES ("replication_num" = "1")
        """

        self._execute_sql(ddl, f"Creating {target_table}")

        # Load data
        self._load_fact_data(table_name, target_table, columns, fk_field, has_tenant, date_col)

        logger.info(f"✓ {target_table} complete\n")

    def _load_fact_data(self, source_table: str, target_table: str, columns: List[Dict], 
                        fk_field: str, has_tenant: bool, date_col: str):
        """Load full transactional data into fact table."""

        col_names = [c['Field'] for c in columns]
        
        # Check if using synthetic date (CRITICAL: this was missing!)
        use_synthetic_date = (date_col == 'synthetic_date')
        
        # Build SELECT fields
        select_list = []
        
        # Tenant keys
        if has_tenant:
            select_list.append("COALESCE(account_id, 'UNKNOWN') AS account_id")
            select_list.append("COALESCE(workspace_id, 'UNKNOWN') AS workspace_id")
            if 'control_unit_id' in col_names:
                select_list.append("COALESCE(control_unit_id, 'UNKNOWN') AS control_unit_id")

        # Fact surrogate key
        id_col = next((c['Field'] for c in columns if c['Field'].endswith('_id') or c['Field'] == 'id'), columns[0]['Field'])
        select_list.append(f"ROW_NUMBER() OVER (ORDER BY {id_col}) AS {fk_field}")

        # Date/Time dimensions (ALWAYS  present for facts)
        if use_synthetic_date:
            # No date in source - use NOW()
            select_list.append("CAST(DATE_FORMAT(NOW(), '%Y%m%d') AS INT) AS date_sk")
            select_list.append("CAST(DATE_FORMAT(NOW(), '%H%i%s') AS INT) AS time_sk")
        else:
            select_list.append(f"CAST(DATE_FORMAT({date_col}, '%Y%m%d') AS INT) AS date_sk")
            select_list.append(f"CAST(DATE_FORMAT({date_col}, '%H%i%s') AS INT) AS time_sk")

        # All source columns (including their created_at/updated_at if present)
        for col in columns:
            col_name = col['Field']
            # Only skip tenant keys that we already added
            if col_name not in ['account_id', 'workspace_id', 'control_unit_id']:
                select_list.append(col_name)

        # StarRocks audit timestamps (in addition to source columns)
        select_list.append("NOW() AS starrocks_created_at")
        select_list.append("NOW() AS starrocks_updated_at")
        select_list.append("NOW() AS starrocks_loaded_at")

        # Build INSERT columns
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

        # Format SELECT with proper commas
        formatted_select = ',\n            '.join(select_list)

        sql = f"""
        INSERT INTO {self.target_db}.{target_table} (
            {', '.join(insert_cols)}
        )
        SELECT
            {formatted_select}
        FROM {self.source_db}.`{source_table}`
        ORDER BY {id_col}
        """

        cursor = self._execute_sql(sql, f"Loading data into {target_table}")
        row_count = cursor.rowcount
        logger.info(f"  Loaded {row_count:,} rows")

    def build_fact_mv(self, fact_profile: Dict):
        """Build materialized view on top of fact table for aggregations."""
        table_name = fact_profile['table_name']
        fact_table = f"fact_{table_name.replace('crm_', '')}"
        target_mv = f"mv_{fact_table}_daily"

        logger.info(f"\n{'='*70}")
        logger.info(f"BUILDING MV ON FACT: {target_mv}")
        logger.info(f"{'='*70}")

        # Get fact table columns
        cursor = self.conn.cursor()
        cursor.execute(f"DESC {self.target_db}.{fact_table}")
        columns = cursor.fetchall()
        col_names = [c['Field'] for c in columns]

        # Check if date_sk exists
        if 'date_sk' not in col_names:
            logger.warning(f"  No date_sk in {fact_table} - skipping MV")
            return

        # Detect tenant
        has_tenant = all(k in col_names for k in ['account_id', 'workspace_id'])

        # Find foreign keys and measures
        fk_cols = [c['Field'] for c in columns if c['Field'].endswith('_id') and 
                   c['Field'] not in ['account_id', 'workspace_id', 'control_unit_id']]
        
        measure_cols = []
        for col in columns:
            col_name = col['Field']
            col_type = col['Type'].lower()
            if any(x in col_type for x in ['int', 'decimal', 'float', 'double']):
                if not col_name.endswith('_id') and col_name not in ['date_sk', 'time_sk']:
                    if any(x in col_name.lower() for x in ['amount', 'quantity', 'weight', 
                                                             'price', 'total', 'count', 'number']):
                        measure_cols.append(col_name)

        # Find fact key for counting
        fact_key = next((c['Field'] for c in columns if c['Field'].endswith('_fk')), 'id')

        # Build SELECT list
        select_list = []
        
        if has_tenant:
            select_list.extend(["account_id", "workspace_id"])
            if 'control_unit_id' in col_names:
                select_list.append("control_unit_id")

        select_list.append("date_sk")
        select_list.extend(fk_cols[:10])  # Limit FKs to avoid too many dimensions
        
        select_list.append(f"COUNT(DISTINCT {fact_key}) AS record_count")
        
        for measure in measure_cols[:10]:  # Limit measures
            select_list.append(f"SUM(COALESCE({measure}, 0)) AS total_{measure}")
            select_list.append(f"AVG(COALESCE({measure}, 0)) AS avg_{measure}")

        # Only add created_at if it exists
        if 'created_at' in col_names:
            select_list.append("MAX(created_at) AS last_updated")
        else:
            select_list.append("CURRENT_TIMESTAMP() AS last_updated")

        # Build GROUP BY
        group_by = []
        if has_tenant:
            group_by.extend(["account_id", "workspace_id"])
            if 'control_unit_id' in col_names:
                group_by.append("control_unit_id")

        group_by.append("date_sk")
        group_by.extend(fk_cols[:10])

        # Distribution key
        if has_tenant:
            dist_key = ["account_id", "workspace_id", "date_sk"]
        else:
            dist_key = ["date_sk"]

        # Format SELECT
        formatted_select = ',\n    '.join(select_list)

        mv_sql = f"""
        CREATE MATERIALIZED VIEW {self.target_db}.{target_mv}
        DISTRIBUTED BY HASH({', '.join(dist_key)}) BUCKETS 16
        REFRESH ASYNC START('2025-12-24 00:00:00') EVERY(INTERVAL 2 MINUTE)
        AS
        SELECT
    {formatted_select}
        FROM {self.target_db}.{fact_table}
        WHERE date_sk IS NOT NULL
        GROUP BY
            {', '.join(group_by)}
        """

        self._execute_sql(mv_sql, f"Creating {target_mv}")

        logger.info(f"✓ {target_mv} complete (refreshes every 2 minutes)\n")

    def build_all(self):
        """Build entire warehouse automatically."""
        logger.info(f"\n{'='*70}")
        logger.info("AUTO WAREHOUSE BUILDER - PRODUCTION FACT TABLES")
        logger.info(f"{'='*70}")
        logger.info(f"Source DB: {self.source_db}")
        logger.info(f"Target DB: {self.target_db}")
        logger.info(f"Total tables: {self.discovery_data['total_tables']}")
        logger.info(f"  Dimensions: {len(self.discovery_data['dimensions'])}")
        logger.info(f"  Facts: {len(self.discovery_data['facts'])}")
        logger.info(f"{'='*70}\n")

        try:
            # Track successes and failures
            dims_success = 0
            dims_failed = 0
            facts_success = 0
            facts_failed = 0
            mvs_success = 0
            mvs_failed = 0
            
            # PHASE 1: Build all dimensions
            logger.info("\n" + "="*70)
            logger.info("PHASE 1: BUILDING DIMENSIONS")
            logger.info("="*70 + "\n")
            
            for dim in self.discovery_data['dimensions']:
                try:
                    self.build_dimension(dim)
                    dims_success += 1
                except Exception as e:
                    dims_failed += 1
                    logger.error(f"Failed to build dimension {dim['table_name']}: {e}")
                    continue

            # PHASE 2: Build fact BASE tables
            logger.info("\n" + "="*70)
            logger.info("PHASE 2: BUILDING FACT BASE TABLES")
            logger.info("="*70 + "\n")

            for fact in self.discovery_data['facts']:
                try:
                    self.build_fact_table(fact)
                    facts_success += 1
                except Exception as e:
                    facts_failed += 1
                    logger.error(f"Failed to build fact table {fact['table_name']}: {e}")
                    continue

            # PHASE 3: Build materialized views on fact tables
            logger.info("\n" + "="*70)
            logger.info("PHASE 3: BUILDING MATERIALIZED VIEWS ON FACTS")
            logger.info("="*70 + "\n")

            for fact in self.discovery_data['facts']:
                try:
                    self.build_fact_mv(fact)
                    mvs_success += 1
                except Exception as e:
                    mvs_failed += 1
                    logger.error(f"Failed to build MV for {fact['table_name']}: {e}")
                    continue

            # Summary
            logger.info("\n" + "="*70)
            logger.info("BUILD COMPLETE - WAREHOUSE READY")
            logger.info("="*70)

            cursor = self.conn.cursor()  # Create cursor before using it
            
            cursor.execute(f"SELECT COUNT(*) as total_count FROM information_schema.tables WHERE TABLE_SCHEMA = '{self.target_db}'")
            total = cursor.fetchone()['total_count']
            
            cursor.execute(f"SELECT COUNT(*) as dim_count FROM information_schema.tables WHERE TABLE_SCHEMA = '{self.target_db}' AND TABLE_NAME LIKE 'dim_%'")
            dims = cursor.fetchone()['dim_count']
            
            cursor.execute(f"SELECT COUNT(*) as fact_count FROM information_schema.tables WHERE TABLE_SCHEMA = '{self.target_db}' AND TABLE_NAME LIKE 'fact_%'")
            facts = cursor.fetchone()['fact_count']
            
            cursor.execute(f"SHOW MATERIALIZED VIEWS FROM {self.target_db}")
            mvs = len(cursor.fetchall())

            logger.info(f"\nCreated objects in {self.target_db}:")
            logger.info(f"  - Dimensions: {dims}  ({dims_success} success, {dims_failed} failed)")
            logger.info(f"  - Fact Tables: {facts}  ({facts_success} success, {facts_failed} failed)")
            logger.info(f"  - Materialized Views: {mvs}  ({mvs_success} success, {mvs_failed} failed)")
            logger.info(f"  - Total: {total}")
            
            if (dims_failed + facts_failed + mvs_failed) > 0:
                logger.warning(f"\n⚠️  COMPLETED WITH {dims_failed + facts_failed + mvs_failed} FAILURES")
                logger.warning(f"   Check logs above for error details")
            else:
                logger.info(f"\n✅  ALL OBJECTS CREATED SUCCESSFULLY")

            logger.info("\n" + "="*70)
            logger.info("WAREHOUSE ARCHITECTURE")
            logger.info("="*70)
            logger.info("Dimensions: Lookup tables with surrogate keys")
            logger.info("Fact Tables: Full transactional data (BASE TABLES)")
            logger.info("Materialized Views: Pre-aggregated analytics (auto-refresh 2 min)")
            logger.info("="*70 + "\n")

        except Exception as e:
            logger.error(f"\nBUILD FAILED: {e}")
            import traceback
            traceback.print_exc()
            raise
        finally:
            self.conn.close()


def main():
    """Main entry point."""
    discovery_file = "warehouse_discovery_results.json"

    if not os.path.exists(discovery_file):
        print(f"ERROR: {discovery_file} not found")
        print("Run auto_warehouse_discovery.py first")
        sys.exit(1)

    builder = AutoWarehouseBuilder(discovery_file)
    builder.build_all()


if __name__ == "__main__":
    main()
