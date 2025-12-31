# PARTITION ANALYSIS FOR AUTO-REFRESH MATERIALIZED VIEWS
**Date:** 2025-12-24
**Database:** c1s1_billing_crm_dev_starrocks → c1s1_billing_analytics

---

## EXECUTIVE SUMMARY

To enable automatic refresh of materialized views in StarRocks, we need to partition the **SOURCE TABLES** in the operational database (`c1s1_billing_crm_dev_starrocks`). The analytics dimension and fact tables do NOT need partitioning because:
- Dimension tables are small and static
- Fact tables are actually VIEWS pointing to materialized views

---

## CURRENT TABLE ANALYSIS

### 1. SOURCE TABLE: `crm_enquiry` ⭐ **PRIMARY TARGET**

**Structure:**
- Engine: OLAP DUPLICATE KEY
- Distribution: HASH(enquiry_id), 10 buckets
- Current: **UNPARTITIONED**

**Data Statistics:**
- Total rows: **1,319**
- Date range: 2025-07-14 to 2025-12-24 (163 days)
- Unique days: **121 days**
- NULL created_at: **172 records** (13%)
- Daily volume: ~10 records/day (varies 1-37)

**Partition Recommendation:**
✅ **PARTITION BY RANGE(created_at) - MONTHLY**
- Reason: Moderate data volume, 121 unique days
- Granularity: Monthly partitions (not daily due to low volume)
- Handle NULLs: Create special partition for NULL dates

**Schema Changes Required:**
```sql
-- New partitioned table
CREATE TABLE crm_enquiry_partitioned (
    ... same columns ...
)
DUPLICATE KEY(enquiry_id)
PARTITION BY RANGE(created_at) (
    PARTITION p_null VALUES LESS THAN ('1900-01-01'),  -- Handle NULLs
    PARTITION p202507 VALUES [('2025-07-01'), ('2025-08-01')),
    PARTITION p202508 VALUES [('2025-08-01'), ('2025-09-01')),
    ...
    PARTITION p202512 VALUES [('2025-12-01'), ('2026-01-01')),
    PARTITION p202601 VALUES [('2026-01-01'), ('2026-02-01'))
)
DISTRIBUTED BY HASH(enquiry_id) BUCKETS 10;
```

---

### 2. SOURCE TABLE: `re_price_sheet` ⚠️ **SECONDARY TARGET**

**Structure:**
- Engine: OLAP DUPLICATE KEY
- Distribution: HASH(price_sheet_id), 10 buckets
- Current: **UNPARTITIONED**

**Data Statistics:**
- Total rows: **1,449**
- Date range: 2025-07-03 to 2025-12-22 (172 days)
- Unique days: **132 days**
- NULL created_at: **0 records** ✅
- Daily volume: ~11 records/day

**Partition Recommendation:**
✅ **PARTITION BY RANGE(created_at) - MONTHLY**
- Reason: Similar volume to crm_enquiry
- Granularity: Monthly partitions
- No NULL handling needed

---

### 3. SOURCE TABLE: `employee` 📌 **DIMENSION (Optional)**

**Structure:**
- Engine: OLAP DUPLICATE KEY
- Distribution: HASH(employee_id), 10 buckets
- Current: **UNPARTITIONED**

**Data Statistics:**
- Total rows: **50** (very small)
- Date range: 2025-05-19 to 2025-12-11
- Updates: Minimal (last update: 2025-12-11)

**Partition Recommendation:**
❌ **DO NOT PARTITION**
- Reason: Only 50 records, minimal updates
- Changes to employee won't affect MVs much
- Partitioning adds unnecessary complexity

---

## TARGET TABLES (ANALYTICS DATABASE)

### Dimension Tables (c1s1_billing_analytics)
All dimension tables analyzed: **DO NOT PARTITION**

| Table | Rows | Status | Reason |
|-------|------|--------|--------|
| dim_company_level | 23 | Skip | Small, static |
| dim_date | 730 | Skip | Generated, not updated |
| dim_department | 21 | Skip | Small, static |
| dim_designation | 33 | Skip | Small, static |
| dim_employee | 50 | Skip | Small, rarely updated |
| dim_job_type | 20 | Skip | Small, static |
| dim_organization | 1,322 | Skip | Static lookup |
| dim_sales_activity_type | 3 | Skip | Small, static |

---

### Fact Tables (c1s1_billing_analytics)
**IMPORTANT DISCOVERY:** Both "fact tables" are actually **VIEWS**!

```sql
fact_employee_daily → VIEW → mv_fact_employee_daily
fact_employee_job_type_daily → VIEW → mv_fact_employee_job_type_daily
```

