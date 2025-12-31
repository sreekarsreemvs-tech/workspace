# StarRocks Warehouse Automation - Complete Architecture

## Overview

This system automatically builds and maintains a StarRocks data warehouse from source tables. It classifies tables as dimensions or facts, creates appropriate schemas, and keeps data synchronized.

---

## File Structure & Responsibilities

### Core Files

#### 1. `/home/voltus-wave/starrocks/api/main.py`
**Purpose:** FastAPI web server - main entry point

**Key Endpoints:**
- `POST /build/initial` - Initial warehouse build
- `POST /sync/full` - Full sync pipeline (schema + data)

**What it does:**
- Orchestrates the entire pipeline
- Calls other modules in sequence
- Handles orphan detection
- Manages cleanup

#### 2. `/home/voltus-wave/starrocks/auto_warehouse_builder.py`
**Purpose:** Table classification and warehouse schema creation

**Key Logic:**
- **Classifies tables** as dimension or fact
- **Builds dimension tables** (SCD Type 1)
- **Builds fact tables** (with surrogate keys)
- **Creates materialized views** for analytics

**How Classification Works:**
```python
# Line ~50-80 in auto_warehouse_builder.py
dimension_keywords = [
    '_master', '_type', '_types', '_status', '_category',
    'lookup', 'reference', 'config'
]

fact_keywords = [
    'transaction', 'order', 'invoice', 'payment',
    'event', 'log', 'history', 'detail'
]

# Classification logic:
if table_name contains dimension_keywords:
    → DIMENSION table
elif table_name contains fact_keywords:
    → FACT table
elif has many foreign keys:
    → FACT table (likely transactional)
else:
    → DIMENSION table (default)
```

#### 3. `/home/voltus-wave/starrocks/incremental_data_sync.py`
**Purpose:** Data synchronization logic

**What it does:**
- Syncs data from source → warehouse
- Handles INSERT of new records
- Handles UPDATE of modified records (attempted)
- Handles DELETE of removed records
- Uses timestamp-based change detection

#### 4. `/home/voltus-wave/starrocks/schema_comparator.py`
**Purpose:** Detects schema changes

**What it does:**
- Compares source tables vs warehouse tables
- Finds new tables (need to be built)
- Finds modified tables (schema changed)
- Finds dropped tables (need cleanup)

#### 5. `/home/voltus-wave/starrocks/targeted_rebuilder.py`
**Purpose:** Rebuilds specific tables

**What it does:**
- Drops modified tables
- Rebuilds them with new schema
- Handles table + materialized view recreation

#### 6. `/home/voltus-wave/starrocks/orchestration/parallel_executor.py`
**Purpose:** Parallel task execution

**What it does:**
- Runs table builds in parallel (for speed)
- Manages threading
- Error handling and retry logic

---

## Complete Pipeline Flow

### Initial Build (`/build/initial`)

```
1. START
   ↓
2. Get all source tables
   ↓
3. For each table:
   ├─→ Classify as DIM or FACT
   │   ├─ Check table name keywords
   │   ├─ Analyze column types
   │   └─ Count foreign key candidates
   │
   ├─→ If DIMENSION:
   │   ├─ Create dim_{table} with SCD Type 1
   │   ├─ Add technical columns (created_at, updated_at)
   │   └─ Load data from source
   │
   └─→ If FACT:
       ├─ Create fact_{table} with surrogate keys
       ├─ Add date_sk, time_sk, {table}_fk
       ├─ Load data with key generation
       └─ Create materialized view (mv_fact_{table}_daily)
   ↓
4. Return build summary
```

### Full Sync (`/sync/full`)

