#!/usr/bin/env python3
"""
Fully Automated Data Warehouse Discovery and Classification.

This script:
1. Scans source database for all tables
2. Auto-classifies as DIMENSION or FACT
3. Analyzes columns and relationships
4. Auto-generates metadata catalog
5. NO MANUAL CONFIGURATION NEEDED

Author: Full Production Automation
Date: 2025-12-24
"""

import pymysql
import json
from typing import Dict, List, Tuple, Optional
from dotenv import load_dotenv
import os
from dataclasses import dataclass, asdict

load_dotenv()


@dataclass
class TableProfile:
    """Analyzed table profile."""
    table_name: str
    row_count: int
    column_count: int
    has_id_column: bool
    has_date_columns: List[str]
    has_foreign_keys: List[str]
    has_measure_columns: List[str]
    update_frequency: str  # LOW, MEDIUM, HIGH
    table_classification: str  # DIMENSION or FACT
    confidence_score: float


class AutoWarehouseDiscovery:
    """
    Automatically discovers and classifies source tables.

    Classification Rules:
    - DIMENSION: Small, slow-changing, has _id or _master in name
    - FACT: Large, fast-changing, has date columns and metrics
    """

    def __init__(self, source_db: str, target_db: str):
        self.source_db = source_db
        self.target_db = target_db
        self.conn = self._get_connection()

    def _get_connection(self):
        """Create StarRocks connection."""
        return pymysql.connect(
            host=os.getenv('STARROCKS_HOST', '172.16.10.13'),
            port=int(os.getenv('STARROCKS_PORT', 9030)),
            user=os.getenv('STARROCKS_USERNAME', 'root'),
            password=os.getenv('STARROCKS_PASSWORD', ''),
            charset='utf8mb4',
            cursorclass=pymysql.cursors.DictCursor
        )

    def discover_all_tables(self) -> List[str]:
        """Get all tables from source database."""
        cursor = self.conn.cursor()
        cursor.execute(f"SHOW TABLES FROM {self.source_db}")
        tables = [row[f'Tables_in_{self.source_db}'] for row in cursor.fetchall()]
        print(f"\n{'='*70}")
        print(f"DISCOVERED {len(tables)} TABLES IN {self.source_db}")
        print(f"{'='*70}")
        for i, table in enumerate(tables, 1):
            print(f"  {i:2d}. {table}")
        print(f"{'='*70}\n")
        return tables

    def analyze_table(self, table_name: str) -> TableProfile:
        """Deep analysis of a single table."""
        cursor = self.conn.cursor()

        try:
            # Get row count - use backticks for table names with spaces
            cursor.execute(f"SELECT COUNT(*) as cnt FROM {self.source_db}.`{table_name}`")
            row_count = cursor.fetchone()['cnt']

            # Get column metadata
            cursor.execute(f"DESCRIBE {self.source_db}.`{table_name}`")
            columns = cursor.fetchall()
        except Exception as e:
            # Skip problematic tables (spaces, invalid names, etc.)
            print(f"SKIPPED (invalid name)")
            return TableProfile(
                table_name=table_name,
                row_count=0,
                column_count=0,
                has_id_column=False,
                has_date_columns=[],
                has_foreign_keys=[],
                has_measure_columns=[],
                update_frequency="LOW",
                table_classification="SKIP",
                confidence_score=0.0
            )

        # Analyze columns
        has_id_column = False
        date_columns = []
        foreign_keys = []
        measure_columns = []

        for col in columns:
            col_name = col['Field'].lower()
            col_type = col['Type'].lower()

            # Check for ID columns
            if col_name.endswith('_id') or col_name == 'id':
                has_id_column = True
                if not col_name.startswith(table_name.replace('crm_', '').replace('_master', '')):
                    foreign_keys.append(col['Field'])

            # Check for date/timestamp columns
            if 'date' in col_type or 'timestamp' in col_type:
                date_columns.append(col['Field'])

            # Check for measure columns (numeric that aren't IDs)
            if ('int' in col_type or 'decimal' in col_type or 'float' in col_type):
                if not col_name.endswith('_id') and col_name not in ['id', 'status_id']:
                    if col_name in ['amount', 'quantity', 'price', 'total', 'count', 'value']:
                        measure_columns.append(col['Field'])

        # Classify table
        classification, confidence = self._classify_table(
            table_name, row_count, len(columns), has_id_column,
            date_columns, foreign_keys, measure_columns
        )

        # Determine update frequency
        if date_columns:
            try:
                cursor.execute(f"""
                    SELECT
                        COUNT(DISTINCT DATE({date_columns[0]})) as unique_dates
                    FROM {self.source_db}.`{table_name}`
                    WHERE {date_columns[0]} IS NOT NULL
                """)
                result = cursor.fetchone()
                unique_dates = result['unique_dates'] if result else 0
            except:
                unique_dates = 0

            if unique_dates > 100:
                update_freq = "HIGH"
            elif unique_dates > 30:
                update_freq = "MEDIUM"
            else:
                update_freq = "LOW"
        else:
            update_freq = "LOW"

        return TableProfile(
            table_name=table_name,
            row_count=row_count,
            column_count=len(columns),
            has_id_column=has_id_column,
            has_date_columns=date_columns,
            has_foreign_keys=foreign_keys,
            has_measure_columns=measure_columns,
            update_frequency=update_freq,
            table_classification=classification,
            confidence_score=confidence
        )

    def _classify_table(
        self,
        table_name: str,
        row_count: int,
        col_count: int,
        has_id: bool,
        date_cols: List[str],
        foreign_keys: List[str],
        measures: List[str]
    ) -> Tuple[str, float]:
        """
        Auto-classify table as DIMENSION or FACT.

        Rules:
        - DIMENSION: Small (<10K rows), few columns, lookup/master table
        - FACT: Large (>1K rows), has dates, has FKs to dims, has measures
        """
        score_dim = 0.0
        score_fact = 0.0

        # Name-based hints
        if any(x in table_name.lower() for x in ['_master', 'type', 'status', 'level', 'department', 'designation', 'employee']):
            score_dim += 3.0

        if any(x in table_name.lower() for x in ['enquiry', 'invoice', 'order', 'transaction', 'sales', 'activity']):
            score_fact += 3.0

        # Size-based hints
        if row_count < 100:
            score_dim += 2.0
        elif row_count < 1000:
            score_dim += 1.0
        elif row_count > 1000:
            score_fact += 2.0

        # Column analysis
        if len(date_cols) >= 2:  # created_at, updated_at
            score_fact += 2.0
        elif len(date_cols) == 0:
            score_dim += 1.0

        if len(foreign_keys) >= 3:  # Many FKs = fact table
            score_fact += 2.0
        elif len(foreign_keys) <= 1:
            score_dim += 1.0

        if len(measures) > 0:  # Has numeric measures
            score_fact += 2.0

        # Decide
        if score_fact > score_dim:
            classification = "FACT"
            confidence = min(score_fact / (score_fact + score_dim), 1.0)
        else:
            classification = "DIMENSION"
            confidence = min(score_dim / (score_fact + score_dim), 1.0)

        return classification, confidence

    def analyze_all(self) -> Dict[str, TableProfile]:
        """Analyze all tables in source database."""
        tables = self.discover_all_tables()
        profiles = {}

        print(f"{'='*70}")
        print("ANALYZING TABLES")
        print(f"{'='*70}\n")

        for table in tables:
            print(f"Analyzing {table}...", end=" ")
            profile = self.analyze_table(table)
            profiles[table] = profile

            print(f"[{profile.table_classification}] "
                  f"({profile.row_count:,} rows, "
                  f"confidence: {profile.confidence_score:.0%})")

        print(f"\n{'='*70}")
        print("CLASSIFICATION SUMMARY")
        print(f"{'='*70}")

        dims = [p for p in profiles.values() if p.table_classification == "DIMENSION"]
        facts = [p for p in profiles.values() if p.table_classification == "FACT"]
        skipped = [p for p in profiles.values() if p.table_classification == "SKIP"]

        print(f"\nDIMENSIONS ({len(dims)}):")
        for p in dims:
            print(f"  - {p.table_name:30s} {p.row_count:6,} rows  [{p.confidence_score:.0%}]")

        print(f"\nFACTS ({len(facts)}):")
        for p in facts:
            print(f"  - {p.table_name:30s} {p.row_count:6,} rows  [{p.confidence_score:.0%}]")

        if skipped:
            print(f"\nSKIPPED ({len(skipped)} tables with invalid names or errors)")

        print(f"\n{'='*70}\n")

        return profiles

    def export_to_json(self, profiles: Dict[str, TableProfile], filename: str):
        """Export analysis to JSON for code generator."""
        data = {
            "source_database": self.source_db,
            "target_database": self.target_db,
            "analysis_date": "2025-12-24",
            "total_tables": len(profiles),
            "dimensions": [asdict(p) for p in profiles.values() if p.table_classification == "DIMENSION"],
            "facts": [asdict(p) for p in profiles.values() if p.table_classification == "FACT"],
        }

        with open(filename, 'w') as f:
            json.dump(data, f, indent=2)

        print(f"Analysis exported to: {filename}")


def main():
    """Main entry point."""
    discovery = AutoWarehouseDiscovery(
        source_db="c1s1_billing_crm_dev_starrocks",
        target_db="c1s1_billing_analytics"
    )

    # Analyze all tables
    profiles = discovery.analyze_all()

    # Export results
    discovery.export_to_json(profiles, "warehouse_discovery_results.json")

    print("\nNext step: Run auto_warehouse_builder.py to create everything automatically")


if __name__ == "__main__":
    main()
