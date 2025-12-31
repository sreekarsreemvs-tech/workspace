"""
FastAPI Application for Warehouse Automation

Provides REST API for monitoring and triggering warehouse sync operations.
"""
import sys
import os

# Add parent directory to path so imports work from anywhere
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import List, Optional, Dict
from datetime import datetime
import logging

from config import settings
from services import MetadataService
from orchestration import ParallelExecutor

# Initialize FastAPI app
app = FastAPI(
    title="StarRocks Warehouse Automation API",
    version="2.0.0",
    description="Production-ready data warehouse automation with parallel execution"
)

# Logging - both console and file
import sys
logging.basicConfig(
    level=settings.log_level,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('/home/voltus-wave/starrocks/logs/api.log')
    ]
)
logger = logging.getLogger(__name__)

# Global state
sync_status = {
    "last_sync": None,
    "status": "idle",
    "tables_processed": 0,
    "tables_failed": 0
}


# Pydantic Models
class SyncRequest(BaseModel):
    """Request model for sync operations."""
    tables: Optional[List[str]] = None
    force: bool = False
    source_db: Optional[str] = None       # Override .env source
    warehouse_db: Optional[str] = None  # Override .env warehouse


class BuildRequest(BaseModel):
    """Request model for warehouse build."""
    source_db: Optional[str] = None      # Override .env source
    warehouse_db: Optional[str] = None   # Override .env warehouse


class SyncResponse(BaseModel):
    """Response model for sync operations."""
    status: str
    message: str
    tables_affected: int
    timestamp: datetime


class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    version: str
    database_connected: bool
    last_sync: Optional[datetime]


class MetricsResponse(BaseModel):
    """Metrics response."""
    total_tables: int
    dimensions: int
    facts: int
    last_sync: Optional[datetime]
    tables_processed: int
    tables_failed: int


# Routes
@app.get("/", response_model=Dict)
def root():
    """Root endpoint."""
    return {
        "service": "StarRocks Warehouse Automation",
        "version": "2.0.0",
        "status": "healthy",
        "endpoints": {
            "health": "/health",
            "metrics": "/metrics",
            "build_initial": "POST /build/initial - Create entire warehouse from scratch",
            "sync_schema": "POST /sync/schema - Detect schema changes",
            "sync_data": "POST /sync/data - Sync data incrementally",
            "sync_full": "POST /sync/full - Complete sync pipeline"
        }
    }


@app.get("/health", response_model=HealthResponse)
def health_check():
    """
    Health check endpoint.
    
    Verifies database connectivity and system status.
    """
    try:
        service = MetadataService()
        snapshot_id = service.get_latest_snapshot_id()
        service.close()
        
        return HealthResponse(
            status="healthy",
            version="2.0.0",
            database_connected=True,
            last_sync=sync_status.get("last_sync")
        )
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "version": "2.0.0",
                "database_connected": False,
                "error": str(e)
            }
        )


@app.get("/metrics", response_model=MetricsResponse)
def get_metrics():
    """
    Get warehouse metrics.
    
    Returns statistics about tables, dimensions, facts, and sync status.
    """
    try:
        service = MetadataService()
        
        all_tables = service.get_all_tables()
        dimensions = service.get_tables_by_classification('DIMENSION')
        facts = service.get_tables_by_classification('FACT')
        
        service.close()
        
        return MetricsResponse(
            total_tables=len(all_tables),
            dimensions=len(dimensions),
            facts=len(facts),
            last_sync=sync_status.get("last_sync"),
            tables_processed=sync_status.get("tables_processed", 0),
            tables_failed=sync_status.get("tables_failed", 0)
        )
    except Exception as e:
        logger.error(f"Failed to get metrics: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/sync/schema", response_model=Dict)
