-- ============================================================================
-- ETL SCRIPTS PART 2: Remaining Fact Tables
-- ============================================================================
-- Continues from etl_load_from_source_to_analytics.sql
-- ============================================================================

USE c1s1_billing_analytics;

-- ----------------------------------------------------------------------------
-- 11. Load fact_invoice (from invoice)
-- ----------------------------------------------------------------------------
INSERT INTO fact_invoice (
    account_id,
    workspace_id,
    control_unit_id,
    invoice_sk,
    invoice_id,
    invoice_number,
    invoice_date_sk,
    due_date_sk,
    payment_date_sk,
    created_date_sk,
    job_sk,
    organization_sk,
    employee_sk,
    job_type_sk,
    job_id,
    organization_id,
    employee_id,
    job_type_id,
    invoice_type,
    invoice_category,
    subtotal,
    tax_amount,
    discount_amount,
    adjustment_amount,
    grand_total,
    currency_code,
    exchange_rate,
    paid_amount,
    outstanding_amount,
    payment_status,
    payment_terms_days,
    invoice_status,
    is_paid,
    is_overdue,
    is_cancelled,
    reference_number,
    purchase_order_number,
    notes,
    source_created_at,
    source_updated_at,
    created_at
)
SELECT
    i.account_id,
    i.workspace_id,
    i.control_unit_id,
    ROW_NUMBER() OVER (PARTITION BY i.account_id, i.workspace_id, i.control_unit_id ORDER BY i.invoice_id) AS invoice_sk,
    i.invoice_id,
    i.invoice_number,
    CAST(DATE_FORMAT(i.invoice_date, '%Y%m%d') AS INT) AS invoice_date_sk,
    CAST(DATE_FORMAT(i.due_date, '%Y%m%d') AS INT) AS due_date_sk,
    CAST(DATE_FORMAT(i.payment_date, '%Y%m%d') AS INT) AS payment_date_sk,
    CAST(DATE_FORMAT(i.created_at, '%Y%m%d') AS INT) AS created_date_sk,
    fj.job_sk,
    do.organization_sk,
    de.employee_sk,
    fj.job_type_sk,
    i.job_id,
    i.organization_id,
    i.employee_id,
    fj.job_type_id,
    i.invoice_type,
    i.invoice_category,
    i.subtotal,
    i.tax_amount,
    i.discount_amount,
    i.adjustment_amount,
    i.grand_total,
    i.currency_code,
    COALESCE(i.exchange_rate, 1.0) AS exchange_rate,
    COALESCE(i.paid_amount, 0) AS paid_amount,
    COALESCE(i.grand_total - i.paid_amount, i.grand_total) AS outstanding_amount,
    i.payment_status,
    i.payment_terms_days,
    i.invoice_status,
    (i.paid_amount >= i.grand_total) AS is_paid,
    (CURRENT_DATE > i.due_date AND (i.grand_total - COALESCE(i.paid_amount, 0)) > 0) AS is_overdue,
    (i.invoice_status = 'Cancelled') AS is_cancelled,
    i.reference_number,
    i.purchase_order_number,
    i.notes,
    i.created_at AS source_created_at,
    i.updated_at AS source_updated_at,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.invoice i
LEFT JOIN c1s1_billing_analytics.fact_job fj
    ON i.job_id = fj.job_id
    AND i.account_id = fj.account_id
LEFT JOIN c1s1_billing_analytics.dim_organization do
    ON i.organization_id = do.organization_id
    AND i.account_id = do.account_id
LEFT JOIN c1s1_billing_analytics.dim_employee de
    ON i.employee_id = de.employee_id
    AND i.account_id = de.account_id;

-- Verify
SELECT COUNT(*) AS total_invoices,
       SUM(grand_total) AS total_invoice_amount,
       SUM(paid_amount) AS total_paid,
       SUM(outstanding_amount) AS total_outstanding
FROM fact_invoice;


