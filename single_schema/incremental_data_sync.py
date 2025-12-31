#!/usr/bin/env python3
"""
Simple Incremental Data Sync

Detects new/updated rows based on created_at/updated_at and syncs to warehouse.
"""

import os
import sys
import logging
from datetime import datetime
from dotenv import load_dotenv
import pymysql

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

load_dotenv()


class IncrementalDataSync:
    """Syncs new/updated data from source to warehouse."""
    
    def __init__(self, source_db: str, warehouse_db: str):
        self.source_db = source_db
        self.warehouse_db = warehouse_db
        self.metadata_db = f"{warehouse_db}_metadata"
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
    
    def get_warehouse_tables(self):
        """Get list of fact and dimension tables in warehouse."""
        cursor = self.conn.cursor()
        
        cursor.execute(f"""
            SELECT TABLE_NAME
            FROM information_schema.tables
            WHERE TABLE_SCHEMA = '{self.warehouse_db}'
            AND TABLE_TYPE = 'BASE TABLE'
            AND (TABLE_NAME LIKE 'fact_%' OR TABLE_NAME LIKE 'dim_%')
        """)
        
        tables = [row['TABLE_NAME'] for row in cursor.fetchall()]
        cursor.close()
        return tables
    
    def get_source_table_name(self, warehouse_table: str):
        """Convert warehouse table name back to source table name."""
        if warehouse_table.startswith('fact_'):
            return warehouse_table[5:]  # Remove 'fact_' prefix
        elif warehouse_table.startswith('dim_'):
            return warehouse_table[4:]   # Remove 'dim_' prefix
        return warehouse_table
    
    def sync_table(self, warehouse_table: str):
        """Sync data for a single table."""
        source_table = self.get_source_table_name(warehouse_table)
        
        logger.info(f"\n{'='*70}")
        logger.info(f"SYNCING: {source_table} → {warehouse_table}")
        logger.info(f"{'='*70}")
        
        cursor = self.conn.cursor()
        
        # Check if source table exists
        cursor.execute(f"""
            SELECT COUNT(*) as exists_count
            FROM information_schema.tables
            WHERE TABLE_SCHEMA = '{self.source_db}'
            AND TABLE_NAME = '{source_table}'
        """)
        
        if cursor.fetchone()['exists_count'] == 0:
            logger.warning(f"  ⚠️  Source table {source_table} not found, skipping")
            cursor.close()
            return
        
        # Get source row count
        cursor.execute(f"SELECT COUNT(*) as cnt FROM {self.source_db}.`{source_table}`")
        source_count = cursor.fetchone()['cnt']
        
        # Get warehouse row count
        cursor.execute(f"SELECT COUNT(*) as cnt FROM {self.warehouse_db}.`{warehouse_table}`")
        warehouse_count = cursor.fetchone()['cnt']
        
        logger.info(f"  Source: {source_count} rows")
        logger.info(f"  Warehouse: {warehouse_count} rows")
        
        # Check if table has timestamp column for incremental sync
        # Priority: updated_at > modified_at > created_at > other date columns
        cursor.execute(f"""
            SELECT COLUMN_NAME
            FROM information_schema.columns
            WHERE TABLE_SCHEMA = '{self.source_db}'
            AND TABLE_NAME = '{source_table}'
            AND COLUMN_NAME IN ('updated_at', 'modified_at', 'last_updated')
        """)
        
        timestamp_col = cursor.fetchone()
        
        # If no update timestamp, try created_at as fallback
        if not timestamp_col:
            cursor.execute(f"""
                SELECT COLUMN_NAME
                FROM information_schema.columns
                WHERE TABLE_SCHEMA = '{self.source_db}'
                AND TABLE_NAME = '{source_table}'
                AND COLUMN_NAME IN ('created_at', 'exam_date', 'transaction_date')
            """)
            timestamp_col = cursor.fetchone()
        
        if timestamp_col and source_count > 0:
            # SMART INCREMENTAL: Only sync changed records using timestamp
            ts_col = timestamp_col['COLUMN_NAME']
            
            # Check if warehouse also has the same timestamp column
            cursor.execute(f"""
                SELECT COLUMN_NAME
                FROM information_schema.columns
                WHERE TABLE_SCHEMA = '{self.warehouse_db}'
                AND TABLE_NAME = '{warehouse_table}'
                AND COLUMN_NAME = '{ts_col}'
            """)
            
            warehouse_has_ts_col = cursor.fetchone() is not None
            
            # Check if table has 'id' column for JOIN-based comparison
            cursor.execute(f"""
                SELECT COLUMN_NAME
                FROM information_schema.columns
                WHERE TABLE_SCHEMA = '{self.source_db}'
                AND TABLE_NAME = '{source_table}'
                AND COLUMN_NAME = 'id'
            """)
            has_id_column = cursor.fetchone() is not None
            
            if warehouse_has_ts_col and has_id_column:
                # PRODUCTION-GRADE UPDATE DETECTION for StarRocks
                # Strategy: Use timestamp >= comparison (simple, fast, reliable)

                # KEY INSIGHT: Using >= instead of > catches ALL updates
                # - If timestamp is SAME or NEWER -> process the record
                # - This solves the "equal timestamp but different data" bug
                # - Delete + Re-insert pattern ensures warehouse stays in sync
                # - Works efficiently at scale (uses indexed JOIN on id + timestamp)

                cursor.execute(f"""
                    SELECT COUNT(*) as changed_count
                    FROM {self.source_db}.`{source_table}` s
                    LEFT JOIN {self.warehouse_db}.`{warehouse_table}` w ON s.id = w.id
                    WHERE s.`{ts_col}` >= COALESCE(w.`{ts_col}`, '1970-01-01')
                       OR w.id IS NULL
                """)
            elif has_id_column:
                # Has id but warehouse doesn't have timestamp - count based on row difference
                cursor.execute(f"""
                    SELECT GREATEST(0, {source_count} - {warehouse_count}) as changed_count
                """)
            else:
                # No id column - can't do smart comparison, use row count
                cursor.execute(f"""
                    SELECT GREATEST(0, {source_count} - {warehouse_count}) as changed_count
                """)
            
            result = cursor.fetchone()
            changed_count = result['changed_count'] if result and result['changed_count'] > 0 else 0
            
            if changed_count == 0:
                logger.info(f"  ✓ No changes detected (source timestamps ≤ warehouse)")
                cursor.close()
                return
            
            logger.info(f"  🔄 Syncing {changed_count:,} changed records (using {ts_col})...")
            
            # Get columns for sync
            cursor.execute(f"""
                SELECT COLUMN_NAME
                FROM information_schema.columns
                WHERE TABLE_SCHEMA = '{self.warehouse_db}'
                AND TABLE_NAME = '{warehouse_table}'
                AND COLUMN_NAME NOT LIKE '%_fk'
                AND COLUMN_NAME NOT LIKE '%_sk'
                AND COLUMN_NAME NOT IN ('starrocks_created_at', 'starrocks_updated_at', 'starrocks_loaded_at')
                ORDER BY ORDINAL_POSITION
            """)
            
            warehouse_cols = [row['COLUMN_NAME'] for row in cursor.fetchall()]
            
            cursor.execute(f"""
                SELECT COLUMN_NAME
                FROM information_schema.columns
                WHERE TABLE_SCHEMA = '{self.source_db}'
                AND TABLE_NAME = '{source_table}'
                ORDER BY ORDINAL_POSITION
            """)
            
            source_cols = [row['COLUMN_NAME'] for row in cursor.fetchall()]
            common_cols = [c for c in warehouse_cols if c in source_cols]
            
            if not common_cols:
                logger.error(f"  ✗ No common columns found")
                cursor.close()
                return
            
            # For StarRocks, use DELETE + INSERT pattern (simple and efficient)
            # Delete records that need updating (timestamp changed or new records)
            if 'id' in common_cols and has_id_column and warehouse_has_ts_col:
                cursor.execute(f"""
                    DELETE FROM {self.warehouse_db}.`{warehouse_table}`
                    WHERE id IN (
                        SELECT s.id
                        FROM {self.source_db}.`{source_table}` s
                        LEFT JOIN {self.warehouse_db}.`{warehouse_table}` w ON s.id = w.id
                        WHERE s.`{ts_col}` >= COALESCE(w.`{ts_col}`, '1970-01-01')
                           OR w.id IS NULL
                    )
                """)
            elif 'id' in common_cols:
                # Has id but can't use JOIN - truncate and reload
                cursor.execute(f"TRUNCATE TABLE {self.warehouse_db}.`{warehouse_table}`")
            
            cols_str = ', '.join([f'`{c}`' for c in common_cols])

            # Check what columns actually exist in warehouse table (surrogate keys, date_sk, etc.)
            cursor.execute(f"""
                SELECT COLUMN_NAME
                FROM information_schema.columns
                WHERE TABLE_SCHEMA = '{self.warehouse_db}'
                AND TABLE_NAME = '{warehouse_table}'
                ORDER BY ORDINAL_POSITION
            """)
            all_warehouse_cols = [row['COLUMN_NAME'] for row in cursor.fetchall()]

            # Insert changed records (timestamp >= comparison to catch updates)
            if warehouse_table.startswith('fact_'):
                base_table_name = warehouse_table[5:]
                fk_col = f"{base_table_name}_fk"

                # Check if warehouse has surrogate keys
                has_date_sk = 'date_sk' in all_warehouse_cols
                has_time_sk = 'time_sk' in all_warehouse_cols
                has_fact_fk = fk_col in all_warehouse_cols

                # Determine date column for fact tables
                date_col = ts_col if ts_col else None
                if not date_col:
                    # Try to find any date column
                    for col in source_cols:
                        if any(x in col.lower() for x in ['date', 'created', 'updated']):
                            date_col = col
                            break

                # Build WHERE clause
                if has_id_column and warehouse_has_ts_col:
                    where_clause = f"""
                        WHERE s.id IN (
                            SELECT s2.id
                            FROM {self.source_db}.`{source_table}` s2
                            LEFT JOIN {self.warehouse_db}.`{warehouse_table}` w ON s2.id = w.id
                            WHERE s2.`{ts_col}` >= COALESCE(w.`{ts_col}`, '1970-01-01')
                               OR w.id IS NULL
                        )
                    """
                else:
                    where_clause = ""

                # Build SELECT list based on what exists in warehouse
                select_fields = []
                insert_fields = []

                if has_date_sk and date_col:
                    select_fields.append(f"CAST(DATE_FORMAT(`{date_col}`, '%Y%m%d') AS INT) as date_sk")
                    insert_fields.append("date_sk")

                if has_time_sk and date_col:
                    select_fields.append(f"CAST(DATE_FORMAT(`{date_col}`, '%H%i%s') AS INT) as time_sk")
                    insert_fields.append("time_sk")

                if has_fact_fk:
                    if date_col:
                        select_fields.append(f"ROW_NUMBER() OVER (ORDER BY `{date_col}`) + {warehouse_count} as {fk_col}")
                    else:
                        # Use id or first column for ordering
                        order_col = 'id' if 'id' in source_cols else source_cols[0]
                        select_fields.append(f"ROW_NUMBER() OVER (ORDER BY `{order_col}`) + {warehouse_count} as {fk_col}")
                    insert_fields.append(fk_col)

                # Add common columns
                select_fields.extend([f"`{c}`" for c in common_cols])
                insert_fields.extend(common_cols)

                insert_sql = f"""
                    INSERT INTO {self.warehouse_db}.`{warehouse_table}`
                    ({', '.join([f'`{f}`' for f in insert_fields])})
                    SELECT
                        {', '.join(select_fields)}
                    FROM {self.source_db}.`{source_table}` s
                    {where_clause}
                """
            else:
                # DIMENSION TABLES
                # Check if dimension has surrogate key
                base_table_name = warehouse_table[4:]  # Remove 'dim_'
                sk_col = f"{base_table_name}_sk"
                has_sk = sk_col in all_warehouse_cols

                # Build WHERE clause
                if has_id_column and warehouse_has_ts_col:
                    where_clause = f"""
                        WHERE s.id IN (
                            SELECT s2.id
                            FROM {self.source_db}.`{source_table}` s2
                            LEFT JOIN {self.warehouse_db}.`{warehouse_table}` w ON s2.id = w.id
                            WHERE s2.`{ts_col}` >= COALESCE(w.`{ts_col}`, '1970-01-01')
                               OR w.id IS NULL
                        )
                    """
                else:
                    where_clause = ""

                # Build SELECT/INSERT lists based on what exists
                select_fields = []
                insert_fields = []

                if has_sk:
                    # Has surrogate key - generate it
                    order_col = 'id' if 'id' in source_cols else source_cols[0]
                    select_fields.append(f"ROW_NUMBER() OVER (ORDER BY `{order_col}`) + {warehouse_count} as {sk_col}")
                    insert_fields.append(sk_col)

                # Add common columns
                select_fields.extend([f"`{c}`" for c in common_cols])
                insert_fields.extend(common_cols)

                insert_sql = f"""
                    INSERT INTO {self.warehouse_db}.`{warehouse_table}`
                    ({', '.join([f'`{f}`' for f in insert_fields])})
                    SELECT
                        {', '.join(select_fields)}
                    FROM {self.source_db}.`{source_table}` s
                    {where_clause}
                """
            
            cursor.execute(insert_sql)
            self.conn.commit()
            
            cursor.execute(f"SELECT COUNT(*) as cnt FROM {self.warehouse_db}.`{warehouse_table}`")
            new_count = cursor.fetchone()['cnt']
            
            logger.info(f"  ✓ Incrementally synced {changed_count:,} records")
            logger.info(f"  📊 Total warehouse rows: {new_count:,}")
            
            # DELETE DETECTION: Find records in warehouse but not in source
            if 'id' in common_cols:
                logger.info(f"  🔍 Checking for deleted records...")
                
                # Get IDs from warehouse
                cursor.execute(f"""
                    SELECT id FROM {self.warehouse_db}.`{warehouse_table}`
                """)
                warehouse_ids = set([row['id'] for row in cursor.fetchall()])
                
                # Get IDs from source
                cursor.execute(f"""
                    SELECT id FROM {self.source_db}.`{source_table}`
                """)
                source_ids = set([row['id'] for row in cursor.fetchall()])
                
                # Find deleted IDs (in warehouse but not in source)
                deleted_ids = warehouse_ids - source_ids
                
                if deleted_ids:
                    logger.info(f"  🗑️  Found {len(deleted_ids)} deleted records")
                    
                    # Delete from warehouse
                    ids_str = ','.join([str(id) for id in deleted_ids])
                    cursor.execute(f"""
                        DELETE FROM {self.warehouse_db}.`{warehouse_table}`
                        WHERE id IN ({ids_str})
                    """)
                    self.conn.commit()
                    
                    logger.info(f"  ✓ Removed {len(deleted_ids)} deleted records from warehouse")
                else:
                    logger.info(f"  ✓ No deleted records found")
            
            
        else:
            # FULL RELOAD: No timestamp column or empty table
            if source_count == warehouse_count and source_count > 0:
                logger.info(f"  ⚠️  No timestamp column - using row count check")
                logger.info(f"  ✓ Counts match, assuming in sync")
                cursor.close()
                return
            
            logger.info(f"  🔄 Full reload (no timestamp column)...")
            
            cursor.execute(f"TRUNCATE TABLE {self.warehouse_db}.`{warehouse_table}`")
            
            # Get columns from warehouse table
            cursor.execute(f"""
                SELECT COLUMN_NAME
                FROM information_schema.columns
                WHERE TABLE_SCHEMA = '{self.warehouse_db}'
                AND TABLE_NAME = '{warehouse_table}'
                AND COLUMN_NAME NOT LIKE '%_fk'
                AND COLUMN_NAME NOT LIKE '%_sk'
                AND COLUMN_NAME NOT IN ('starrocks_created_at', 'starrocks_updated_at')
                ORDER BY ORDINAL_POSITION
            """)
            
            warehouse_cols = [row['COLUMN_NAME'] for row in cursor.fetchall()]
            
            # Get matching columns from source
            cursor.execute(f"""
                SELECT COLUMN_NAME
                FROM information_schema.columns
                WHERE TABLE_SCHEMA = '{self.source_db}'
                AND TABLE_NAME = '{source_table}'
                ORDER BY ORDINAL_POSITION
            """)
            
            source_cols = [row['COLUMN_NAME'] for row in cursor.fetchall()]
            
            # Find common columns
            common_cols = [c for c in warehouse_cols if c in source_cols]
            
            if not common_cols:
                logger.error(f"  ✗ No common columns found")
                cursor.close()
                return
            
            # Insert data with proper surrogate key generation
            cols_str = ', '.join([f'`{c}`' for c in common_cols])
            
            if warehouse_table.startswith('fact_'):
                # For fact tables, generate surrogate keys
                # Remove 'fact_' prefix for FK column name
                base_table_name = warehouse_table[5:]  # Remove 'fact_' prefix
                
                date_col = None
                for col in ['created_at', 'updated_at', 'transaction_date', 'date']:
                    if col in source_cols:
                        date_col = col
                        break
                
                if date_col:
                    insert_sql = f"""
                        INSERT INTO {self.warehouse_db}.`{warehouse_table}` 
                        (date_sk, time_sk, {base_table_name}_fk, {cols_str})
                        SELECT 
                            CAST(DATE_FORMAT(`{date_col}`, '%Y%m%d') AS INT) as date_sk,
                            CAST(DATE_FORMAT(`{date_col}`, '%H%i%s') AS INT) as time_sk,
                            ROW_NUMBER() OVER (ORDER BY `{date_col}`) as {base_table_name}_fk,
                            {cols_str}
                        FROM {self.source_db}.`{source_table}`
                    """
                else:
                    logger.warning(f"  ⚠️  No date column found for fact table, using current date")
                    insert_sql = f"""
                        INSERT INTO {self.warehouse_db}.`{warehouse_table}` 
                        (date_sk, time_sk, {base_table_name}_fk, {cols_str})
                        SELECT 
                            CAST(DATE_FORMAT(NOW(), '%Y%m%d') AS INT) as date_sk,
                            CAST(DATE_FORMAT(NOW(), '%H%i%s') AS INT) as time_sk,
                            ROW_NUMBER() OVER (ORDER BY 1) as {base_table_name}_fk,
                            {cols_str}
                        FROM {self.source_db}.`{source_table}`
                    """
            else:
                # For dimension tables, simpler insert
                insert_sql = f"""
                    INSERT INTO {self.warehouse_db}.`{warehouse_table}` ({cols_str})
                    SELECT {cols_str}
                    FROM {self.source_db}.`{source_table}`
                """
            
            
            cursor.execute(insert_sql)
            self.conn.commit()
            
            # Verify
            cursor.execute(f"SELECT COUNT(*) as cnt FROM {self.warehouse_db}.`{warehouse_table}`")
            new_count = cursor.fetchone()['cnt']
            
            logger.info(f"  ✓ Full reload: {new_count:,} rows")
        
        cursor.close()
    
    def sync_all(self):
        """Sync all warehouse tables."""
        logger.info(f"\n{'='*70}")
        logger.info(f"INCREMENTAL DATA SYNC - STARTING")
        logger.info(f"{'='*70}\n")
        
        warehouse_tables = self.get_warehouse_tables()
        logger.info(f"Found {len(warehouse_tables)} tables to sync\n")
        
        success = 0
        skipped = 0
        failed = 0
        
        for table in warehouse_tables:
            try:
                self.sync_table(table)
                success += 1
            except Exception as e:
                logger.error(f"  ✗ Failed to sync {table}: {e}")
                failed += 1
        
        logger.info(f"\n{'='*70}")
        logger.info(f"INCREMENTAL DATA SYNC - COMPLETE")
        logger.info(f"  ✓ Success: {success}")
        logger.info(f"  ⚠️  Skipped: {skipped}")
        logger.info(f"  ✗ Failed: {failed}")
        logger.info(f"{'='*70}\n")


def main():
    """Main entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Incremental Data Sync')
    parser.add_argument('--source-db', required=True, help='Source database')
    parser.add_argument('--warehouse-db', required=True, help='Warehouse database')
    parser.add_argument('--table', help='Specific table to sync (optional)')
    
    args = parser.parse_args()
    
    syncer = IncrementalDataSync(args.source_db, args.warehouse_db)
    
    if args.table:
        syncer.sync_table(args.table)
    else:
        syncer.sync_all()


if __name__ == "__main__":
    main()
