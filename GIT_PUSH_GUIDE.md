# Git Push Guide - StarRocks Data Warehouse Automation

## ✅ Ready to Push

Your project is now organized and ready for version control.

---

## What Will Be Pushed

### **Included (Production Code)**
- ✅ `single_schema/` - Production single-schema system (backed up)
- ✅ `MULTISCHEMAS/` - Multi-schema POC
- ✅ `api/` - API server (optional)
- ✅ `config/` - Configuration files
- ✅ `core/` - Core modules
- ✅ `orchestration/` - Orchestration scripts
- ✅ `services/` - Service modules
- ✅ `README.md` - Main documentation
- ✅ `BACKUP_SUMMARY.md` - Backup information
- ✅ `requirements.txt` - Python dependencies

### **Excluded (in .gitignore)**
- ❌ `.env` - Secrets (DATABASE CREDENTIALS)
- ❌ `logs/` - Log files
- ❌ `venv/` - Virtual environment
- ❌ `spark_install/` - Large Spark installation
- ❌ `__pycache__/` - Python cache
- ❌ `*.pyc` - Compiled Python
- ❌ `generated/` - Generated files
- ❌ `archive/old_outputs/` - Old outputs
- ❌ `results/*.json` - Discovery results (can be regenerated)

---

## Before You Push - Security Check

### ⚠️ CRITICAL: Remove Secrets

1. **Check .env is NOT tracked:**
```bash
git status | grep .env
# Should show nothing (file is ignored)
```

2. **Remove any hardcoded credentials:**
```bash
# Search for potential secrets
grep -r "password\|secret\|api_key" --include="*.py" --include="*.json" single_schema/ MULTISCHEMAS/
```

3. **Create .env.example:**
```bash
cp .env .env.example
# Edit .env.example and replace real values with placeholders
```

---

## Git Commands

### **First Time Setup**

```bash
cd /home/voltus-wave/starrocks

# Initialize git (if not already)
git init

# Check what will be committed
git status

# Add files
git add .

# Check what's staged
git status

# Create first commit
git commit -m "Initial commit: StarRocks Data Warehouse Automation

- Production single-schema system (single_schema/)
- Multi-schema POC (MULTISCHEMAS/)
- Automated classification and sync
- Complete documentation"

# Add remote (replace with your repo URL)
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPO.git

# Push to GitHub
git push -u origin main
```

---

## Recommended: Create .env.example

```bash
# Create template for others
cat > .env.example << 'EOF'
# MySQL Source Database
MYSQL_HOST=your-mysql-host.com
MYSQL_PORT=3306
MYSQL_USER=your_user
MYSQL_PASSWORD=your_password

# StarRocks Warehouse
STARROCKS_HOST=your-starrocks-host
STARROCKS_PORT=9030
STARROCKS_HTTP_PORT=8030
STARROCKS_USER=root
STARROCKS_PASSWORD=

# Default Databases
SOURCE_DB=your_source_database
WAREHOUSE_DB=your_warehouse_database

# API Configuration
API_HOST=0.0.0.0
API_PORT=8000
EOF

git add .env.example
git commit -m "Add environment template"
```

---

## Project Structure for Git

```
starrocks/
├── .gitignore                 ← Ignores secrets/logs/cache
├── .env.example              ← Template (safe to commit)
├── README.md                  ← Project overview
├── BACKUP_SUMMARY.md          ← Backup info
├── GIT_PUSH_GUIDE.md          ← This file
│
├── single_schema/             ← Production code
│   ├── *.py
│   ├── PRODUCTION_README.md
│   └── md/
│
├── MULTISCHEMAS/              ← POC code
│   ├── *.py
│   ├── README.md
│   └── config/
│
├── api/                       ← API server
├── config/                    ← Configs
├── core/                      ← Core modules
└── orchestration/             ← Orchestration
```

---

## Files Size Check

```bash
# Check for large files before pushing
find . -type f -size +10M -not -path "./venv/*" -not -path "./spark_install/*"

# If large files found, add to .gitignore
```

---

## What NOT to Push

### ❌ Never Push These:
1. `.env` - Contains database passwords
2. `logs/` - Contains sensitive query logs
3. `venv/` - Too large (1GB+)
4. `spark_install/` - Too large (500MB+)
5. `__pycache__/` - Generated files
6. Personal API keys or tokens

### ✅ Safe to Push:
1. Python source code
2. Documentation (*.md)
3. Configuration templates
4. Requirements.txt
5. .gitignore

---

## After Pushing - Setup Instructions for Team

Add this to your README:

```markdown
## Setup Instructions

1. Clone repository
   ```bash
   git clone https://github.com/YOUR_USERNAME/YOUR_REPO.git
   cd starrocks
   ```

2. Create virtual environment
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

3. Install dependencies
   ```bash
   pip install -r requirements.txt
   ```

4. Configure environment
   ```bash
   cp .env.example .env
   # Edit .env with your database credentials
   ```

5. Run production system
   ```bash
   cd single_schema/
   python3 auto_warehouse_discovery.py --source-db SOURCE --target-db WAREHOUSE
   ```
```

---

## Quick Checklist

Before `git push`, verify:

- [ ] `.env` is in `.gitignore` ✅
- [ ] No hardcoded passwords in code ✅
- [ ] `.env.example` created with placeholders ✅
- [ ] Large files excluded (venv/, spark_install/) ✅
- [ ] README.md is updated ✅
- [ ] All documentation is complete ✅
- [ ] Secrets removed from all files ✅

---

## Common Issues

### Issue: .env already tracked

```bash
# Remove from git but keep file
git rm --cached .env
git commit -m "Remove .env from tracking"
```

### Issue: Large files in history

```bash
# Use git-filter-branch or BFG Repo Cleaner
# (Search online for specific instructions)
```

---

## Summary

**Ready to push:**
```bash
git add .
git commit -m "Your message"
git push origin main
```

**Protected:**
- ✅ Database credentials (.env ignored)
- ✅ Logs excluded
- ✅ Large files excluded

**Included:**
- ✅ All source code
- ✅ Documentation
- ✅ Configuration templates
- ✅ Production and POC systems
