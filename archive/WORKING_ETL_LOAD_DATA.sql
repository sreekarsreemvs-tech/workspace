-- ============================================================================
-- WORKING ETL: Load from c1s1_billing_crm_dev_starrocks → c1s1_billing_analytics
-- ============================================================================
-- Verified against actual StarRocks tables
-- Date: 2025-12-23
-- ============================================================================

-- Set target database
USE c1s1_billing_analytics;

-- ============================================================================
-- STEP 1: POPULATE dim_date (2025-2026)
-- ============================================================================
-- Note: StarRocks may not support WITH RECURSIVE, so using alternative approach

-- Clear existing data
TRUNCATE TABLE dim_date;

-- Insert dates for 2025-2026 (730 days)
-- Using a numbers table approach
INSERT INTO dim_date (
    date_sk,
    full_date,
    day_of_week,
    day_of_week_name,
    day_of_month,
    day_of_year,
    is_weekend,
    is_weekday,
    week_of_year,
    week_start_date,
    week_end_date,
    year_week,
    month_number,
    month_name,
    month_short_name,
    year_month,
    quarter_number,
    quarter_name,
    year_quarter,
    year_number,
    is_current_day,
    is_current_week,
    is_current_month,
    is_current_quarter,
    is_current_year,
    days_from_today
)
SELECT
    CAST(DATE_FORMAT(date_value, '%Y%m%d') AS INT) AS date_sk,
    date_value AS full_date,
    DAYOFWEEK(date_value) AS day_of_week,
    DAYNAME(date_value) AS day_of_week_name,
    DAY(date_value) AS day_of_month,
    DAYOFYEAR(date_value) AS day_of_year,
    DAYOFWEEK(date_value) IN (1, 7) AS is_weekend,
    DAYOFWEEK(date_value) NOT IN (1, 7) AS is_weekday,
    WEEK(date_value, 3) AS week_of_year,
    DATE_SUB(date_value, INTERVAL DAYOFWEEK(date_value) - 1 DAY) AS week_start_date,
    DATE_ADD(date_value, INTERVAL 7 - DAYOFWEEK(date_value) DAY) AS week_end_date,
    CONCAT(YEAR(date_value), '-W', LPAD(WEEK(date_value, 3), 2, '0')) AS year_week,
    MONTH(date_value) AS month_number,
    MONTHNAME(date_value) AS month_name,
    DATE_FORMAT(date_value, '%b') AS month_short_name,
    DATE_FORMAT(date_value, '%Y-%m') AS year_month,
    QUARTER(date_value) AS quarter_number,
    CONCAT('Q', QUARTER(date_value)) AS quarter_name,
    CONCAT(YEAR(date_value), '-Q', QUARTER(date_value)) AS year_quarter,
    YEAR(date_value) AS year_number,
    date_value = CURRENT_DATE AS is_current_day,
    YEARWEEK(date_value, 3) = YEARWEEK(CURRENT_DATE, 3) AS is_current_week,
    DATE_FORMAT(date_value, '%Y%m') = DATE_FORMAT(CURRENT_DATE, '%Y%m') AS is_current_month,
    CONCAT(YEAR(date_value), '-Q', QUARTER(date_value)) = CONCAT(YEAR(CURRENT_DATE), '-Q', QUARTER(CURRENT_DATE)) AS is_current_quarter,
    YEAR(date_value) = YEAR(CURRENT_DATE) AS is_current_year,
    DATEDIFF(date_value, CURRENT_DATE) AS days_from_today
FROM (
    -- Generate 730 dates using numbers 0-729
    SELECT DATE_ADD('2025-01-01', INTERVAL n DAY) AS date_value
    FROM (
        SELECT a.N + b.N * 10 + c.N * 100 AS n
        FROM
            (SELECT 0 AS N UNION SELECT 1 UNION SELECT 2 UNION SELECT 3 UNION SELECT 4
             UNION SELECT 5 UNION SELECT 6 UNION SELECT 7 UNION SELECT 8 UNION SELECT 9) a,
            (SELECT 0 AS N UNION SELECT 1 UNION SELECT 2 UNION SELECT 3 UNION SELECT 4
             UNION SELECT 5 UNION SELECT 6 UNION SELECT 7 UNION SELECT 8 UNION SELECT 9) b,
            (SELECT 0 AS N UNION SELECT 1 UNION SELECT 2 UNION SELECT 3 UNION SELECT 4
             UNION SELECT 5 UNION SELECT 6 UNION SELECT 7) c
    ) numbers
    WHERE n < 730
) date_series;

