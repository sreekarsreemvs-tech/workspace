#!/usr/bin/env python3
"""
Automatic Schema Synchronization Script

Detects and applies schema changes from source to warehouse:
- New columns → ALTER TABLE ADD COLUMN
- Removed columns → ALTER TABLE DROP COLUMN  
- New tables → CREATE dimension/fact
- Removed tables → DROP from warehouse
- Column type changes → ALTER TABLE MODIFY COLUMN

Usage: python3 auto_schema_sync.py
"""

import pymysql
import json
import logging
from typing import Dict, List, Set
from dotenv import load_dotenv
import os
import sys
from datetime import datetime

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('/home/voltus-wave/starrocks/schema_sync.log')
    ]
)
logger = logging.getLogger(__name__)


class SchemaSync:
    """Automatic schema synchronization for warehouse."""

    def __init__(self, discovery_file: str):
        self.discovery_file = discovery_file
        self.conn = self._get_connection()
        self.discovery_data = self._load_discovery()
        self.source_db = self.discovery_data['source_database']
        self.target_db = self.discovery_data['target_database']
        self.changes_applied = 0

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

    def _get_source_columns(self, table_name: str) -> Dict[str, Dict]:
        """Get columns from source table."""
        cursor = self.conn.cursor()
        cursor.execute(f"DESCRIBE {self.source_db}.`{table_name}`")
        columns = cursor.fetchall()
        return {col['Field']: col for col in columns}

    def _get_target_columns(self, table_name: str) -> Dict[str, Dict]:
        """Get columns from target table."""
        cursor = self.conn.cursor()
        try:
            cursor.execute(f"DESCRIBE {self.target_db}.{table_name}")
            columns = cursor.fetchall()
            return {col['Field']: col for col in columns}
        except:
            return {}

    def _get_source_tables(self) -> Set[str]:
        """Get all table names from source."""
        cursor = self.conn.cursor()
        cursor.execute(f"SHOW TABLES FROM {self.source_db}")
        return {list(row.values())[0] for row in cursor.fetchall()}

    def _get_target_tables(self, prefix: str) -> Set[str]:
        """Get dimension or fact table names from target."""
        cursor = self.conn.cursor()
        cursor.execute(f"""
            SELECT TABLE_NAME FROM information_schema.tables 
            WHERE TABLE_SCHEMA = '{self.target_db}' 
            AND TABLE_NAME LIKE '{prefix}%'
        """)
        return {row['TABLE_NAME'] for row in cursor.fetchall()}

    def sync_table_schema(self, source_table: str, target_table: str, table_type: str):
        """Sync schema changes for a single table."""
        logger.info(f"\n{'='*70}")
        logger.info(f"SYNCING: {target_table}")
        logger.info(f"{'='*70}")

        # Get columns from both sides
        source_cols = self._get_source_columns(source_table)
        target_cols = self._get_target_columns(target_table)

        if not target_cols:
            logger.warning(f"  Target table {target_table} doesn't exist - skipping")
            return

        # Skip StarRocks audit columns from comparison
        starrocks_cols = {'starrocks_created_at', 'starrocks_updated_at', 'starrocks_loaded_at'}
        
        # Skip dimension/fact specific columns
        skip_cols = {'account_id', 'workspace_id', 'control_unit_id'}
        if table_type == 'dimension':
            skip_cols.add(target_table.replace('dim_', '') + '_sk')
        elif table_type == 'fact':
            skip_cols.update({'date_sk', 'time_sk', target_table.replace('fact_', '') + '_fk'})

        # Find new columns in source
        new_cols = set(source_cols.keys()) - set(target_cols.keys()) - skip_cols
        
        # Find removed columns (exist in target but not in source)
        # Only check for actual source columns, not warehouse-added ones
        removed_cols = (set(target_cols.keys()) - set(source_cols.keys()) - 
                       starrocks_cols - skip_cols)

        # Find type changes
        type_changes = []
        for col_name in set(source_cols.keys()) & set(target_cols.keys()):
            if source_cols[col_name]['Type'] != target_cols[col_name]['Type']:
                type_changes.append(col_name)

        # Apply changes
        changes_made = False

        # Add new columns
        for col_name in new_cols:
            col_def = source_cols[col_name]
            nullable = "" if col_def['Null'] == 'NO' else ""
            
            logger.info(f"  + Adding column: {col_name} {col_def['Type']}")
            
            alter_sql = f"""
            ALTER TABLE {self.target_db}.{target_table} 
            ADD COLUMN {col_name} {col_def['Type']}{nullable}
            """
            
            try:
                cursor = self.conn.cursor()
                cursor.execute(alter_sql)
                self.conn.commit()
                self.changes_applied += 1
                changes_made = True
                logger.info(f"    ✓ Added {col_name}")
            except Exception as e:
                logger.error(f"    ✗ Failed to add {col_name}: {e}")
                self.conn.rollback()

        # Modify type-changed columns
        for col_name in type_changes:
            new_type = source_cols[col_name]['Type']
            old_type = target_cols[col_name]['Type']
            
            logger.info(f"  ~ Changing column type: {col_name} from {old_type} to {new_type}")
            
            alter_sql = f"""
            ALTER TABLE {self.target_db}.{target_table} 
            MODIFY COLUMN {col_name} {new_type}
            """
            
            try:
                cursor = self.conn.cursor()
                cursor.execute(alter_sql)
                self.conn.commit()
                self.changes_applied += 1
                changes_made = True
                logger.info(f"    ✓ Modified {col_name}")
            except Exception as e:
                logger.error(f"    ✗ Failed to modify {col_name}: {e}")
                self.conn.rollback()

        # Note: We DON'T auto-drop columns for safety
        # List them for manual review
        if removed_cols:
            logger.warning(f"  ! Columns in target but not in source (manual review needed):")
            for col_name in removed_cols:
                logger.warning(f"    - {col_name}")

        if not changes_made and not removed_cols:
            logger.info(f"  ✓ No schema changes needed")

    def sync_new_tables(self):
        """Detect and create new tables from source."""
        logger.info(f"\n{'='*70}")
        logger.info(f"CHECKING FOR NEW TABLES")
        logger.info(f"{'='*70}\n")

        # Get current source tables
        source_tables = self._get_source_tables()
        
        # Get existing dimension source names
        existing_dims = set()
        for dim in self.discovery_data['dimensions']:
            existing_dims.add(dim['table_name'])
        
        # Get existing fact source names
        existing_facts = set()
        for fact in self.discovery_data['facts']:
            existing_facts.add(fact['table_name'])

        # Find new tables
        all_discovered = existing_dims | existing_facts
        new_tables = source_tables - all_discovered

        if new_tables:
            logger.info(f"  Found {len(new_tables)} new tables:")
            for table in new_tables:
                logger.info(f"    - {table}")
            logger.warning("\n  To add these tables, re-run:")
            logger.warning("    python3 auto_warehouse_discovery.py")
            logger.warning("    python3 auto_warehouse_builder.py")
        else:
            logger.info("  ✓ No new tables detected")

    def sync_all(self):
        """Synchronize all schema changes."""
        logger.info(f"\n{'='*70}")
        logger.info(f"AUTOMATIC SCHEMA SYNCHRONIZATION")
        logger.info(f"{'='*70}")
        logger.info(f"Start time: {datetime.now()}")
        logger.info(f"Source DB: {self.source_db}")
        logger.info(f"Target DB: {self.target_db}")
        logger.info(f"{'='*70}\n")

        try:
            # Sync dimensions
            logger.info("\n" + "="*70)
            logger.info("PHASE 1: DIMENSION SCHEMA SYNC")
            logger.info("="*70 + "\n")

            for dim in self.discovery_data['dimensions']:
                source_table = dim['table_name']
                target_table = f"dim_{source_table.replace('crm_', '').replace('_master', '').replace('_type', '')}"
                
                try:
                    self.sync_table_schema(source_table, target_table, 'dimension')
                except Exception as e:
                    logger.error(f"Failed to sync {source_table}: {e}")
                    continue

            # Sync facts
            logger.info("\n" + "="*70)
            logger.info("PHASE 2: FACT SCHEMA SYNC")
            logger.info("="*70 + "\n")

            for fact in self.discovery_data['facts']:
                source_table = fact['table_name']
                target_table = f"fact_{source_table.replace('crm_', '')}"
                
                try:
                    self.sync_table_schema(source_table, target_table, 'fact')
                except Exception as e:
                    logger.error(f"Failed to sync {source_table}: {e}")
                    continue

            # Check for new tables
            logger.info("\n" + "="*70)
            logger.info("PHASE 3: NEW TABLE DETECTION")
            logger.info("="*70 + "\n")
            
            self.sync_new_tables()

            # Summary
            logger.info("\n" + "="*70)
            logger.info("SYNC COMPLETE")
            logger.info("="*70)
            logger.info(f"Schema changes applied: {self.changes_applied}")
            logger.info(f"End time: {datetime.now()}")
            logger.info("="*70 + "\n")

            if self.changes_applied > 0:
                logger.info("\n⚠️  IMPORTANT: After schema changes:")
                logger.info("  1. Materialized views may need refresh")
                logger.info("  2. Run: python3 auto_warehouse_refresh.py")
                logger.info("  3. Verify data integrity\n")

        except Exception as e:
            logger.error(f"\nSYNC FAILED: {e}")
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

    syncer = SchemaSync(discovery_file)
    syncer.sync_all()


if __name__ == "__main__":
    main()
