#!/usr/bin/env python3
"""
Cleanup script to drop all existing dimension tables from target schema.
Run this before rebuilding the warehouse from scratch.
"""

import pymysql
import os
from dotenv import load_dotenv

load_dotenv()

def cleanup_tables():
    """Drop all dimension tables from c1s1_billing_analytics."""
    
    conn = pymysql.connect(
        host=os.getenv('STARROCKS_HOST', '172.16.10.13'),
        port=int(os.getenv('STARROCKS_PORT', 9030)),
        user=os.getenv('STARROCKS_USERNAME', 'root'),
        password=os.getenv('STARROCKS_PASSWORD', ''),
        charset='utf8mb4',
        cursorclass=pymysql.cursors.DictCursor
    )
    
    cursor = conn.cursor()
    
    # Get all tables in target schema
    cursor.execute("SHOW TABLES FROM c1s1_billing_analytics")
    tables = cursor.fetchall()
    
    table_list = [list(row.values())[0] for row in tables]
    
    print(f"Found {len(table_list)} tables in c1s1_billing_analytics")
    print(f"{'='*70}")
    
    # Drop all dim_ tables
    dim_tables = [t for t in table_list if t.startswith('dim_')]
    mv_tables = [t for t in table_list if t.startswith('mv_')]
    fact_tables = [t for t in table_list if t.startswith('fact_')]
    
    print(f"\nRemoving {len(dim_tables)} dimension tables...")
    for table in dim_tables:
        try:
            cursor.execute(f"DROP TABLE IF EXISTS c1s1_billing_analytics.{table}")
            conn.commit()
            print(f"  ✓ Dropped {table}")
        except Exception as e:
            print(f"  ✗ Failed to drop {table}: {e}")
    
    print(f"\nRemoving {len(mv_tables)} materialized views...")
    for table in mv_tables:
        try:
            cursor.execute(f"DROP MATERIALIZED VIEW IF EXISTS c1s1_billing_analytics.{table}")
            conn.commit()
            print(f"  ✓ Dropped {table}")
        except Exception as e:
            print(f"  ✗ Failed to drop {table}: {e}")
    
    print(f"\nRemoving {len(fact_tables)} fact tables...")
    for table in fact_tables:
        try:
            cursor.execute(f"DROP TABLE IF EXISTS c1s1_billing_analytics.{table}")
            conn.commit()
            print(f"  ✓ Dropped {table}")
        except Exception as e:
            print(f"  ✗ Failed to drop {table}: {e}")
    
    # Verify cleanup
    cursor.execute("SHOW TABLES FROM c1s1_billing_analytics")
    remaining = cursor.fetchall()
    
    print(f"\n{'='*70}")
    print(f"CLEANUP COMPLETE")
    print(f"{'='*70}")
    print(f"Removed: {len(dim_tables)} dims + {len(mv_tables)} MVs + {len(fact_tables)} facts = {len(dim_tables) + len(mv_tables) + len(fact_tables)} total")
    print(f"Remaining tables: {len(remaining)}")
    print(f"{'='*70}\n")
    
    conn.close()

if __name__ == "__main__":
    cleanup_tables()