-- Verify dim_date loaded
SELECT 'dim_date loaded:' AS status, COUNT(*) AS row_count FROM dim_date;


-- ============================================================================
-- STEP 2: POPULATE dim_job_type
-- ============================================================================

-- Already populated (from crm_job_type_master) - verify
SELECT 'dim_job_type count:' AS status, COUNT(*) AS row_count FROM dim_job_type;


-- ============================================================================
-- STEP 3: POPULATE dim_employee
-- ============================================================================

-- Clear existing
TRUNCATE TABLE dim_employee;

-- Load employees
INSERT INTO dim_employee (
    account_id,
    workspace_id,
    control_unit_id,
    employee_sk,
    employee_id,
    account_user_id,
    employee_code,
    employee_name,
    first_name,
    middle_name,
    last_name,
    display_name,
    salutation,
    email,
    profile_photo_url,
    date_of_birth,
    gender_id,
    marital_status_id,
    nationality_id,
    date_of_joining,
    date_of_leaving,
    department_id,
    department_name,
    designation_id,
    designation_name,
    is_active,
    source_created_at,
    source_updated_at,
    created_at,
    updated_at
)
SELECT
    e.account_id,
    e.workspace_id,
    e.control_unit_id,
    ROW_NUMBER() OVER (PARTITION BY e.account_id, e.workspace_id, e.control_unit_id ORDER BY e.employee_id) AS employee_sk,
    e.employee_id,
    e.account_user_id,
    e.employee_code,
    TRIM(CONCAT(COALESCE(e.first_name, ''), ' ', COALESCE(e.last_name, ''))) AS employee_name,
    e.first_name,
    e.middle_name,
    e.last_name,
    e.display_name,
    e.salutation,
    NULL AS email,  -- Not in source table - will need to join if exists
    e.profile_photo_url,
    e.date_of_birth,
    e.gender_id,
    e.marital_status_id,
    e.nationality_id,
    NULL AS date_of_joining,  -- Not visible in DESC output
    NULL AS date_of_leaving,
    e.department_id,
    d.department_name,
    e.designation_id,
    ds.designation_name,
    1 AS is_active,  -- Assuming active employees in source
    NULL AS source_created_at,
    NULL AS source_updated_at,
    NOW() AS created_at,
    NOW() AS updated_at
FROM c1s1_billing_crm_dev_starrocks.employee e
LEFT JOIN c1s1_billing_crm_dev_starrocks.department d
    ON e.department_id = d.department_id
    AND e.account_id = d.account_id
    AND e.workspace_id = d.workspace_id
LEFT JOIN c1s1_billing_crm_dev_starrocks.designation ds
    ON e.designation_id = ds.designation_id
    AND e.account_id = ds.account_id
    AND e.workspace_id = ds.workspace_id;

-- Verify
SELECT 'dim_employee loaded:' AS status, COUNT(*) AS row_count FROM dim_employee;


