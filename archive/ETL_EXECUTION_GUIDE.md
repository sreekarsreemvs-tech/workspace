# ETL Execution Guide
**Purpose:** Load data from c1s1_billing_crm_dev_starrocks → c1s1_billing_analytics

---

## Quick Start

### Step 1: Execute First ETL Script (Dimensions + Core Facts)
```bash
mysql -h <starrocks-host> -P 9030 -u root < etl_load_from_source_to_analytics.sql
```

This loads:
- ✅ All dimension tables (dim_date, dim_job_type, dim_employee, etc.)
- ✅ fact_enquiry
- ✅ fact_job (consolidated from sea/air/road)

### Step 2: Execute Second ETL Script (Remaining Facts)
```bash
mysql -h <starrocks-host> -P 9030 -u root < etl_load_remaining_facts.sql
```

This loads:
- ✅ fact_invoice
- ✅ fact_purchase_invoice
- ✅ fact_price_sheet
- ✅ fact_sales_activity
- ✅ Updates fact_job with financial metrics

---

## Detailed Execution Order

### Phase 1: Dimensions (Run First)
```sql
-- 1. dim_date (730 rows for 2 years)
-- 2. dim_job_type (9 job types)
-- 3. dim_company_level
-- 4. dim_department
-- 5. dim_designation
-- 6. dim_organization
-- 7. dim_sales_activity_type
-- 8. dim_employee
```

### Phase 2: Transaction Facts
```sql
-- 9. fact_enquiry (from crm_enquiry)
-- 10. fact_job (UNION of sea/air/road jobs)
-- 11. fact_invoice (from invoice)
-- 12. fact_purchase_invoice (from purchase_invoice)
-- 13. fact_price_sheet (from re_price_sheet)
-- 14. fact_sales_activity (from crm_sales_activity)
```

### Phase 3: Updates & Calculations
```sql
-- 15. Update fact_job with revenue/cost from invoices
```

---

## Alternative: Execute from StarRocks CLI

### Option 1: Direct Execution
```bash
# Connect to StarRocks
mysql -h localhost -P 9030 -u root

# Execute scripts
SOURCE /path/to/etl_load_from_source_to_analytics.sql;
SOURCE /path/to/etl_load_remaining_facts.sql;
```

### Option 2: Copy-Paste Sections
1. Open StarRocks CLI
2. Copy sections from SQL files
3. Paste and execute one section at a time
4. Verify each section before proceeding

---

## Verification Checklist

### After Dimensions Load
```sql
USE c1s1_billing_analytics;

-- Check dimension counts
SELECT 'dim_date' AS table_name, COUNT(*) AS rows FROM dim_date
UNION ALL
SELECT 'dim_job_type', COUNT(*) FROM dim_job_type
UNION ALL
SELECT 'dim_employee', COUNT(*) FROM dim_employee
UNION ALL
SELECT 'dim_organization', COUNT(*) FROM dim_organization
UNION ALL
SELECT 'dim_department', COUNT(*) FROM dim_department
UNION ALL
SELECT 'dim_designation', COUNT(*) FROM dim_designation
UNION ALL
SELECT 'dim_company_level', COUNT(*) FROM dim_company_level
UNION ALL
SELECT 'dim_sales_activity_type', COUNT(*) FROM dim_sales_activity_type;
```

**Expected Results:**
- dim_date: 730 rows
- dim_job_type: ~9 rows
- dim_employee: (varies by your data)
- dim_organization: (varies)
- Others: (varies)

### After Facts Load
```sql
-- Check fact counts
SELECT 'fact_enquiry' AS table_name, COUNT(*) AS rows FROM fact_enquiry
UNION ALL
SELECT 'fact_job', COUNT(*) FROM fact_job
UNION ALL
SELECT 'fact_invoice', COUNT(*) FROM fact_invoice
UNION ALL
SELECT 'fact_purchase_invoice', COUNT(*) FROM fact_purchase_invoice
UNION ALL
SELECT 'fact_price_sheet', COUNT(*) FROM fact_price_sheet
UNION ALL
SELECT 'fact_sales_activity', COUNT(*) FROM fact_sales_activity;
```

### Data Quality Checks
```sql
-- 1. Check for orphaned records (missing foreign keys)
SELECT COUNT(*) AS orphaned_enquiries
FROM fact_enquiry
WHERE employee_sk IS NULL OR organization_sk IS NULL;

-- 2. Check job mode distribution
SELECT job_mode, COUNT(*) AS count
FROM fact_job
GROUP BY job_mode;

-- 3. Check revenue calculations
SELECT
    COUNT(*) AS jobs_with_revenue,
    SUM(total_revenue) AS total_revenue,
    SUM(total_cost) AS total_cost,
    SUM(gross_profit) AS gross_profit,
    AVG(gross_margin_percent) AS avg_margin
FROM fact_job
WHERE total_revenue > 0;

-- 4. Check invoice vs job linkage
SELECT
    (SELECT COUNT(*) FROM fact_invoice WHERE job_sk IS NOT NULL) AS invoices_with_jobs,
    (SELECT COUNT(*) FROM fact_invoice WHERE job_sk IS NULL) AS invoices_without_jobs;
```

---

## Common Issues & Solutions