-- ----------------------------------------------------------------------------
-- 12. Load fact_purchase_invoice (from purchase_invoice)
-- ----------------------------------------------------------------------------
INSERT INTO fact_purchase_invoice (
    account_id,
    workspace_id,
    control_unit_id,
    purchase_invoice_sk,
    purchase_invoice_id,
    purchase_invoice_number,
    invoice_date_sk,
    due_date_sk,
    payment_date_sk,
    created_date_sk,
    job_sk,
    vendor_org_sk,
    employee_sk,
    job_type_sk,
    job_id,
    vendor_id,
    employee_id,
    job_type_id,
    invoice_type,
    cost_category,
    subtotal,
    tax_amount,
    discount_amount,
    adjustment_amount,
    grand_total,
    currency_code,
    exchange_rate,
    paid_amount,
    outstanding_amount,
    payment_status,
    payment_terms_days,
    invoice_status,
    is_paid,
    is_overdue,
    is_cancelled,
    vendor_invoice_number,
    purchase_order_number,
    notes,
    source_created_at,
    source_updated_at,
    created_at
)
SELECT
    pi.account_id,
    pi.workspace_id,
    pi.control_unit_id,
    ROW_NUMBER() OVER (PARTITION BY pi.account_id, pi.workspace_id, pi.control_unit_id ORDER BY pi.purchase_invoice_id) AS purchase_invoice_sk,
    pi.purchase_invoice_id,
    pi.purchase_invoice_number,
    CAST(DATE_FORMAT(pi.invoice_date, '%Y%m%d') AS INT) AS invoice_date_sk,
    CAST(DATE_FORMAT(pi.due_date, '%Y%m%d') AS INT) AS due_date_sk,
    CAST(DATE_FORMAT(pi.payment_date, '%Y%m%d') AS INT) AS payment_date_sk,
    CAST(DATE_FORMAT(pi.created_at, '%Y%m%d') AS INT) AS created_date_sk,
    fj.job_sk,
    do.organization_sk AS vendor_org_sk,
    de.employee_sk,
    fj.job_type_sk,
    pi.job_id,
    pi.vendor_id,
    pi.employee_id,
    fj.job_type_id,
    pi.invoice_type,
    pi.cost_category,
    pi.subtotal,
    pi.tax_amount,
    pi.discount_amount,
    pi.adjustment_amount,
    pi.grand_total,
    pi.currency_code,
    COALESCE(pi.exchange_rate, 1.0) AS exchange_rate,
    COALESCE(pi.paid_amount, 0) AS paid_amount,
    COALESCE(pi.grand_total - pi.paid_amount, pi.grand_total) AS outstanding_amount,
    pi.payment_status,
    pi.payment_terms_days,
    pi.invoice_status,
    (pi.paid_amount >= pi.grand_total) AS is_paid,
    (CURRENT_DATE > pi.due_date AND (pi.grand_total - COALESCE(pi.paid_amount, 0)) > 0) AS is_overdue,
    (pi.invoice_status = 'Cancelled') AS is_cancelled,
    pi.vendor_invoice_number,
    pi.purchase_order_number,
    pi.notes,
    pi.created_at AS source_created_at,
    pi.updated_at AS source_updated_at,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.purchase_invoice pi
LEFT JOIN c1s1_billing_analytics.fact_job fj
    ON pi.job_id = fj.job_id
    AND pi.account_id = fj.account_id
LEFT JOIN c1s1_billing_analytics.dim_organization do
    ON pi.vendor_id = do.organization_id
    AND pi.account_id = do.account_id
LEFT JOIN c1s1_billing_analytics.dim_employee de
    ON pi.employee_id = de.employee_id
    AND pi.account_id = de.account_id;

-- Verify
SELECT COUNT(*) AS total_purchase_invoices,
       SUM(grand_total) AS total_cost,
       SUM(paid_amount) AS total_paid,
       SUM(outstanding_amount) AS total_outstanding
FROM fact_purchase_invoice;


