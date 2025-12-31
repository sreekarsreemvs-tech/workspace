#!/bin/bash
# Push StarRocks Automation to GitHub
# Repository: https://github.com/sreekarsreemvs-tech/workspace.git

cd /home/voltus-wave/starrocks

echo "=========================================="
echo "Pushing StarRocks to GitHub"
echo "=========================================="

# Step 1: Initialize git (if not already)
if [ ! -d .git ]; then
    echo "Initializing git repository..."
    git init
    git branch -M main
else
    echo "Git repository already initialized"
fi

# Step 2: Configure git (if not already)
if [ -z "$(git config user.name)" ]; then
    echo "Configuring git user..."
    read -p "Enter your name: " name
    read -p "Enter your email: " email
    git config user.name "$name"
    git config user.email "$email"
else
    echo "Git user already configured"
fi

# Step 3: Check for secrets
echo ""
echo "Security check: Verifying .env is ignored..."
if git check-ignore .env > /dev/null 2>&1; then
    echo "✅ .env is properly ignored (safe)"
else
    echo "❌ WARNING: .env might be committed!"
    exit 1
fi

# Step 4: Show status
echo ""
echo "Current status:"
git status

# Step 5: Add files
echo ""
read -p "Add all files? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    echo "Adding files..."
    git add .

    echo ""
    echo "Files staged for commit:"
    git status
fi

# Step 6: Commit
echo ""
read -p "Create commit? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    echo "Enter commit message (or press Enter for default):"
    read commit_msg

    if [ -z "$commit_msg" ]; then
        commit_msg="Initial commit: StarRocks Data Warehouse Automation

- Production single-schema system (single_schema/)
- Multi-schema POC (MULTISCHEMAS/)
- Automated classification and sync
- Complete documentation"
    fi

    git commit -m "$commit_msg"
fi

# Step 7: Add remote
echo ""
echo "Adding remote repository..."
if git remote get-url origin > /dev/null 2>&1; then
    echo "Remote 'origin' already exists:"
    git remote get-url origin
    read -p "Update remote URL? (y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        git remote set-url origin https://github.com/sreekarsreemvs-tech/workspace.git
    fi
else
    git remote add origin https://github.com/sreekarsreemvs-tech/workspace.git
fi

# Step 8: Push
echo ""
echo "=========================================="
echo "Ready to push to GitHub!"
echo "Repository: https://github.com/sreekarsreemvs-tech/workspace.git"
echo "=========================================="
read -p "Push to GitHub now? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    echo "Pushing to GitHub..."
    git push -u origin main

    if [ $? -eq 0 ]; then
        echo ""
        echo "=========================================="
        echo "✅ SUCCESS! Code pushed to GitHub"
        echo "=========================================="
        echo "View at: https://github.com/sreekarsreemvs-tech/workspace"
    else
        echo ""
        echo "❌ Push failed. You may need to:"
        echo "1. Set up SSH keys (if using git@github.com)"
        echo "2. Use personal access token (if using HTTPS)"
        echo "3. Check repository permissions"
    fi
else
    echo ""
    echo "Push cancelled. To push manually later:"
    echo "git push -u origin main"
fi