async def sync_schema(
    request: SyncRequest = None,
    background_tasks: BackgroundTasks = None
):
    """
    Trigger schema change detection.
    
    Returns detailed information about:
    - New tables discovered
    - Modified tables (column changes)
    - Dropped tables
    - Column-level changes
    """
    try:
        from schema_change_detector import SchemaChangeDetector
        import json
        
        if request is None:
            request = SyncRequest()
        
        source_db = request.source_db or settings.source_db
        warehouse_db = request.warehouse_db or settings.warehouse_db
        
        logger.info(f"Detecting schema changes: {source_db} -> {warehouse_db}")
        
        detector = SchemaChangeDetector(source_db, warehouse_db)
        changes = detector.detect_changes()
        
        # Format detailed response
        response = {
            "status": "completed",
            "source_db": source_db,
            "warehouse_db": warehouse_db,
            "timestamp": datetime.now().isoformat(),
            "changes": {
                "new_tables": [],
                "modified_tables": [],
                "dropped_tables": changes.get("dropped_tables", []),
                "total_changes": 0
            }
        }
        
        # New tables
        for table in changes.get("new_tables", []):
            response["changes"]["new_tables"].append({
                "table": table["table_name"],
                "classification": table.get("classification", "UNKNOWN"),
                "columns": table.get("column_count", 0)
            })
        
        # Modified tables with column details
        for table in changes.get("modified_tables", []):
            table_info = {
                "table": table["table_name"],
                "changes": {
                    "new_columns": table.get("new_columns", []),
                    "modified_columns": table.get("modified_columns", []),
                    "dropped_columns": table.get("dropped_columns", [])
                }
            }
            response["changes"]["modified_tables"].append(table_info)
        
        response["changes"]["total_changes"] = (
            len(response["changes"]["new_tables"]) +
            len(response["changes"]["modified_tables"]) +
            len(response["changes"]["dropped_tables"])
        )
        
        logger.info(f"Schema detection complete: {response['changes']['total_changes']} changes found")
        
        return response
        
    except Exception as e:
        logger.error(f"Schema sync failed: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/sync/data", response_model=SyncResponse)
