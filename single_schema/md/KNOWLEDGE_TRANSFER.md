# Knowledge Transfer: StarRocks Warehouse CRUD Automation

## Current Status Summary

| Operation | Status | Details |
|-----------|--------|---------|
| **CREATE** | ✅ Working | New tables auto-detected and built as fact/dim tables |
| **INSERT** | ✅ Working | New records sync to warehouse correctly |
| **DELETE** | ✅ Working | Deleted records removed from warehouse (id=22 test passed) |
| **UPDATE** | ❌ NOT WORKING | Modified records do NOT sync to warehouse |

---

## What We Accomplished

### 1. Fixed DELETE Detection
**File:** `/home/voltus-wave/starrocks/incremental_data_sync.py`

**What was added:**
- DELETE detection compares warehouse IDs vs source IDs
- Finds orphaned records (in warehouse but not in source)
- Deletes them automatically after each sync

**Test Result:**
```
INSERT id=22 → Synced ✅
DELETE id=22 from source → Removed from warehouse ✅
```

### 2. Attempted UPDATE Fix (FAILED)
**Goal:** Detect when records are modified in source and sync changes

**Approach Tried:**
- Compare `source.updated_at` with `warehouse.updated_at`
- If source newer → DELETE old + INSERT new

**Why It Failed:**
Tables without `id` column broke with error:
```
Column 's.id' cannot be resolved
```

**Fix Applied:**
- Added check: only use JOIN if table has `id` column
- Fallback to row count for tables without `id`

**Current Problem:**
Even with `id` column, UPDATE still doesn't work for `sreekar_new_record_test`:
- Source: student_name='aaaanaaannyaaa', updated_at='12:28:24'
- Warehouse: student_name='Rohit', updated_at='12:28:24'
- Timestamps are EQUAL → No update detected

---

## Root Cause of UPDATE Failure

### The Core Issue
The sync logic is:
```sql
WHERE source.updated_at > warehouse.updated_at
```

**Problem:** If timestamps are equal, NO update happens!

**How This Happened:**
1. User updated source: name='aaaanaaannyaaa'
2. A previous buggy sync copied `updated_at` timestamp to warehouse
3. But didn't copy the actual `student_name` field
4. Now both have same timestamp but different data
5. Current query sees "12:28:24 = 12:28:24" → NO UPDATE

### Why Timestamps Became Equal
In earlier sync attempts, the warehouse got the `updated_at` value from source, but the INSERT/DELETE logic had bugs that prevented the actual data from syncing.

---

## Files Modified

### `/home/voltus-wave/starrocks/incremental_data_sync.py`

**Key Changes:**

1. **Lines 103-125:** Changed timestamp column priority
   - Prioritizes `updated_at` > `modified_at` > `created_at`
   - Falls back to `exam_date` if no update timestamp

2. **Lines 127-165:** UPDATE detection logic
   - Checks if warehouse has same timestamp column as source
   - Compares source timestamp vs warehouse timestamp using JOIN
   - Only works if table has `id` column
   - Falls back to row count if no `id`

3. **Lines 206-225:** DELETE old records before INSERT
   - Deletes records from warehouse that need updating
   - Uses JOIN to find changed records
   - Only if table has `id` column

4. **Lines 228-280:** INSERT changed records
   - Separate logic for fact tables vs dimension tables
   - Uses subquery to find which records changed
   - Only if table has `id` column

5. **Lines 285-320:** DELETE detection (NEW)
   - Compares all IDs in warehouse vs source
   - Finds deleted_ids = warehouse_ids - source_ids
   - Deletes orphaned records

**Lines Added:** ~100 lines
**Complexity:** High - many edge cases to handle

---

## Current State of Code

### What Works
```python
# DELETE detection - WORKING
if 'id' in common_cols and has_id_column:
    warehouse_ids = get_warehouse_ids()
    source_ids = get_source_ids()
    deleted_ids = warehouse_ids - source_ids
    DELETE FROM warehouse WHERE id IN (deleted_ids)
```

### What Doesn't Work
```python
# UPDATE detection - BROKEN
WHERE source.updated_at > warehouse.updated_at
# Problem: If timestamps are equal, nothing happens!
```

---

## Test Results

### DELETE Test ✅
```
Source before: id=21, id=22
Warehouse before: id=21, id=22

Action: DELETE FROM source WHERE id=22
Sync

Source after: id=21
Warehouse after: id=21  ← CORRECTLY REMOVED id=22
```