-- ----------------------------------------------------------------------------
-- 13. Load fact_price_sheet (from re_price_sheet)
-- ----------------------------------------------------------------------------
INSERT INTO fact_price_sheet (
    account_id,
    workspace_id,
    control_unit_id,
    price_sheet_sk,
    price_sheet_id,
    price_sheet_number,
    created_date_sk,
    quoted_date_sk,
    enquiry_sk,
    employee_sk,
    organization_sk,
    job_type_sk,
    enquiry_id,
    employee_id,
    organization_id,
    job_type_id,
    price_sheet_state,
    price_sheet_version,
    total_sell_price,
    total_buy_price,
    estimated_profit,
    profit_margin_percent,
    currency_code,
    valid_from_date,
    valid_to_date,
    validity_days,
    is_quoted,
    is_won,
    is_lost,
    is_expired,
    win_probability,
    loss_reason,
    competitor_name,
    notes,
    source_created_at,
    source_updated_at,
    created_at
)
SELECT
    ps.account_id,
    ps.workspace_id,
    ps.control_unit_id,
    ROW_NUMBER() OVER (PARTITION BY ps.account_id, ps.workspace_id, ps.control_unit_id ORDER BY ps.price_sheet_id) AS price_sheet_sk,
    ps.price_sheet_id,
    ps.price_sheet_number,
    CAST(DATE_FORMAT(ps.created_at, '%Y%m%d') AS INT) AS created_date_sk,
    CAST(DATE_FORMAT(ps.quoted_date, '%Y%m%d') AS INT) AS quoted_date_sk,
    fe.enquiry_sk,
    de.employee_sk,
    do.organization_sk,
    djt.job_type_sk,
    ps.enquiry_id,
    ps.employee_id,
    fe.organization_id,
    fe.job_type_id,
    ps.price_sheet_state,
    ps.price_sheet_version,
    ps.total_sell_price,
    ps.total_buy_price,
    (ps.total_sell_price - ps.total_buy_price) AS estimated_profit,
    CASE
        WHEN ps.total_sell_price > 0 THEN ((ps.total_sell_price - ps.total_buy_price) / ps.total_sell_price * 100)
        ELSE 0
    END AS profit_margin_percent,
    ps.currency_code,
    ps.valid_from_date,
    ps.valid_to_date,
    DATEDIFF(ps.valid_to_date, ps.valid_from_date) AS validity_days,
    (ps.price_sheet_state_id IN (2, 3, 4)) AS is_quoted,
    (ps.price_sheet_state_id = 3) AS is_won,
    (ps.price_sheet_state_id = 4) AS is_lost,
    (CURRENT_DATE > ps.valid_to_date) AS is_expired,
    ps.win_probability,
    ps.loss_reason,
    ps.competitor_name,
    ps.notes,
    ps.created_at AS source_created_at,
    ps.updated_at AS source_updated_at,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.re_price_sheet ps
INNER JOIN c1s1_billing_analytics.fact_enquiry fe
    ON ps.enquiry_id = fe.enquiry_id
    AND ps.account_id = fe.account_id
LEFT JOIN c1s1_billing_analytics.dim_employee de
    ON ps.employee_id = de.employee_id
    AND ps.account_id = de.account_id
LEFT JOIN c1s1_billing_analytics.dim_organization do
    ON fe.organization_id = do.organization_id
    AND fe.account_id = do.account_id
LEFT JOIN c1s1_billing_analytics.dim_job_type djt
    ON fe.job_type_id = djt.job_type_id;

-- Verify
SELECT price_sheet_state,
       COUNT(*) AS count,
       SUM(total_sell_price) AS total_quoted_value,
       AVG(profit_margin_percent) AS avg_margin
FROM fact_price_sheet
GROUP BY price_sheet_state;


