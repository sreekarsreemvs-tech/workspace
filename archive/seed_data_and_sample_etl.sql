-- ============================================================================
-- SEED DATA AND SAMPLE DATA FOR c1s1_billing_analytics
-- ============================================================================
-- Purpose: Populate reference/master data tables
-- Run after creating tables from complete_starrocks_schema.sql
-- ============================================================================

USE c1s1_billing_analytics;

-- ============================================================================
-- 1. POPULATE dim_job_type (9 freight modes)
-- ============================================================================

INSERT INTO dim_job_type (
    job_type_sk, job_type_id, job_type_name, job_type_code,
    job_category, direction,
    is_freight, is_value_added_service,
    category_sort_order, type_sort_order, display_color,
    is_active, created_at
) VALUES
-- Sea Freight (3 types)
(1, 1, 'Sea Import', 'SEA_IMP', 'Sea', 'Import', TRUE, FALSE, 1, 1, '#1E88E5', TRUE, NOW()),
(2, 2, 'Sea Export', 'SEA_EXP', 'Sea', 'Export', TRUE, FALSE, 1, 2, '#1565C0', TRUE, NOW()),
(3, 3, 'Sea Cross Trade', 'SEA_CT', 'Sea', 'Cross Trade', TRUE, FALSE, 1, 3, '#0D47A1', TRUE, NOW()),

-- Air Freight (3 types)
(4, 4, 'Air Import', 'AIR_IMP', 'Air', 'Import', TRUE, FALSE, 2, 1, '#43A047', TRUE, NOW()),
(5, 5, 'Air Export', 'AIR_EXP', 'Air', 'Export', TRUE, FALSE, 2, 2, '#2E7D32', TRUE, NOW()),
(6, 6, 'Air Cross Trade', 'AIR_CT', 'Air', 'Cross Trade', TRUE, FALSE, 2, 3, '#1B5E20', TRUE, NOW()),

-- Road/Land Freight (3 types)
(7, 7, 'Road Import', 'ROAD_IMP', 'Land', 'Import', TRUE, FALSE, 3, 1, '#FB8C00', TRUE, NOW()),
(8, 8, 'Road Export', 'ROAD_EXP', 'Land', 'Export', TRUE, FALSE, 3, 2, '#EF6C00', TRUE, NOW()),
(9, 9, 'Road Cross Trade', 'ROAD_CT', 'Land', 'Cross Trade', TRUE, FALSE, 3, 3, '#E65100', TRUE, NOW());

-- Verify
SELECT * FROM dim_job_type ORDER BY category_sort_order, type_sort_order;


-- ============================================================================
-- 2. POPULATE dim_date (2 years: 2025-2026)
-- ============================================================================
-- This generates 730 rows for date dimension

DELIMITER $$

CREATE PROCEDURE populate_dim_date(start_date DATE, end_date DATE)
BEGIN
    DECLARE current_date DATE;
    DECLARE date_key INT;

    SET current_date = start_date;

    WHILE current_date <= end_date DO
        SET date_key = DATE_FORMAT(current_date, '%Y%m%d');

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
        ) VALUES (
            date_key,
            current_date,
            DAYOFWEEK(current_date),
            DAYNAME(current_date),
            DAY(current_date),
            DAYOFYEAR(current_date),
            CASE WHEN DAYOFWEEK(current_date) IN (1, 7) THEN TRUE ELSE FALSE END,
            CASE WHEN DAYOFWEEK(current_date) NOT IN (1, 7) THEN TRUE ELSE FALSE END,
            WEEK(current_date, 3),
            DATE_SUB(current_date, INTERVAL DAYOFWEEK(current_date) - 1 DAY),
            DATE_ADD(current_date, INTERVAL 7 - DAYOFWEEK(current_date) DAY),
            CONCAT(YEAR(current_date), '-W', LPAD(WEEK(current_date, 3), 2, '0')),
            MONTH(current_date),
            MONTHNAME(current_date),
            DATE_FORMAT(current_date, '%b'),
            DATE_FORMAT(current_date, '%Y-%m'),
            QUARTER(current_date),
            CONCAT('Q', QUARTER(current_date)),
            CONCAT(YEAR(current_date), '-Q', QUARTER(current_date)),
            YEAR(current_date),
            current_date = CURRENT_DATE,
            YEARWEEK(current_date, 3) = YEARWEEK(CURRENT_DATE, 3),
            DATE_FORMAT(current_date, '%Y%m') = DATE_FORMAT(CURRENT_DATE, '%Y%m'),
            CONCAT(YEAR(current_date), '-Q', QUARTER(current_date)) = CONCAT(YEAR(CURRENT_DATE), '-Q', QUARTER(CURRENT_DATE)),
            YEAR(current_date) = YEAR(CURRENT_DATE),
            DATEDIFF(current_date, CURRENT_DATE)
        );

        SET current_date = DATE_ADD(current_date, INTERVAL 1 DAY);
    END WHILE;
