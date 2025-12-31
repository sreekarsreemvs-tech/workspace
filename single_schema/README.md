# Production StarRocks Warehouse Automation

## Core Scripts

### 1. Discovery & Initial Build
- `auto_warehouse_discovery.py` - Scans source, classifies tables
- `auto_warehouse_builder.py` - **Batch**: Creates all dims/facts/MVs from scratch

### 2. Real-Time Updates
- `auto_warehouse_refresh.py` - **Real-time**: Incremental data sync (every 2 min)
- `auto_schema_sync.py` - **Real-time**: Schema change detection (every 6 hours)

### 3. Deployment
- `production_realtime_pipeline.sh` - One-command production deployment

## Architecture

```
Source (c1s1_billing_crm_dev_starrocks)
    ↓ Every 2 minutes (auto)
Warehouse (sreekartest_11_26)
    ├─ Dimensions (339 tables)
    ├─ Facts (224 tables)
    └─ MVs (auto-refresh 2 min)
```

## Usage

**Initial Setup:**
```bash
python3 auto_warehouse_discovery.py
python3 auto_warehouse_builder.py
```

**Production Deployment:**
```bash
./production_realtime_pipeline.sh
```

**Monitor:**
```bash
tail -f logs/refresh.log
```

That's it - fully automated real-time warehouse.
