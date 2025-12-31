-- ============================================================================
-- COMPLETE STARROCKS SCHEMA FOR C1S1 BILLING ANALYTICS
-- ============================================================================
-- Database: c1s1_billing_analytics
-- Created: 2025-12-23
-- Purpose: Dimension and Fact tables for comprehensive business analytics
-- ============================================================================

USE c1s1_billing_analytics;

-- ============================================================================
-- SECTION 1: DIMENSION TABLES
-- ============================================================================

-- ----------------------------------------------------------------------------
-- dim_date - Calendar dimension (REFERENCE - Already provided)
-- ----------------------------------------------------------------------------
CREATE TABLE dim_date (
    date_sk             INT NOT NULL COMMENT 'YYYYMMDD surrogate key',
    full_date           DATE NOT NULL,

    day_of_week         TINYINT,
    day_of_week_name    VARCHAR(10),
    day_of_month        TINYINT,
    day_of_year         SMALLINT,
    is_weekend          BOOLEAN,
    is_weekday          BOOLEAN,

    week_of_year        TINYINT,
    week_start_date     DATE,
    week_end_date       DATE,
    year_week           VARCHAR(10),

    month_number        TINYINT,
    month_name          VARCHAR(15),
    month_short_name    VARCHAR(3),
    year_month          VARCHAR(10),

    quarter_number      TINYINT,
    quarter_name        VARCHAR(10),
    year_quarter        VARCHAR(10),

    year_number         SMALLINT,

    is_current_day      BOOLEAN,
    is_current_week     BOOLEAN,
    is_current_month    BOOLEAN,
    is_current_quarter  BOOLEAN,
    is_current_year     BOOLEAN,

    days_from_today     INT
)
PRIMARY KEY (date_sk)
COMMENT "Calendar date dimension"
DISTRIBUTED BY HASH(date_sk) BUCKETS 1
PROPERTIES (
    "replication_num" = "1"
);

-- ----------------------------------------------------------------------------
-- dim_job_type - Job type dimension (REFERENCE - Already provided)
-- ----------------------------------------------------------------------------
CREATE TABLE dim_job_type (
    job_type_sk             INT NOT NULL,
    job_type_id             INT NOT NULL,

    job_type_name           VARCHAR(100) NOT NULL,
    job_type_code           VARCHAR(50),
    job_category            VARCHAR(50) NOT NULL,
    direction               VARCHAR(50),

    is_freight              BOOLEAN,
    is_value_added_service  BOOLEAN,

    category_sort_order     INT,
    type_sort_order         INT,
    display_color           VARCHAR(20),

    is_active               BOOLEAN,
    created_at              DATETIME
)
PRIMARY KEY (job_type_sk)
COMMENT "Job type dimension"
DISTRIBUTED BY HASH(job_type_sk) BUCKETS 1
PROPERTIES (
    "replication_num" = "1"
);

-- ----------------------------------------------------------------------------
-- dim_employee - Employee dimension (REFERENCE - Already provided)
-- ----------------------------------------------------------------------------
CREATE TABLE dim_employee (
    account_id          VARCHAR(36) NOT NULL,
    workspace_id        VARCHAR(36) NOT NULL,
    control_unit_id     VARCHAR(36) NOT NULL,
    employee_sk         BIGINT NOT NULL,

    employee_id         VARCHAR(36) NOT NULL,
    account_user_id     VARCHAR(36) NOT NULL,
    employee_code       VARCHAR(50),

    employee_name       VARCHAR(200) NOT NULL,
    first_name          VARCHAR(100),
    middle_name         VARCHAR(100),
    last_name           VARCHAR(100),
    display_name        VARCHAR(200),
    salutation          VARCHAR(20),

    email               VARCHAR(255),
    personal_email      VARCHAR(255),
    official_email      VARCHAR(255),
    profile_url         VARCHAR(500),
    profile_photo_url   VARCHAR(500),
    mobile              VARCHAR(50),
    alternate_phone     VARCHAR(50),

    date_of_birth       DATE,
    gender_id           INT,
    marital_status_id   INT,
    nationality_id      INT,

    date_of_joining     DATE,
    date_of_leaving     DATE,

    department_id       VARCHAR(36),
    department_name     VARCHAR(100),
    designation_id      VARCHAR(36),
    designation_name    VARCHAR(100),

    manager_employee_sk BIGINT,
    manager_name        VARCHAR(200),

    ctc                 DECIMAL(18,2),
    gross_salary        DECIMAL(18,2),

    is_active           BOOLEAN,

    source_created_at   DATETIME,
    source_updated_at   DATETIME,
    created_at          DATETIME,
    updated_at          DATETIME
)
PRIMARY KEY (
    account_id,
    workspace_id,
    control_unit_id,
    employee_sk
)
COMMENT "Employee dimension (SCD Type 1)"
DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 16
PROPERTIES (
    "replication_num" = "1"
);