### Issue 1: "Table not found"
**Cause:** Schema not created yet
**Solution:**
```sql
-- Ensure schema exists
CREATE DATABASE IF NOT EXISTS c1s1_billing_analytics;
USE c1s1_billing_analytics;

-- Run table creation script first
SOURCE /path/to/complete_starrocks_schema.sql;
```

### Issue 2: "Duplicate key error"
**Cause:** Re-running ETL without truncating
**Solution:**
```sql
-- Truncate tables before re-running
TRUNCATE TABLE fact_sales_activity;
TRUNCATE TABLE fact_price_sheet;
TRUNCATE TABLE fact_purchase_invoice;
TRUNCATE TABLE fact_invoice;
TRUNCATE TABLE fact_job;
TRUNCATE TABLE fact_enquiry;

-- Then truncate dimensions
TRUNCATE TABLE dim_employee;
TRUNCATE TABLE dim_organization;
TRUNCATE TABLE dim_sales_activity_type;
TRUNCATE TABLE dim_designation;
TRUNCATE TABLE dim_department;
TRUNCATE TABLE dim_company_level;
TRUNCATE TABLE dim_job_type;
TRUNCATE TABLE dim_date;
```

### Issue 3: "NULL foreign keys"
**Cause:** Dimension records missing from source
**Solution:**
```sql
-- Check which records are causing issues
SELECT DISTINCT employee_id
FROM c1s1_billing_crm_dev_starrocks.crm_enquiry
WHERE employee_id NOT IN (SELECT employee_id FROM c1s1_billing_analytics.dim_employee);

-- Option 1: Add missing employees to source
-- Option 2: Allow NULL foreign keys (already handled in scripts)
```

### Issue 4: Slow execution
**Cause:** Large data volumes
**Solution:**
```sql
-- Add WHERE clause to limit data during testing
-- Example: Load only last 3 months
WHERE created_at >= DATE_SUB(CURRENT_DATE, INTERVAL 3 MONTH)

-- Or partition the load
WHERE YEAR(created_at) = 2025 AND MONTH(created_at) = 1
```

---

## Incremental Load (Daily Updates)

For daily updates after initial load:

```sql
-- 1. Set date range for incremental load
SET @last_load_date = '2025-01-20';
SET @current_date = CURRENT_DATE;

-- 2. Load new/updated enquiries
INSERT INTO fact_enquiry (...)
SELECT ...
FROM c1s1_billing_crm_dev_starrocks.crm_enquiry
WHERE updated_at >= @last_load_date;

-- 3. Load new jobs
INSERT INTO fact_job (...)
SELECT ...
WHERE created_at >= @last_load_date;

-- 4. Update existing records
UPDATE fact_enquiry fe
SET is_quoted = TRUE, quoted_value = ...
WHERE fe.enquiry_id IN (
    SELECT enquiry_id
    FROM c1s1_billing_crm_dev_starrocks.re_price_sheet
    WHERE created_at >= @last_load_date
);
```

---

## Performance Optimization

### 1. Add Indexes (After Load)
```sql
-- Not needed for StarRocks column store
-- Distribution keys already optimize lookups
```

### 2. Check Table Statistics
```sql
SHOW TABLE STATUS LIKE 'fact_%';
SHOW TABLE STATUS LIKE 'dim_%';
```

### 3. Monitor Query Performance
```sql
-- Example query to test
EXPLAIN
SELECT
    e.employee_name,
    COUNT(fe.enquiry_id) AS total_enquiries,
    SUM(fe.quoted_value) AS total_quoted
FROM fact_enquiry fe
INNER JOIN dim_employee e ON fe.employee_sk = e.employee_sk
WHERE fe.created_date_sk >= 20250101
GROUP BY e.employee_sk, e.employee_name;
```

---

## Next Steps After ETL

1. **Create Materialized Views** (for dashboard queries)
   - Pre-aggregate employee metrics
   - Pre-join common dimension combinations

2. **Schedule Daily ETL** (cron job)
   ```bash
   0 3 * * * /path/to/daily_incremental_load.sh
   ```

3. **Create Dashboard Queries**
   - Employee performance
   - Sales pipeline
   - Revenue analytics
   - Customer insights

4. **Setup Monitoring**
   - Data freshness alerts
   - ETL failure notifications
   - Data quality checks

---

## Contact & Support

- Review schema: [complete_starrocks_schema.sql](complete_starrocks_schema.sql)
- Mapping guide: [SCHEMA_MAPPING_AND_ETL_GUIDE.md](SCHEMA_MAPPING_AND_ETL_GUIDE.md)
- Sample queries: See SCHEMA_MAPPING_AND_ETL_GUIDE.md Section "Query Examples"

---

**Ready to Execute?**

```bash
# 1. Verify source database connection
mysql -h <host> -P 9030 -u root -e "SHOW DATABASES LIKE 'c1s1_billing_crm_dev_starrocks';"

# 2. Verify target database and tables exist
mysql -h <host> -P 9030 -u root -e "USE c1s1_billing_analytics; SHOW TABLES;"

# 3. Execute ETL
mysql -h <host> -P 9030 -u root < etl_load_from_source_to_analytics.sql
mysql -h <host> -P 9030 -u root < etl_load_remaining_facts.sql

# 4. Verify success
mysql -h <host> -P 9030 -u root c1s1_billing_analytics < verification_queries.sql
```

**Good luck! 🚀**
