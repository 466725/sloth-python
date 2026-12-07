#!/usr/bin/env bash
set -euo pipefail

repo_root="${GITHUB_WORKSPACE:?GITHUB_WORKSPACE must be set}"

target_branch="${AUTO_FIX_BRANCH:?AUTO_FIX_BRANCH must be set}"
auto_fix_apps="${AUTO_FIX_APPS:-}"

: "${AUTO_FIX_OUTPUT:?AUTO_FIX_OUTPUT must be set}"
: "${AUTO_FIX_PATCH:?AUTO_FIX_PATCH must be set}"

mkdir -p "$(dirname "$AUTO_FIX_OUTPUT")"
mkdir -p "$(dirname "$AUTO_FIX_PATCH")"
printf 'changed=false\n' > "$AUTO_FIX_OUTPUT"

cd "$repo_root"

current_branch="$(git branch --show-current)"
if [[ "$current_branch" != "$target_branch" ]]; then
  echo "Expected checked-out branch '$target_branch', found '$current_branch'." >&2
  exit 1
fi

if [[ -z "$auto_fix_apps" ]]; then
  echo "No frontend package files changed; skipping auto-fix."
  exit 0
fi

lint_failed=0
format_failed=0

run_fixers() {
  local app_dir="$1"
  local lint_status=0
  local format_status=0

  cd "$repo_root/$app_dir"

  if [[ "$app_dir" == "apps/dsa-web-cypress-tests" ]]; then
    CYPRESS_INSTALL_BINARY=0 npm ci
  else
    npm ci
  fi

  npm run lint -- --fix --max-warnings 0 || lint_status=$?
  if (( lint_status == 0 )); then
    npm run format || format_status=$?
  else
    echo "Skipping Prettier after ESLint failed in $app_dir." >&2
  fi

  if (( lint_status != 0 )); then
    echo "ESLint reported remaining issues in $app_dir." >&2
    lint_failed=1
  fi
  if (( format_status != 0 )); then
    echo "Formatting failed in $app_dir." >&2
    format_failed=1
  fi
}

read -r -a app_dirs <<< "$auto_fix_apps"
for app_dir in "${app_dirs[@]}"; do
  case "$app_dir" in
    apps/dsa-web|apps/dsa-web-cypress-tests|apps/dsa-web-playwright-tests) ;;
    *)
      echo "Unsupported frontend package: $app_dir" >&2
      exit 1
      ;;
  esac
  echo "Running auto-fixers for $app_dir."
  run_fixers "$app_dir"
done

if (( lint_failed != 0 )); then
  echo "One or more ESLint auto-fix runs failed; no auto-fix patch will be uploaded." >&2
fi
if (( format_failed != 0 )); then
  echo "One or more Prettier runs failed; no auto-fix patch will be uploaded." >&2
fi
if (( lint_failed != 0 || format_failed != 0 )); then
  exit 1
fi

cd "$repo_root"
git add -u -- \
  apps/dsa-web \
  apps/dsa-web-cypress-tests \
  apps/dsa-web-playwright-tests

if git diff --cached --quiet; then
  echo "No frontend lint or formatting fixes were needed."
  exit 0
fi

git diff --cached --binary > "$AUTO_FIX_PATCH"
printf 'changed=true\n' > "$AUTO_FIX_OUTPUT"