-- ----------------------------------------------------------------------------
-- dim_company_level - Company hierarchy/level dimension
-- ----------------------------------------------------------------------------
CREATE TABLE dim_company_level (
    account_id              VARCHAR(36) NOT NULL,
    workspace_id            VARCHAR(36) NOT NULL,
    control_unit_id         VARCHAR(36) NOT NULL,
    company_level_sk        BIGINT NOT NULL,

    company_level_id        VARCHAR(36) NOT NULL,
    company_level_name      VARCHAR(100) NOT NULL,
    company_level_code      VARCHAR(50),

    parent_level_id         VARCHAR(36),
    parent_level_sk         BIGINT,
    parent_level_name       VARCHAR(100),

    level_type              VARCHAR(50),
    hierarchy_level         TINYINT,
    hierarchy_path          VARCHAR(500),

    sort_order              INT,
    description             TEXT,

    is_active               BOOLEAN DEFAULT TRUE,
    is_head_office          BOOLEAN DEFAULT FALSE,

    source_created_at       DATETIME,
    source_updated_at       DATETIME,
    created_at              DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at              DATETIME DEFAULT CURRENT_TIMESTAMP
)
PRIMARY KEY (
    account_id,
    workspace_id,
    control_unit_id,
    company_level_sk
)
COMMENT "Company level/hierarchy dimension (SCD Type 1)"
DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 8
PROPERTIES (
    "replication_num" = "1"
);

-- ----------------------------------------------------------------------------
-- dim_department - Department dimension
-- ----------------------------------------------------------------------------
CREATE TABLE dim_department (
    account_id              VARCHAR(36) NOT NULL,
    workspace_id            VARCHAR(36) NOT NULL,
    control_unit_id         VARCHAR(36) NOT NULL,
    department_sk           BIGINT NOT NULL,

    department_id           VARCHAR(36) NOT NULL,
    department_name         VARCHAR(100) NOT NULL,
    department_code         VARCHAR(50),

    parent_department_id    VARCHAR(36),
    parent_department_sk    BIGINT,
    parent_department_name  VARCHAR(100),

    department_head_id      VARCHAR(36),
    department_head_name    VARCHAR(200),

    cost_center_code        VARCHAR(50),
    location                VARCHAR(100),

    sort_order              INT,
    description             TEXT,

    is_active               BOOLEAN DEFAULT TRUE,
    is_operational          BOOLEAN DEFAULT TRUE,

    source_created_at       DATETIME,
    source_updated_at       DATETIME,
    created_at              DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at              DATETIME DEFAULT CURRENT_TIMESTAMP
)
PRIMARY KEY (
    account_id,
    workspace_id,
    control_unit_id,
    department_sk
)
COMMENT "Department dimension (SCD Type 1)"
DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 8
PROPERTIES (
    "replication_num" = "1"
);

-- ----------------------------------------------------------------------------
-- dim_designation - Designation/job title dimension
-- ----------------------------------------------------------------------------
CREATE TABLE dim_designation (
    account_id              VARCHAR(36) NOT NULL,
    workspace_id            VARCHAR(36) NOT NULL,
    control_unit_id         VARCHAR(36) NOT NULL,
    designation_sk          BIGINT NOT NULL,

    designation_id          VARCHAR(36) NOT NULL,
    designation_name        VARCHAR(100) NOT NULL,
    designation_code        VARCHAR(50),

    seniority_level         VARCHAR(50),
    job_family              VARCHAR(50),
    job_category            VARCHAR(50),

    min_salary              DECIMAL(18,2),
    max_salary              DECIMAL(18,2),
    grade_level             VARCHAR(20),

    reports_to_designation_id   VARCHAR(36),
    reports_to_designation_sk   BIGINT,
    reports_to_designation_name VARCHAR(100),

    sort_order              INT,
    description             TEXT,

    is_active               BOOLEAN DEFAULT TRUE,
    is_management           BOOLEAN DEFAULT FALSE,
    is_executive            BOOLEAN DEFAULT FALSE,

    source_created_at       DATETIME,
    source_updated_at       DATETIME,
    created_at              DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at              DATETIME DEFAULT CURRENT_TIMESTAMP
)
PRIMARY KEY (
    account_id,
    workspace_id,
    control_unit_id,
    designation_sk
)
COMMENT "Designation/job title dimension (SCD Type 1)"
DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 8
PROPERTIES (
    "replication_num" = "1"
);

-- ----------------------------------------------------------------------------
-- dim_organization - Customer/organization dimension
-- ----------------------------------------------------------------------------
CREATE TABLE dim_organization (
    account_id              VARCHAR(36) NOT NULL,
    workspace_id            VARCHAR(36) NOT NULL,
    control_unit_id         VARCHAR(36) NOT NULL,
    organization_sk         BIGINT NOT NULL,

    organization_id         VARCHAR(36) NOT NULL,
    organization_name       VARCHAR(255) NOT NULL,
    organization_code       VARCHAR(50),

    -- Organization Type
    organization_type       VARCHAR(50),
    is_customer             BOOLEAN DEFAULT FALSE,
    is_vendor               BOOLEAN DEFAULT FALSE,
    is_partner              BOOLEAN DEFAULT FALSE,

    -- Contact Information
    primary_contact_name    VARCHAR(200),
    primary_email           VARCHAR(255),
    primary_phone           VARCHAR(50),
    website                 VARCHAR(500),

    -- Address
    address_line1           VARCHAR(255),
    address_line2           VARCHAR(255),
    city                    VARCHAR(100),
    state                   VARCHAR(100),
    country                 VARCHAR(100),
    zipcode                 VARCHAR(20),

    -- Business Details
    industry                VARCHAR(100),
    business_type           VARCHAR(50),
    company_size            VARCHAR(50),
    annual_revenue          DECIMAL(18,2),

    -- Tax & Legal
    tax_id                  VARCHAR(100),
    registration_number     VARCHAR(100),
    legal_entity_type       VARCHAR(50),

    -- Relationship
    customer_category       VARCHAR(50),
    customer_tier           VARCHAR(20),
    account_manager_id      VARCHAR(36),
    account_manager_name    VARCHAR(200),

    -- Credit Terms
    credit_limit            DECIMAL(18,2),
    payment_terms_days      INT,
    credit_rating           VARCHAR(20),

    -- Metrics
    total_enquiries         INT DEFAULT 0,
    total_jobs              INT DEFAULT 0,
    total_revenue           DECIMAL(18,2) DEFAULT 0,

    -- Status
    is_active               BOOLEAN DEFAULT TRUE,
    is_blacklisted          BOOLEAN DEFAULT FALSE,

    -- Metadata
    source_created_at       DATETIME,
    source_updated_at       DATETIME,
    created_at              DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at              DATETIME DEFAULT CURRENT_TIMESTAMP
)
PRIMARY KEY (
    account_id,
    workspace_id,
    control_unit_id,
    organization_sk
)
COMMENT "Customer/organization dimension (SCD Type 1)"
DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 16
PROPERTIES (
    "replication_num" = "1"
);

