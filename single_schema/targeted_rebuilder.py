#!/usr/bin/env python3
"""
Targeted Warehouse Rebuilder

Rebuilds only specific tables in the warehouse based on schema changes.
Works with schema_change_detector.py output.
"""

import os
import sys
import json
import logging
import argparse
from typing import Dict, List
from dotenv import load_dotenv
import pymysql

# Import from existing builder
sys.path.append('/home/voltus-wave/starrocks')
from auto_warehouse_builder import AutoWarehouseBuilder

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('/home/voltus-wave/starrocks/targeted_rebuild.log')
    ]
)
logger = logging.getLogger(__name__)

load_dotenv()


class TargetedWarehouseRebuilder:
    """Rebuilds only specified tables efficiently."""
    
    def __init__(self, source_db: str, target_db: str):
        self.source_db = source_db
        self.target_db = target_db
        self.metadata_db = f"{target_db}_metadata"
        self.conn = self._get_connection()
    
    def _get_connection(self):
        """Create StarRocks connection."""
        return pymysql.connect(
            host=os.getenv('STARROCKS_HOST', '172.16.10.13'),
            port=int(os.getenv('STARROCKS_PORT', 9030)),
            user=os.getenv('STARROCKS_USER', 'root'),
            password=os.getenv('STARROCKS_PASSWORD', ''),
            charset='utf8mb4',
            cursorclass=pymysql.cursors.DictCursor
        )
    
    def get_table_classification(self, table_name: str) -> str:
        """Get current classification from snapshot."""
        cursor = self.conn.cursor()
        
        query = f"""
        SELECT DISTINCT table_classification
        FROM {self.metadata_db}.schema_snapshots
        WHERE table_name = '{table_name}'
        AND snapshot_id = (SELECT MAX(snapshot_id) FROM {self.metadata_db}.schema_snapshots)
        LIMIT 1
        """
        
        cursor.execute(query)
        result = cursor.fetchone()
        cursor.close()
        
        return result['table_classification'] if result else 'DIMENSION'
    
    def build_table(self, table_name: str, classification: str):
        """Build a single table with proper classification."""
        logger.info(f"\n{'='*70}")
        logger.info(f"REBUILDING: {table_name} (Type: {classification})")
        logger.info(f"{'='*70}")
        
        cursor = self.conn.cursor()
        
        # Get table metadata
        cursor.execute(f"""
            SELECT 
                column_name,
                column_type,
                column_order,
                is_nullable,
                table_row_count
            FROM {self.metadata_db}.schema_snapshots
            WHERE table_name = '{table_name}'
            AND snapshot_id = (SELECT MAX(snapshot_id) FROM {self.metadata_db}.schema_snapshots)
            ORDER BY column_order
        """)
        
        columns = cursor.fetchall()
        row_count = columns[0]['table_row_count'] if columns else 0
        
        # Build table profile
        table_profile = {
            'table_name': table_name,
            'row_count': row_count,
            'column_count': len(columns),
            'table_classification': classification,
            'has_id_column': any(c['column_name'].lower() == 'id' for c in columns),
            'has_date_columns': [c['column_name'] for c in columns 
                                if 'date' in c['column_type'].lower() or 'time' in c['column_type'].lower()],
            'has_foreign_keys': [c['column_name'] for c in columns 
                                if c['column_name'].lower().endswith('_id')],
            'has_measure_columns': [c['column_name'] for c in columns
                                   if any(t in c['column_type'].lower() for t in ('int', 'decimal', 'double', 'float'))
                                   and not c['column_name'].lower().endswith('_id')
                                   and c['column_name'].lower() not in ('id', 'status', 'type')]
        }
        
        cursor.close()
        
        # Drop existing warehouse objects
        self._drop_existing_objects(table_name, classification)
        
        # Build using warehouse builder
        # Create temporary discovery file content
        temp_discovery = {
            'source_database': self.source_db,
            'target_database': self.target_db,
            'dimensions': [],
            'facts': []
        }
        
        import tempfile
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump(temp_discovery, f)
            temp_file = f.name
        
        builder = AutoWarehouseBuilder(temp_file)
        builder.source_db = self.source_db
        builder.target_db = self.target_db
        
        # Clean up temp file
        os.unlink(temp_file)
        
        try:
            if classification == 'DIMENSION':
                builder.build_dimension(table_profile)
                logger.info(f"✓ {table_name} dimension built successfully")
            else:  # FACT
                builder.build_fact_table(table_profile)
                builder.build_fact_mv(table_profile)
                logger.info(f"✓ {table_name} fact table + MV built successfully")
        except Exception as e:
            logger.error(f"✗ Failed to build {table_name}: {e}")
            raise
    
    def _drop_existing_objects(self, table_name: str, classification: str):
        """Drop existing warehouse objects for this table."""
        cursor = self.conn.cursor()
        
        # Determine prefixes
        dim_name = f"dim_{table_name}"
        fact_name = f"fact_{table_name}"
        mv_name = f"mv_fact_{table_name}_daily"
        
        # Drop all possible objects
        objects_to_drop = [dim_name, fact_name, mv_name]
        
        for obj in objects_to_drop:
            try:
                cursor.execute(f"DROP TABLE IF EXISTS {self.target_db}.`{obj}`")
                logger.info(f"  Dropped: {obj}")
            except Exception as e:
                logger.debug(f"  Could not drop {obj}: {e}")
        
        self.conn.commit()
        cursor.close()
    
    def rebuild_tables(self, table_list: List[str]):
        """Rebuild multiple tables."""
        logger.info(f"\n{'='*70}")
        logger.info(f"TARGETED REBUILD - Processing {len(table_list)} tables")
        logger.info(f"{'='*70}\n")
        
        success_count = 0
        failed_count = 0
        
        for table_name in table_list:
            try:
                classification = self.get_table_classification(table_name)
                self.build_table(table_name, classification)
                success_count += 1
            except Exception as e:
                logger.error(f"Failed to rebuild {table_name}: {e}")
                failed_count += 1
                continue
        
        logger.info(f"\n{'='*70}")
        logger.info(f"TARGETED REBUILD COMPLETE")
        logger.info(f"  ✓ Success: {success_count}")
        logger.info(f"  ✗ Failed: {failed_count}")
        logger.info(f"{'='*70}\n")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description='Targeted Warehouse Rebuilder')
    parser.add_argument('--source-db', required=True, help='Source database name')
    parser.add_argument('--target-db', required=True, help='Target warehouse database name')
    parser.add_argument('--tables', required=True, help='Comma-separated list of tables to rebuild')
    
    args = parser.parse_args()
    
    tables = [t.strip() for t in args.tables.split(',')]
    
    rebuilder = TargetedWarehouseRebuilder(args.source_db, args.target_db)
    rebuilder.rebuild_tables(tables)


if __name__ == "__main__":
    main()
