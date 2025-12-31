#!/usr/bin/env python3
"""
Multi-Schema Incremental Data Sync - POC

Syncs data across multiple schemas with schema change detection.
Extends single-schema sync with metadata-driven approach.

Author: Multi-Schema POC
Date: 2025-12-30
"""

import pymysql
import json
import os
import sys
import logging
import argparse
from typing import Dict, List
from dotenv import load_dotenv
from datetime import datetime

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('logs/multi_schema_sync.log')
    ]
)
logger = logging.getLogger(__name__)


class MultiSchemaSync:
    """
    Syncs data across multiple schemas using metadata mappings.

    Key Features:
    - Uses schema_table_mapping for automation
    - Independent sync per schema
    - Schema change detection
    - Timestamp-based incremental sync
    """

    def __init__(self, config_file: str = "config/schemas.json"):
        self.config = self._load_config(config_file)
        self.conn = self._get_connection()
        self.warehouse_db = self.config['warehouse_db']
        self.metadata_db = self.config['metadata_db']

    def _load_config(self, config_file: str) -> Dict:
        """Load configuration."""
        config_path = os.path.join(os.path.dirname(__file__), config_file)
        with open(config_path) as f:
            return json.load(f)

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

    def get_schema_tables(self, schema_prefix: str = None) -> List[Dict]:
        """Get table mappings from metadata."""
        cursor = self.conn.cursor()

        if schema_prefix:
            query = f"""
            SELECT * FROM {self.metadata_db}.schema_table_mapping
            WHERE schema_prefix = '{schema_prefix}'
            """
        else:
            query = f"SELECT * FROM {self.metadata_db}.schema_table_mapping"

        cursor.execute(query)
        mappings = cursor.fetchall()
        cursor.close()

        return mappings

    def sync_table(self, mapping: Dict):
        """Sync a single table using metadata mapping."""
        source_schema = mapping['source_schema']
        source_table = mapping['source_table']
        target_table = mapping['target_table']

        logger.info(f"\n{'='*70}")
        logger.info(f"SYNCING: {source_schema}.{source_table} → {target_table}")
        logger.info(f"{'='*70}")

        cursor = self.conn.cursor()

        # Check if source table exists
        try:
            cursor.execute(f"SELECT COUNT(*) as cnt FROM {source_schema}.`{source_table}`")
            source_count = cursor.fetchone()['cnt']
        except Exception as e:
            logger.warning(f"  ⚠️  Source table not accessible: {e}")
            cursor.close()
            return

        # Get warehouse row count
        try:
            cursor.execute(f"SELECT COUNT(*) as cnt FROM {self.warehouse_db}.`{target_table}`")
            warehouse_count = cursor.fetchone()['cnt']
        except Exception as e:
            logger.warning(f"  ⚠️  Warehouse table not found: {e}")
            cursor.close()
            return

        logger.info(f"  Source: {source_count:,} rows")
        logger.info(f"  Warehouse: {warehouse_count:,} rows")

        # Check for timestamp column
        cursor.execute(f"""
            SELECT COLUMN_NAME
            FROM information_schema.columns
            WHERE TABLE_SCHEMA = '{source_schema}'
            AND TABLE_NAME = '{source_table}'
            AND COLUMN_NAME IN ('updated_at', 'modified_at', 'last_updated')
        """)

        timestamp_col = cursor.fetchone()

        if not timestamp_col:
            cursor.execute(f"""
                SELECT COLUMN_NAME
                FROM information_schema.columns
                WHERE TABLE_SCHEMA = '{source_schema}'
                AND TABLE_NAME = '{source_table}'
                AND COLUMN_NAME IN ('created_at', 'exam_date', 'transaction_date')
            """)
            timestamp_col = cursor.fetchone()

        if timestamp_col and source_count > 0:
            ts_col = timestamp_col['COLUMN_NAME']

            # Check warehouse has same column
            cursor.execute(f"""
                SELECT COLUMN_NAME
                FROM information_schema.columns
                WHERE TABLE_SCHEMA = '{self.warehouse_db}'
                AND TABLE_NAME = '{target_table}'
                AND COLUMN_NAME = '{ts_col}'
            """)

            warehouse_has_ts = cursor.fetchone() is not None

            # Check for id column
            cursor.execute(f"""
                SELECT COLUMN_NAME
                FROM information_schema.columns
                WHERE TABLE_SCHEMA = '{source_schema}'
                AND TABLE_NAME = '{source_table}'
                AND COLUMN_NAME = 'id'
            """)
            has_id = cursor.fetchone() is not None

            if warehouse_has_ts and has_id:
                # Smart incremental sync
                cursor.execute(f"""
                    SELECT COUNT(*) as changed_count
                    FROM {source_schema}.`{source_table}` s
                    LEFT JOIN {self.warehouse_db}.`{target_table}` w ON s.id = w.id
                    WHERE s.`{ts_col}` >= COALESCE(w.`{ts_col}`, '1970-01-01')
                       OR w.id IS NULL
                """)

                result = cursor.fetchone()
                changed_count = result['changed_count'] if result and result['changed_count'] > 0 else 0

                if changed_count == 0:
                    logger.info(f"  ✓ No changes detected")
                    cursor.close()
                    return

                logger.info(f"  🔄 Syncing {changed_count:,} changed records...")

                # Delete old versions
                cursor.execute(f"""
                    DELETE FROM {self.warehouse_db}.`{target_table}`
                    WHERE id IN (
                        SELECT s.id
                        FROM {source_schema}.`{source_table}` s
                        LEFT JOIN {self.warehouse_db}.`{target_table}` w ON s.id = w.id
                        WHERE s.`{ts_col}` >= COALESCE(w.`{ts_col}`, '1970-01-01')
                           OR w.id IS NULL
                    )
                """)

                # Get common columns
                cursor.execute(f"""
                    SELECT COLUMN_NAME
                    FROM information_schema.columns
                    WHERE TABLE_SCHEMA = '{self.warehouse_db}'
                    AND TABLE_NAME = '{target_table}'
                    AND COLUMN_NAME NOT LIKE '%_fk'
                    AND COLUMN_NAME NOT LIKE '%_sk'
                    AND COLUMN_NAME NOT IN ('starrocks_created_at', 'starrocks_updated_at', 'starrocks_loaded_at')
                    ORDER BY ORDINAL_POSITION
                """)

                warehouse_cols = [row['COLUMN_NAME'] for row in cursor.fetchall()]

                cursor.execute(f"""
                    SELECT COLUMN_NAME
                    FROM information_schema.columns
                    WHERE TABLE_SCHEMA = '{source_schema}'
                    AND TABLE_NAME = '{source_table}'
                    ORDER BY ORDINAL_POSITION
                """)

                source_cols = [row['COLUMN_NAME'] for row in cursor.fetchall()]
                common_cols = [c for c in warehouse_cols if c in source_cols]

                cols_str = ', '.join([f'`{c}`' for c in common_cols])

                # Insert changed records
                insert_sql = f"""
                    INSERT INTO {self.warehouse_db}.`{target_table}` ({cols_str})
                    SELECT {cols_str}
                    FROM {source_schema}.`{source_table}` s
                    WHERE id IN (
                        SELECT s2.id
                        FROM {source_schema}.`{source_table}` s2
                        LEFT JOIN {self.warehouse_db}.`{target_table}` w ON s2.id = w.id
                        WHERE s2.`{ts_col}` >= COALESCE(w.`{ts_col}`, '1970-01-01')
                           OR w.id IS NULL
                    )
                """

                cursor.execute(insert_sql)
                self.conn.commit()

                logger.info(f"  ✓ Synced {changed_count:,} records")
            else:
                logger.info(f"  ⚠️  Cannot use smart sync (missing id or timestamp)")
        else:
            logger.info(f"  ⚠️  No timestamp column - skipping sync")

        cursor.close()

    def sync_schema(self, schema_prefix: str):
        """Sync all tables for a specific schema."""
        logger.info(f"\n{'='*70}")
        logger.info(f"SYNCING SCHEMA: {schema_prefix}")
        logger.info(f"{'='*70}")

        mappings = self.get_schema_tables(schema_prefix)
        logger.info(f"Found {len(mappings)} tables to sync\n")

        success = 0
        failed = 0

        for mapping in mappings:
            try:
                self.sync_table(mapping)
                success += 1
            except Exception as e:
                logger.error(f"Failed to sync {mapping['target_table']}: {e}")
                failed += 1

        logger.info(f"\n{'='*70}")
        logger.info(f"SCHEMA SYNC COMPLETE: {schema_prefix}")
        logger.info(f"  ✓ Success: {success}")
        logger.info(f"  ✗ Failed: {failed}")
        logger.info(f"{'='*70}\n")

    def sync_all(self):
        """Sync all schemas."""
        logger.info(f"\n{'='*70}")
        logger.info("MULTI-SCHEMA SYNC - STARTING")
        logger.info(f"{'='*70}\n")

        os.makedirs("logs", exist_ok=True)

        for schema_config in self.config['schemas']:
            if not schema_config.get('enabled', True):
                logger.info(f"⊘ Skipping disabled schema: {schema_config['schema_prefix']}")
                continue

            try:
                self.sync_schema(schema_config['schema_prefix'])
            except Exception as e:
                logger.error(f"Failed to sync schema {schema_config['schema_prefix']}: {e}")

        logger.info(f"\n{'='*70}")
        logger.info("MULTI-SCHEMA SYNC - COMPLETE")
        logger.info(f"{'='*70}\n")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description='Multi-Schema Data Sync')
    parser.add_argument('--schema', help='Specific schema prefix to sync (optional)')

    args = parser.parse_args()

    syncer = MultiSchemaSync()

    if args.schema:
        syncer.sync_schema(args.schema)
    else:
        syncer.sync_all()


if __name__ == "__main__":
    main()
