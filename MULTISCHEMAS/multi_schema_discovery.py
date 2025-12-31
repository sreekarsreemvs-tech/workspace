#!/usr/bin/env python3
"""
Multi-Schema Warehouse Discovery - POC

Discovers and classifies tables across multiple source schemas.
Extends single-schema pattern with schema prefix support.

Author: Multi-Schema POC
Date: 2025-12-30
"""

import pymysql
import json
import os
import sys
from typing import Dict, List, Tuple
from dataclasses import dataclass, asdict
from dotenv import load_dotenv
from datetime import datetime

load_dotenv()


@dataclass
class TableProfile:
    """Enhanced table profile with schema tracking."""
    source_schema: str          # NEW: Which schema this came from
    schema_prefix: str          # NEW: Prefix to use (crm, billing, etc)
    table_name: str
    target_table_name: str      # NEW: Final warehouse table name
    row_count: int
    column_count: int
    has_id_column: bool
    has_date_columns: List[str]
    has_foreign_keys: List[str]
    has_measure_columns: List[str]
    update_frequency: str
    table_classification: str   # DIMENSION or FACT
    confidence_score: float


class MultiSchemaDiscovery:
    """
    Discovers and classifies tables across multiple schemas.

    Key Features:
    - Schema prefix support (crm_, billing_, inv_)
    - Automated classification per table
    - Metadata tracking with schema lineage
    """

    def __init__(self, config_file: str = "config/schemas.json"):
        self.config = self._load_config(config_file)
        self.conn = self._get_connection()
        self.warehouse_db = self.config['warehouse_db']
        self.metadata_db = self.config['metadata_db']
        self.all_profiles = {}  # {schema_prefix: {table: profile}}

    def _load_config(self) -> Dict:
        """Load multi-schema configuration."""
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

    def discover_schema(self, schema_config: Dict) -> Dict[str, TableProfile]:
        """Discover all tables in a single schema."""
        source_db = schema_config['source_db']
        schema_prefix = schema_config['schema_prefix']

        print(f"\n{'='*70}")
        print(f"DISCOVERING SCHEMA: {source_db} (prefix: {schema_prefix})")
        print(f"{'='*70}")

        cursor = self.conn.cursor()

        # Get all tables from source schema
        try:
            cursor.execute(f"SHOW TABLES FROM {source_db}")
            tables = [row[f'Tables_in_{source_db}'] for row in cursor.fetchall()]
        except Exception as e:
            print(f"ERROR: Cannot access {source_db}: {e}")
            return {}

        print(f"Found {len(tables)} tables in {source_db}\n")

        profiles = {}
        for table in tables:
            print(f"  Analyzing {table}...", end=" ")
            profile = self.analyze_table(source_db, table, schema_prefix)

            if profile.table_classification != "SKIP":
                profiles[table] = profile
                print(f"[{profile.table_classification}] "
                      f"({profile.row_count:,} rows, "
                      f"confidence: {profile.confidence_score:.0%}) "
                      f"→ {profile.target_table_name}")
            else:
                print(f"[SKIPPED]")

        return profiles

    def analyze_table(self, source_db: str, table_name: str, schema_prefix: str) -> TableProfile:
        """Analyze a single table with schema prefix."""
        cursor = self.conn.cursor()

        try:
            # Get row count
            cursor.execute(f"SELECT COUNT(*) as cnt FROM {source_db}.`{table_name}`")
            row_count = cursor.fetchone()['cnt']

            # Get column metadata
            cursor.execute(f"DESCRIBE {source_db}.`{table_name}`")
            columns = cursor.fetchall()
        except Exception as e:
            # Skip problematic tables
            return TableProfile(
                source_schema=source_db,
                schema_prefix=schema_prefix,
                table_name=table_name,
                target_table_name=f"SKIP_{table_name}",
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

            if col_name.endswith('_id') or col_name == 'id':
                has_id_column = True
                if not col_name.startswith(table_name.replace('crm_', '').replace('_master', '')):
                    foreign_keys.append(col['Field'])

            if 'date' in col_type or 'timestamp' in col_type:
                date_columns.append(col['Field'])

            if ('int' in col_type or 'decimal' in col_type or 'float' in col_type):
                if not col_name.endswith('_id') and col_name not in ['id', 'status_id']:
                    if any(x in col_name for x in ['amount', 'quantity', 'price', 'total', 'count', 'value']):
                        measure_columns.append(col['Field'])

        # Classify table
        classification, confidence = self._classify_table(
            table_name, row_count, len(columns), has_id_column,
            date_columns, foreign_keys, measure_columns
        )

        # Generate target table name with schema prefix
        if classification == "DIMENSION":
            # Strip common prefixes and suffixes
            clean_name = table_name.replace('crm_', '').replace('_master', '').replace('_type', '')
            target_name = f"dim_{schema_prefix}_{clean_name}"
        elif classification == "FACT":
            clean_name = table_name.replace('crm_', '')
            target_name = f"fact_{schema_prefix}_{clean_name}"
        else:
            target_name = f"skip_{table_name}"

        # Determine update frequency
        update_freq = "LOW"
        if date_columns:
            try:
                cursor.execute(f"""
                    SELECT COUNT(DISTINCT DATE({date_columns[0]})) as unique_dates
                    FROM {source_db}.`{table_name}`
                    WHERE {date_columns[0]} IS NOT NULL
                """)
                result = cursor.fetchone()
                unique_dates = result['unique_dates'] if result else 0

                if unique_dates > 100:
                    update_freq = "HIGH"
                elif unique_dates > 30:
                    update_freq = "MEDIUM"
            except:
                pass

        return TableProfile(
            source_schema=source_db,
            schema_prefix=schema_prefix,
            table_name=table_name,
            target_table_name=target_name,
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
        Same logic as single-schema but works across all schemas.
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
        if len(date_cols) >= 2:
            score_fact += 2.0
        elif len(date_cols) == 0:
            score_dim += 1.0

        if len(foreign_keys) >= 3:
            score_fact += 2.0
        elif len(foreign_keys) <= 1:
            score_dim += 1.0

        if len(measures) > 0:
            score_fact += 2.0

        # Decide
        if score_fact > score_dim:
            classification = "FACT"
            confidence = min(score_fact / (score_fact + score_dim), 1.0) if (score_fact + score_dim) > 0 else 0.5
        else:
            classification = "DIMENSION"
            confidence = min(score_dim / (score_fact + score_dim), 1.0) if (score_fact + score_dim) > 0 else 0.5

        return classification, confidence

    def discover_all(self) -> Dict:
        """Discover all configured schemas."""
        print(f"\n{'='*70}")
        print("MULTI-SCHEMA DISCOVERY - STARTING")
        print(f"{'='*70}")
        print(f"Warehouse DB: {self.warehouse_db}")
        print(f"Metadata DB: {self.metadata_db}")
        print(f"Schemas to process: {len([s for s in self.config['schemas'] if s.get('enabled', True)])}")
        print(f"{'='*70}\n")

        all_results = {
            "discovery_timestamp": datetime.now().isoformat(),
            "warehouse_db": self.warehouse_db,
            "metadata_db": self.metadata_db,
            "schemas": []
        }

        for schema_config in self.config['schemas']:
            if not schema_config.get('enabled', True):
                print(f"⊘ Skipping disabled schema: {schema_config['source_db']}")
                continue

            profiles = self.discover_schema(schema_config)
            self.all_profiles[schema_config['schema_prefix']] = profiles

            # Count dimensions and facts
            dims = [p for p in profiles.values() if p.table_classification == "DIMENSION"]
            facts = [p for p in profiles.values() if p.table_classification == "FACT"]

            schema_result = {
                "source_db": schema_config['source_db'],
                "schema_prefix": schema_config['schema_prefix'],
                "total_tables": len(profiles),
                "dimensions": [asdict(p) for p in dims],
                "facts": [asdict(p) for p in facts],
                "summary": {
                    "total": len(profiles),
                    "dimensions": len(dims),
                    "facts": len(facts)
                }
            }
            all_results["schemas"].append(schema_result)

            print(f"\n{'='*70}")
            print(f"SCHEMA SUMMARY: {schema_config['source_db']}")
            print(f"{'='*70}")
            print(f"Dimensions: {len(dims)}")
            print(f"Facts: {len(facts)}")
            print(f"Total: {len(profiles)}")
            print(f"{'='*70}\n")

        return all_results

    def export_results(self, results: Dict):
        """Export discovery results to JSON."""
        os.makedirs("results", exist_ok=True)
        output_file = "results/multi_schema_discovery.json"

        with open(output_file, 'w') as f:
            json.dump(results, f, indent=2)

        print(f"\n{'='*70}")
        print("DISCOVERY COMPLETE")
        print(f"{'='*70}")
        print(f"Results saved to: {output_file}")

        # Print summary
        total_dims = sum(len(s['dimensions']) for s in results['schemas'])
        total_facts = sum(len(s['facts']) for s in results['schemas'])
        total_tables = sum(s['summary']['total'] for s in results['schemas'])

        print(f"\nOverall Summary:")
        print(f"  Schemas processed: {len(results['schemas'])}")
        print(f"  Total tables: {total_tables}")
        print(f"  Total dimensions: {total_dims}")
        print(f"  Total facts: {total_facts}")
        print(f"{'='*70}\n")


def main():
    """Main entry point."""
    discovery = MultiSchemaDiscovery()
    results = discovery.discover_all()
    discovery.export_results(results)

    print("\nNext step: Run multi_schema_builder.py to create warehouse")


if __name__ == "__main__":
    main()