-- ----------------------------------------------------------------------------
-- dim_sales_activity_type - Sales activity type dimension
-- ----------------------------------------------------------------------------
CREATE TABLE dim_sales_activity_type (
    account_id              VARCHAR(36) NOT NULL,
    workspace_id            VARCHAR(36) NOT NULL,
    control_unit_id         VARCHAR(36) NOT NULL,
    activity_type_sk        INT NOT NULL,

    activity_type_id        INT NOT NULL,
    activity_type_name      VARCHAR(100) NOT NULL,
    activity_type_code      VARCHAR(50),

    activity_category       VARCHAR(50),
    activity_subcategory    VARCHAR(50),

    is_billable             BOOLEAN DEFAULT FALSE,
    requires_follow_up      BOOLEAN DEFAULT FALSE,

    default_duration_minutes INT,
    sort_order              INT,
    display_color           VARCHAR(20),
    display_icon            VARCHAR(50),

    is_active               BOOLEAN DEFAULT TRUE,

    created_at              DATETIME DEFAULT CURRENT_TIMESTAMP
)
PRIMARY KEY (
    account_id,
    workspace_id,
    control_unit_id,
    activity_type_sk
)
COMMENT "Sales activity type dimension"
DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 4
PROPERTIES (
    "replication_num" = "1"
);

-- ============================================================================
-- SECTION 2: FACT TABLES
-- ============================================================================

-- ----------------------------------------------------------------------------
-- fact_employee_daily - Daily performance metrics (REFERENCE - Already provided)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_employee_daily (
    account_id          VARCHAR(36) NOT NULL,
    workspace_id        VARCHAR(36) NOT NULL,
    control_unit_id     VARCHAR(36) NOT NULL,

    date_sk             INT NOT NULL,
    employee_sk         BIGINT NOT NULL,

    total_enquiries     INT,
    quoted_count        INT,
    won_count           INT,
    lost_count          INT,

    total_revenue       DECIMAL(18,2),
    gross_profit        DECIMAL(18,2),

    created_at          DATETIME
)
ENGINE=OLAP
DUPLICATE KEY (
    account_id,
    workspace_id,
    control_unit_id,
    date_sk,
    employee_sk
)
DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 32
PROPERTIES (
    "replication_num" = "1"
);

-- ----------------------------------------------------------------------------
-- fact_employee_job_type_daily - Job type breakdown (REFERENCE - Already provided)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_employee_job_type_daily (
    account_id      VARCHAR(36) NOT NULL,
    workspace_id    VARCHAR(36) NOT NULL,
    control_unit_id VARCHAR(36) NOT NULL,

    date_sk         INT NOT NULL,
    employee_sk     BIGINT NOT NULL,
    job_type_sk     INT NOT NULL,

    enquiry_count   INT,
    won_count       INT,
    revenue         DECIMAL(18,2),

    created_at      DATETIME
)
ENGINE=OLAP
DUPLICATE KEY (
    account_id,
    workspace_id,
    control_unit_id,
    date_sk,
    employee_sk,
    job_type_sk
)
DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 16
PROPERTIES (
    "replication_num" = "1"
);

