# StarRocks Schema Mapping & ETL Guide
**Database:** c1s1_billing_analytics
**Date:** 2025-12-23
**Purpose:** Complete mapping from MySQL tables to StarRocks dimension and fact tables

---

## Table of Contents
1. [Schema Overview](#schema-overview)
2. [Dimension Tables Mapping](#dimension-tables-mapping)
3. [Fact Tables Mapping](#fact-tables-mapping)
4. [ETL Implementation Guide](#etl-implementation-guide)
5. [Query Examples](#query-examples)

---

## Schema Overview

### Tables Created

**7 Dimension Tables:**
1. `dim_date` - Calendar dimension (730 rows for 2 years)
2. `dim_job_type` - Job types (9 freight modes)
3. `dim_employee` - Employee master
4. `dim_company_level` - Company hierarchy
5. `dim_department` - Departments
6. `dim_designation` - Job titles/designations
7. `dim_organization` - Customers/vendors
8. `dim_sales_activity_type` - Activity types

**11 Fact Tables:**
1. `fact_employee_daily` - Daily employee metrics
2. `fact_employee_job_type_daily` - Daily job type breakdown
3. `fact_enquiry` - Enquiry transactions
4. `fact_job` - Job transactions (all modes)
5. `fact_invoice` - Sales invoices
6. `fact_purchase_invoice` - Purchase invoices
7. `fact_sales_activity` - Sales activities
8. `fact_price_sheet` - Quotations/price sheets
9. `fact_employee_performance_monthly` - Monthly employee snapshot
10. `fact_organization_performance_monthly` - Monthly customer snapshot

---

## Dimension Tables Mapping

### 1. dim_employee (from MySQL `employee`)

**Source Table:** `employee`
**Related Tables:** `company_level`, `department`, `designation`

```sql
-- MySQL to StarRocks Mapping
MySQL Column                    → StarRocks Column
---------------------------------|---------------------------------
employee.employee_id            → employee_id (Natural Key)
employee.account_user_id        → account_user_id
CONCAT(first_name, last_name)   → employee_name
employee.email                  → email
employee.department_id          → department_id
employee.designation_id         → designation_id
company_level.company_level_name → company_level_name
department.department_name      → department_name
designation.designation_name    → designation_name

-- Target columns for job types:
employee.sea_import             → sea_import_target
employee.air_export             → air_export_target
(etc. for all 9 job types)
```

**Surrogate Key Generation:**
```python
# Generate employee_sk as sequential ID
employee_sk = ROW_NUMBER() OVER (ORDER BY employee_id)
```

---

### 2. dim_company_level (from MySQL `company_level`)

**Source Table:** `company_level`

```sql
-- MySQL to StarRocks Mapping
MySQL Column                    → StarRocks Column
---------------------------------|---------------------------------
company_level.company_level_id  → company_level_id (Natural Key)
company_level.company_level_name → company_level_name
company_level.company_level_code → company_level_code
company_level.parent_level_id   → parent_level_id
company_level.hierarchy_level   → hierarchy_level
```

**Surrogate Key Generation:**
```python
company_level_sk = ROW_NUMBER() OVER (ORDER BY company_level_id)
```

---

### 3. dim_department (from MySQL `department`)

**Source Table:** `department`

```sql
-- MySQL to StarRocks Mapping
MySQL Column                    → StarRocks Column
---------------------------------|---------------------------------
department.department_id        → department_id (Natural Key)
department.department_name      → department_name
department.department_code      → department_code
department.parent_department_id → parent_department_id
department.department_head_id   → department_head_id
department.is_active            → is_active
```

**Surrogate Key Generation:**
```python
department_sk = ROW_NUMBER() OVER (ORDER BY department_id)
```

---

### 4. dim_designation (from MySQL `designation`)

**Source Table:** `designation`

```sql
-- MySQL to StarRocks Mapping
MySQL Column                    → StarRocks Column
---------------------------------|---------------------------------
designation.designation_id      → designation_id (Natural Key)
designation.designation_name    → designation_name
designation.designation_code    → designation_code
designation.seniority_level     → seniority_level
designation.grade_level         → grade_level
designation.is_active           → is_active
```

**Surrogate Key Generation:**
```python
designation_sk = ROW_NUMBER() OVER (ORDER BY designation_id)
```

---

### 5. dim_organization (from MySQL `crm_organization`)

**Source Table:** `crm_organization`

```sql
-- MySQL to StarRocks Mapping
MySQL Column                        → StarRocks Column
------------------------------------|---------------------------------
crm_organization.organization_id    → organization_id (Natural Key)
crm_organization.organization_name  → organization_name
crm_organization.organization_code  → organization_code
crm_organization.organization_type  → organization_type
crm_organization.primary_contact    → primary_contact_name
crm_organization.email              → primary_email
crm_organization.phone              → primary_phone
crm_organization.address            → address_line1
crm_organization.city               → city
crm_organization.country            → country
crm_organization.industry           → industry
crm_organization.credit_limit       → credit_limit
crm_organization.is_customer        → is_customer
crm_organization.is_vendor          → is_vendor
```

**Surrogate Key Generation:**
```python
organization_sk = ROW_NUMBER() OVER (ORDER BY organization_id)
```

---

### 6. dim_sales_activity_type (from MySQL `crm_sales_activity_type`)

**Source Table:** `crm_sales_activity_type`

```sql
-- MySQL to StarRocks Mapping
MySQL Column                        → StarRocks Column
------------------------------------|---------------------------------
activity_type_id                    → activity_type_id (Natural Key)
activity_type_name                  → activity_type_name
activity_type_code                  → activity_type_code
activity_category                   → activity_category
is_active                           → is_active
```

**Surrogate Key Generation:**
```python
activity_type_sk = activity_type_id  # Can use natural key as SK for small dimension
```

---

## Fact Tables Mapping

### 1. fact_enquiry (from MySQL `crm_enquiry`)

**Source Table:** `crm_enquiry`
**Related Tables:** `crm_job_type_master`, `crm_organization`, `employee`

```sql
-- MySQL to StarRocks Mapping
MySQL Column                    → StarRocks Column
---------------------------------|---------------------------------
crm_enquiry.enquiry_id          → enquiry_id (Natural Key)
crm_enquiry.enquiry_number      → enquiry_number
crm_enquiry.created_at          → created_date_sk (DATE_FORMAT('%Y%m%d'))
crm_enquiry.created_by          → created_by (lookup employee_sk)
crm_enquiry.organization_id     → organization_id (lookup organization_sk)
crm_enquiry.job_type_id         → job_type_id (lookup job_type_sk)
crm_enquiry.enquiry_subject     → enquiry_subject
crm_enquiry.origin              → origin_port
crm_enquiry.destination         → destination_port
crm_enquiry.cargo_description   → cargo_description
crm_enquiry.no_of_containers    → no_of_containers
crm_enquiry.gross_weight        → gross_weight
```

**Derived Columns:**
```python
# Pipeline status from re_price_sheet
is_quoted = EXISTS(SELECT 1 FROM re_price_sheet WHERE enquiry_id = e.enquiry_id)
is_won = EXISTS(SELECT 1 FROM re_price_sheet WHERE enquiry_id = e.enquiry_id AND state = 'Won')
is_lost = EXISTS(SELECT 1 FROM re_price_sheet WHERE enquiry_id = e.enquiry_id AND state = 'Lost')

# Converted to job
is_converted_to_job = EXISTS(SELECT 1 FROM crm_sea_job WHERE enquiry_id = e.enquiry_id)
                   OR EXISTS(SELECT 1 FROM crm_air_job WHERE enquiry_id = e.enquiry_id)
                   OR EXISTS(SELECT 1 FROM crm_road_job WHERE enquiry_id = e.enquiry_id)

# Days metrics
days_to_quote = DATEDIFF(ps.quoted_date, e.created_at)
days_in_pipeline = DATEDIFF(CURRENT_DATE, e.created_at)
```

**Surrogate Key Generation:**
```python
enquiry_sk = ROW_NUMBER() OVER (ORDER BY enquiry_id)
```

---

### 2. fact_job (from MySQL `crm_sea_job`, `crm_air_job`, `crm_road_job`)

**Source Tables:** UNION of `crm_sea_job`, `crm_air_job`, `crm_road_job`

```sql
-- MySQL to StarRocks Mapping (for all job modes)
MySQL Column                    → StarRocks Column
---------------------------------|---------------------------------
job.job_id                      → job_id (Natural Key)
job.job_number                  → job_number
job.created_at                  → created_date_sk
job.enquiry_id                  → enquiry_id (lookup enquiry_sk)
job.job_type_id                 → job_type_id (lookup job_type_sk)
job.created_by                  → employee_id (lookup employee_sk)
job.organization_id             → organization_id (lookup organization_sk)

-- Sea-specific
crm_sea_job.vessel_name         → vessel_name
crm_sea_job.voyage_number       → voyage_number
crm_sea_job.master_bl           → master_bl_number
crm_sea_job.etd                 → etd
crm_sea_job.eta                 → eta

-- Air-specific
crm_air_job.flight_number       → flight_number
crm_air_job.etd                 → etd
crm_air_job.eta                 → eta

-- Road-specific
crm_road_job.truck_number       → truck_number
crm_road_job.delivery_date      → delivery_date
```

**ETL Logic - Consolidate Job Modes:**
```sql
-- UNION ALL three job types
SELECT
    job_id, job_number, 'Sea' AS job_mode, job_type_id,
    vessel_name, voyage_number, NULL AS flight_number, NULL AS truck_number,
    etd, eta, ...
FROM crm_sea_job

UNION ALL

SELECT
    job_id, job_number, 'Air' AS job_mode, job_type_id,
    NULL, NULL, flight_number, NULL,
    etd, eta, ...
FROM crm_air_job

UNION ALL

SELECT
    job_id, job_number, 'Road' AS job_mode, job_type_id,
    NULL, NULL, NULL, truck_number,
    NULL, NULL, ...  -- Road may not have ETD/ETA
FROM crm_road_job
```

**Financial Metrics:**
```python
# Calculate from invoice and purchase_invoice
total_revenue = SUM(invoice.grand_total WHERE job_id = job.job_id)
total_cost = SUM(purchase_invoice.grand_total WHERE job_id = job.job_id)
gross_profit = total_revenue - total_cost
gross_margin_percent = (gross_profit / total_revenue * 100) IF total_revenue > 0
```

**Surrogate Key Generation:**
```python
job_sk = ROW_NUMBER() OVER (ORDER BY job_id)
```

---

### 3. fact_invoice (from MySQL `invoice`)

**Source Table:** `invoice`
**Related Tables:** `crm_sea_job`, `crm_air_job`, `crm_road_job`, `crm_organization`

```sql
-- MySQL to StarRocks Mapping
MySQL Column                    → StarRocks Column
---------------------------------|---------------------------------
invoice.invoice_id              → invoice_id (Natural Key)
invoice.invoice_number          → invoice_number
invoice.invoice_date            → invoice_date_sk
invoice.due_date                → due_date_sk
invoice.job_id                  → job_id (lookup job_sk)
invoice.organization_id         → organization_id (lookup organization_sk)
invoice.subtotal                → subtotal
invoice.tax_amount              → tax_amount
invoice.discount_amount         → discount_amount
invoice.grand_total             → grand_total
invoice.currency                → currency_code
invoice.paid_amount             → paid_amount
invoice.payment_status          → payment_status
```

**Derived Columns:**
```python
outstanding_amount = grand_total - paid_amount
is_paid = (paid_amount >= grand_total)
is_overdue = (CURRENT_DATE > due_date AND outstanding_amount > 0)
days_overdue = DATEDIFF(CURRENT_DATE, due_date) IF is_overdue ELSE 0
```

**Surrogate Key Generation:**
```python
invoice_sk = ROW_NUMBER() OVER (ORDER BY invoice_id)
```

---

### 4. fact_purchase_invoice (from MySQL `purchase_invoice`)

**Source Table:** `purchase_invoice`

```sql
-- MySQL to StarRocks Mapping
MySQL Column                        → StarRocks Column
------------------------------------|---------------------------------
purchase_invoice.purchase_invoice_id → purchase_invoice_id (Natural Key)
purchase_invoice.invoice_number     → purchase_invoice_number
purchase_invoice.invoice_date       → invoice_date_sk
purchase_invoice.vendor_id          → vendor_id (lookup organization_sk)
purchase_invoice.job_id             → job_id (lookup job_sk)
purchase_invoice.grand_total        → grand_total
purchase_invoice.paid_amount        → paid_amount
```

**Surrogate Key Generation:**
```python
purchase_invoice_sk = ROW_NUMBER() OVER (ORDER BY purchase_invoice_id)
```

---

### 5. fact_sales_activity (from MySQL `crm_sales_activity`)

**Source Table:** `crm_sales_activity`
**Related Tables:** `crm_sales_activity_type`, `crm_sales_activity_user_xref`

```sql
-- MySQL to StarRocks Mapping
MySQL Column                    → StarRocks Column
---------------------------------|---------------------------------
activity.activity_id            → activity_id (Natural Key)
activity.created_at             → activity_date_sk
activity.activity_type_id       → activity_type_id (lookup activity_type_sk)
activity.subject                → activity_subject
activity.description            → activity_description
activity.scheduled_start        → scheduled_start
activity.scheduled_end          → scheduled_end
activity.status                 → activity_status
activity.is_completed           → is_completed

-- From crm_sales_activity_user_xref
user_xref.account_user_id       → employee_id (lookup employee_sk)
```

**Derived Columns:**
```python
duration_minutes = TIMESTAMPDIFF(MINUTE, actual_start, actual_end)
```

**Surrogate Key Generation:**
```python
activity_sk = ROW_NUMBER() OVER (ORDER BY activity_id)
```

---

### 6. fact_price_sheet (from MySQL `re_price_sheet`)

**Source Table:** `re_price_sheet`

```sql
-- MySQL to StarRocks Mapping
MySQL Column                    → StarRocks Column
---------------------------------|---------------------------------
re_price_sheet.price_sheet_id   → price_sheet_id (Natural Key)
re_price_sheet.price_sheet_number → price_sheet_number
re_price_sheet.enquiry_id       → enquiry_id (lookup enquiry_sk)
re_price_sheet.created_at       → created_date_sk
re_price_sheet.price_sheet_state → price_sheet_state
re_price_sheet.total_sell_price → total_sell_price
re_price_sheet.total_buy_price  → total_buy_price
re_price_sheet.currency         → currency_code
re_price_sheet.valid_from       → valid_from_date
re_price_sheet.valid_to         → valid_to_date
```

**Derived Columns:**
```python
estimated_profit = total_sell_price - total_buy_price
profit_margin_percent = (estimated_profit / total_sell_price * 100) IF total_sell_price > 0

is_quoted = (price_sheet_state IN ('Quoted', 'Won', 'Lost'))
is_won = (price_sheet_state = 'Won')
is_lost = (price_sheet_state = 'Lost')
is_expired = (CURRENT_DATE > valid_to_date)

validity_days = DATEDIFF(valid_to_date, valid_from_date)
```

**Surrogate Key Generation:**
```python
price_sheet_sk = ROW_NUMBER() OVER (ORDER BY price_sheet_id)
```

---

### 7. fact_employee_performance_monthly (Aggregate)

**Source Tables:** Aggregation from multiple fact tables

```sql
-- Aggregation Logic
INSERT INTO fact_employee_performance_monthly
SELECT
    account_id,
    workspace_id,
    control_unit_id,
    DATE_FORMAT(created_at, '%Y%m') AS month_sk,
    employee_sk,

    -- From fact_enquiry
    COUNT(DISTINCT fe.enquiry_id) AS enquiries_created,
    SUM(fe.is_quoted) AS enquiries_quoted,
    SUM(fe.is_won) AS enquiries_won,
    SUM(fe.is_lost) AS enquiries_lost,

    -- From fact_job
    COUNT(DISTINCT fj.job_id) AS jobs_completed,
    SUM(fj.total_revenue) AS total_revenue,
    SUM(fj.total_cost) AS total_cost,
    SUM(fj.gross_profit) AS gross_profit,

    -- From fact_invoice
    COUNT(DISTINCT fi.invoice_id) AS invoices_created,
    SUM(fi.grand_total) AS total_invoiced,
    SUM(fi.paid_amount) AS total_collected,

    -- From fact_sales_activity
    COUNT(DISTINCT fsa.activity_id) AS total_activities,
    SUM(fsa.is_completed) AS completed_activities,

    NOW() AS created_at
FROM dim_employee de
LEFT JOIN fact_enquiry fe ON de.employee_sk = fe.employee_sk
LEFT JOIN fact_job fj ON de.employee_sk = fj.employee_sk
LEFT JOIN fact_invoice fi ON de.employee_sk = fi.employee_sk
LEFT JOIN fact_sales_activity fsa ON de.employee_sk = fsa.employee_sk
WHERE de.is_active = TRUE
GROUP BY account_id, workspace_id, control_unit_id, month_sk, employee_sk;
```

---

## ETL Implementation Guide

### ETL Execution Order

**Phase 1: Dimensions (Run Once, then Daily Updates)**
```
1. dim_date (pre-populate 2 years)
2. dim_job_type (pre-populate master data)
3. dim_company_level
4. dim_department
5. dim_designation
6. dim_sales_activity_type
7. dim_employee (depends on 3, 4, 5)
8. dim_organization
```

**Phase 2: Transaction Facts (Daily)**
```
9. fact_enquiry
10. fact_price_sheet (depends on fact_enquiry)
11. fact_job (depends on fact_enquiry)
12. fact_invoice (depends on fact_job)
13. fact_purchase_invoice (depends on fact_job)
14. fact_sales_activity
```

**Phase 3: Aggregate Facts (Daily)**
```
15. fact_employee_daily (aggregates from transactions)
16. fact_employee_job_type_daily (aggregates from transactions)
```

**Phase 4: Monthly Snapshots (Monthly, on 1st of month)**
```
17. fact_employee_performance_monthly
18. fact_organization_performance_monthly
```

---

### Sample ETL Python Script

```python
# load_fact_enquiry.py
import pymysql
from datetime import datetime

def load_fact_enquiry():
    # Connect to MySQL
    mysql_conn = pymysql.connect(
        host='mysql-host',
        user='user',
        password='password',
        database='source_db'
    )
    mysql_cursor = mysql_conn.cursor(pymysql.cursors.DictCursor)

    # Connect to StarRocks
    sr_conn = pymysql.connect(
        host='starrocks-host',
        port=9030,
        user='root',
        database='c1s1_billing_analytics'
    )
    sr_cursor = sr_conn.cursor()

    try:
        # Extract from MySQL with all joins
        mysql_cursor.execute("""
            SELECT
                e.account_id,
                e.workspace_id,
                e.control_unit_id,
                e.enquiry_id,
                e.enquiry_number,
                DATE_FORMAT(e.created_at, '%Y%m%d') AS created_date_sk,
                e.created_by AS employee_id,
                e.organization_id,
                e.job_type_id,
                e.enquiry_subject,
                e.origin,
                e.destination,
                e.cargo_description,
                e.no_of_containers,
                e.gross_weight,
                e.volume_cbm,

                -- Check if quoted
                CASE WHEN ps.price_sheet_id IS NOT NULL THEN 1 ELSE 0 END AS is_quoted,
                CASE WHEN ps.price_sheet_state = 'Won' THEN 1 ELSE 0 END AS is_won,
                CASE WHEN ps.price_sheet_state = 'Lost' THEN 1 ELSE 0 END AS is_lost,

                -- Check if converted to job
                CASE WHEN (sj.job_id IS NOT NULL OR aj.job_id IS NOT NULL OR rj.job_id IS NOT NULL)
                     THEN 1 ELSE 0 END AS is_converted_to_job,

                ps.total_sell_price AS quoted_value,

                e.created_at AS source_created_at,
                e.updated_at AS source_updated_at

            FROM crm_enquiry e
            LEFT JOIN re_price_sheet ps ON e.enquiry_id = ps.enquiry_id
            LEFT JOIN crm_sea_job sj ON e.enquiry_id = sj.enquiry_id
            LEFT JOIN crm_air_job aj ON e.enquiry_id = aj.enquiry_id
            LEFT JOIN crm_road_job rj ON e.enquiry_id = rj.enquiry_id
            WHERE e.created_at >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)
        """)

        enquiries = mysql_cursor.fetchall()
        print(f"Extracted {len(enquiries)} enquiries from MySQL")

        # Load lookup maps from StarRocks
        sr_cursor.execute("SELECT employee_id, employee_sk FROM dim_employee")
        employee_map = {row[0]: row[1] for row in sr_cursor.fetchall()}

        sr_cursor.execute("SELECT organization_id, organization_sk FROM dim_organization")
        org_map = {row[0]: row[1] for row in sr_cursor.fetchall()}

        sr_cursor.execute("SELECT job_type_id, job_type_sk FROM dim_job_type")
        job_type_map = {row[0]: row[1] for row in sr_cursor.fetchall()}

        # Insert into StarRocks
        for idx, enq in enumerate(enquiries, 1):
            enquiry_sk = idx  # Generate surrogate key
            employee_sk = employee_map.get(enq['employee_id'])
            organization_sk = org_map.get(enq['organization_id'])
            job_type_sk = job_type_map.get(enq['job_type_id'])

            sr_cursor.execute("""
                INSERT INTO fact_enquiry (
                    account_id, workspace_id, control_unit_id,
                    enquiry_sk, enquiry_id, enquiry_number,
                    created_date_sk, employee_sk, organization_sk, job_type_sk,
                    employee_id, organization_id, job_type_id,
                    enquiry_subject, origin_port, destination_port,
                    cargo_description, no_of_containers, gross_weight, volume_cbm,
                    is_quoted, is_won, is_lost, is_converted_to_job,
                    quoted_value,
                    source_created_at, source_updated_at,
                    created_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, NOW()
                )
            """, (
                enq['account_id'], enq['workspace_id'], enq['control_unit_id'],
                enquiry_sk, enq['enquiry_id'], enq['enquiry_number'],
                enq['created_date_sk'], employee_sk, organization_sk, job_type_sk,
                enq['employee_id'], enq['organization_id'], enq['job_type_id'],
                enq['enquiry_subject'], enq['origin'], enq['destination'],
                enq['cargo_description'], enq['no_of_containers'],
                enq['gross_weight'], enq['volume_cbm'],
                enq['is_quoted'], enq['is_won'], enq['is_lost'],
                enq['is_converted_to_job'], enq['quoted_value'],
                enq['source_created_at'], enq['source_updated_at']
            ))

            if idx % 100 == 0:
                print(f"Loaded {idx}/{len(enquiries)} enquiries...")
                sr_conn.commit()

        sr_conn.commit()
        print(f"Successfully loaded {len(enquiries)} enquiries")

    except Exception as e:
        print(f"Error: {e}")
        sr_conn.rollback()
        raise
    finally:
        mysql_cursor.close()
        mysql_conn.close()
        sr_cursor.close()
        sr_conn.close()

if __name__ == '__main__':
    load_fact_enquiry()
```

---

## Query Examples

### Example 1: Employee Performance Dashboard

```sql
-- Get employee performance for current month
SELECT
    e.employee_name,
    e.designation_name,
    e.department_name,

    SUM(fep.enquiries_created) AS total_enquiries,
    SUM(fep.enquiries_won) AS won_enquiries,
    SUM(fep.win_rate_percent) AS avg_win_rate,

    SUM(fep.total_revenue) AS total_revenue,
    SUM(fep.gross_profit) AS gross_profit,
    SUM(fep.gross_margin_percent) AS avg_margin,

    e.budget_target AS revenue_target,
    (SUM(fep.total_revenue) / e.budget_target * 100) AS achievement_percent

FROM fact_employee_performance_monthly fep
INNER JOIN dim_employee e
    ON fep.employee_sk = e.employee_sk
    AND fep.account_id = e.account_id
WHERE fep.month_sk = DATE_FORMAT(CURRENT_DATE, '%Y%m')
  AND e.is_active = TRUE
GROUP BY e.employee_sk, e.employee_name, e.designation_name,
         e.department_name, e.budget_target
ORDER BY total_revenue DESC;
```

### Example 2: Sales Pipeline Analysis

```sql
-- Analyze sales pipeline by stage
SELECT
    jt.job_type_name,
    COUNT(DISTINCT e.enquiry_id) AS total_enquiries,

    SUM(CASE WHEN e.is_quoted THEN 1 ELSE 0 END) AS quoted,
    SUM(CASE WHEN e.is_won THEN 1 ELSE 0 END) AS won,
    SUM(CASE WHEN e.is_lost THEN 1 ELSE 0 END) AS lost,

    ROUND(SUM(CASE WHEN e.is_quoted THEN 1 ELSE 0 END) / COUNT(*) * 100, 2) AS quote_rate,
    ROUND(SUM(CASE WHEN e.is_won THEN 1 ELSE 0 END) /
          NULLIF(SUM(CASE WHEN e.is_quoted THEN 1 ELSE 0 END), 0) * 100, 2) AS win_rate,

    SUM(e.quoted_value) AS total_pipeline_value,
    SUM(e.weighted_value) AS weighted_pipeline

FROM fact_enquiry e
INNER JOIN dim_job_type jt ON e.job_type_sk = jt.job_type_sk
INNER JOIN dim_date d ON e.created_date_sk = d.date_sk
WHERE d.is_current_year = TRUE
  AND e.is_active = TRUE
GROUP BY jt.job_type_name
ORDER BY total_pipeline_value DESC;
```

### Example 3: Customer Performance Analysis

```sql
-- Top customers by revenue
SELECT
    o.organization_name,
    o.customer_tier,
    o.account_manager_name,

    SUM(j.total_revenue) AS total_revenue,
    SUM(j.gross_profit) AS total_profit,
    COUNT(DISTINCT j.job_id) AS total_jobs,

    AVG(j.gross_margin_percent) AS avg_margin,
    SUM(i.outstanding_amount) AS outstanding_ar,
    AVG(DATEDIFF(i.payment_date_sk, i.invoice_date_sk)) AS avg_payment_days

FROM dim_organization o
INNER JOIN fact_job j
    ON o.organization_sk = j.organization_sk
LEFT JOIN fact_invoice i
    ON j.job_sk = i.job_sk
INNER JOIN dim_date d
    ON j.created_date_sk = d.date_sk
WHERE d.is_current_year = TRUE
  AND o.is_customer = TRUE
GROUP BY o.organization_sk, o.organization_name, o.customer_tier, o.account_manager_name
ORDER BY total_revenue DESC
LIMIT 20;
```

### Example 4: Job Type Performance by Mode

```sql
-- Compare Sea, Air, Road performance
SELECT
    j.job_mode,
    jt.job_category,
    jt.direction,

    COUNT(DISTINCT j.job_id) AS total_jobs,
    SUM(j.total_revenue) AS total_revenue,
    SUM(j.gross_profit) AS gross_profit,
    ROUND(AVG(j.gross_margin_percent), 2) AS avg_margin,

    AVG(j.transit_days) AS avg_transit_days,
    AVG(j.days_to_complete) AS avg_completion_days,

    SUM(CASE WHEN j.is_completed THEN 1 ELSE 0 END) AS completed_jobs,
    SUM(CASE WHEN j.is_cancelled THEN 1 ELSE 0 END) AS cancelled_jobs

FROM fact_job j
INNER JOIN dim_job_type jt ON j.job_type_sk = jt.job_type_sk
INNER JOIN dim_date d ON j.created_date_sk = d.date_sk
WHERE d.year_number = YEAR(CURRENT_DATE)
GROUP BY j.job_mode, jt.job_category, jt.direction
ORDER BY total_revenue DESC;
```

### Example 5: Monthly Revenue Trend

```sql
-- Monthly revenue trend by employee
SELECT
    d.year_month,
    e.employee_name,

    SUM(fep.total_revenue) AS revenue,
    SUM(fep.gross_profit) AS profit,
    SUM(fep.enquiries_created) AS enquiries,
    SUM(fep.jobs_completed) AS jobs,

    e.budget_target AS target,
    ROUND(SUM(fep.total_revenue) / e.budget_target * 100, 2) AS achievement_pct

FROM fact_employee_performance_monthly fep
INNER JOIN dim_employee e ON fep.employee_sk = e.employee_sk
INNER JOIN (
    SELECT DISTINCT month_sk, year_month
    FROM dim_date
    WHERE year_number = YEAR(CURRENT_DATE)
) d ON fep.month_sk = d.month_sk
WHERE e.is_active = TRUE
GROUP BY d.year_month, e.employee_sk, e.employee_name, e.budget_target
ORDER BY d.year_month, revenue DESC;
```

---

## Performance Optimization Tips

### 1. Partitioning Strategy
- All fact tables partitioned by date (monthly partitions)
- Enables fast pruning for date-range queries
- Easy to drop old partitions for data retention

### 2. Distribution Strategy
- All tables distributed by `(account_id, workspace_id, control_unit_id)`
- Ensures tenant isolation
- Co-located joins on tenant keys

### 3. Bucketing
- Dimensions: 1-16 buckets (based on size)
- Facts: 16-32 buckets (for parallelism)

### 4. Indexes (Future Enhancement)
- Bitmap indexes on low-cardinality columns (status, flags)
- Bloom filter indexes on high-cardinality columns (IDs, numbers)

### 5. Materialized Views
- Create MVs for common aggregate queries
- Pre-join dimension tables with facts
- Refresh nightly after ETL

---

## Monitoring & Maintenance

### Check Row Counts
```sql
SELECT
    TABLE_NAME,
    TABLE_ROWS,
    DATA_LENGTH / 1024 / 1024 AS size_mb
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = 'c1s1_billing_analytics'
ORDER BY TABLE_ROWS DESC;
```

### Check Partition Health
```sql
SHOW PARTITIONS FROM fact_enquiry;
SHOW PARTITIONS FROM fact_job;
SHOW PARTITIONS FROM fact_invoice;
```

### Add New Partitions (before month starts)
```sql
ALTER TABLE fact_enquiry
ADD PARTITION p202601 VALUES LESS THAN (20260201);

ALTER TABLE fact_job
ADD PARTITION p202601 VALUES LESS THAN (20260201);
```

---

## Next Steps

1. **Create Database**: Run `CREATE DATABASE c1s1_billing_analytics;`
2. **Run Schema**: Execute `complete_starrocks_schema.sql`
3. **Load Dimensions**: Start with `dim_date`, then others
4. **Build ETL Scripts**: Use Python templates provided
5. **Test with Sample Data**: Load 1 month of data first
6. **Schedule ETL**: Use cron for daily/monthly jobs
7. **Create Materialized Views**: For dashboard queries
8. **Monitor Performance**: Track query times and data freshness

---

**End of Schema Mapping & ETL Guide**