END$$

DELIMITER ;

-- Execute the procedure to populate 2 years
CALL populate_dim_date('2025-01-01', '2026-12-31');

-- Verify
SELECT COUNT(*) AS total_dates FROM dim_date;
SELECT * FROM dim_date WHERE is_current_day = TRUE;


-- ============================================================================
-- 3. SAMPLE dim_sales_activity_type
-- ============================================================================

INSERT INTO dim_sales_activity_type (
    account_id, workspace_id, control_unit_id,
    activity_type_sk, activity_type_id,
    activity_type_name, activity_type_code,
    activity_category, activity_subcategory,
    is_billable, requires_follow_up,
    default_duration_minutes, sort_order, display_color, display_icon,
    is_active, created_at
) VALUES
-- Sample activity types (adjust tenant IDs as needed)
('default', 'default', 'default', 1, 1, 'Phone Call', 'CALL', 'Communication', 'Outbound', FALSE, TRUE, 15, 1, '#2196F3', 'phone', TRUE, NOW()),
('default', 'default', 'default', 2, 2, 'Email', 'EMAIL', 'Communication', 'Outbound', FALSE, FALSE, 5, 2, '#4CAF50', 'email', TRUE, NOW()),
('default', 'default', 'default', 3, 3, 'Meeting', 'MEETING', 'Engagement', 'Face-to-Face', FALSE, TRUE, 60, 3, '#FF9800', 'meeting', TRUE, NOW()),
('default', 'default', 'default', 4, 4, 'Site Visit', 'VISIT', 'Engagement', 'On-site', TRUE, TRUE, 120, 4, '#9C27B0', 'location', TRUE, NOW()),
('default', 'default', 'default', 5, 5, 'Quotation Sent', 'QUOTE', 'Sales', 'Proposal', FALSE, TRUE, 10, 5, '#F44336', 'document', TRUE, NOW()),
('default', 'default', 'default', 6, 6, 'Follow Up', 'FOLLOWUP', 'Sales', 'Follow-up', FALSE, TRUE, 15, 6, '#00BCD4', 'refresh', TRUE, NOW()),
('default', 'default', 'default', 7, 7, 'Demo/Presentation', 'DEMO', 'Engagement', 'Presentation', FALSE, TRUE, 45, 7, '#3F51B5', 'present', TRUE, NOW()),
('default', 'default', 'default', 8, 8, 'Contract Negotiation', 'NEGOTIATE', 'Sales', 'Closing', FALSE, TRUE, 90, 8, '#E91E63', 'handshake', TRUE, NOW());

-- Verify
SELECT * FROM dim_sales_activity_type ORDER BY sort_order;


-- ============================================================================
-- 4. SAMPLE EMPLOYEES (Replace with real data from MySQL)
-- ============================================================================

-- Sample employee data (replace tenant IDs with actual values)
INSERT INTO dim_employee (
    account_id, workspace_id, control_unit_id, employee_sk,
    employee_id, account_user_id, employee_code,
    employee_name, first_name, last_name, email,
    date_of_joining,
    department_id, department_name,
    designation_id, designation_name,
    budget_target, actual_target,
    sea_import_target, sea_export_target, air_import_target, air_export_target,
    is_active, created_at
) VALUES
('acc-001', 'ws-001', 'cu-001', 1, 'emp-001', 'user-001', 'EMP001',
 'John Smith', 'John', 'Smith', 'john.smith@company.com',
 '2024-01-01',
 'dept-001', 'Sales',
 'desig-001', 'Sales Manager',
 1000000.00, 800000.00,
 5, 5, 3, 3,
 TRUE, NOW()),

('acc-001', 'ws-001', 'cu-001', 2, 'emp-002', 'user-002', 'EMP002',
 'Sarah Johnson', 'Sarah', 'Johnson', 'sarah.johnson@company.com',
 '2024-02-01',
 'dept-001', 'Sales',
 'desig-002', 'Sales Executive',
 750000.00, 600000.00,
 4, 4, 2, 2,
 TRUE, NOW()),