-- ----------------------------------------------------------------------------
-- fact_enquiry - Enquiry fact table (from crm_enquiry)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_enquiry (
    account_id              VARCHAR(36) NOT NULL,
    workspace_id            VARCHAR(36) NOT NULL,
    control_unit_id         VARCHAR(36) NOT NULL,

    enquiry_sk              BIGINT NOT NULL,
    enquiry_id              VARCHAR(36) NOT NULL,
    enquiry_number          VARCHAR(100),

    -- Date Keys
    created_date_sk         INT NOT NULL,
    modified_date_sk        INT,
    quoted_date_sk          INT,
    won_date_sk             INT,
    lost_date_sk            INT,

    -- Dimension Keys
    employee_sk             BIGINT,
    created_by_employee_sk  BIGINT,
    modified_by_employee_sk BIGINT,
    organization_sk         BIGINT,
    job_type_sk             INT,

    -- Natural Keys
    employee_id             VARCHAR(36),
    created_by              VARCHAR(36),
    modified_by             VARCHAR(36),
    organization_id         VARCHAR(36),
    job_type_id             INT,

    -- Enquiry Details
    enquiry_subject         VARCHAR(500),
    enquiry_source          VARCHAR(50),
    enquiry_status          VARCHAR(50),
    enquiry_priority        VARCHAR(20),

    -- Origin & Destination
    origin_port             VARCHAR(100),
    origin_city             VARCHAR(100),
    origin_country          VARCHAR(100),

    destination_port        VARCHAR(100),
    destination_city        VARCHAR(100),
    destination_country     VARCHAR(100),

    -- Cargo Details
    cargo_type              VARCHAR(50),
    cargo_description       TEXT,
    commodity               VARCHAR(200),

    no_of_containers        INT DEFAULT 0,
    container_type          VARCHAR(50),

    gross_weight            DECIMAL(18,2),
    volume_cbm              DECIMAL(18,2),
    chargeable_weight       DECIMAL(18,2),

    -- Incoterms
    incoterm                VARCHAR(20),

    -- Pipeline Metrics
    is_quoted               BOOLEAN DEFAULT FALSE,
    is_won                  BOOLEAN DEFAULT FALSE,
    is_lost                 BOOLEAN DEFAULT FALSE,
    is_converted_to_job     BOOLEAN DEFAULT FALSE,

    quoted_value            DECIMAL(18,2) DEFAULT 0,
    expected_revenue        DECIMAL(18,2) DEFAULT 0,
    probability_percent     DECIMAL(5,2) DEFAULT 0,
    weighted_value          DECIMAL(18,2) DEFAULT 0,

    -- Job Reference (if converted)
    job_id                  VARCHAR(36),
    job_number              VARCHAR(100),

    -- Days Metrics
    days_to_quote           INT,
    days_to_close           INT,
    days_in_pipeline        INT,

    -- Flags
    is_active               BOOLEAN DEFAULT TRUE,
    is_deleted              BOOLEAN DEFAULT FALSE,

    -- Metadata
    source_created_at       DATETIME,
    source_updated_at       DATETIME,
    created_at              DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at              DATETIME DEFAULT CURRENT_TIMESTAMP
)
ENGINE=OLAP
DUPLICATE KEY (
    account_id,
    workspace_id,
    control_unit_id,
    enquiry_sk
)
PARTITION BY RANGE(created_date_sk) (
    PARTITION p202501 VALUES LESS THAN (20250201),
    PARTITION p202502 VALUES LESS THAN (20250301),
    PARTITION p202503 VALUES LESS THAN (20250401),
    PARTITION p202504 VALUES LESS THAN (20250501),
    PARTITION p202505 VALUES LESS THAN (20250601),
    PARTITION p202506 VALUES LESS THAN (20250701),
    PARTITION p202507 VALUES LESS THAN (20250801),
    PARTITION p202508 VALUES LESS THAN (20250901),
    PARTITION p202509 VALUES LESS THAN (20251001),
    PARTITION p202510 VALUES LESS THAN (20251101),
    PARTITION p202511 VALUES LESS THAN (20251201),
    PARTITION p202512 VALUES LESS THAN (20260101)
)
DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 32
PROPERTIES (
    "replication_num" = "1"
)
COMMENT "Enquiry fact table - grain: one row per enquiry";

