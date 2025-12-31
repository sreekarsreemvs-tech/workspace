"""
Metadata Service - Single Source of Truth

Reads table classifications and metadata from database instead of JSON files.
This ensures real-time accuracy and eliminates stale data issues.
"""
from typing import List, Dict, Optional
from dataclasses import dataclass
import pymysql

from config import settings
from core.exceptions import MetadataError


@dataclass
class TableMetadata:
    """Table metadata from snapshot."""
    
    table_name: str
    classification: str  # 'DIMENSION' or 'FACT'
    column_count: int
    row_count: int
    columns: List[Dict[str, str]]
    has_date_columns: bool
    snapshot_id: int


class MetadataService:
    """
    Service to interact with metadata database.
    
    Replaces JSON file dependency with direct database queries.
    """
    
    def __init__(self):
        self.conn = self._get_connection()
    
    def _get_connection(self):
        """Create database connection."""
        try:
            return pymysql.connect(
                host=settings.starrocks_host,
                port=settings.starrocks_port,
                user=settings.starrocks_user,
                password=settings.starrocks_password,
                charset='utf8mb4',
                cursorclass=pymysql.cursors.DictCursor,
                connect_timeout=30
            )
        except Exception as e:
            raise MetadataError(f"Failed to connect to database: {e}")
    
    def get_latest_snapshot_id(self) -> int:
        """Get the latest snapshot ID."""
        try:
            cursor = self.conn.cursor()
            query = f"""
                SELECT MAX(snapshot_id) as latest_id
                FROM {settings.metadata_db}.schema_snapshots
            """
            cursor.execute(query)
            result = cursor.fetchone()
            cursor.close()
            
            return result['latest_id'] if result and result['latest_id'] else 0
        except Exception as e:
            raise MetadataError(f"Failed to get latest snapshot ID: {e}")
    
    def get_table_classification(self, table_name: str) -> str:
        """
        Get table classification from latest snapshot.
        
        Args:
            table_name: Source table name
            
        Returns:
            'DIMENSION' or 'FACT'
        """
        try:
            cursor = self.conn.cursor()
            query = f"""
                SELECT DISTINCT table_classification
                FROM {settings.metadata_db}.schema_snapshots
                WHERE table_name = %s
                AND snapshot_id = (
                    SELECT MAX(snapshot_id) 
                    FROM {settings.metadata_db}.schema_snapshots
                )
                LIMIT 1
            """
            cursor.execute(query, (table_name,))
            result = cursor.fetchone()
            cursor.close()
            
            if not result:
                raise MetadataError(
                    f"Table not found in metadata",
                    table_name=table_name
                )
            
            return result['table_classification']
        except pymysql.Error as e:
            raise MetadataError(
                f"Failed to get classification: {e}",
                table_name=table_name
            )
    
    def get_table_metadata(self, table_name: str) -> TableMetadata:
        """
        Get complete metadata for a table.
        
        Args:
            table_name: Source table name
            
        Returns:
            TableMetadata object
        """
        try:
            cursor = self.conn.cursor()
            
            # Get latest snapshot for this table
            query = f"""
                SELECT 
                    table_name,
                    column_name,
                    column_type,
                    column_order,
                    table_row_count,
                    table_classification,
                    snapshot_id
                FROM {settings.metadata_db}.schema_snapshots
                WHERE table_name = %s
                AND snapshot_id = (
                    SELECT MAX(snapshot_id)
                    FROM {settings.metadata_db}.schema_snapshots
                )
                ORDER BY column_order
            """
            cursor.execute(query, (table_name,))
            rows = cursor.fetchall()
            cursor.close()
            
            if not rows:
                raise MetadataError(
                    f"No metadata found",
                    table_name=table_name
                )
            
            # Build column list
            columns = [
                {
                    'name': row['column_name'],
                    'type': row['column_type'],
                    'order': row['column_order']
                }
                for row in rows
            ]
            
            # Check for date columns
            has_date_columns = any(
                'date' in col['type'].lower() or 
                'time' in col['type'].lower()
                for col in columns
            )
            
            return TableMetadata(
                table_name=rows[0]['table_name'],
                classification=rows[0]['table_classification'],
                column_count=len(columns),
                row_count=rows[0]['table_row_count'],
                columns=columns,
                has_date_columns=has_date_columns,
                snapshot_id=rows[0]['snapshot_id']
            )
        except pymysql.Error as e:
            raise MetadataError(
                f"Failed to get table metadata: {e}",
                table_name=table_name
            )
    
    def get_all_tables(self) -> List[str]:
        """Get list of all tables in latest snapshot."""
        try:
            cursor = self.conn.cursor()
            query = f"""
                SELECT DISTINCT table_name
                FROM {settings.metadata_db}.schema_snapshots
                WHERE snapshot_id = (
                    SELECT MAX(snapshot_id)
                    FROM {settings.metadata_db}.schema_snapshots
                )
                ORDER BY table_name
            """
            cursor.execute(query)
            result = cursor.fetchall()
            cursor.close()
            
            return [row['table_name'] for row in result]
        except Exception as e:
            raise MetadataError(f"Failed to get table list: {e}")
    
    def get_tables_by_classification(
        self,
        classification: str
    ) -> List[str]:
        """
        Get tables filtered by classification.
        
        Args:
            classification: 'DIMENSION' or 'FACT'
            
        Returns:
            List of table names
        """
        try:
            cursor = self.conn.cursor()
            query = f"""
                SELECT DISTINCT table_name
                FROM {settings.metadata_db}.schema_snapshots
                WHERE table_classification = %s
                AND snapshot_id = (
                    SELECT MAX(snapshot_id)
                    FROM {settings.metadata_db}.schema_snapshots
                )
                ORDER BY table_name
            """
            cursor.execute(query, (classification,))
            result = cursor.fetchall()
            cursor.close()
            
            return [row['table_name'] for row in result]
        except Exception as e:
            raise MetadataError(
                f"Failed to get tables by classification: {e}",
                details={'classification': classification}
            )
    
    def close(self):
        """Close database connection."""
        if self.conn:
            self.conn.close()