-- ============================================================================
-- STEP 4: CREATE OTHER DIMENSIONS (if tables don't exist yet)
-- ============================================================================
-- These need to be created if they don't exist in c1s1_billing_analytics

-- Check which dimension tables exist
SELECT TABLE_NAME
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = 'c1s1_billing_analytics'
  AND TABLE_TYPE = 'BASE TABLE'
ORDER BY TABLE_NAME;


-- ============================================================================
-- STEP 5: POPULATE fact_employee_daily (Sample - needs real calculation logic)
-- ============================================================================

-- Clear existing
TRUNCATE TABLE fact_employee_daily;

-- Load daily metrics (simplified version)
-- You'll need to add proper metric calculations based on your business logic
INSERT INTO fact_employee_daily (
    account_id,
    workspace_id,
    control_unit_id,
    date_sk,
    employee_sk,
    total_enquiries,
    quoted_count,
    won_count,
    lost_count,
    total_revenue,
    gross_profit,
    created_at
)
SELECT
    de.account_id,
    de.workspace_id,
    de.control_unit_id,
    CAST(DATE_FORMAT(e.created_at, '%Y%m%d') AS INT) AS date_sk,
    de.employee_sk,
    COUNT(DISTINCT e.enquiry_id) AS total_enquiries,
    SUM(CASE WHEN ps.price_sheet_id IS NOT NULL THEN 1 ELSE 0 END) AS quoted_count,
    0 AS won_count,  -- Need to add win logic
    0 AS lost_count, -- Need to add loss logic
    0.00 AS total_revenue,  -- Need to calculate from invoices
    0.00 AS gross_profit,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.crm_enquiry e
INNER JOIN dim_employee de
    ON e.sales_executive = de.account_user_id
    AND e.account_id = de.account_id
    AND e.workspace_id = de.workspace_id
    AND e.control_unit_id = de.control_unit_id
LEFT JOIN c1s1_billing_crm_dev_starrocks.re_price_sheet ps
    ON e.enquiry_id = ps.enquiry_id
WHERE e.created_at IS NOT NULL
GROUP BY
    de.account_id,
    de.workspace_id,
    de.control_unit_id,
    CAST(DATE_FORMAT(e.created_at, '%Y%m%d') AS INT),
    de.employee_sk;

-- Verify
SELECT 'fact_employee_daily loaded:' AS status, COUNT(*) AS row_count FROM fact_employee_daily;


-- ============================================================================
-- STEP 6: POPULATE fact_employee_job_type_daily
-- ============================================================================

-- Clear existing
TRUNCATE TABLE fact_employee_job_type_daily;

-- Load job type breakdown
INSERT INTO fact_employee_job_type_daily (
    account_id,
    workspace_id,
    control_unit_id,
    date_sk,
    employee_sk,
    job_type_sk,
    enquiry_count,
    won_count,
    revenue,
    created_at
)
SELECT
    de.account_id,
    de.workspace_id,
    de.control_unit_id,
    CAST(DATE_FORMAT(e.created_at, '%Y%m%d') AS INT) AS date_sk,
    de.employee_sk,
    djt.job_type_sk,
    COUNT(DISTINCT e.enquiry_id) AS enquiry_count,
    0 AS won_count,  -- Need win logic
    0.00 AS revenue,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.crm_enquiry e
INNER JOIN dim_employee de
    ON e.sales_executive = de.account_user_id
    AND e.account_id = de.account_id
    AND e.workspace_id = de.workspace_id
    AND e.control_unit_id = de.control_unit_id
INNER JOIN dim_job_type djt
    ON e.job_type_id = djt.job_type_id
WHERE e.created_at IS NOT NULL
  AND e.job_type_id IS NOT NULL
GROUP BY
    de.account_id,
    de.workspace_id,
    de.control_unit_id,
    CAST(DATE_FORMAT(e.created_at, '%Y%m%d') AS INT),
    de.employee_sk,
    djt.job_type_sk;

-- Verify
SELECT 'fact_employee_job_type_daily loaded:' AS status, COUNT(*) AS row_count
FROM fact_employee_job_type_daily;


-- ============================================================================
-- FINAL VERIFICATION
-- ============================================================================

SELECT '=== ETL SUMMARY ===' AS status;

SELECT
    'Dimensions' AS category,
    'dim_date' AS table_name,
    COUNT(*) AS row_count
FROM dim_date
UNION ALL
SELECT 'Dimensions', 'dim_job_type', COUNT(*) FROM dim_job_type
UNION ALL
SELECT 'Dimensions', 'dim_employee', COUNT(*) FROM dim_employee
UNION ALL
SELECT 'Facts', 'fact_employee_daily', COUNT(*) FROM fact_employee_daily
UNION ALL
SELECT 'Facts', 'fact_employee_job_type_daily', COUNT(*) FROM fact_employee_job_type_daily;

-- Check date coverage
SELECT
    'Date Range:' AS info,
    MIN(full_date) AS min_date,
    MAX(full_date) AS max_date,
    COUNT(*) AS total_days
FROM dim_date;

-- Check employee distribution
SELECT
    department_name,
    COUNT(*) AS employee_count
FROM dim_employee
GROUP BY department_name
ORDER BY employee_count DESC;

SELECT '✓ ETL Load Complete!' AS status;

-- ============================================================================
-- NEXT STEPS:
-- ============================================================================
-- 1. Create additional dimension tables (dim_organization, dim_company_level, etc.)
-- 2. Create additional fact tables (fact_enquiry, fact_job, fact_invoice, etc.)
-- 3. Add proper metric calculations for revenue, profit, win rates
-- 4. Schedule daily incremental loads
-- ============================================================================