async def sync_data(request: SyncRequest, background_tasks: BackgroundTasks):
    """
    Trigger data synchronization.
    
    Syncs data for specified tables or all tables.
    """
    try:
        service = MetadataService()
        
        if request.tables:
            tables_to_sync = request.tables
        else:
            tables_to_sync = service.get_all_tables()
        
        service.close()
        
        # Update global status
        sync_status["status"] = "running"
        sync_status["tables_processed"] = 0
        sync_status["tables_failed"] = 0
        
        # This would trigger incremental_data_sync
        # For now, return placeholder
        
        sync_status["last_sync"] = datetime.now()
        sync_status["status"] = "idle"
        
        return SyncResponse(
            status="completed",
            message=f"Data sync triggered for {len(tables_to_sync)} tables",
            tables_affected=len(tables_to_sync),
            timestamp=datetime.now()
        )
    except Exception as e:
        logger.error(f"Data sync failed: {e}")
        sync_status["status"] = "failed"
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/sync/full", response_model=Dict)
async def sync_full(
    request: SyncRequest = None,
    background_tasks: BackgroundTasks = None
):
    """
    Complete sync pipeline (FULL POWER).
    
    This endpoint does EVERYTHING:
    1. Detects schema changes (new/modified/dropped tables)
    2. Builds new tables (fact/dim with MVs)
    3. Rebuilds modified tables
    4. Syncs all data
    
    Returns detailed information about everything that changed.
    """
    try:
        from schema_change_detector import SchemaChangeDetector
        from targeted_rebuilder import TargetedWarehouseRebuilder
        from incremental_data_sync import IncrementalDataSync
        
        if request is None:
            request = SyncRequest()
        
        source_db = request.source_db or settings.source_db
        warehouse_db = request.warehouse_db or settings.warehouse_db
        
        logger.info("=" * 70)
        logger.info("FULL SYNC PIPELINE STARTED (FULL POWER MODE)")
        logger.info("=" * 70)
        logger.info(f"Source: {source_db}")
        logger.info(f"Warehouse: {warehouse_db}")
        
        result = {
            "status": "completed",
            "source_db": source_db,
            "warehouse_db": warehouse_db,
            "timestamp": datetime.now().isoformat(),
            "pipeline": {
                "schema_detection": {},
                "table_rebuild": {},
                "data_sync": {}
            }
        }
        
        # STEP 0: Orphan Detection (find warehouse tables without source)
        logger.info("\n" + "="*70)
        logger.info("STEP 0: ORPHAN DETECTION")
        logger.info("="*70)
        
        import pymysql
        conn = pymysql.connect(
            host=os.getenv('STARROCKS_HOST', '172.16.10.13'),
            port=int(os.getenv('STARROCKS_PORT', 9030)),
            user=os.getenv('STARROCKS_USER', 'root'),
            password=os.getenv('STARROCKS_PASSWORD', ''),
            charset='utf8mb4',
            cursorclass=pymysql.cursors.DictCursor
        )
        cursor = conn.cursor()
        
        # Get all fact/dim tables in warehouse
        cursor.execute(f"""
            SELECT TABLE_NAME 
            FROM information_schema.tables 
            WHERE TABLE_SCHEMA = '{warehouse_db}' 
            AND (TABLE_NAME LIKE 'fact_%' OR TABLE_NAME LIKE 'dim_%')
        """)
        warehouse_tables = [row['TABLE_NAME'] for row in cursor.fetchall()]
        
        # Get all tables in source
        cursor.execute(f"""
            SELECT TABLE_NAME 
            FROM information_schema.tables 
            WHERE TABLE_SCHEMA = '{source_db}'
        """)
        source_tables_raw = [row['TABLE_NAME'] for row in cursor.fetchall()]
        
        # Helper function: replicate warehouse builder's naming logic
        def get_warehouse_table_name(source_table: str, table_type: str) -> str:
            """
            Replicate the warehouse builder's table naming logic.
            
            Dimensions: dim_{table_name without crm_/ops_ and without _master/_type}
            Facts: fact_{table_name without crm_/ops_}
            """
            if table_type == 'dim':
                # Remove common prefixes and suffixes for dimensions
                clean_name = source_table
                for prefix in ['crm_', 'ops_', 'hrms_', 'act_', 'ph_', 'opm_']:
                    if clean_name.startswith(prefix):
                        clean_name = clean_name[len(prefix):]
                        break
                # Remove common suffixes
                clean_name = clean_name.replace('_master', '').replace('_type', '')
                return f"dim_{clean_name}"
            else:  # fact
                # Remove common prefixes only
                clean_name = source_table
                for prefix in ['crm_', 'ops_', 'hrms_', 'act_', 'ph_', 'opm_']:
                    if clean_name.startswith(prefix):
                        clean_name = clean_name[len(prefix):]
                        break
                return f"fact_{clean_name}"
        
        # Build source→warehouse mapping
        source_to_warehouse_map = {}
        for source_table in source_tables_raw:
            # Try both dim and fact variants
            dim_name = get_warehouse_table_name(source_table, 'dim')
            fact_name = get_warehouse_table_name(source_table, 'fact')
            source_to_warehouse_map[dim_name] = source_table
            source_to_warehouse_map[fact_name] = source_table
        
        # Find orphans
        orphaned_warehouse_tables = []
        for wh_table in warehouse_tables:
            if wh_table not in source_to_warehouse_map:
                orphaned_warehouse_tables.append(wh_table)
        
        # Get unique source tables that are orphaned
        orphaned_tables = list(set([
            wh_table.replace('fact_', '').replace('dim_', '') 
            for wh_table in orphaned_warehouse_tables
        ]))
        
        result["pipeline"]["orphan_detection"] = {
            "orphaned_warehouse_tables": orphaned_warehouse_tables,
            "orphaned_source_tables": orphaned_tables,
            "count": len(orphaned_warehouse_tables)
        }
        
        logger.info(f"  ✓ Found {len(orphaned_warehouse_tables)} orphaned warehouse tables")
        if orphaned_warehouse_tables:
            logger.info(f"  Examples: {orphaned_warehouse_tables[:5]}")
        
        cursor.close()
        conn.close()
        
        # STEP 1: Detect schema changes
        logger.info("\n" + "="*70)
        logger.info("STEP 1/3: DETECTING SCHEMA CHANGES")
        logger.info("="*70)
        
        detector = SchemaChangeDetector(source_db, warehouse_db)
        
        # Capture current and last snapshot
        current_schema = detector.capture_current_schema()
        last_snapshot = detector.get_last_snapshot()
        changes = detector.detect_changes(current_schema, last_snapshot)
        detector.save_snapshot(current_schema)
        
        new_tables = changes.get("new_tables", [])
        modified_tables = changes.get("modified_tables", [])
        dropped_tables = changes.get("dropped_tables", [])
        
        result["pipeline"]["schema_detection"] = {
            "new_tables": new_tables,
            "modified_tables": modified_tables,
            "dropped_tables": dropped_tables,
            "total_changes": len(new_tables) + len(modified_tables) + len(dropped_tables)
        }
        
        logger.info(f"  ✓ New tables: {len(new_tables)}")
        logger.info(f"  ✓ Modified tables: {len(modified_tables)}")
        logger.info(f"  ✓ Dropped tables: {len(dropped_tables)}")
        
        # STEP 2: Build/Rebuild changed tables
        tables_to_rebuild = new_tables + modified_tables
        
        if tables_to_rebuild:
            logger.info("\n" + "="*70)
            logger.info(f"STEP 2/3: BUILDING {len(tables_to_rebuild)} TABLES")
            logger.info("="*70)
            
            rebuilder = TargetedWarehouseRebuilder(source_db, warehouse_db)
            rebuilder.rebuild_tables(tables_to_rebuild)
            
            result["pipeline"]["table_rebuild"] = {
                "tables_rebuilt": tables_to_rebuild,
                "count": len(tables_to_rebuild)
            }
            
            logger.info(f"  ✓ Built/rebuilt {len(tables_to_rebuild)} tables")
        else:
            logger.info("\n" + "="*70)
            logger.info("STEP 2/3: No tables to rebuild")
            logger.info("="*70)
            result["pipeline"]["table_rebuild"] = {
                "tables_rebuilt": [],
                "count": 0
            }
        
        # STEP 2.5: Clean up orphaned warehouse tables (tables with no source)
        orphaned_warehouse_tables = result["pipeline"]["orphan_detection"].get("orphaned_warehouse_tables", [])
        
        if orphaned_warehouse_tables:
            logger.info("\n" + "="*70)
            logger.info(f"CLEANUP: DROPPING {len(orphaned_warehouse_tables)} ORPHANED WAREHOUSE TABLES")
            logger.info("="*70)
            
            import pymysql
            conn = pymysql.connect(
                host=os.getenv('STARROCKS_HOST', '172.16.10.13'),
                port=int(os.getenv('STARROCKS_PORT', 9030)),
                user=os.getenv('STARROCKS_USER', 'root'),
                password=os.getenv('STARROCKS_PASSWORD', ''),
                charset='utf8mb4',
                cursorclass=pymysql.cursors.DictCursor
            )
            cursor = conn.cursor()
            
            dropped_count = 0
            for wh_table in orphaned_warehouse_tables:
                try:
                    # Drop the warehouse table directly
                    cursor.execute(f"DROP TABLE IF EXISTS `{warehouse_db}`.`{wh_table}`")
                    logger.info(f"  ✓ Dropped: {wh_table}")
                    dropped_count += 1
                    
                    # Also drop associated MV if it's a fact table
                    if wh_table.startswith('fact_'):
                        mv_name = f"mv_{wh_table}_daily"
                        try:
                            cursor.execute(f"DROP TABLE IF EXISTS `{warehouse_db}`.`{mv_name}`")
                            logger.info(f"  ✓ Dropped MV: {mv_name}")
                            dropped_count += 1
                        except Exception as e:
                            logger.debug(f"  Could not drop MV {mv_name}: {e}")
                    
                except Exception as e:
                    logger.error(f"  ✗ Failed to drop {wh_table}: {e}")
            
            conn.commit()
            cursor.close()
            conn.close()
            
            result["pipeline"]["table_cleanup"] = {
                "orphaned_warehouse_tables": orphaned_warehouse_tables,
                "objects_dropped": dropped_count
            }
            
            logger.info(f"  ✓ Cleaned up {dropped_count} warehouse objects")
        else:
            result["pipeline"]["table_cleanup"] = {
                "orphaned_warehouse_tables": [],
                "objects_dropped": 0
            }
        
        # STEP 3: Sync data
        logger.info("\n" + "="*70)
        logger.info("STEP 3/3: SYNCING DATA")
        logger.info("="*70)
        
        syncer = IncrementalDataSync(source_db, warehouse_db)
        syncer.sync_all()
        
        result["pipeline"]["data_sync"] = {
            "completed": True,
            "message": "Data sync completed for all tables"
        }
        
        logger.info(f"  ✓ Data sync completed")
        
        logger.info("\n" + "=" * 70)
        logger.info("FULL SYNC PIPELINE COMPLETED ✅")
        logger.info("=" * 70)
        
        sync_status["last_sync"] = datetime.now()
        
        return result
        
    except Exception as e:
        logger.error(f"Full sync failed: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/build/initial", response_model=SyncResponse)