**Conclusion:**
- ✅ Fact tables do NOT need partitioning (they're views)
- ✅ Materialized views will benefit from partitioned SOURCE tables
- ✅ MVs will auto-refresh when source table partitions change

---

## RECOMMENDED PARTITIONING STRATEGY

### Option 1: **PARTITION SOURCE TABLES** (Recommended)

**Tables to Partition:**
1. `c1s1_billing_crm_dev_starrocks.crm_enquiry` ⭐
2. `c1s1_billing_crm_dev_starrocks.re_price_sheet` ⚠️

**Partition Type:** RANGE partitioning by created_at
**Granularity:** MONTHLY (not daily, volume too low)
**Time to Complete:** 30-60 minutes total

**Benefits:**
- ✅ Materialized views will auto-refresh
- ✅ Better query performance on date filters
- ✅ Easier data archival/purging
- ✅ Native StarRocks feature, no external monitoring

**Risks:**
- ⚠️ Requires data migration (30-60 min downtime OR careful cutover)
- ⚠️ Must handle 172 NULL dates in crm_enquiry
- ⚠️ Application must be stopped during atomic rename

---

### Option 2: **SCHEDULED REFRESH** (Simpler Alternative)

Instead of partitioning, use scheduled MV refresh:

```sql
CREATE MATERIALIZED VIEW mv_fact_employee_daily
REFRESH ASYNC START('2025-12-24 00:00:00') EVERY(INTERVAL 2 MINUTE)
AS SELECT ...
```

**Benefits:**
- ✅ No data migration needed
- ✅ No schema changes
- ✅ Works immediately
- ✅ Refresh interval customizable (1-5 minutes)

**Drawbacks:**
- ⚠️ Refreshes even if no data changed
- ⚠️ 1-5 minute latency (vs instant with partitions)
- ⚠️ Rescans entire source table each time

---

## NULL HANDLING STRATEGY

**Problem:** 172 records in `crm_enquiry` have NULL `created_at`

**Solution 1: Special Partition** (Recommended)
```sql
PARTITION p_null VALUES LESS THAN ('1900-01-01')
```
- Records with NULL created_at go to this partition
- Can query separately if needed
- Preserves all data

**Solution 2: Use COALESCE**
```sql
PARTITION BY RANGE(COALESCE(created_at, '1900-01-01'))
```
- Automatically assigns NULL dates to old partition
- Cleaner, but less visible

---

## MIGRATION PLAN (If Partitioning Chosen)

### Phase 1: Backup (5 min)
```sql
CREATE TABLE crm_enquiry_backup AS SELECT * FROM crm_enquiry;
CREATE TABLE re_price_sheet_backup AS SELECT * FROM re_price_sheet;
```

### Phase 2: Create Partitioned Tables (10 min)
- Create new tables with partition definitions
- Auto-generate partitions from July 2025 to Jan 2026

### Phase 3: Data Migration (30-60 min)
```sql
INSERT INTO crm_enquiry_partitioned SELECT * FROM crm_enquiry;
INSERT INTO re_price_sheet_partitioned SELECT * FROM re_price_sheet;
```
- Verify row counts match exactly
- Applications can still write to old table during this

### Phase 4: Atomic Cutover (5 min DOWNTIME)
```bash
# Stop application writes
RENAME TABLE crm_enquiry TO crm_enquiry_old,
             crm_enquiry_partitioned TO crm_enquiry;
RENAME TABLE re_price_sheet TO re_price_sheet_old,
             re_price_sheet_partitioned TO re_price_sheet;
# Resume application writes
```

### Phase 5: Recreate Materialized Views (10 min)
```sql
DROP MATERIALIZED VIEW mv_fact_employee_daily;
DROP MATERIALIZED VIEW mv_fact_employee_job_type_daily;

-- Recreate with same definition (now uses partitioned source)
CREATE MATERIALIZED VIEW mv_fact_employee_daily ...
CREATE MATERIALIZED VIEW mv_fact_employee_job_type_daily ...
```

### Phase 6: Test & Monitor (1 week)
- Insert test record → verify MV auto-updates
- Monitor refresh status
- Keep old tables for 1 week
- Drop old tables after stability confirmed

---

## DATA SAFETY MEASURES

### Before Migration:
1. ✅ Full backup of both tables
2. ✅ Verify row counts match
3. ✅ Test queries on partitioned tables
4. ✅ Document rollback plan

### During Migration:
1. ✅ Use transactions where possible
2. ✅ Verify counts after each INSERT
3. ✅ Keep old tables as backup

### After Migration:
1. ✅ Monitor for 1 week before deleting old tables
2. ✅ Verify MV refresh working
3. ✅ Check application performance

---

## FINAL RECOMMENDATION

**For your use case (low data volume, ~10 records/day):**

**I recommend OPTION 2: Scheduled Refresh (2-minute interval)**

**Reasons:**
1. ✅ Much simpler - no migration needed
2. ✅ Zero downtime
3. ✅ 2-minute latency is acceptable for analytics
4. ✅ Only 1,300 rows to scan (very fast)
5. ✅ Can implement in 5 minutes

**Reserve partitioning for when:**
- Daily volume exceeds 1,000 records/day
- You need sub-second latency
- Source tables grow to millions of rows

---

**Would you like to proceed with Option 1 (partitioning) or Option 2 (scheduled refresh)?**