-- ----------------------------------------------------------------------------
-- fact_job - Job fact table (from crm_sea_job, crm_air_job, crm_road_job)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_job (
    account_id              VARCHAR(36) NOT NULL,
    workspace_id            VARCHAR(36) NOT NULL,
    control_unit_id         VARCHAR(36) NOT NULL,

    job_sk                  BIGINT NOT NULL,
    job_id                  VARCHAR(36) NOT NULL,
    job_number              VARCHAR(100) NOT NULL,

    -- Date Keys
    created_date_sk         INT NOT NULL,
    booking_date_sk         INT,
    etd_date_sk             INT,
    eta_date_sk             INT,
    delivery_date_sk        INT,
    completed_date_sk       INT,

    -- Dimension Keys
    enquiry_sk              BIGINT,
    job_type_sk             INT NOT NULL,
    employee_sk             BIGINT,
    organization_sk         BIGINT,
    shipper_org_sk          BIGINT,
    consignee_org_sk        BIGINT,

    -- Natural Keys
    enquiry_id              VARCHAR(36),
    job_type_id             INT,
    employee_id             VARCHAR(36),
    organization_id         VARCHAR(36),
    shipper_id              VARCHAR(36),
    consignee_id            VARCHAR(36),

    -- Job Details
    job_mode                VARCHAR(50), -- 'Sea', 'Air', 'Road'
    job_direction           VARCHAR(50), -- 'Import', 'Export', 'Cross Trade'
    service_type            VARCHAR(50), -- 'FCL', 'LCL', 'Air Freight', etc.

    -- Origin & Destination
    origin_port             VARCHAR(100),
    origin_city             VARCHAR(100),
    origin_country          VARCHAR(100),

    destination_port        VARCHAR(100),
    destination_city        VARCHAR(100),
    destination_country     VARCHAR(100),

    -- Cargo Details
    cargo_description       TEXT,
    commodity               VARCHAR(200),

    no_of_containers        INT DEFAULT 0,
    container_sizes         VARCHAR(200),

    gross_weight            DECIMAL(18,2),
    volume_cbm              DECIMAL(18,2),
    chargeable_weight       DECIMAL(18,2),

    -- Transport Details
    vessel_name             VARCHAR(200),
    voyage_number           VARCHAR(100),
    flight_number           VARCHAR(100),
    truck_number            VARCHAR(100),

    master_bl_number        VARCHAR(100),
    house_bl_number         VARCHAR(100),
    booking_reference       VARCHAR(100),

    -- Dates
    booking_date            DATE,
    etd                     DATE,
    eta                     DATE,
    delivery_date           DATE,

    -- Incoterms
    incoterm                VARCHAR(20),

    -- Financial Metrics
    total_revenue           DECIMAL(18,2) DEFAULT 0,
    total_cost              DECIMAL(18,2) DEFAULT 0,
    gross_profit            DECIMAL(18,2) DEFAULT 0,
    gross_margin_percent    DECIMAL(5,2) DEFAULT 0,

    invoiced_amount         DECIMAL(18,2) DEFAULT 0,
    paid_amount             DECIMAL(18,2) DEFAULT 0,
    outstanding_amount      DECIMAL(18,2) DEFAULT 0,

    -- Status
    job_status              VARCHAR(50),
    is_completed            BOOLEAN DEFAULT FALSE,
    is_cancelled            BOOLEAN DEFAULT FALSE,
    is_invoiced             BOOLEAN DEFAULT FALSE,
    is_paid                 BOOLEAN DEFAULT FALSE,

    -- Days Metrics
    transit_days            INT,
    days_to_delivery        INT,
    days_to_complete        INT,

    -- Metadata
    source_created_at       DATETIME,
    source_updated_at       DATETIME,
    created_at              DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at              DATETIME DEFAULT CURRENT_TIMESTAMP
)
ENGINE=OLAP
DUPLICATE KEY (
    account_id,
    workspace_id,
    control_unit_id,
    job_sk
)
PARTITION BY RANGE(created_date_sk) (
    PARTITION p202501 VALUES LESS THAN (20250201),
    PARTITION p202502 VALUES LESS THAN (20250301),
    PARTITION p202503 VALUES LESS THAN (20250401),
    PARTITION p202504 VALUES LESS THAN (20250501),
    PARTITION p202505 VALUES LESS THAN (20250601),
    PARTITION p202506 VALUES LESS THAN (20250701),
    PARTITION p202507 VALUES LESS THAN (20250801),
    PARTITION p202508 VALUES LESS THAN (20250901),
    PARTITION p202509 VALUES LESS THAN (20251001),
    PARTITION p202510 VALUES LESS THAN (20251101),
    PARTITION p202511 VALUES LESS THAN (20251201),
    PARTITION p202512 VALUES LESS THAN (20260101)
)
DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 32
PROPERTIES (
    "replication_num" = "1"
)
COMMENT "Job fact table - grain: one row per job (all modes)";

-- ----------------------------------------------------------------------------
-- fact_invoice - Invoice fact table (from invoice)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_invoice (
    account_id              VARCHAR(36) NOT NULL,
    workspace_id            VARCHAR(36) NOT NULL,
    control_unit_id         VARCHAR(36) NOT NULL,

    invoice_sk              BIGINT NOT NULL,
    invoice_id              VARCHAR(36) NOT NULL,
    invoice_number          VARCHAR(100) NOT NULL,

    -- Date Keys
    invoice_date_sk         INT NOT NULL,
    due_date_sk             INT,
    payment_date_sk         INT,
    created_date_sk         INT,

    -- Dimension Keys
    job_sk                  BIGINT,
    organization_sk         BIGINT,
    employee_sk             BIGINT,
    job_type_sk             INT,

    -- Natural Keys
    job_id                  VARCHAR(36),
    organization_id         VARCHAR(36),
    employee_id             VARCHAR(36),
    job_type_id             INT,

    -- Invoice Details
    invoice_type            VARCHAR(50), -- 'Sales', 'Proforma', 'Credit Note', etc.
    invoice_category        VARCHAR(50),

    -- Financial Metrics
    subtotal                DECIMAL(18,2) DEFAULT 0,
    tax_amount              DECIMAL(18,2) DEFAULT 0,
    discount_amount         DECIMAL(18,2) DEFAULT 0,
    adjustment_amount       DECIMAL(18,2) DEFAULT 0,
    grand_total             DECIMAL(18,2) NOT NULL,

    currency_code           VARCHAR(10),
    exchange_rate           DECIMAL(18,6) DEFAULT 1.0,
    base_currency_total     DECIMAL(18,2),

    -- Payment Tracking
    paid_amount             DECIMAL(18,2) DEFAULT 0,
    outstanding_amount      DECIMAL(18,2) DEFAULT 0,

    payment_status          VARCHAR(50), -- 'Pending', 'Partial', 'Paid', 'Overdue'
    payment_terms_days      INT,

    -- Status
    invoice_status          VARCHAR(50),
    is_paid                 BOOLEAN DEFAULT FALSE,
    is_overdue              BOOLEAN DEFAULT FALSE,
    is_cancelled            BOOLEAN DEFAULT FALSE,

    days_overdue            INT DEFAULT 0,
    days_to_payment         INT,

    -- References
    reference_number        VARCHAR(100),
    purchase_order_number   VARCHAR(100),

    -- Notes
    notes                   TEXT,

    -- Metadata
    source_created_at       DATETIME,
    source_updated_at       DATETIME,
    created_at              DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at              DATETIME DEFAULT CURRENT_TIMESTAMP
)
ENGINE=OLAP
DUPLICATE KEY (
    account_id,
    workspace_id,
    control_unit_id,
    invoice_sk
)
PARTITION BY RANGE(invoice_date_sk) (
    PARTITION p202501 VALUES LESS THAN (20250201),
    PARTITION p202502 VALUES LESS THAN (20250301),
    PARTITION p202503 VALUES LESS THAN (20250401),
    PARTITION p202504 VALUES LESS THAN (20250501),
    PARTITION p202505 VALUES LESS THAN (20250601),
    PARTITION p202506 VALUES LESS THAN (20250701),
    PARTITION p202507 VALUES LESS THAN (20250801),
    PARTITION p202508 VALUES LESS THAN (20250901),
    PARTITION p202509 VALUES LESS THAN (20251001),
    PARTITION p202510 VALUES LESS THAN (20251101),
    PARTITION p202511 VALUES LESS THAN (20251201),
    PARTITION p202512 VALUES LESS THAN (20260101)
)
DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 32
PROPERTIES (
    "replication_num" = "1"
)
COMMENT "Invoice fact table - grain: one row per invoice";

