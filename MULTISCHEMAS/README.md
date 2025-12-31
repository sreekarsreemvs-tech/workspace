# Multi-Schema Data Warehouse POC

## Overview
Proof-of-concept for extending the stable single-schema pipeline to support multiple source schemas with automated classification and schema change detection.

## POC Objectives
1. ✅ Handle 2-3 schemas simultaneously
2. ✅ Automated dimension/fact classification
3. ✅ Schema change detection across multiple schemas
4. ✅ Metadata-driven rebuilding with schema tracking
5. ✅ No regression on existing single-schema pipeline

## Directory Structure
```
MULTISCHEMAS/
├── README.md                          # This file
├── multi_schema_discovery.py          # Discovers tables across multiple schemas
├── multi_schema_builder.py            # Builds warehouse with schema prefixes
├── multi_schema_metadata.py           # Enhanced metadata tracking
├── multi_schema_sync.py               # Syncs data across all schemas
├── multi_schema_orchestrator.py       # Main orchestrator
├── config/
│   └── schemas.json                   # Schema configuration
├── tests/
│   └── test_multi_schema.py           # POC tests
└── docs/
    └── POC_FINDINGS.md                # POC results and findings
```

## Quick Start

### 1. Configure Schemas
Edit `config/schemas.json`:
```json
{
  "schemas": [
    {
      "source_db": "crm_schema",
      "prefix": "crm",
      "priority": 1,
      "sync_interval_minutes": 2
    },
    {
      "source_db": "billing_schema",
      "prefix": "billing",
      "priority": 2,
      "sync_interval_minutes": 5
    },
    {
      "source_db": "inventory_schema",
      "prefix": "inv",
      "priority": 3,
      "sync_interval_minutes": 10
    }
  ],
  "warehouse_db": "multischema_warehouse"
}
```

### 2. Initial Discovery & Build
```bash
# Discover all schemas
python3 multi_schema_discovery.py

# Build warehouse
python3 multi_schema_builder.py

# View results
python3 -c "import json; print(json.dumps(json.load(open('results/multi_schema_discovery.json')), indent=2))"
```

### 3. Ongoing Sync
```bash
# Run orchestrator (manages all schemas)
python3 multi_schema_orchestrator.py

# Or run individual sync
python3 multi_schema_sync.py --schema crm
```

## Key Features

### 1. Schema Prefix Naming
```
crm_schema.customers        → dim_crm_customers
billing_schema.customers    → dim_billing_customers
inventory_schema.customers  → dim_inv_customers

crm_schema.orders          → fact_crm_orders
billing_schema.invoices    → fact_billing_invoices
```

### 2. Enhanced Metadata Tracking
```sql
CREATE TABLE multischema_warehouse_metadata.schema_snapshots (
    snapshot_id BIGINT,
    source_schema VARCHAR(100),      -- NEW: Which schema
    source_table VARCHAR(200),
    target_table VARCHAR(200),       -- dim_crm_customers
    schema_prefix VARCHAR(50),       -- 'crm'
    table_classification VARCHAR(20),
    ...
)
```

### 3. Automated Classification
- Analyzes table patterns across all schemas
- Consistent classification logic
- Confidence scoring per table

### 4. Independent Schema Management
- Each schema syncs independently
- Different sync intervals per schema
- Isolated failure handling

## Testing the POC

### Test Scenarios
1. ✅ Multiple schemas with overlapping table names
2. ✅ Schema changes in one schema don't affect others
3. ✅ Different sync frequencies work correctly
4. ✅ Metadata tracks all schemas independently
5. ✅ No regression on single-schema pipeline

### Run Tests
```bash
cd tests
python3 test_multi_schema.py
```

## POC Success Criteria

- [ ] Successfully processes 3 schemas
- [ ] Automated classification with >90% accuracy
- [ ] Schema change detection working
- [ ] Metadata tracking complete
- [ ] Performance acceptable (<5 min for 1000 tables)
- [ ] Documentation complete

## Next Steps After POC
1. Review findings in `docs/POC_FINDINGS.md`
2. Identify production requirements
3. Plan rollout strategy
4. Create production-grade version