-- ----------------------------------------------------------------------------
-- 14. Load fact_sales_activity (from crm_sales_activity)
-- ----------------------------------------------------------------------------
INSERT INTO fact_sales_activity (
    account_id,
    workspace_id,
    control_unit_id,
    activity_sk,
    activity_id,
    activity_date_sk,
    created_date_sk,
    completed_date_sk,
    employee_sk,
    activity_type_sk,
    organization_sk,
    enquiry_sk,
    job_sk,
    employee_id,
    activity_type_id,
    organization_id,
    enquiry_id,
    job_id,
    activity_subject,
    activity_description,
    activity_outcome,
    scheduled_start,
    scheduled_end,
    actual_start,
    actual_end,
    duration_minutes,
    activity_status,
    is_completed,
    is_billable,
    completion_percent,
    requires_follow_up,
    follow_up_date,
    notes,
    source_created_at,
    source_updated_at,
    created_at
)
SELECT
    sa.account_id,
    sa.workspace_id,
    sa.control_unit_id,
    ROW_NUMBER() OVER (PARTITION BY sa.account_id, sa.workspace_id, sa.control_unit_id ORDER BY sa.activity_id) AS activity_sk,
    sa.activity_id,
    CAST(DATE_FORMAT(COALESCE(sa.activity_date, sa.created_at), '%Y%m%d') AS INT) AS activity_date_sk,
    CAST(DATE_FORMAT(sa.created_at, '%Y%m%d') AS INT) AS created_date_sk,
    CAST(DATE_FORMAT(sa.completed_date, '%Y%m%d') AS INT) AS completed_date_sk,
    de.employee_sk,
    dat.activity_type_sk,
    do.organization_sk,
    fe.enquiry_sk,
    fj.job_sk,
    sax.account_user_id AS employee_id,
    sa.activity_type_id,
    sa.organization_id,
    sa.enquiry_id,
    sa.job_id,
    sa.activity_subject,
    sa.activity_description,
    sa.activity_outcome,
    sa.scheduled_start,
    sa.scheduled_end,
    sa.actual_start,
    sa.actual_end,
    TIMESTAMPDIFF(MINUTE, sa.actual_start, sa.actual_end) AS duration_minutes,
    sa.activity_status,
    COALESCE(sa.is_completed, FALSE) AS is_completed,
    COALESCE(dat.is_billable, FALSE) AS is_billable,
    COALESCE(sa.completion_percent, 0) AS completion_percent,
    COALESCE(sa.requires_follow_up, FALSE) AS requires_follow_up,
    sa.follow_up_date,
    sa.notes,
    sa.created_at AS source_created_at,
    sa.updated_at AS source_updated_at,
    NOW() AS created_at
FROM c1s1_billing_crm_dev_starrocks.crm_sales_activity sa
LEFT JOIN c1s1_billing_crm_dev_starrocks.crm_sales_activity_user_xref sax
    ON sa.activity_id = sax.activity_id
    AND sa.account_id = sax.account_id
LEFT JOIN c1s1_billing_analytics.dim_employee de
    ON sax.account_user_id = de.account_user_id
    AND sa.account_id = de.account_id
LEFT JOIN c1s1_billing_analytics.dim_sales_activity_type dat
    ON sa.activity_type_id = dat.activity_type_id
    AND sa.account_id = dat.account_id
LEFT JOIN c1s1_billing_analytics.dim_organization do
    ON sa.organization_id = do.organization_id
    AND sa.account_id = do.account_id
LEFT JOIN c1s1_billing_analytics.fact_enquiry fe
    ON sa.enquiry_id = fe.enquiry_id
    AND sa.account_id = fe.account_id
LEFT JOIN c1s1_billing_analytics.fact_job fj
    ON sa.job_id = fj.job_id
    AND sa.account_id = fj.account_id;

-- Verify
SELECT activity_status,
       is_completed,
       COUNT(*) AS activity_count
FROM fact_sales_activity
GROUP BY activity_status, is_completed
ORDER BY activity_status;