-- ----------------------------------------------------------------------------
-- fact_purchase_invoice - Purchase invoice fact table (from purchase_invoice)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_purchase_invoice (
    account_id              VARCHAR(36) NOT NULL,
    workspace_id            VARCHAR(36) NOT NULL,
    control_unit_id         VARCHAR(36) NOT NULL,

    purchase_invoice_sk     BIGINT NOT NULL,
    purchase_invoice_id     VARCHAR(36) NOT NULL,
    purchase_invoice_number VARCHAR(100) NOT NULL,

    -- Date Keys
    invoice_date_sk         INT NOT NULL,
    due_date_sk             INT,
    payment_date_sk         INT,
    created_date_sk         INT,

    -- Dimension Keys
    job_sk                  BIGINT,
    vendor_org_sk           BIGINT,
    employee_sk             BIGINT,
    job_type_sk             INT,

    -- Natural Keys
    job_id                  VARCHAR(36),
    vendor_id               VARCHAR(36),
    employee_id             VARCHAR(36),
    job_type_id             INT,

    -- Invoice Details
    invoice_type            VARCHAR(50),
    cost_category           VARCHAR(50),

    -- Financial Metrics
    subtotal                DECIMAL(18,2) DEFAULT 0,
    tax_amount              DECIMAL(18,2) DEFAULT 0,
    discount_amount         DECIMAL(18,2) DEFAULT 0,
    adjustment_amount       DECIMAL(18,2) DEFAULT 0,
    grand_total             DECIMAL(18,2) NOT NULL,

    currency_code           VARCHAR(10),
    exchange_rate           DECIMAL(18,6) DEFAULT 1.0,
    base_currency_total     DECIMAL(18,2),

    -- Payment Tracking
    paid_amount             DECIMAL(18,2) DEFAULT 0,
    outstanding_amount      DECIMAL(18,2) DEFAULT 0,

    payment_status          VARCHAR(50),
    payment_terms_days      INT,

    -- Status
    invoice_status          VARCHAR(50),
    is_paid                 BOOLEAN DEFAULT FALSE,
    is_overdue              BOOLEAN DEFAULT FALSE,
    is_cancelled            BOOLEAN DEFAULT FALSE,

    days_overdue            INT DEFAULT 0,
    days_to_payment         INT,

    -- References
    vendor_invoice_number   VARCHAR(100),
    purchase_order_number   VARCHAR(100),

    -- Notes
    notes                   TEXT,

    -- Metadata
    source_created_at       DATETIME,
    source_updated_at       DATETIME,
    created_at              DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at              DATETIME DEFAULT CURRENT_TIMESTAMP
)
ENGINE=OLAP
DUPLICATE KEY (
    account_id,
    workspace_id,
    control_unit_id,
    purchase_invoice_sk
)
PARTITION BY RANGE(invoice_date_sk) (
    PARTITION p202501 VALUES LESS THAN (20250201),
    PARTITION p202502 VALUES LESS THAN (20250301),
    PARTITION p202503 VALUES LESS THAN (20250401),
    PARTITION p202504 VALUES LESS THAN (20250501),
    PARTITION p202505 VALUES LESS THAN (20250601),
    PARTITION p202506 VALUES LESS THAN (20250701),
    PARTITION p202507 VALUES LESS THAN (20250801),
    PARTITION p202508 VALUES LESS THAN (20250901),
    PARTITION p202509 VALUES LESS THAN (20251001),
    PARTITION p202510 VALUES LESS THAN (20251101),
    PARTITION p202511 VALUES LESS THAN (20251201),
    PARTITION p202512 VALUES LESS THAN (20260101)
)
DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 32
PROPERTIES (
    "replication_num" = "1"
)
COMMENT "Purchase invoice fact table - grain: one row per purchase invoice";

