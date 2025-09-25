#!/usr/bin/env bash
# Bootstrap a GitHub repo called "overnight-think.ai" and push the current project.
# Requirements:
#   - git 2.30+
#   - curl
#   - A personal access token with repo scope exported as GITHUB_TOKEN
#   - Your GitHub username exported as GITHUB_USERNAME
#
# Usage:
#   chmod +x scripts/create_github_repo.sh
#   ./scripts/create_github_repo.sh [--private|--public] [--default-branch main]

set -euo pipefail

REPO_NAME="overnight-think.ai"
VISIBILITY="public"
DEFAULT_BRANCH="main"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --private)
      VISIBILITY="private"
      shift
      ;;
    --public)
      VISIBILITY="public"
      shift
      ;;
    --default-branch)
      DEFAULT_BRANCH="$2"
      shift 2
      ;;
    *)
      echo "Unknown argument: $1" >&2
      exit 1
      ;;
  esac
done

# Resolve GitHub username if not provided up front
if [[ -z "${GITHUB_USERNAME:-}" ]]; then
  if command -v gh >/dev/null 2>&1; then
    set +e
    GH_LOGIN=$(gh api user -q .login 2>/dev/null)
    GH_STATUS=$?
    set -e
    if [[ $GH_STATUS -eq 0 && -n "$GH_LOGIN" ]]; then
      GITHUB_USERNAME="$GH_LOGIN"
      echo "Detected GitHub username: $GITHUB_USERNAME"
    fi
  fi
  while [[ -z "${GITHUB_USERNAME:-}" ]]; do
    read -r -p "GitHub username: " GITHUB_USERNAME
  done
fi

# Resolve GitHub token, preferring env var, then gh auth token, then prompt
if [[ -z "${GITHUB_TOKEN:-}" ]]; then
  if command -v gh >/dev/null 2>&1; then
    set +e
    GH_TOKEN=$(gh auth token 2>/dev/null)
    GH_STATUS=$?
    set -e
    if [[ $GH_STATUS -eq 0 && -n "$GH_TOKEN" ]]; then
      GITHUB_TOKEN="$GH_TOKEN"
      echo "Using token from gh auth"
    fi
  fi
  while [[ -z "${GITHUB_TOKEN:-}" ]]; do
    read -r -s -p "GitHub personal access token (repo scope): " GITHUB_TOKEN
    echo
  done
fi

: "${GITHUB_USERNAME:?A GitHub username is required}"
: "${GITHUB_TOKEN:?A GitHub personal access token with repo scope is required}"

if ! command -v git >/dev/null 2>&1; then
  echo "git not found" >&2
  exit 1
fi

if ! command -v curl >/dev/null 2>&1; then
  echo "curl not found" >&2
  exit 1
fi

if ! command -v jq >/dev/null 2>&1; then
  echo "jq not found" >&2
  exit 1
fi

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  git init
fi

if [[ ! -f .gitignore ]]; then
  cat <<'GI' > .gitignore
__pycache__/
*.pyc
*.pyo
*.log
.DS_Store
.eggs/
*.egg-info/
.dist/
build/
.env
.venv/
venv/
.envrc
coverage.xml
htmlcov/
.pytest_cache/

# Local run artifacts
.data/
data/runs/
data/artifacts/
GI
  git add .gitignore
fi

git config --global init.defaultBranch "$DEFAULT_BRANCH" >/dev/null 2>&1 || true

git add .

git status --short
read -r -p "Proceed with commit and push to GitHub repo '$REPO_NAME'? [y/N] " CONFIRM
if [[ ! "$CONFIRM" =~ ^[Yy]$ ]]; then
  echo "Aborting." >&2
  exit 1
fi

if ! git diff --cached --quiet; then
  git commit -m "Initial commit" || true
fi

CURRENT_BRANCH=$(git branch --show-current)
if [[ -n "$CURRENT_BRANCH" && "$CURRENT_BRANCH" != "$DEFAULT_BRANCH" ]]; then
  git branch -M "$DEFAULT_BRANCH"
fi

API_PAYLOAD=$(jq -n \
  --arg name "$REPO_NAME" \
  --argjson private $( [[ "$VISIBILITY" == "private" ]] && echo true || echo false ) \
  '{name: $name, private: $private}'
)

# Create repo via GitHub REST API (idempotent)
CREATE_RESP=$(curl -sS -w '\n%{http_code}' \
  -H "Accept: application/vnd.github+json" \
  -H "Authorization: Bearer ${GITHUB_TOKEN}" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  -d "$API_PAYLOAD" \
  https://api.github.com/user/repos)

HTTP_STATUS=$(echo "$CREATE_RESP" | tail -n1)
BODY=$(echo "$CREATE_RESP" | sed '$d')

if [[ "$HTTP_STATUS" == "201" ]]; then
  echo "GitHub repo created: $REPO_NAME"
elif [[ "$HTTP_STATUS" == "422" ]]; then
  echo "GitHub repo already exists, continuing" >&2
else
  echo "Failed to create repo (status $HTTP_STATUS):" >&2
  echo "$BODY" >&2
  exit 1
fi

GIT_REMOTE_URL="git@github.com:${GITHUB_USERNAME}/${REPO_NAME}.git"
if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "$GIT_REMOTE_URL"
else
  git remote add origin "$GIT_REMOTE_URL"
fi

git push -u origin "$DEFAULT_BRANCH"

echo "Repository pushed to https://github.com/${GITHUB_USERNAME}/${REPO_NAME}"
