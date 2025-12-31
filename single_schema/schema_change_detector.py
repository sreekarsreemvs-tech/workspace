#!/usr/bin/env python3
"""
Schema Change Detection Engine

Detects schema changes by comparing current source schema with last snapshot.
Only processes changed tables for efficient warehouse sync.
"""

import os
import sys
import json
import logging
from datetime import datetime
from typing import Dict, List, Set, Tuple
from dotenv import load_dotenv
import pymysql

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('/home/voltus-wave/starrocks/schema_change_detector.log')
    ]
)
logger = logging.getLogger(__name__)

load_dotenv()


class SchemaChangeDetector:
    """Detects schema changes and identifies tables needing rebuild."""
    
    def __init__(self, source_db: str, target_db: str):
        self.source_db = source_db
        self.target_db = target_db
        self.metadata_db = f"{target_db}_metadata"
        self.conn = self._get_connection()
        self._ensure_metadata_table()
    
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
    
    def _ensure_metadata_table(self):
        """Create metadata database and snapshot table if not exists."""
        cursor = self.conn.cursor()
        
        # Create metadata database
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {self.metadata_db}")
        logger.info(f"✓ Metadata database {self.metadata_db} ready")
        
        # Create snapshot table
        create_table_sql = f"""
        CREATE TABLE IF NOT EXISTS {self.metadata_db}.schema_snapshots (
            snapshot_id BIGINT,
            snapshot_timestamp DATETIME,
            table_name VARCHAR(200),
            column_name VARCHAR(200),
            column_type VARCHAR(100),
            column_order INT,
            is_nullable VARCHAR(10),
            table_row_count BIGINT,
            table_classification VARCHAR(20)
        ) ENGINE=OLAP
        DUPLICATE KEY(snapshot_id, snapshot_timestamp, table_name)
        DISTRIBUTED BY HASH(table_name) BUCKETS 16
        PROPERTIES ("replication_num" = "1")
        """
        
        try:
            cursor.execute(create_table_sql)
            logger.info(f"✓ Snapshot table ready: {self.metadata_db}.schema_snapshots")
        except Exception as e:
            logger.warning(f"Snapshot table may already exist: {e}")
        
        cursor.close()
    
    def capture_current_schema(self) -> List[Dict]:
        """Capture current schema from source database."""
        logger.info(f"📸 Capturing current schema from {self.source_db}")
        
        cursor = self.conn.cursor()
        
        # Get all columns from source database
        query = f"""
        SELECT 
            TABLE_NAME as table_name,
            COLUMN_NAME as column_name,
            DATA_TYPE as column_type,
            ORDINAL_POSITION as column_order,
            IS_NULLABLE as is_nullable
        FROM information_schema.columns
        WHERE TABLE_SCHEMA = '{self.source_db}'
        ORDER BY TABLE_NAME, ORDINAL_POSITION
        """
        
        cursor.execute(query)
        schema = cursor.fetchall()
        
        logger.info(f"✓ Captured {len(schema)} columns from {len(set(s['table_name'] for s in schema))} tables")
        
        cursor.close()
        return schema
    
    def get_last_snapshot(self) -> List[Dict]:
        """Get the last saved schema snapshot."""
        logger.info("📚 Retrieving last schema snapshot")
        
        cursor = self.conn.cursor()
        
        # Check if snapshot exists
        cursor.execute(f"SELECT COUNT(*) as cnt FROM {self.metadata_db}.schema_snapshots")
        result = cursor.fetchone()
        
        if result['cnt'] == 0:
            logger.info("⚠️  No previous snapshot found (first run)")
            cursor.close()
            return []
        
        # Get latest snapshot
        query = f"""
        SELECT 
            table_name,
            column_name,
            column_type,
            column_order,
            is_nullable,
            table_classification
        FROM {self.metadata_db}.schema_snapshots
        WHERE snapshot_id = (SELECT MAX(snapshot_id) FROM {self.metadata_db}.schema_snapshots)
        ORDER BY table_name, column_order
        """
        
        cursor.execute(query)
        snapshot = cursor.fetchall()
        
        logger.info(f"✓ Retrieved snapshot with {len(snapshot)} columns")
        
        cursor.close()
        return snapshot
    
    def detect_changes(self, current_schema: List[Dict], last_snapshot: List[Dict]) -> Dict:
        """Detect changes between current and last snapshot."""
        logger.info("🔍 Detecting schema changes")
        
        # Convert to sets for comparison
        current_tables = set(s['table_name'] for s in current_schema)
        snapshot_tables = set(s['table_name'] for s in last_snapshot) if last_snapshot else set()
        
        # Detect table-level changes
        new_tables = current_tables - snapshot_tables
        dropped_tables = snapshot_tables - current_tables
        existing_tables = current_tables & snapshot_tables
        
        # Detect column-level changes in existing tables
        modified_tables = set()
        
        for table in existing_tables:
            current_cols = [(s['column_name'], s['column_type']) 
                          for s in current_schema if s['table_name'] == table]
            snapshot_cols = [(s['column_name'], s['column_type']) 
                           for s in last_snapshot if s['table_name'] == table]
            
            if current_cols != snapshot_cols:
                modified_tables.add(table)
        
        changes = {
            'new_tables': list(new_tables),
            'dropped_tables': list(dropped_tables),
            'modified_tables': list(modified_tables),
            'unchanged_tables': list(existing_tables - modified_tables)
        }
        
        # Log summary
        logger.info(f"✓ Change Detection Results:")
        logger.info(f"  📊 New tables: {len(changes['new_tables'])}")
        logger.info(f"  🗑️  Dropped tables: {len(changes['dropped_tables'])}")
        logger.info(f"  ✏️  Modified tables: {len(changes['modified_tables'])}")
        logger.info(f"  ✅ Unchanged tables: {len(changes['unchanged_tables'])}")
        
        if changes['new_tables']:
            logger.info(f"  New: {changes['new_tables'][:5]}{'...' if len(changes['new_tables']) > 5 else ''}")
        if changes['modified_tables']:
            logger.info(f"  Modified: {changes['modified_tables'][:5]}{'...' if len(changes['modified_tables']) > 5 else ''}")
        
        return changes
    
    def classify_table(self, table_name: str, current_schema: List[Dict]) -> str:
        """Classify a table as DIMENSION or FACT based on its columns."""
        table_cols = [s for s in current_schema if s['table_name'] == table_name]
        
        if not table_cols:
            return 'DIMENSION'
        
        # Count measure columns (numeric types)
        measure_types = ('int', 'bigint', 'decimal', 'double', 'float', 'tinyint', 'smallint')
        measure_cols = [c for c in table_cols 
                       if any(t in c['column_type'].lower() for t in measure_types)
                       and not c['column_name'].lower().endswith('_id')
                       and c['column_name'].lower() not in ('id', 'status', 'type', 'version')]
        
        # Count date columns
        date_cols = [c for c in table_cols 
                    if any(t in c['column_type'].lower() for t in ('date', 'time', 'timestamp'))]
        
        # Classification logic
        if len(measure_cols) >= 3 and len(date_cols) >= 1:
            return 'FACT'
        else:
            return 'DIMENSION'
    
    def save_snapshot(self, current_schema: List[Dict]):
        """Save current schema as new snapshot."""
        logger.info("💾 Saving new schema snapshot")
        
        cursor = self.conn.cursor()
        
        # Get next snapshot ID
        cursor.execute(f"SELECT IFNULL(MAX(snapshot_id), 0) + 1 as next_id FROM {self.metadata_db}.schema_snapshots")
        snapshot_id = cursor.fetchone()['next_id']
        snapshot_timestamp = datetime.now()
        
        # Get row counts for each table
        table_row_counts = {}
        for table in set(s['table_name'] for s in current_schema):
            try:
                cursor.execute(f"SELECT COUNT(*) as cnt FROM {self.source_db}.`{table}`")
                table_row_counts[table] = cursor.fetchone()['cnt']
            except:
                table_row_counts[table] = 0
        
        # Prepare batch insert
        values = []
        for schema_row in current_schema:
            table_name = schema_row['table_name']
            classification = self.classify_table(table_name, current_schema)
            row_count = table_row_counts.get(table_name, 0)
            
            values.append(f"({snapshot_id}, '{snapshot_timestamp}', '{table_name}', "
                        f"'{schema_row['column_name']}', '{schema_row['column_type']}', "
                        f"{schema_row['column_order']}, '{schema_row['is_nullable']}', "
                        f"{row_count}, '{classification}')")
        
        # Insert in batches
        batch_size = 1000
        for i in range(0, len(values), batch_size):
            batch = values[i:i+batch_size]
            insert_sql = f"""
            INSERT INTO {self.metadata_db}.schema_snapshots 
            (snapshot_id, snapshot_timestamp, table_name, column_name, column_type, 
             column_order, is_nullable, table_row_count, table_classification)
            VALUES {','.join(batch)}
            """
            cursor.execute(insert_sql)
        
        self.conn.commit()
        logger.info(f"✓ Saved snapshot ID: {snapshot_id} with {len(current_schema)} columns")
        
        cursor.close()
    
    def run(self) -> Dict:
        """Main execution: detect changes and return results."""
        logger.info("="*70)
        logger.info("SCHEMA CHANGE DETECTION - STARTING")
        logger.info("="*70)
        
        # Step 1: Capture current schema
        current_schema = self.capture_current_schema()
        
        # Step 2: Get last snapshot
        last_snapshot = self.get_last_snapshot()
        
        # Step 3: Detect changes
        changes = self.detect_changes(current_schema, last_snapshot)
        
        # Step 4: Save new snapshot
        self.save_snapshot(current_schema)
        
        logger.info("="*70)
        logger.info("SCHEMA CHANGE DETECTION - COMPLETE")
        logger.info("="*70)
        
        return changes


def main():
    """Main entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Schema Change Detector')
    parser.add_argument('--source-db', required=True, help='Source database name')
    parser.add_argument('--target-db', required=True, help='Target warehouse database name')
    
    args = parser.parse_args()
    
    detector = SchemaChangeDetector(args.source_db, args.target_db)
    changes = detector.run()
    
    # Output results as JSON for downstream processing
    print("\n" + "="*70)
    print("CHANGE DETECTION RESULTS (JSON)")
    print("="*70)
    print(json.dumps(changes, indent=2))


if __name__ == "__main__":
    main()