-- ----------------------------------------------------------------------------
-- fact_sales_activity - Sales activity fact table
-- ----------------------------------------------------------------------------
CREATE TABLE fact_sales_activity (
    account_id              VARCHAR(36) NOT NULL,
    workspace_id            VARCHAR(36) NOT NULL,
    control_unit_id         VARCHAR(36) NOT NULL,

    activity_sk             BIGINT NOT NULL,
    activity_id             VARCHAR(36) NOT NULL,

    -- Date Keys
    activity_date_sk        INT NOT NULL,
    created_date_sk         INT,
    completed_date_sk       INT,

    -- Dimension Keys
    employee_sk             BIGINT NOT NULL,
    activity_type_sk        INT NOT NULL,
    organization_sk         BIGINT,
    enquiry_sk              BIGINT,
    job_sk                  BIGINT,

    -- Natural Keys
    employee_id             VARCHAR(36),
    activity_type_id        INT,
    organization_id         VARCHAR(36),
    enquiry_id              VARCHAR(36),
    job_id                  VARCHAR(36),

    -- Activity Details
    activity_subject        VARCHAR(500),
    activity_description    TEXT,
    activity_outcome        VARCHAR(50),

    -- Time Tracking
    scheduled_start         DATETIME,
    scheduled_end           DATETIME,
    actual_start            DATETIME,
    actual_end              DATETIME,

    duration_minutes        INT,

    -- Status
    activity_status         VARCHAR(50),
    is_completed            BOOLEAN DEFAULT FALSE,
    is_billable             BOOLEAN DEFAULT FALSE,

    completion_percent      DECIMAL(5,2) DEFAULT 0,

    -- Follow-up
    requires_follow_up      BOOLEAN DEFAULT FALSE,
    follow_up_date          DATE,

    -- Notes
    notes                   TEXT,

    -- Metadata
    source_created_at       DATETIME,
    source_updated_at       DATETIME,
    created_at              DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at              DATETIME DEFAULT CURRENT_TIMESTAMP
)
ENGINE=OLAP
DUPLICATE KEY (
    account_id,
    workspace_id,
    control_unit_id,
    activity_sk
)
PARTITION BY RANGE(activity_date_sk) (
    PARTITION p202501 VALUES LESS THAN (20250201),
    PARTITION p202502 VALUES LESS THAN (20250301),
    PARTITION p202503 VALUES LESS THAN (20250401),
    PARTITION p202504 VALUES LESS THAN (20250501),
    PARTITION p202505 VALUES LESS THAN (20250601),
    PARTITION p202506 VALUES LESS THAN (20250701),
    PARTITION p202507 VALUES LESS THAN (20250801),
    PARTITION p202508 VALUES LESS THAN (20250901),
    PARTITION p202509 VALUES LESS THAN (20251001),
    PARTITION p202510 VALUES LESS THAN (20251101),
    PARTITION p202511 VALUES LESS THAN (20251201),
    PARTITION p202512 VALUES LESS THAN (20260101)
)
DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 32
PROPERTIES (
    "replication_num" = "1"
)
COMMENT "Sales activity fact table - grain: one row per activity";

-- ----------------------------------------------------------------------------
-- fact_price_sheet - Pricing/quotation fact table (from re_price_sheet)
-- ----------------------------------------------------------------------------
CREATE TABLE fact_price_sheet (
    account_id              VARCHAR(36) NOT NULL,
    workspace_id            VARCHAR(36) NOT NULL,
    control_unit_id         VARCHAR(36) NOT NULL,

    price_sheet_sk          BIGINT NOT NULL,
    price_sheet_id          VARCHAR(36) NOT NULL,
    price_sheet_number      VARCHAR(100),

    -- Date Keys
    created_date_sk         INT NOT NULL,
    quoted_date_sk          INT,
    approved_date_sk        INT,
    accepted_date_sk        INT,
    rejected_date_sk        INT,

    -- Dimension Keys
    enquiry_sk              BIGINT NOT NULL,
    employee_sk             BIGINT,
    organization_sk         BIGINT,
    job_type_sk             INT,

    -- Natural Keys
    enquiry_id              VARCHAR(36) NOT NULL,
    employee_id             VARCHAR(36),
    organization_id         VARCHAR(36),
    job_type_id             INT,

    -- Price Sheet Details
    price_sheet_state       VARCHAR(50), -- 'Draft', 'Quoted', 'Won', 'Lost'
    price_sheet_version     INT DEFAULT 1,

    -- Pricing
    total_sell_price        DECIMAL(18,2) DEFAULT 0,
    total_buy_price         DECIMAL(18,2) DEFAULT 0,
    estimated_profit        DECIMAL(18,2) DEFAULT 0,
    profit_margin_percent   DECIMAL(5,2) DEFAULT 0,

    currency_code           VARCHAR(10),

    -- Validity
    valid_from_date         DATE,
    valid_to_date           DATE,
    validity_days           INT,

    -- Status Flags
    is_quoted               BOOLEAN DEFAULT FALSE,
    is_won                  BOOLEAN DEFAULT FALSE,
    is_lost                 BOOLEAN DEFAULT FALSE,
    is_expired              BOOLEAN DEFAULT FALSE,

    -- Win/Loss Details
    win_probability         DECIMAL(5,2) DEFAULT 0,
    loss_reason             VARCHAR(255),
    competitor_name         VARCHAR(200),

    -- Days Metrics
    days_to_quote           INT,
    days_to_decision        INT,

    -- Notes
    notes                   TEXT,

    -- Metadata
    source_created_at       DATETIME,
    source_updated_at       DATETIME,
    created_at              DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at              DATETIME DEFAULT CURRENT_TIMESTAMP
)
ENGINE=OLAP
DUPLICATE KEY (
    account_id,
    workspace_id,
    control_unit_id,
    price_sheet_sk
)
PARTITION BY RANGE(created_date_sk) (
    PARTITION p202501 VALUES LESS THAN (20250201),
    PARTITION p202502 VALUES LESS THAN (20250301),
    PARTITION p202503 VALUES LESS THAN (20250401),
    PARTITION p202504 VALUES LESS THAN (20250501),
    PARTITION p202505 VALUES LESS THAN (20250601),
    PARTITION p202506 VALUES LESS THAN (20250701),
    PARTITION p202507 VALUES LESS THAN (20250801),
    PARTITION p202508 VALUES LESS THAN (20250901),
    PARTITION p202509 VALUES LESS THAN (20251001),
    PARTITION p202510 VALUES LESS THAN (20251101),
    PARTITION p202511 VALUES LESS THAN (20251201),
    PARTITION p202512 VALUES LESS THAN (20260101)
)
DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 32
PROPERTIES (
    "replication_num" = "1"
)
COMMENT "Price sheet/quotation fact table - grain: one row per price sheet";

