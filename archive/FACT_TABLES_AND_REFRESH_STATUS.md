# Fact Tables & Auto-Refresh Status

## Question 1: Are Fact Tables in Tables Section? ✅ YES

**205 Materialized Views (MVs) ARE Physical Tables**

In StarRocks, materialized views are **actual tables with stored data**, they're just auto-refreshing tables.

Check them:
```sql
-- See all fact MVs (they're real tables)
SHOW MATERIALIZED VIEWS FROM c1s1_billing_analytics;

-- Query a fact MV (it has data)
SELECT * FROM c1s1_billing_analytics.mv_fact_EXCHANGE_RATE_daily LIMIT 10;
```

We also created 203 **companion views** (`fact_*`) that point to the MVs for easier querying:
```sql
-- This is a VIEW pointing to the MV
SELECT * FROM c1s1_billing_analytics.fact_EXCHANGE_RATE_daily;
-- Same as:
SELECT * FROM c1s1_billing_analytics.mv_fact_EXCHANGE_RATE_daily;
```

---

## Question 2: Do They Auto-Update with New Source Records?

### ✅ **FACT MVs: YES - Auto-Refresh Every 2 Minutes**

```sql
-- Insert new record in source
INSERT INTO c1s1_billing_crm_dev_starrocks.crm_air_enquiry (...) VALUES (...);

-- Wait 2 minutes (StarRocks refreshes automatically)

--Then query the fact MV - new data will be there!
SELECT * FROM c1s1_billing_analytics.mv_fact_crm_air_enquiry_daily;
```

**How it works:**
- StarRocks runs this automatically every 2 minutes:
  ```sql
  REFRESH MATERIALIZED VIEW mv_fact_crm_air_enquiry_daily;
  ```
- It re-aggregates data from the source table
- Updates are automatic - zero manual intervention

### ❌ **DIMENSION Tables: NO - Static Snapshots**

Dimensions are **snapshots** - they don't auto-update.

**Current Limitation:**
```sql
-- Insert new city in source
INSERT INTO c1s1_billing_crm_dev_starrocks.crm_city_master (city_id, city_name) 
VALUES (99999, 'New Dubai');

-- Dimension table will NOT have it
SELECT * FROM c1s1_billing_analytics.dim_city WHERE city_id = 99999;
-- Returns: 0 rows
```

**Solution Options:**

**Option 1: Full Rebuild (Simple)**
```bash
# Drop all dims, rebuild everything
python3 cleanup_empty_tables.py
python3 auto_warehouse_builder.py
```

**Option 2: Incremental Update (Production)**

I can modify the builder to support incremental dimension loads:

```python
# Add to builder: detect new/changed records
def refresh_dimension(dim_name):
    """Load only new/changed records."""
    sql = f"""
    INSERT INTO {target_db}.{dim_name}
    SELECT ... FROM source_table s
    WHERE s.updated_at > (SELECT MAX(updated_at) FROM {target_db}.{dim_name})
    OR s.id NOT IN (SELECT source_id FROM {target_db}.{dim_name})
    """  
```

**Option 3: Scheduled Rebuild**
```bash
# Cron job: rebuild dimensions daily at 2 AM
0 2 * * * cd /home/voltus-wave/starrocks && python3 auto_warehouse_builder.py --dims-only
```

---

## Summary Table

| Object Type | Count | Auto-Refresh? | How to Update |
|------------|-------|---------------|---------------|
| **Dimension Tables** | 339 | ❌ NO | Re-run builder or implement incremental |
| **Fact MVs** | 205 | ✅ YES (every 2 min) | Automatic - no action needed |
| **Companion Views** | 203 | ✅ YES | Auto (they point to MVs) |

---

## Recommendation

**For production, implement incremental dimension updates:**

1. Track `updated_at` timestamp in source tables
2. Add MERGE/UPSERT logic to builder  
3. Run dimension refresh hourly/daily via cron
4. Fact MVs continue auto-refreshing every 2 minutes

Want me to implement the incremental dimension update logic?