-- ----------------------------------------------------------------------------
-- 15. Update fact_job with financial metrics (revenue & cost)
-- ----------------------------------------------------------------------------
UPDATE c1s1_billing_analytics.fact_job fj
SET
    total_revenue = (
        SELECT COALESCE(SUM(grand_total), 0)
        FROM c1s1_billing_analytics.fact_invoice fi
        WHERE fi.job_id = fj.job_id
          AND fi.account_id = fj.account_id
    ),
    total_cost = (
        SELECT COALESCE(SUM(grand_total), 0)
        FROM c1s1_billing_analytics.fact_purchase_invoice fpi
        WHERE fpi.job_id = fj.job_id
          AND fpi.account_id = fj.account_id
    ),
    invoiced_amount = (
        SELECT COALESCE(SUM(grand_total), 0)
        FROM c1s1_billing_analytics.fact_invoice fi
        WHERE fi.job_id = fj.job_id
          AND fi.account_id = fj.account_id
          AND fi.is_cancelled = FALSE
    ),
    paid_amount = (
        SELECT COALESCE(SUM(paid_amount), 0)
        FROM c1s1_billing_analytics.fact_invoice fi
        WHERE fi.job_id = fj.job_id
          AND fi.account_id = fj.account_id
    ),
    is_invoiced = (
        SELECT COUNT(*) > 0
        FROM c1s1_billing_analytics.fact_invoice fi
        WHERE fi.job_id = fj.job_id
          AND fi.account_id = fj.account_id
    );

-- Calculate derived fields
UPDATE c1s1_billing_analytics.fact_job
SET
    gross_profit = total_revenue - total_cost,
    gross_margin_percent = CASE
        WHEN total_revenue > 0 THEN ((total_revenue - total_cost) / total_revenue * 100)
        ELSE 0
    END,
    outstanding_amount = invoiced_amount - paid_amount,
    is_paid = (paid_amount >= invoiced_amount AND invoiced_amount > 0);

-- Verify
SELECT job_mode,
       COUNT(*) AS job_count,
       SUM(total_revenue) AS total_revenue,
       SUM(total_cost) AS total_cost,
       SUM(gross_profit) AS total_profit,
       AVG(gross_margin_percent) AS avg_margin
FROM c1s1_billing_analytics.fact_job
GROUP BY job_mode;


-- ============================================================================
-- FINAL VERIFICATION QUERIES
-- ============================================================================

-- Check all dimension row counts
SELECT 'Dimension Tables' AS category, '' AS table_name, NULL AS row_count
UNION ALL
SELECT '', 'dim_date', COUNT(*) FROM dim_date
UNION ALL
SELECT '', 'dim_job_type', COUNT(*) FROM dim_job_type
UNION ALL
SELECT '', 'dim_company_level', COUNT(*) FROM dim_company_level
UNION ALL
SELECT '', 'dim_department', COUNT(*) FROM dim_department
UNION ALL
SELECT '', 'dim_designation', COUNT(*) FROM dim_designation
UNION ALL
SELECT '', 'dim_employee', COUNT(*) FROM dim_employee
UNION ALL
SELECT '', 'dim_organization', COUNT(*) FROM dim_organization
UNION ALL
SELECT '', 'dim_sales_activity_type', COUNT(*) FROM dim_sales_activity_type
UNION ALL
SELECT 'Fact Tables', '', NULL
UNION ALL
SELECT '', 'fact_enquiry', COUNT(*) FROM fact_enquiry
UNION ALL
SELECT '', 'fact_job', COUNT(*) FROM fact_job
UNION ALL
SELECT '', 'fact_invoice', COUNT(*) FROM fact_invoice
UNION ALL
SELECT '', 'fact_purchase_invoice', COUNT(*) FROM fact_purchase_invoice
UNION ALL
SELECT '', 'fact_price_sheet', COUNT(*) FROM fact_price_sheet
UNION ALL
SELECT '', 'fact_sales_activity', COUNT(*) FROM fact_sales_activity;


-- Check table sizes
SELECT
    TABLE_NAME,
    TABLE_ROWS,
    ROUND(DATA_LENGTH / 1024 / 1024, 2) AS size_mb
FROM information_schema.TABLES
WHERE TABLE_SCHEMA = 'c1s1_billing_analytics'
  AND TABLE_TYPE = 'BASE TABLE'
ORDER BY DATA_LENGTH DESC;


-- ============================================================================
-- SUCCESS MESSAGE
-- ============================================================================
SELECT '✓ ETL Complete! All dimension and fact tables loaded successfully.' AS status;