('acc-001', 'ws-001', 'cu-001', 3, 'emp-003', 'user-003', 'EMP003',
 'Michael Chen', 'Michael', 'Chen', 'michael.chen@company.com',
 '2024-03-01',
 'dept-002', 'Operations',
 'desig-003', 'Operations Manager',
 0, 0,
 0, 0, 0, 0,
 TRUE, NOW());

-- Verify
SELECT employee_sk, employee_name, designation_name, department_name, budget_target
FROM dim_employee
ORDER BY employee_sk;


-- ============================================================================
-- 5. SAMPLE ORGANIZATIONS/CUSTOMERS
-- ============================================================================

INSERT INTO dim_organization (
    account_id, workspace_id, control_unit_id, organization_sk,
    organization_id, organization_name, organization_code,
    organization_type, is_customer, is_vendor,
    primary_contact_name, primary_email, primary_phone,
    city, country,
    industry, customer_tier,
    credit_limit, payment_terms_days,
    is_active, created_at
) VALUES
('acc-001', 'ws-001', 'cu-001', 1, 'org-001', 'ABC Trading Co.', 'ABC001',
 'Corporate', TRUE, FALSE,
 'David Lee', 'david@abctrading.com', '+1-555-0101',
 'New York', 'USA',
 'Import/Export', 'Gold',
 500000.00, 30,
 TRUE, NOW()),

('acc-001', 'ws-001', 'cu-001', 2, 'org-002', 'Global Logistics Ltd.', 'GLO001',
 'Corporate', TRUE, TRUE,
 'Emma Wilson', 'emma@globallogistics.com', '+44-20-1234-5678',
 'London', 'UK',
 'Logistics', 'Platinum',
 1000000.00, 45,
 TRUE, NOW()),

('acc-001', 'ws-001', 'cu-001', 3, 'org-003', 'Pacific Shipping Inc.', 'PAC001',
 'Corporate', TRUE, FALSE,
 'Robert Kim', 'robert@pacificship.com', '+81-3-1234-5678',
 'Tokyo', 'Japan',
 'Shipping', 'Silver',
 250000.00, 30,
 TRUE, NOW());

-- Verify
SELECT organization_sk, organization_name, customer_tier, credit_limit
FROM dim_organization
ORDER BY organization_sk;


-- ============================================================================
-- 6. VERIFICATION QUERIES
-- ============================================================================

-- Check all dimensions are populated
SELECT 'dim_date' AS table_name, COUNT(*) AS row_count FROM dim_date
UNION ALL
SELECT 'dim_job_type', COUNT(*) FROM dim_job_type
UNION ALL
SELECT 'dim_employee', COUNT(*) FROM dim_employee
UNION ALL
SELECT 'dim_organization', COUNT(*) FROM dim_organization
UNION ALL
SELECT 'dim_sales_activity_type', COUNT(*) FROM dim_sales_activity_type;


-- ============================================================================
-- 7. SAMPLE FACT DATA (for testing queries)
-- ============================================================================

-- Sample enquiries
INSERT INTO fact_enquiry (
    account_id, workspace_id, control_unit_id,
    enquiry_sk, enquiry_id, enquiry_number,
    created_date_sk, employee_sk, organization_sk, job_type_sk,
    employee_id, organization_id, job_type_id,
    enquiry_subject, origin_port, destination_port,
    cargo_description, no_of_containers, gross_weight,
    is_quoted, is_won, quoted_value,
    source_created_at, created_at
) VALUES
('acc-001', 'ws-001', 'cu-001',
 1, 'enq-001', 'ENQ-2025-001',
 20250115, 1, 1, 1,
 'emp-001', 'org-001', 1,
 'Sea Import - Electronics from China', 'Shanghai', 'Los Angeles',
 'Consumer Electronics', 2, 15000.00,
 TRUE, TRUE, 5500.00,
 '2025-01-15 10:30:00', NOW()),

('acc-001', 'ws-001', 'cu-001',
 2, 'enq-002', 'ENQ-2025-002',
 20250116, 2, 2, 4,
 'emp-002', 'org-002', 4,
 'Air Import - Medical Supplies', 'Frankfurt', 'New York',
 'Pharmaceutical Products', 0, 500.00,
 TRUE, FALSE, 8000.00,
 '2025-01-16 14:20:00', NOW()),

('acc-001', 'ws-001', 'cu-001',
 3, 'enq-003', 'ENQ-2025-003',
 20250117, 1, 3, 2,
 'emp-001', 'org-003', 2,
 'Sea Export - Automotive Parts to Japan', 'Los Angeles', 'Tokyo',
 'Auto Parts', 1, 8000.00,
 FALSE, FALSE, 0,
 '2025-01-17 09:45:00', NOW());

