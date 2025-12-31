-- ============================================================================
-- ETL SCRIPTS: Load Data from c1s1_billing_crm_dev_starrocks to c1s1_billing_analytics
-- ============================================================================
-- Source DB: c1s1_billing_crm_dev_starrocks (operational/transactional data)
-- Target DB: c1s1_billing_analytics (dimensional model)
-- ============================================================================

-- ============================================================================
-- PHASE 1: LOAD DIMENSION TABLES
-- ============================================================================
-- Load dimensions first (required for fact table foreign keys)
-- Run these in order due to dependencies
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Load dim_date (Generate for 2 years)
-- ----------------------------------------------------------------------------
USE c1s1_billing_analytics;

-- Delete existing data
TRUNCATE TABLE dim_date;

-- Insert date range (2025-2026)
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
WITH RECURSIVE date_series AS (
    SELECT DATE('2025-01-01') AS date_value
    UNION ALL
    SELECT DATE_ADD(date_value, INTERVAL 1 DAY)
    FROM date_series
    WHERE date_value < DATE('2026-12-31')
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
FROM date_series;

-- Verify
SELECT COUNT(*) AS total_dates FROM dim_date;
SELECT * FROM dim_date WHERE is_current_day = TRUE;


-- ----------------------------------------------------------------------------
-- 2. Load dim_job_type (from crm_job_type_master)
-- ----------------------------------------------------------------------------
INSERT INTO c1s1_billing_analytics.dim_job_type (
    job_type_sk,
    job_type_id,
    job_type_name,
    job_type_code,
    job_category,
    direction,
    is_freight,
    is_value_added_service,
    category_sort_order,
    type_sort_order,
    display_color,
    is_active,
    created_at
)
SELECT
    ROW_NUMBER() OVER (ORDER BY job_type_id) AS job_type_sk,
    job_type_id,
    job_type_name,
    job_type_code,
    job_category,
    direction,
    COALESCE(is_freight, TRUE) AS is_freight,
    COALESCE(is_value_added_service, FALSE) AS is_value_added_service,
    CASE
        WHEN job_category = 'Sea' THEN 1
        WHEN job_category = 'Air' THEN 2
        WHEN job_category = 'Land' OR job_category = 'Road' THEN 3
        ELSE 99
    END AS category_sort_order,
    CASE
        WHEN direction = 'Import' THEN 1
        WHEN direction = 'Export' THEN 2
        WHEN direction = 'Cross Trade' THEN 3
        ELSE 99
    END AS type_sort_order,
    CASE
        WHEN job_category = 'Sea' THEN '#1E88E5'
        WHEN job_category = 'Air' THEN '#43A047'
        WHEN job_category = 'Land' OR job_category = 'Road' THEN '#FB8C00'
        ELSE '#9E9E9E'
    END AS display_color,
    COALESCE(is_active, TRUE) AS is_active,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.crm_job_type_master
WHERE status_id = 1;

-- Verify
SELECT * FROM c1s1_billing_analytics.dim_job_type ORDER BY category_sort_order, type_sort_order;


-- ----------------------------------------------------------------------------
-- 3. Load dim_company_level (from company_level)
-- ----------------------------------------------------------------------------
INSERT INTO c1s1_billing_analytics.dim_company_level (
    account_id,
    workspace_id,
    control_unit_id,
    company_level_sk,
    company_level_id,
    company_level_name,
    company_level_code,
    parent_level_id,
    level_type,
    hierarchy_level,
    sort_order,
    description,
    is_active,
    source_created_at,
    source_updated_at,
    created_at
)
SELECT
    account_id,
    workspace_id,
    control_unit_id,
    ROW_NUMBER() OVER (PARTITION BY account_id, workspace_id, control_unit_id ORDER BY company_level_id) AS company_level_sk,
    company_level_id,
    company_level_name,
    company_level_code,
    parent_company_level_id AS parent_level_id,
    level_type,
    hierarchy_level,
    sort_order,
    description,
    COALESCE(status_id = 1, TRUE) AS is_active,
    created_at AS source_created_at,
    updated_at AS source_updated_at,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.company_level
WHERE status_id = 1;

-- Verify
SELECT COUNT(*) FROM c1s1_billing_analytics.dim_company_level;


-- ----------------------------------------------------------------------------
-- 4. Load dim_department (from department)
-- ----------------------------------------------------------------------------
INSERT INTO c1s1_billing_analytics.dim_department (
    account_id,
    workspace_id,
    control_unit_id,
    department_sk,
    department_id,
    department_name,
    department_code,
    parent_department_id,
    department_head_id,
    cost_center_code,
    sort_order,
    description,
    is_active,
    source_created_at,
    source_updated_at,
    created_at
)
SELECT
    account_id,
    workspace_id,
    control_unit_id,
    ROW_NUMBER() OVER (PARTITION BY account_id, workspace_id, control_unit_id ORDER BY department_id) AS department_sk,
    department_id,
    department_name,
    department_code,
    parent_department_id,
    department_head_id,
    cost_center_code,
    sort_order,
    description,
    COALESCE(status_id = 1, TRUE) AS is_active,
    created_at AS source_created_at,
    updated_at AS source_updated_at,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.department
WHERE status_id = 1;

-- Verify
SELECT COUNT(*) FROM c1s1_billing_analytics.dim_department;


-- ----------------------------------------------------------------------------
-- 5. Load dim_designation (from designation)
-- ----------------------------------------------------------------------------
INSERT INTO c1s1_billing_analytics.dim_designation (
    account_id,
    workspace_id,
    control_unit_id,
    designation_sk,
    designation_id,
    designation_name,
    designation_code,
    seniority_level,
    job_family,
    grade_level,
    min_salary,
    max_salary,
    sort_order,
    description,
    is_active,
    source_created_at,
    source_updated_at,
    created_at
)
SELECT
    account_id,
    workspace_id,
    control_unit_id,
    ROW_NUMBER() OVER (PARTITION BY account_id, workspace_id, control_unit_id ORDER BY designation_id) AS designation_sk,
    designation_id,
    designation_name,
    designation_code,
    seniority_level,
    job_family,
    grade_level,
    min_salary,
    max_salary,
    sort_order,
    description,
    COALESCE(status_id = 1, TRUE) AS is_active,
    created_at AS source_created_at,
    updated_at AS source_updated_at,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.designation
WHERE status_id = 1;

-- Verify
SELECT COUNT(*) FROM c1s1_billing_analytics.dim_designation;


-- ----------------------------------------------------------------------------
-- 6. Load dim_organization (from crm_organization)
-- ----------------------------------------------------------------------------
INSERT INTO c1s1_billing_analytics.dim_organization (
    account_id,
    workspace_id,
    control_unit_id,
    organization_sk,
    organization_id,
    organization_name,
    organization_code,
    organization_type,
    is_customer,
    is_vendor,
    is_partner,
    primary_contact_name,
    primary_email,
    primary_phone,
    website,
    address_line1,
    address_line2,
    city,
    state,
    country,
    zipcode,
    industry,
    business_type,
    tax_id,
    registration_number,
    customer_category,
    customer_tier,
    credit_limit,
    payment_terms_days,
    is_active,
    source_created_at,
    source_updated_at,
    created_at
)
SELECT
    account_id,
    workspace_id,
    control_unit_id,
    ROW_NUMBER() OVER (PARTITION BY account_id, workspace_id, control_unit_id ORDER BY organization_id) AS organization_sk,
    organization_id,
    organization_name,
    organization_code,
    organization_type,
    COALESCE(is_customer, FALSE) AS is_customer,
    COALESCE(is_vendor, FALSE) AS is_vendor,
    COALESCE(is_partner, FALSE) AS is_partner,
    primary_contact_name,
    primary_email,
    primary_phone,
    website,
    address_line1,
    address_line2,
    city,
    state,
    country,
    zipcode,
    industry,
    business_type,
    tax_id,
    registration_number,
    customer_category,
    customer_tier,
    credit_limit,
    payment_terms_days,
    COALESCE(status_id = 1, TRUE) AS is_active,
    created_at AS source_created_at,
    updated_at AS source_updated_at,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.crm_organization
WHERE status_id = 1;

-- Verify
SELECT COUNT(*) FROM c1s1_billing_analytics.dim_organization;


-- ----------------------------------------------------------------------------
-- 7. Load dim_sales_activity_type (from crm_sales_activity_type)
-- ----------------------------------------------------------------------------
INSERT INTO c1s1_billing_analytics.dim_sales_activity_type (
    account_id,
    workspace_id,
    control_unit_id,
    activity_type_sk,
    activity_type_id,
    activity_type_name,
    activity_type_code,
    activity_category,
    activity_subcategory,
    is_billable,
    requires_follow_up,
    default_duration_minutes,
    sort_order,
    display_color,
    display_icon,
    is_active,
    created_at
)
SELECT
    account_id,
    workspace_id,
    control_unit_id,
    activity_type_id AS activity_type_sk,
    activity_type_id,
    activity_type_name,
    activity_type_code,
    activity_category,
    activity_subcategory,
    COALESCE(is_billable, FALSE) AS is_billable,
    COALESCE(requires_follow_up, FALSE) AS requires_follow_up,
    default_duration_minutes,
    sort_order,
    display_color,
    display_icon,
    COALESCE(status_id = 1, TRUE) AS is_active,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.crm_sales_activity_type
WHERE status_id = 1;

-- Verify
SELECT COUNT(*) FROM c1s1_billing_analytics.dim_sales_activity_type;


-- ----------------------------------------------------------------------------
-- 8. Load dim_employee (from employee with lookups)
-- ----------------------------------------------------------------------------
INSERT INTO c1s1_billing_analytics.dim_employee (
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
    personal_email,
    official_email,
    profile_url,
    profile_photo_url,
    mobile,
    alternate_phone,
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
    manager_employee_sk,
    manager_name,
    ctc,
    gross_salary,
    is_active,
    source_created_at,
    source_updated_at,
    created_at
)
SELECT
    e.account_id,
    e.workspace_id,
    e.control_unit_id,
    ROW_NUMBER() OVER (PARTITION BY e.account_id, e.workspace_id, e.control_unit_id ORDER BY e.employee_id) AS employee_sk,
    e.employee_id,
    e.account_user_id,
    e.employee_code,
    CONCAT(COALESCE(e.first_name, ''), ' ', COALESCE(e.last_name, '')) AS employee_name,
    e.first_name,
    e.middle_name,
    e.last_name,
    e.display_name,
    e.salutation,
    e.email,
    e.personal_email,
    e.official_email,
    e.profile_url,
    e.profile_photo_url,
    e.mobile,
    e.alternate_phone,
    e.date_of_birth,
    e.gender_id,
    e.marital_status_id,
    e.nationality_id,
    e.date_of_joining,
    e.date_of_leaving,
    e.department_id,
    d.department_name,
    e.designation_id,
    ds.designation_name,
    NULL AS manager_employee_sk, -- Will update in second pass
    NULL AS manager_name,
    e.ctc,
    e.gross_salary,
    COALESCE(e.status_id = 1, TRUE) AS is_active,
    e.created_at AS source_created_at,
    e.updated_at AS source_updated_at,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.employee e
LEFT JOIN c1s1_billing_crm_dev_starrocks.department d
    ON e.department_id = d.department_id
    AND e.account_id = d.account_id
    AND e.workspace_id = d.workspace_id
    AND e.control_unit_id = d.control_unit_id
LEFT JOIN c1s1_billing_crm_dev_starrocks.designation ds
    ON e.designation_id = ds.designation_id
    AND e.account_id = ds.account_id
    AND e.workspace_id = ds.workspace_id
    AND e.control_unit_id = ds.control_unit_id
WHERE e.status_id = 1;

-- Verify
SELECT COUNT(*) FROM c1s1_billing_analytics.dim_employee;


-- ============================================================================
-- PHASE 2: LOAD FACT TABLES
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 9. Load fact_enquiry (from crm_enquiry)
-- ----------------------------------------------------------------------------
INSERT INTO c1s1_billing_analytics.fact_enquiry (
    account_id,
    workspace_id,
    control_unit_id,
    enquiry_sk,
    enquiry_id,
    enquiry_number,
    created_date_sk,
    modified_date_sk,
    employee_sk,
    created_by_employee_sk,
    organization_sk,
    job_type_sk,
    employee_id,
    created_by,
    organization_id,
    job_type_id,
    enquiry_subject,
    enquiry_source,
    enquiry_status,
    enquiry_priority,
    origin_port,
    origin_city,
    origin_country,
    destination_port,
    destination_city,
    destination_country,
    cargo_type,
    cargo_description,
    commodity,
    no_of_containers,
    container_type,
    gross_weight,
    volume_cbm,
    chargeable_weight,
    incoterm,
    is_quoted,
    is_won,
    is_lost,
    is_converted_to_job,
    quoted_value,
    is_active,
    source_created_at,
    source_updated_at,
    created_at
)
SELECT
    e.account_id,
    e.workspace_id,
    e.control_unit_id,
    ROW_NUMBER() OVER (PARTITION BY e.account_id, e.workspace_id, e.control_unit_id ORDER BY e.enquiry_id) AS enquiry_sk,
    e.enquiry_id,
    e.enquiry_number,
    CAST(DATE_FORMAT(e.created_at, '%Y%m%d') AS INT) AS created_date_sk,
    CAST(DATE_FORMAT(e.updated_at, '%Y%m%d') AS INT) AS modified_date_sk,
    de_emp.employee_sk,
    de_created.employee_sk AS created_by_employee_sk,
    do.organization_sk,
    djt.job_type_sk,
    e.employee_id,
    e.created_by,
    e.organization_id,
    e.job_type_id,
    e.enquiry_subject,
    e.enquiry_source,
    e.enquiry_status,
    e.enquiry_priority,
    e.origin_port,
    e.origin_city,
    e.origin_country,
    e.destination_port,
    e.destination_city,
    e.destination_country,
    e.cargo_type,
    e.cargo_description,
    e.commodity,
    e.no_of_containers,
    e.container_type,
    e.gross_weight,
    e.volume_cbm,
    e.chargeable_weight,
    e.incoterm,
    EXISTS(SELECT 1 FROM c1s1_billing_crm_dev_starrocks.re_price_sheet ps WHERE ps.enquiry_id = e.enquiry_id) AS is_quoted,
    EXISTS(SELECT 1 FROM c1s1_billing_crm_dev_starrocks.re_price_sheet ps WHERE ps.enquiry_id = e.enquiry_id AND ps.price_sheet_state_id = 3) AS is_won,
    EXISTS(SELECT 1 FROM c1s1_billing_crm_dev_starrocks.re_price_sheet ps WHERE ps.enquiry_id = e.enquiry_id AND ps.price_sheet_state_id = 4) AS is_lost,
    (EXISTS(SELECT 1 FROM c1s1_billing_crm_dev_starrocks.crm_sea_job sj WHERE sj.enquiry_id = e.enquiry_id)
     OR EXISTS(SELECT 1 FROM c1s1_billing_crm_dev_starrocks.crm_air_job aj WHERE aj.enquiry_id = e.enquiry_id)
     OR EXISTS(SELECT 1 FROM c1s1_billing_crm_dev_starrocks.crm_road_job rj WHERE rj.enquiry_id = e.enquiry_id)) AS is_converted_to_job,
    (SELECT MAX(ps.total_sell_price) FROM c1s1_billing_crm_dev_starrocks.re_price_sheet ps WHERE ps.enquiry_id = e.enquiry_id) AS quoted_value,
    COALESCE(e.status_id = 1, TRUE) AS is_active,
    e.created_at AS source_created_at,
    e.updated_at AS source_updated_at,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.crm_enquiry e
LEFT JOIN c1s1_billing_analytics.dim_employee de_emp
    ON e.employee_id = de_emp.employee_id
    AND e.account_id = de_emp.account_id
    AND e.workspace_id = de_emp.workspace_id
    AND e.control_unit_id = de_emp.control_unit_id
LEFT JOIN c1s1_billing_analytics.dim_employee de_created
    ON e.created_by = de_created.account_user_id
    AND e.account_id = de_created.account_id
    AND e.workspace_id = de_created.workspace_id
    AND e.control_unit_id = de_created.control_unit_id
LEFT JOIN c1s1_billing_analytics.dim_organization do
    ON e.organization_id = do.organization_id
    AND e.account_id = do.account_id
    AND e.workspace_id = do.workspace_id
    AND e.control_unit_id = do.control_unit_id
LEFT JOIN c1s1_billing_analytics.dim_job_type djt
    ON e.job_type_id = djt.job_type_id;

-- Verify
SELECT COUNT(*) FROM c1s1_billing_analytics.fact_enquiry;


-- ----------------------------------------------------------------------------
-- 10. Load fact_job (UNION of crm_sea_job, crm_air_job, crm_road_job)
-- ----------------------------------------------------------------------------
INSERT INTO c1s1_billing_analytics.fact_job (
    account_id,
    workspace_id,
    control_unit_id,
    job_sk,
    job_id,
    job_number,
    created_date_sk,
    booking_date_sk,
    etd_date_sk,
    eta_date_sk,
    enquiry_sk,
    job_type_sk,
    employee_sk,
    organization_sk,
    enquiry_id,
    job_type_id,
    employee_id,
    organization_id,
    job_mode,
    job_direction,
    service_type,
    origin_port,
    destination_port,
    cargo_description,
    commodity,
    no_of_containers,
    gross_weight,
    volume_cbm,
    vessel_name,
    voyage_number,
    flight_number,
    truck_number,
    master_bl_number,
    house_bl_number,
    booking_date,
    etd,
    eta,
    incoterm,
    job_status,
    is_completed,
    source_created_at,
    source_updated_at,
    created_at
)
-- Sea Jobs
SELECT
    sj.account_id,
    sj.workspace_id,
    sj.control_unit_id,
    ROW_NUMBER() OVER (ORDER BY sj.job_id) AS job_sk,
    sj.job_id,
    sj.job_number,
    CAST(DATE_FORMAT(sj.created_at, '%Y%m%d') AS INT) AS created_date_sk,
    CAST(DATE_FORMAT(sj.booking_date, '%Y%m%d') AS INT) AS booking_date_sk,
    CAST(DATE_FORMAT(sj.etd, '%Y%m%d') AS INT) AS etd_date_sk,
    CAST(DATE_FORMAT(sj.eta, '%Y%m%d') AS INT) AS eta_date_sk,
    fe.enquiry_sk,
    djt.job_type_sk,
    de.employee_sk,
    do.organization_sk,
    sj.enquiry_id,
    sj.job_type_id,
    sj.employee_id,
    sj.organization_id,
    'Sea' AS job_mode,
    CASE
        WHEN djt.direction IS NOT NULL THEN djt.direction
        ELSE 'Unknown'
    END AS job_direction,
    sj.service_type,
    sj.origin_port,
    sj.destination_port,
    sj.cargo_description,
    sj.commodity,
    sj.no_of_containers,
    sj.gross_weight,
    sj.volume_cbm,
    sj.vessel_name,
    sj.voyage_number,
    NULL AS flight_number,
    NULL AS truck_number,
    sj.master_bl_number,
    sj.house_bl_number,
    sj.booking_date,
    sj.etd,
    sj.eta,
    sj.incoterm,
    sj.job_status,
    sj.is_completed,
    sj.created_at AS source_created_at,
    sj.updated_at AS source_updated_at,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.crm_sea_job sj
LEFT JOIN c1s1_billing_analytics.fact_enquiry fe
    ON sj.enquiry_id = fe.enquiry_id
LEFT JOIN c1s1_billing_analytics.dim_job_type djt
    ON sj.job_type_id = djt.job_type_id
LEFT JOIN c1s1_billing_analytics.dim_employee de
    ON sj.employee_id = de.employee_id
    AND sj.account_id = de.account_id
LEFT JOIN c1s1_billing_analytics.dim_organization do
    ON sj.organization_id = do.organization_id
    AND sj.account_id = do.account_id

UNION ALL

-- Air Jobs
SELECT
    aj.account_id,
    aj.workspace_id,
    aj.control_unit_id,
    ROW_NUMBER() OVER (ORDER BY aj.job_id) + (SELECT COUNT(*) FROM c1s1_billing_crm_dev_starrocks.crm_sea_job) AS job_sk,
    aj.job_id,
    aj.job_number,
    CAST(DATE_FORMAT(aj.created_at, '%Y%m%d') AS INT) AS created_date_sk,
    CAST(DATE_FORMAT(aj.booking_date, '%Y%m%d') AS INT) AS booking_date_sk,
    CAST(DATE_FORMAT(aj.etd, '%Y%m%d') AS INT) AS etd_date_sk,
    CAST(DATE_FORMAT(aj.eta, '%Y%m%d') AS INT) AS eta_date_sk,
    fe.enquiry_sk,
    djt.job_type_sk,
    de.employee_sk,
    do.organization_sk,
    aj.enquiry_id,
    aj.job_type_id,
    aj.employee_id,
    aj.organization_id,
    'Air' AS job_mode,
    CASE
        WHEN djt.direction IS NOT NULL THEN djt.direction
        ELSE 'Unknown'
    END AS job_direction,
    aj.service_type,
    aj.origin_port,
    aj.destination_port,
    aj.cargo_description,
    aj.commodity,
    0 AS no_of_containers,
    aj.gross_weight,
    aj.volume_cbm,
    NULL AS vessel_name,
    NULL AS voyage_number,
    aj.flight_number,
    NULL AS truck_number,
    aj.mawb_number AS master_bl_number,
    aj.hawb_number AS house_bl_number,
    aj.booking_date,
    aj.etd,
    aj.eta,
    aj.incoterm,
    aj.job_status,
    aj.is_completed,
    aj.created_at AS source_created_at,
    aj.updated_at AS source_updated_at,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.crm_air_job aj
LEFT JOIN c1s1_billing_analytics.fact_enquiry fe
    ON aj.enquiry_id = fe.enquiry_id
LEFT JOIN c1s1_billing_analytics.dim_job_type djt
    ON aj.job_type_id = djt.job_type_id
LEFT JOIN c1s1_billing_analytics.dim_employee de
    ON aj.employee_id = de.employee_id
    AND aj.account_id = de.account_id
LEFT JOIN c1s1_billing_analytics.dim_organization do
    ON aj.organization_id = do.organization_id
    AND aj.account_id = do.account_id

UNION ALL

-- Road Jobs
SELECT
    rj.account_id,
    rj.workspace_id,
    rj.control_unit_id,
    ROW_NUMBER() OVER (ORDER BY rj.job_id) +
        (SELECT COUNT(*) FROM c1s1_billing_crm_dev_starrocks.crm_sea_job) +
        (SELECT COUNT(*) FROM c1s1_billing_crm_dev_starrocks.crm_air_job) AS job_sk,
    rj.job_id,
    rj.job_number,
    CAST(DATE_FORMAT(rj.created_at, '%Y%m%d') AS INT) AS created_date_sk,
    CAST(DATE_FORMAT(rj.booking_date, '%Y%m%d') AS INT) AS booking_date_sk,
    NULL AS etd_date_sk,
    NULL AS eta_date_sk,
    fe.enquiry_sk,
    djt.job_type_sk,
    de.employee_sk,
    do.organization_sk,
    rj.enquiry_id,
    rj.job_type_id,
    rj.employee_id,
    rj.organization_id,
    'Road' AS job_mode,
    CASE
        WHEN djt.direction IS NOT NULL THEN djt.direction
        ELSE 'Unknown'
    END AS job_direction,
    rj.service_type,
    rj.origin_location AS origin_port,
    rj.destination_location AS destination_port,
    rj.cargo_description,
    rj.commodity,
    0 AS no_of_containers,
    rj.gross_weight,
    rj.volume_cbm,
    NULL AS vessel_name,
    NULL AS voyage_number,
    NULL AS flight_number,
    rj.truck_number,
    NULL AS master_bl_number,
    NULL AS house_bl_number,
    rj.booking_date,
    NULL AS etd,
    NULL AS eta,
    rj.incoterm,
    rj.job_status,
    rj.is_completed,
    rj.created_at AS source_created_at,
    rj.updated_at AS source_updated_at,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.crm_road_job rj
LEFT JOIN c1s1_billing_analytics.fact_enquiry fe
    ON rj.enquiry_id = fe.enquiry_id
LEFT JOIN c1s1_billing_analytics.dim_job_type djt
    ON rj.job_type_id = djt.job_type_id
LEFT JOIN c1s1_billing_analytics.dim_employee de
    ON rj.employee_id = de.employee_id
    AND rj.account_id = de.account_id
LEFT JOIN c1s1_billing_analytics.dim_organization do
    ON rj.organization_id = do.organization_id
    AND rj.account_id = do.account_id;

-- Verify
SELECT job_mode, COUNT(*) AS job_count
FROM c1s1_billing_analytics.fact_job
GROUP BY job_mode;


-- ============================================================================
-- Continue with remaining fact tables in next script...
-- ============================================================================
