#!/usr/bin/env python3
"""
Drop all companion fact_ views - we only need the mv_fact_ materialized views.
"""

import pymysql
import os
from dotenv import load_dotenv

load_dotenv()

def drop_fact_views():
    """Drop all fact_ views (keep only mv_fact_ materialized views)."""
    
    conn = pymysql.connect(
        host=os.getenv('STARROCKS_HOST', '172.16.10.13'),
        port=int(os.getenv('STARROCKS_PORT', 9030)),
        user=os.getenv('STARROCKS_USERNAME', 'root'),
        password=os.getenv('STARROCKS_PASSWORD', ''),
        charset='utf8mb4',
        cursorclass=pymysql.cursors.DictCursor
    )
    
    cursor = conn.cursor()
    
    # Get all fact_ views (not mv_fact_)
    cursor.execute("""
        SELECT TABLE_NAME, TABLE_TYPE 
        FROM information_schema.tables 
        WHERE TABLE_SCHEMA = 'c1s1_billing_analytics' 
        AND TABLE_NAME LIKE 'fact_%'
        AND TABLE_NAME NOT LIKE 'mv_fact_%'
    """)
    views = cursor.fetchall()
    
    print(f"Found {len(views)} companion views to drop")
    print(f"{'='*70}")
    
    for view in views:
        view_name = view['TABLE_NAME']
        try:
            cursor.execute(f"DROP VIEW IF EXISTS c1s1_billing_analytics.{view_name}")
            conn.commit()
            print(f"  ✓ Dropped {view_name}")
        except Exception as e:
            print(f"  ✗ Failed to drop {view_name}: {e}")
    
    print(f"\n{'='*70}")
    print(f"CLEANUP COMPLETE - Removed {len(views)} views")
    print(f"Only mv_fact_* materialized views remain (they ARE tables)")
    print(f"{'='*70}\n")
    
    conn.close()

if __name__ == "__main__":
    drop_fact_views()