-- Verify
SELECT
    e.enquiry_number,
    emp.employee_name,
    org.organization_name,
    jt.job_type_name,
    e.enquiry_subject,
    e.is_quoted,
    e.is_won,
    e.quoted_value
FROM fact_enquiry e
INNER JOIN dim_employee emp ON e.employee_sk = emp.employee_sk
INNER JOIN dim_organization org ON e.organization_sk = org.organization_sk
INNER JOIN dim_job_type jt ON e.job_type_sk = jt.job_type_sk
ORDER BY e.created_date_sk DESC;


-- ============================================================================
-- 8. SAMPLE DAILY FACTS (for testing)
-- ============================================================================

INSERT INTO fact_employee_daily (
    account_id, workspace_id, control_unit_id,
    date_sk, employee_sk,
    total_enquiries, quoted_count, won_count, lost_count,
    total_revenue, gross_profit,
    created_at
) VALUES
-- Employee 1 - January 15, 2025
('acc-001', 'ws-001', 'cu-001', 20250115, 1, 5, 3, 2, 0, 25000.00, 5000.00, NOW()),
('acc-001', 'ws-001', 'cu-001', 20250116, 1, 6, 4, 2, 1, 28000.00, 5600.00, NOW()),

-- Employee 2 - January 15, 2025
('acc-001', 'ws-001', 'cu-001', 20250115, 2, 3, 2, 1, 0, 15000.00, 3000.00, NOW()),
('acc-001', 'ws-001', 'cu-001', 20250116, 2, 4, 3, 1, 1, 18000.00, 3600.00, NOW());

-- Verify
SELECT
    d.full_date,
    e.employee_name,
    fed.total_enquiries,
    fed.quoted_count,
    fed.won_count,
    fed.total_revenue,
    fed.gross_profit
FROM fact_employee_daily fed
INNER JOIN dim_employee e ON fed.employee_sk = e.employee_sk
INNER JOIN dim_date d ON fed.date_sk = d.date_sk
ORDER BY d.full_date DESC, e.employee_name;


-- ============================================================================
-- 9. SAMPLE JOB TYPE DAILY FACTS
-- ============================================================================

INSERT INTO fact_employee_job_type_daily (
    account_id, workspace_id, control_unit_id,
    date_sk, employee_sk, job_type_sk,
    enquiry_count, won_count, revenue,
    created_at
) VALUES
-- Employee 1, Sea Import, Jan 15
('acc-001', 'ws-001', 'cu-001', 20250115, 1, 1, 2, 1, 12000.00, NOW()),
-- Employee 1, Air Import, Jan 15
('acc-001', 'ws-001', 'cu-001', 20250115, 1, 4, 1, 1, 8000.00, NOW()),
-- Employee 2, Sea Export, Jan 15
('acc-001', 'ws-001', 'cu-001', 20250115, 2, 2, 2, 1, 10000.00, NOW());

-- Verify
SELECT
    d.full_date,
    e.employee_name,
    jt.job_type_name,
    fejt.enquiry_count,
    fejt.won_count,
    fejt.revenue
FROM fact_employee_job_type_daily fejt
INNER JOIN dim_employee e ON fejt.employee_sk = e.employee_sk
INNER JOIN dim_job_type jt ON fejt.job_type_sk = jt.job_type_sk
INNER JOIN dim_date d ON fejt.date_sk = d.date_sk
ORDER BY d.full_date DESC, e.employee_name, jt.job_type_name;


-- ============================================================================
-- 10. FINAL VERIFICATION - TABLE SUMMARY
-- ============================================================================

SELECT
    TABLE_NAME,
    TABLE_ROWS,
    ROUND(DATA_LENGTH / 1024 / 1024, 2) AS size_mb,
    TABLE_COMMENT
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = 'c1s1_billing_analytics'
  AND TABLE_TYPE = 'BASE TABLE'
ORDER BY
    CASE
        WHEN TABLE_NAME LIKE 'dim_%' THEN 1
        WHEN TABLE_NAME LIKE 'fact_%' THEN 2
        ELSE 3
    END,
    TABLE_NAME;

-- ============================================================================
-- END OF SEED DATA SCRIPT
-- ============================================================================
-- Next Steps:
-- 1. Build Python ETL scripts to load real data from MySQL
-- 2. Create materialized views for dashboard queries
-- 3. Set up daily ETL jobs in cron
-- 4. Monitor data freshness and query performance
-- ============================================================================
