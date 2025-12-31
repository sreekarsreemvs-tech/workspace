# Single-Schema Production Data Warehouse System

## ⚠️ PRODUCTION CODE - DO NOT MODIFY

This directory contains the **stable, production-ready** single-schema data warehouse automation system.

**Status:** ✅ Production Ready
**Tested:** Yes (563 tables, 339 dims + 224 facts)
**In Use:** Yes
**Last Verified:** 2025-12-30

---

## Purpose

This is the **backup of the working production system** before attempting multi-schema POC.

### Why This Backup?
- Preserve proven, working code
- Reference for multi-schema implementation
- Rollback point if POC fails
- Documentation of single-schema pattern

---

## Production Files

### Core Scripts

| File | Purpose | Status |
|------|---------|--------|
| `auto_warehouse_discovery.py` | Discovers & classifies tables | ✅ Production |
| `auto_warehouse_builder.py` | Builds dim/fact tables + MVs | ✅ Production |
| `incremental_data_sync.py` | Syncs data incrementally | ✅ Production |
| `schema_change_detector.py` | Detects schema changes | ✅ Production |
| `targeted_rebuilder.py` | Rebuilds changed tables | ✅ Production |
| `auto_schema_sync.py` | Auto schema synchronization | ✅ Production |
| `auto_warehouse_refresh.py` | Incremental warehouse refresh | ✅ Production |

### Configuration

| File | Purpose |
|------|---------|
| `.env` | Database connection settings |

### Documentation

| File | Purpose |
|------|---------|
| `README.md` | System overview |
| `API_EXAMPLES.md` | API usage examples |
| `md/ARCHITECTURE.md` | Complete architecture explanation |
| `md/KNOWLEDGE_TRANSFER.md` | Implementation details & lessons learned |

---

## Architecture Summary

### Single Schema Pattern

```
Source DB (1 schema)
  c1s1_billing_crm_dev_starrocks
        ↓
    Discovery
        ↓
    Classification
        ↓
    Build Warehouse
        ↓
  c1s1_billing_analytics
    ├─ dim_* (339 tables)
    ├─ fact_* (224 tables)
    └─ mv_* (224 materialized views)
        ↓
    Ongoing Sync
```

### Key Features

1. **Automated Classification**
   - Analyzes table patterns
   - Scores dimension vs fact
   - 90%+ accuracy

2. **Metadata Tracking**
   - Separate metadata schema
   - Schema version history
   - Change detection

3. **Incremental Sync**
   - Timestamp-based
   - INSERT/UPDATE/DELETE support
   - Orphan cleanup

4. **Schema Evolution**
   - Detects new tables
   - Detects schema changes
   - Auto-rebuild changed tables

---

## Usage

### Initial Setup

```bash
# 1. Discovery
python3 auto_warehouse_discovery.py \
  --source-db c1s1_billing_crm_dev_starrocks \
  --target-db c1s1_billing_analytics

# 2. Build
python3 auto_warehouse_builder.py
```

### Ongoing Operations

```bash
# Detect schema changes
python3 schema_change_detector.py \
  --source-db c1s1_billing_crm_dev_starrocks \
  --target-db c1s1_billing_analytics

# Sync data
python3 incremental_data_sync.py \
  --source-db c1s1_billing_crm_dev_starrocks \
  --warehouse-db c1s1_billing_analytics
```

---

## Production Metrics

**Scale:**
- Source tables: 563
- Dimensions created: 339
- Facts created: 224
- Materialized views: 224
- Total warehouse objects: 787

**Performance:**
- Classification: <1 sec per table
- Build time: ~10 min for 563 tables
- Sync time: ~2-5 min for incremental
- Schema detection: <30 sec

**Reliability:**
- INSERT: ✅ Working
- DELETE: ✅ Working
- UPDATE: ⚠️ Limited (timestamp-based)
- Schema changes: ✅ Working

---

## Known Limitations

### 1. Single Schema Only
- Cannot process multiple source schemas
- No schema prefix support
- Name collisions if multiple sources

### 2. UPDATE Detection Issues
- Requires `updated_at` column
- Fails if timestamps equal
- No hash-based comparison

### 3. No Cross-Schema Relationships
- Cannot maintain FKs across schemas
- No unified customer dimension

---

## What's Next?

See `/home/voltus-wave/starrocks/MULTISCHEMAS/` for POC of multi-schema support.

**POC Goals:**
- [ ] Handle 2-3 schemas simultaneously
- [ ] Schema prefix naming (dim_crm_customers)
- [ ] Enhanced metadata tracking
- [ ] Independent schema management

---

## Important Notes

### DO NOT MODIFY THIS CODE!

This is the **production backup**. Any changes should be:

1. Made in the main directory (`/home/voltus-wave/starrocks/`)
2. Tested thoroughly
3. Documented
4. Only then update production

### Reference Usage

Use this code as:
- ✅ Reference for multi-schema POC
- ✅ Rollback if POC breaks
- ✅ Pattern library for new features
- ❌ NOT for active development

---

## Directory Structure

```
single_schema/
├── PRODUCTION_README.md          # This file
├── auto_warehouse_discovery.py   # Discovery & classification
├── auto_warehouse_builder.py     # Warehouse builder
├── incremental_data_sync.py      # Data sync
├── schema_change_detector.py     # Change detection
├── targeted_rebuilder.py         # Selective rebuild
├── auto_schema_sync.py           # Schema sync
├── auto_warehouse_refresh.py     # Refresh handler
├── .env                          # Configuration
├── README.md                     # Original README
├── API_EXAMPLES.md               # API examples
└── md/
    ├── ARCHITECTURE.md           # Architecture docs
    └── KNOWLEDGE_TRANSFER.md     # Implementation notes
```

---

## Contact / Questions

For questions about this production system:
1. Review `md/ARCHITECTURE.md` for architecture
2. Review `md/KNOWLEDGE_TRANSFER.md` for implementation details
3. Check git history for change rationale

---

## Version Info

**Version:** 1.0 (Production)
**Date Backed Up:** 2025-12-30
**Source:** `/home/voltus-wave/starrocks/` (main directory)
**Status:** Frozen for reference
