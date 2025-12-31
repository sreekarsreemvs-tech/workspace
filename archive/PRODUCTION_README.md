# Production Real-Time Warehouse Pipeline

## Architecture

```
RAW DATA (Source StarRocks)
    ↓ Every 2 minutes (auto)
CURATED (Facts & Dimensions)
    ↓ Every 2 minutes (auto)
ANALYTICS (Materialized Views)
```

## One-Command Deployment

```bash
chmod +x production_realtime_pipeline.sh
./production_realtime_pipeline.sh
```

This installs cron jobs that:
- Sync raw → facts/dims: **Every 2 minutes**
- Check schema changes: **Every 6 hours**
- MVs: **Auto-refresh every 2 minutes** (already configured)

## Result

**Total latency: 2-4 minutes maximum**
- New data in source → appears in MVs within 4 minutes
- Fully automated, zero manual work

## Monitor

```bash
# Watch live updates
tail -f /home/voltus-wave/starrocks/logs/refresh.log

# Check last run
tail -20 /home/voltus-wave/starrocks/logs/refresh.log
```

## Production Status

```bash
# Verify cron is running
crontab -l

# Check warehouse status
mysql -h 172.16.10.13 -P 9030 -u root -e "
SELECT TABLE_NAME, TABLE_ROWS 
FROM information_schema.tables 
WHERE TABLE_SCHEMA='sreekartest_11_26' 
AND TABLE_NAME LIKE 'fact_%' 
ORDER BY TABLE_ROWS DESC LIMIT 10"
```

## What Happens Automatically

1. **New row in source table** → Detected within 2 min
2. **Inserted into fact/dim** → Within next 2 min
3. **MV updates** → Within next 2 min (auto)

**Max end-to-end: 6 minutes** from source insert to MV availability.

## Emergency Manual Sync

```bash
# Force immediate sync
python3 auto_warehouse_refresh.py
```