```
1. ORPHAN DETECTION
   ↓
   - Find warehouse tables without source
   - Log orphaned tables
   ↓
2. SCHEMA DETECTION
   ↓
   - Compare source vs warehouse schemas
   - Find: new tables, modified tables, dropped tables
   ↓
3. TABLE REBUILD
   ↓
   - Rebuild modified tables (drop + recreate)
   ↓
4. TABLE CLEANUP
   ↓
   - Drop orphaned tables
   - Drop associated materialized views
   ↓
5. DATA SYNC
   ↓
   For each warehouse table:
   ├─→ Check if source exists
   ├─→ Get row counts
   ├─→ Detect changes (timestamp or row count)
   ├─→ If changes detected:
   │   ├─ DELETE old records (if has id + timestamp)
   │   ├─ INSERT new/changed records
   │   └─ DELETE orphaned records (in warehouse, not in source)
   └─→ Log results
   ↓
6. Return sync summary
```

---

## Table Classification Logic

### Location
`/home/voltus-wave/starrocks/auto_warehouse_builder.py`

### Classification Rules

#### DIMENSION Tables
**Indicators:**
- Table name contains: `_master`, `_type`, `_status`, `_category`, `_config`
- Examples: 
  - `customer_master` → `dim_customer`
  - `product_type` → `dim_product`
  - `status_master` → `dim_status`

**Schema:**
```sql
CREATE TABLE dim_{name} (
    {original_columns},
    starrocks_created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    starrocks_updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    starrocks_loaded_at DATETIME DEFAULT CURRENT_TIMESTAMP
) DUPLICATE KEY ({first_column})
```

#### FACT Tables
**Indicators:**
- Table name contains: `transaction`, `order`, `invoice`, `payment`, `event`, `log`
- Has many foreign key candidates (columns ending in `_id`)
- Default if not clearly a dimension

**Schema:**
```sql
CREATE TABLE fact_{name} (
    date_sk INT,                    -- Date surrogate key (YYYYMMDD)
    {table}_fk BIGINT,             -- Fact surrogate key
    time_sk INT,                    -- Time surrogate key (HHMMSS)
    {original_columns},
    starrocks_created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    starrocks_updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    starrocks_loaded_at DATETIME DEFAULT CURRENT_TIMESTAMP
) PRIMARY KEY (date_sk, {table}_fk)
```

**Materialized View:**
```sql
CREATE MATERIALIZED VIEW mv_fact_{name}_daily
AS
SELECT 
    date_sk,
    COUNT(*) as record_count,
    -- Aggregations based on columns
FROM fact_{name}
GROUP BY date_sk
```

---

## Table Naming Logic

### Prefix Stripping
Source table names often have prefixes that are removed:

```python
# From auto_warehouse_builder.py
prefixes_to_strip = ['crm_', 'ops_', 'hrms_', 'act_', 'ph_', 'opm_']

# Examples:
crm_customers → dim_customers  (or fact_customers)
ops_orders → fact_orders
hrms_employees → dim_employees
```

### Suffix Handling (Dimensions Only)
```python
# Dimensions strip these suffixes:
'_master', '_type'

# Examples:
customer_master → dim_customer
order_type → dim_order
```

---

## Data Sync Logic

### Change Detection Strategy

#### 1. Timestamp-Based (Primary)
```python
# Check for updated_at, modified_at, or created_at
if table_has_timestamp_column:
    # Find records where source.updated_at > warehouse.updated_at
    changed_records = source WHERE updated_at > (
        SELECT MAX(updated_at) FROM warehouse
    )
```

#### 2. Row Count (Fallback)
```python
# If no timestamp column
if source_count != warehouse_count:
    # Truncate and full reload
    TRUNCATE warehouse
    INSERT ALL from source
```

### Sync Operations

#### INSERT (New Records)
```sql
-- For fact tables
INSERT INTO warehouse (date_sk, time_sk, fact_fk, cols...)
SELECT 
    DATE_FORMAT(date_col, '%Y%m%d') as date_sk,
    DATE_FORMAT(date_col, '%H%i%s') as time_sk,
    ROW_NUMBER() OVER (ORDER BY date_col) as fact_fk,
    cols...
FROM source
WHERE {change_detection_logic}
```