-- ============================================================================
-- SECTION 3: AGGREGATE FACT TABLES (Periodic Snapshots)
-- ============================================================================

-- ----------------------------------------------------------------------------
-- fact_employee_performance_monthly - Monthly employee performance snapshot
-- ----------------------------------------------------------------------------
CREATE TABLE fact_employee_performance_monthly (
    account_id              VARCHAR(36) NOT NULL,
    workspace_id            VARCHAR(36) NOT NULL,
    control_unit_id         VARCHAR(36) NOT NULL,

    month_sk                INT NOT NULL, -- YYYYMM format
    employee_sk             BIGINT NOT NULL,

    -- Dimension Keys
    department_sk           BIGINT,
    designation_sk          BIGINT,

    -- Natural Keys
    employee_id             VARCHAR(36),

    -- Enquiry Metrics
    enquiries_created       INT DEFAULT 0,
    enquiries_quoted        INT DEFAULT 0,
    enquiries_won           INT DEFAULT 0,
    enquiries_lost          INT DEFAULT 0,

    -- Conversion Metrics
    quote_rate_percent      DECIMAL(5,2) DEFAULT 0,
    win_rate_percent        DECIMAL(5,2) DEFAULT 0,

    -- Job Metrics
    jobs_completed          INT DEFAULT 0,
    jobs_in_progress        INT DEFAULT 0,

    -- Revenue Metrics
    total_revenue           DECIMAL(18,2) DEFAULT 0,
    total_cost              DECIMAL(18,2) DEFAULT 0,
    gross_profit            DECIMAL(18,2) DEFAULT 0,
    gross_margin_percent    DECIMAL(5,2) DEFAULT 0,

    -- Invoice Metrics
    invoices_created        INT DEFAULT 0,
    total_invoiced          DECIMAL(18,2) DEFAULT 0,
    total_collected         DECIMAL(18,2) DEFAULT 0,
    collection_rate_percent DECIMAL(5,2) DEFAULT 0,

    -- Activity Metrics
    total_activities        INT DEFAULT 0,
    completed_activities    INT DEFAULT 0,
    calls_made              INT DEFAULT 0,
    meetings_held           INT DEFAULT 0,

    -- Target Achievement
    revenue_target          DECIMAL(18,2) DEFAULT 0,
    revenue_achievement_percent DECIMAL(5,2) DEFAULT 0,

    enquiry_target          INT DEFAULT 0,
    enquiry_achievement_percent DECIMAL(5,2) DEFAULT 0,

    -- Metadata
    created_at              DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at              DATETIME DEFAULT CURRENT_TIMESTAMP
)
ENGINE=OLAP
AGGREGATE KEY (
    account_id,
    workspace_id,
    control_unit_id,
    month_sk,
    employee_sk
)
DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 16
PROPERTIES (
    "replication_num" = "1"
)
COMMENT "Monthly employee performance snapshot - grain: one row per employee per month";

-- ----------------------------------------------------------------------------
-- fact_organization_performance_monthly - Monthly customer performance
-- ----------------------------------------------------------------------------
CREATE TABLE fact_organization_performance_monthly (
    account_id              VARCHAR(36) NOT NULL,
    workspace_id            VARCHAR(36) NOT NULL,
    control_unit_id         VARCHAR(36) NOT NULL,

    month_sk                INT NOT NULL,
    organization_sk         BIGINT NOT NULL,

    -- Natural Keys
    organization_id         VARCHAR(36),

    -- Activity Metrics
    enquiries_received      INT DEFAULT 0,
    quotations_sent         INT DEFAULT 0,
    jobs_completed          INT DEFAULT 0,

    -- Revenue Metrics
    total_revenue           DECIMAL(18,2) DEFAULT 0,
    total_invoiced          DECIMAL(18,2) DEFAULT 0,
    total_collected         DECIMAL(18,2) DEFAULT 0,
    outstanding_amount      DECIMAL(18,2) DEFAULT 0,

    -- Average Metrics
    avg_job_value           DECIMAL(18,2) DEFAULT 0,
    avg_payment_days        DECIMAL(8,2) DEFAULT 0,

    -- Customer Health
    health_score            DECIMAL(5,2) DEFAULT 0,
    satisfaction_rating     DECIMAL(3,1) DEFAULT 0,

    -- Metadata
    created_at              DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at              DATETIME DEFAULT CURRENT_TIMESTAMP
)
ENGINE=OLAP
AGGREGATE KEY (
    account_id,
    workspace_id,
    control_unit_id,
    month_sk,
    organization_sk
)
DISTRIBUTED BY HASH(account_id, workspace_id, control_unit_id) BUCKETS 16
PROPERTIES (
    "replication_num" = "1"
)
COMMENT "Monthly customer performance snapshot - grain: one row per customer per month";

-- ============================================================================
-- END OF SCHEMA
-- ============================================================================
