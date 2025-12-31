#!/usr/bin/env python3
"""
Multi-Schema Orchestrator - POC

Manages the complete multi-schema pipeline:
1. Discovery
2. Build
3. Ongoing sync with schema change detection

Author: Multi-Schema POC
Date: 2025-12-30
"""

import sys
import os
import time
import logging
import argparse
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, os.path.dirname(__file__))

from multi_schema_discovery import MultiSchemaDiscovery
from multi_schema_builder import MultiSchemaBuilder
from multi_schema_sync import MultiSchemaSync

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('logs/orchestrator.log')
    ]
)
logger = logging.getLogger(__name__)


class MultiSchemaOrchestrator:
    """
    Orchestrates the complete multi-schema pipeline.

    Modes:
    - initial: Full discovery + build
    - sync: Incremental data sync
    - continuous: Ongoing sync loop
    """

    def __init__(self):
        self.discovery_file = "results/multi_schema_discovery.json"

    def initial_build(self):
        """Run initial discovery and build."""
        logger.info(f"\n{'='*70}")
        logger.info("MULTI-SCHEMA ORCHESTRATOR - INITIAL BUILD")
        logger.info(f"{'='*70}\n")

        # Step 1: Discovery
        logger.info("STEP 1: Discovery")
        logger.info("-" * 70)
        discovery = MultiSchemaDiscovery()
        results = discovery.discover_all()
        discovery.export_results(results)

        # Step 2: Build
        logger.info("\n\nSTEP 2: Build Warehouse")
        logger.info("-" * 70)
        builder = MultiSchemaBuilder()
        builder.build_all()

        logger.info(f"\n{'='*70}")
        logger.info("INITIAL BUILD COMPLETE")
        logger.info(f"{'='*70}")
        logger.info("Next: Run with --mode sync for ongoing data sync")
        logger.info(f"{'='*70}\n")

    def run_sync(self):
        """Run one-time sync."""
        logger.info(f"\n{'='*70}")
        logger.info("MULTI-SCHEMA ORCHESTRATOR - SYNC")
        logger.info(f"{'='*70}\n")

        syncer = MultiSchemaSync()
        syncer.sync_all()

        logger.info(f"\n{'='*70}")
        logger.info("SYNC COMPLETE")
        logger.info(f"{'='*70}\n")

    def continuous_sync(self, interval_minutes: int = 5):
        """Run continuous sync loop."""
        logger.info(f"\n{'='*70}")
        logger.info("MULTI-SCHEMA ORCHESTRATOR - CONTINUOUS MODE")
        logger.info(f"{'='*70}")
        logger.info(f"Sync interval: {interval_minutes} minutes")
        logger.info("Press Ctrl+C to stop")
        logger.info(f"{'='*70}\n")

        syncer = MultiSchemaSync()

        iteration = 0
        try:
            while True:
                iteration += 1
                logger.info(f"\n{'='*70}")
                logger.info(f"SYNC ITERATION #{iteration} - {datetime.now()}")
                logger.info(f"{'='*70}\n")

                syncer.sync_all()

                logger.info(f"\nNext sync in {interval_minutes} minutes...")
                time.sleep(interval_minutes * 60)

        except KeyboardInterrupt:
            logger.info(f"\n{'='*70}")
            logger.info("CONTINUOUS SYNC STOPPED BY USER")
            logger.info(f"Total iterations: {iteration}")
            logger.info(f"{'='*70}\n")

    def detect_schema_changes(self):
        """Detect schema changes and report."""
        logger.info(f"\n{'='*70}")
        logger.info("SCHEMA CHANGE DETECTION")
        logger.info(f"{'='*70}\n")

        # Re-run discovery
        discovery = MultiSchemaDiscovery()
        new_results = discovery.discover_all()

        # Compare with previous
        if os.path.exists(self.discovery_file):
            import json
            with open(self.discovery_file) as f:
                old_results = json.load(f)

            # Detect new tables, dropped tables, etc.
            for new_schema in new_results['schemas']:
                schema_prefix = new_schema['schema_prefix']

                # Find corresponding old schema
                old_schema = next(
                    (s for s in old_results['schemas'] if s['schema_prefix'] == schema_prefix),
                    None
                )

                if not old_schema:
                    logger.info(f"  🆕 New schema: {schema_prefix}")
                    continue

                # Get table names
                new_tables = set(d['table_name'] for d in new_schema['dimensions'] + new_schema['facts'])
                old_tables = set(d['table_name'] for d in old_schema['dimensions'] + old_schema['facts'])

                added = new_tables - old_tables
                removed = old_tables - new_tables

                if added:
                    logger.info(f"  Schema {schema_prefix}:")
                    logger.info(f"    ➕ New tables: {len(added)}")
                    for table in list(added)[:5]:
                        logger.info(f"       - {table}")

                if removed:
                    logger.info(f"  Schema {schema_prefix}:")
                    logger.info(f"    ➖ Dropped tables: {len(removed)}")
                    for table in list(removed)[:5]:
                        logger.info(f"       - {table}")

                if not added and not removed:
                    logger.info(f"  ✓ Schema {schema_prefix}: No changes")

            # Save new results
            discovery.export_results(new_results)

        else:
            logger.info("  No previous discovery found - saving baseline")
            discovery.export_results(new_results)

        logger.info(f"\n{'='*70}\n")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description='Multi-Schema Orchestrator')
    parser.add_argument(
        '--mode',
        choices=['initial', 'sync', 'continuous', 'detect-changes'],
        default='initial',
        help='Operation mode'
    )
    parser.add_argument(
        '--interval',
        type=int,
        default=5,
        help='Sync interval in minutes (for continuous mode)'
    )

    args = parser.parse_args()

    orchestrator = MultiSchemaOrchestrator()

    if args.mode == 'initial':
        orchestrator.initial_build()
    elif args.mode == 'sync':
        orchestrator.run_sync()
    elif args.mode == 'continuous':
        orchestrator.continuous_sync(args.interval)
    elif args.mode == 'detect-changes':
        orchestrator.detect_schema_changes()


if __name__ == "__main__":
    main()