#### UPDATE (Modified Records)
```sql
-- Step 1: Delete old versions
DELETE FROM warehouse
WHERE id IN (
    SELECT id FROM source 
    WHERE updated_at > {last_sync}
)

-- Step 2: Insert new versions
INSERT INTO warehouse
SELECT * FROM source
WHERE updated_at > {last_sync}
```

#### DELETE (Removed Records)
```sql
-- Compare IDs
warehouse_ids = SELECT id FROM warehouse
source_ids = SELECT id FROM source
deleted_ids = warehouse_ids - source_ids

-- Remove orphaned records
DELETE FROM warehouse
WHERE id IN (deleted_ids)
```

---

## Key Technical Decisions

### 1. Why DUPLICATE KEY for Dimensions?
- Allows multiple versions of slowly changing dimensions
- No primary key enforcement overhead
- Faster inserts

### 2. Why PRIMARY KEY for Facts?
- Ensures uniqueness on (date_sk, fact_fk)
- Better query performance for aggregations
- Required for materialized views

### 3. Why Surrogate Keys?
- Natural keys might change
- Integer keys faster for joins
- Enables historization

### 4. Why Materialized Views?
- Pre-aggregated daily metrics
- Automatic refresh on data changes
- Much faster analytics queries

---

## Configuration

### Environment Variables (`.env`)
```bash
# StarRocks Connection
STARROCKS_HOST=172.16.10.13
STARROCKS_PORT=9030
STARROCKS_USER=root
STARROCKS_PASSWORD=

# Default Databases
SOURCE_DB=c1s1_billing_crm_dev_starrocks
WAREHOUSE_DB=sreekar_test_db
```

### API Usage
```bash
# Initial build
curl -X POST http://localhost:8000/build/initial \
  -H "Content-Type: application/json" \
  -d '{
    "source_db": "my_source",
    "warehouse_db": "my_warehouse"
  }'

# Regular sync
curl -X POST http://localhost:8000/sync/full \
  -H "Content-Type: application/json" \
  -d '{
    "warehouse_db": "my_warehouse"
  }'
```

---

## Data Flow Diagram

```
┌─────────────────┐
│  Source Tables  │
│  (MySQL/SR)     │
└────────┬────────┘
         │
         │ 1. Classify
         ↓
┌─────────────────────────────┐
│  auto_warehouse_builder.py  │
│  - dimension_keywords       │
│  - fact_keywords            │
│  - analyze columns          │
└────────┬────────────────────┘
         │
         ├─→ Dimension? ─→ CREATE dim_{table}
         │                 └─→ Load data
         │
         └─→ Fact? ─→ CREATE fact_{table}
                      ├─→ Generate surrogate keys
                      ├─→ Load data
                      └─→ CREATE materialized view
         
         
┌─────────────────┐
│ Warehouse Tables│
│  - dim_*        │
│  - fact_*       │
│  - mv_*         │
└────────┬────────┘
         │
         │ 2. Sync Changes
         ↓
┌──────────────────────────┐
│ incremental_data_sync.py │
│ - Detect changes         │
│ - INSERT new             │
│ - UPDATE modified        │
│ - DELETE removed         │
└──────────────────────────┘
```

---

## Summary

**System Purpose:** Automate data warehouse creation and maintenance

**Key Components:**
1. **Classification Engine:** Determines dim vs fact
2. **Schema Builder:** Creates warehouse tables
3. **Sync Engine:** Keeps data up-to-date
4. **Change Detector:** Finds schema and data changes
5. **Cleanup Manager:** Removes orphaned objects

**Current State:**
- ✅ Classification working
- ✅ Schema creation working
- ✅ INSERT working
- ✅ DELETE working
- ❌ UPDATE not fully working (timestamp comparison issue)

**Files to Know:**
- `api/main.py` - Orchestrator
- `auto_warehouse_builder.py` - Classification & schema
- `incremental_data_sync.py` - Data sync
- `schema_comparator.py` - Change detection
- `targeted_rebuilder.py` - Table rebuilds
