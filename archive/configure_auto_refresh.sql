-- ============================================================================
-- CONFIGURE AUTO-REFRESH FOR MATERIALIZED VIEWS
-- ============================================================================
-- StarRocks Async MVs require scheduled refresh configuration
-- This sets up automatic refresh every 10 seconds for near-realtime updates
-- ============================================================================

USE c1s1_billing_analytics;

-- ============================================================================
-- Configure automatic refresh every 10 seconds
-- ============================================================================

SELECT 'Configuring auto-refresh for mv_fact_employee_daily...' as status;

ALTER MATERIALIZED VIEW mv_fact_employee_daily
SET (
    "partition_refresh_number" = "-1",
    "auto_refresh_partitions_limit" = "-1",
    "excluded_trigger_tables" = "",
    "auto_refresh" = "true"
);

-- Set refresh interval to 10 seconds
ALTER MATERIALIZED VIEW mv_fact_employee_daily
REFRESH ASYNC START(CURRENT_TIMESTAMP) EVERY(INTERVAL 10 SECOND);

SELECT 'Configuring auto-refresh for mv_fact_employee_job_type_daily...' as status;

ALTER MATERIALIZED VIEW mv_fact_employee_job_type_daily
SET (
    "partition_refresh_number" = "-1",
    "auto_refresh_partitions_limit" = "-1",
    "excluded_trigger_tables" = "",
    "auto_refresh" = "true"
);

-- Set refresh interval to 10 seconds
ALTER MATERIALIZED VIEW mv_fact_employee_job_type_daily
REFRESH ASYNC START(CURRENT_TIMESTAMP) EVERY(INTERVAL 10 SECOND);

SELECT '✓ Auto-refresh configured successfully!' as status;
SELECT 'MVs will refresh every 10 seconds automatically' as info;

-- ============================================================================
-- Verify configuration
-- ============================================================================

SELECT 'Current MV Status:' as status;

SHOW MATERIALIZED VIEWS;

SELECT '
CONFIGURATION COMPLETE!

✅ Both materialized views now refresh automatically every 10 seconds
✅ Latency: 10-20 seconds (near real-time)
✅ No manual intervention needed

TEST IT:
1. Insert a new enquiry into crm_enquiry
2. Wait 10-20 seconds
3. Query mv_fact_employee_daily to see updated data

MONITOR:
- Check last refresh: SHOW MATERIALIZED VIEWS
- Manual refresh if needed: REFRESH MATERIALIZED VIEW mv_fact_employee_daily
' as summary;

-- ============================================================================
-- END
-- ============================================================================