### UPDATE Test ❌
```
Source before: id=21, name='Rohit', updated_at='11:55:17'
Warehouse before: id=21, name='Rohit', updated_at='11:55:17'

Action: UPDATE source SET name='aaaanaaannyaaa', updated_at='12:28:24'
Sync (buggy)

Source after: id=21, name='aaaanaaannyaaa', updated_at='12:28:24'
Warehouse after: id=21, name='Rohit', updated_at='12:28:24'
                                      ↑ Copied timestamp but NOT name!

Now both have same timestamp → Future syncs see no difference
```

---

## Why UPDATE Is Hard

### The Fundamental Problem
In data warehousing, detecting UPDATE requires one of:

1. **Timestamp comparison** (what we tried)
   - Requires `updated_at` column in source
   - Requires user to update timestamp on every change
   - Fails if timestamps become equal

2. **Hash comparison** (better but complex)
   - Compute hash of all fields
   - Compare hashes
   - Update if different

3. **Full reload** (simple but slow)
   - TRUNCATE + INSERT all data
   - Works but slow for millions of rows

### Our Current Approach Issues
- Uses timestamp comparison
- Breaks if timestamps equal
- Breaks if no `id` column
- Breaks if no `updated_at` column
- Too many edge cases

---

## Recommendations

### Option 1: Fix Current Approach (Medium Effort)
**Change the comparison logic:**
```python
# Instead of just timestamp comparison
WHERE source.updated_at > warehouse.updated_at

# Use ANY difference detection
WHERE (source.updated_at > warehouse.updated_at)
   OR (source.field1 != warehouse.field1)
   OR (source.field2 != warehouse.field2)
   ...
```

**Pros:** Catches all changes
**Cons:** Slow for wide tables, must compare all fields

### Option 2: Hash-Based Detection (Hard, Best)
```python
# Add hash column to source tables
ALTER TABLE source ADD COLUMN row_hash VARCHAR(64);

# Update hash on every change
UPDATE source 
SET field='value', 
    row_hash=MD5(CONCAT(field1, field2, ...)),
    updated_at=NOW();

# Sync compares hashes
WHERE source.row_hash != warehouse.row_hash
```

**Pros:** Fast, reliable, catches all changes
**Cons:** Requires source table modifications

### Option 3: Simple Full Reload (Easy, Slow)
```python
# For tables with updated_at
if source_count != warehouse_count:
    TRUNCATE warehouse
    INSERT ALL from source
```

**Pros:** Simple, always works
**Cons:** Slow for large tables

### Option 4: Just Fix The Broken Record (Quick Workaround)
```sql
-- Force warehouse to reload this specific record
DELETE FROM warehouse WHERE id=21;

-- Re-run sync (will insert as new)
```

**Pros:** Unblocks testing immediately
**Cons:** Doesn't fix underlying issue

---

## Next Steps

### Immediate (to unblock)
1. Fix the one broken record (id=21) manually
2. Test UPDATE again with fresh data
3. Make sure user updates BOTH data AND timestamp

### Short Term (production fix)
1. Pick one of the 4 options above
2. Implement it properly
3. Test thoroughly
4. Document requirements for users

### Long Term (best practice)
1. Add hash columns to all source tables
2. Use hash-based change detection
3. Automatic timestamp updates via triggers
4. Comprehensive test suite

---

## Key Files

- `/home/voltus-wave/starrocks/incremental_data_sync.py` - Main sync logic
- `/home/voltus-wave/starrocks/api/main.py` - API endpoints
- `/home/voltus-wave/starrocks/logs/api.log` - Sync logs

## API Endpoint

```bash
curl -X POST http://localhost:8000/sync/full \
  -H "Content-Type: application/json" \
  -d '{"warehouse_db": "sreekar_test_db"}'
```

---

## Summary

**What's Working:**
- CREATE/INSERT/DELETE all work correctly
- 415 tables syncing successfully
- Orphan cleanup functional
- DELETE detection proven with tests

**What's Broken:**
- UPDATE does not sync modified records
- Root cause: Timestamp comparison too simplistic
- Specific issue: Equal timestamps prevent detection
- Affects all tables that get updates

**Impact:**
- Users can add/delete records fine
- Cannot modify existing records reliably
- Warehouse data becomes stale for updates

**Resolution Needed:**
Choose and implement one of the 4 recommended options above.
