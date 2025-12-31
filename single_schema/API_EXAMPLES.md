# Complete API Examples - All Endpoints with Payload Override

## Build Initial Warehouse

### Using .env defaults
```bash
curl -X POST http://localhost:8000/build/initial
```

### Override warehouse only
```bash
curl -X POST http://localhost:8000/build/initial \
  -H "Content-Type: application/json" \
  -d '{
    "warehouse_db": "my_custom_warehouse"
  }'
```

### Override both source and warehouse
```bash
curl -X POST http://localhost:8000/build/initial \
  -H "Content-Type: application/json" \
  -d '{
    "source_db": "my_source_db",
    "warehouse_db": "my_warehouse_db"
  }'
```

---

## Sync Schema (Detect Changes)

### Using .env defaults
```bash
curl -X POST http://localhost:8000/sync/schema
```

### Override databases
```bash
curl -X POST http://localhost:8000/sync/schema \
  -H "Content-Type: application/json" \
  -d '{
    "source_db": "my_source_db",
    "warehouse_db": "my_warehouse_db"
  }'
```

---

## Sync Data

### All tables with .env defaults
```bash
curl -X POST http://localhost:8000/sync/data
```

### Specific tables with custom databases
```bash
curl -X POST http://localhost:8000/sync/data \
  -H "Content-Type: application/json" \
  -d '{
    "source_db": "my_source_db",
    "warehouse_db": "my_warehouse_db",
    "tables": ["table1", "table2"]
  }'
```

---

## Full Sync (Complete Pipeline)

### Using .env defaults
```bash
curl -X POST http://localhost:8000/sync/full
```

### Override both databases
```bash
curl -X POST http://localhost:8000/sync/full \
  -H "Content-Type: application/json" \
  -d '{
    "source_db": "c1s1_billing_crm_dev_starrocks",
    "warehouse_db": "c1s1_billing_v1"
  }'
```

---

## Summary

**All endpoints now accept:**
- `source_db` (optional) - overrides SOURCE_DATABASE from .env
- `warehouse_db` (optional) - overrides WAREHOUSE_DATABASE from .env

**If not provided in payload:** Falls back to .env values

**This gives you complete flexibility to:**
- Use different sources/warehouses per request
- Test with different databases
- Run parallel pipelines for different environments