async def build_initial_warehouse(
    request: BuildRequest = None,
    background_tasks: BackgroundTasks = None
):
    """
    Build entire warehouse from scratch (INITIAL LOAD).
    
    Request Body (optional):
    {
        "source_db": "c1s1_billing_crm_dev_starrocks",  // optional
        "warehouse_db": "c1s1_billing_v1"                // optional
    }
    
    If not provided, uses values from .env
    
    This endpoint:
    1. Runs warehouse discovery on source database
    2. Classifies all tables as DIMENSION or FACT
    3. Creates all dim_* tables with surrogate keys
    4. Creates all fact_* tables with measures and foreign keys
    5. Creates all mv_* materialized views for aggregations
    6. Loads all historical data from source to warehouse
    
    Use this for:
    - First-time warehouse setup
    - Complete warehouse rebuild
    - New warehouse database creation
    """
    try:
        from auto_warehouse_discovery import AutoWarehouseDiscovery
        from auto_warehouse_builder import AutoWarehouseBuilder
        import json
        import tempfile
        
        # Use payload values or fall back to .env
        if request is None:
            request = BuildRequest()
        
        source_database = request.source_db or settings.source_db
        warehouse_database = request.warehouse_db or settings.warehouse_db
        
        logger.info("Starting initial warehouse build...")
        logger.info(f"Source DB: {source_database}")
        logger.info(f"Warehouse DB: {warehouse_database}")
        
        # Step 1: Discovery
        logger.info("Step 1/3: Discovering tables...")
        discovery = AutoWarehouseDiscovery(
            source_db=source_database,
            target_db=warehouse_database
        )
        
        # Analyze all tables
        profiles = discovery.analyze_all()
        
        # Export to temp file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            discovery_file = f.name
        
        discovery.export_to_json(profiles, discovery_file)
        
        # Load the exported data to get stats
        with open(discovery_file, 'r') as f:
            discovery_data = json.load(f)
        
        logger.info(f"  Found {discovery_data['total_tables']} tables")
        logger.info(f"  - Dimensions: {len(discovery_data['dimensions'])}")
        logger.info(f"  - Facts: {len(discovery_data['facts'])}")
        
        # Step 2: Build warehouse
        logger.info("Step 2/3: Building warehouse objects...")
        builder = AutoWarehouseBuilder(discovery_file)
        builder.build_all()
        
        # Step 3: Update sync status
        logger.info("Step 3/3: Updating status...")
        sync_status["last_sync"] = datetime.now()
        sync_status["tables_processed"] = discovery_data['total_tables']
        sync_status["tables_failed"] = 0
        
        # Cleanup temp file
        import os
        os.unlink(discovery_file)
        
        logger.info("✅ Initial warehouse build completed!")
        
        return SyncResponse(
            status="completed",
            message=f"Initial warehouse build completed: {len(discovery_data['dimensions'])} dimensions, {len(discovery_data['facts'])} facts created",
            tables_affected=discovery_data['total_tables'],
            timestamp=datetime.now()
        )
        
    except Exception as e:
        logger.error(f"Initial warehouse build failed: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500, 
            detail=f"Initial warehouse build failed: {str(e)}"
        )


@app.get("/status")
def get_status():
    """Get current sync status."""
    return sync_status


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app,
        host=settings.api_host,
        port=settings.api_port,
        workers=1  # Single worker for testing
    )
