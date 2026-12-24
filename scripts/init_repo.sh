#!/usr/bin/env bash
# Initialise git with main and develop branches and push to your GitHub repo.
# Usage: bash scripts/init_repo.sh https://github.com/<your-username>/fraud-investigation-copilot.git
set -euo pipefail
REMOTE="${1:?pass your GitHub repo URL}"

git init -b main
git add .
git commit -m "Initial release: fraud investigation copilot v0.1.0"
git tag v0.1.0
git branch develop
git remote add origin "$REMOTE"
git push -u origin main
git push -u origin develop
git push origin v0.1.0
echo "Pushed main, develop and tag v0.1.0. Next: set main as the default branch and add branch protection."
