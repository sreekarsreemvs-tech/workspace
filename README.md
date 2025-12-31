# StarRocks Data Warehouse Automation

## Directory Structure

```
/home/voltus-wave/starrocks/
│
├── single_schema/              ← PRODUCTION: Single-schema system (stable)
│   ├── *.py (7 scripts)
│   ├── .env
│   ├── PRODUCTION_README.md   ← Read this for production docs
│   └── md/ (architecture docs)
│
├── MULTISCHEMAS/              ← POC: Multi-schema support (experimental)
│   ├── README.md              ← Read this for POC docs
│   ├── multi_schema_*.py
│   └── config/schemas.json
│
├── api/                       ← API server (optional)
├── archive/                   ← Historical files
├── logs/                      ← Log files
└── BACKUP_SUMMARY.md          ← Backup information
```

---

## Quick Start

### For Production (Single-Schema)

See [single_schema/PRODUCTION_README.md](single_schema/PRODUCTION_README.md)

```bash
cd single_schema/
python3 auto_warehouse_discovery.py --source-db SOURCE --target-db WAREHOUSE
python3 auto_warehouse_builder.py
python3 incremental_data_sync.py --source-db SOURCE --warehouse-db WAREHOUSE
```

---

### For POC (Multi-Schema)

See [MULTISCHEMAS/README.md](MULTISCHEMAS/README.md)

```bash
cd MULTISCHEMAS/
python3 multi_schema_orchestrator.py --mode initial
python3 multi_schema_orchestrator.py --mode continuous --interval 5
```

---

## What's What?

| Directory | Purpose | Status |
|-----------|---------|--------|
| **single_schema/** | Production single-schema system | ✅ Stable, Tested |
| **MULTISCHEMAS/** | Multi-schema POC | 🔬 Experimental |
| **api/** | REST API for warehouse operations | ✅ Optional |
| **archive/** | Old files and reference implementations | 📦 Archive |

---

## Documentation

- **Single-Schema Architecture:** [single_schema/md/ARCHITECTURE.md](single_schema/md/ARCHITECTURE.md)
- **Implementation Notes:** [single_schema/md/KNOWLEDGE_TRANSFER.md](single_schema/md/KNOWLEDGE_TRANSFER.md)
- **Multi-Schema POC:** [MULTISCHEMAS/README.md](MULTISCHEMAS/README.md)
- **Backup Info:** [BACKUP_SUMMARY.md](BACKUP_SUMMARY.md)

---

## Project Status

**Production System:** Single-schema automation
- 563 tables processed
- 339 dimensions + 224 facts created
- Incremental sync working
- Schema change detection working

**POC:** Multi-schema support
- Schema prefix naming
- Enhanced metadata tracking
- Independent schema management
- Status: Development

---

## Choose Your Path

### I want to use the production system
→ Go to `single_schema/` and read `PRODUCTION_README.md`

### I want to work on multi-schema POC
→ Go to `MULTISCHEMAS/` and read `README.md`

### I want to understand the architecture
→ Read `single_schema/md/ARCHITECTURE.md`
