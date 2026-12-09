#!/usr/bin/env bash
# Fails when Claude is the author or a co-author of a commit.
#   check_claude_attribution.sh <commit-msg-file>   commit-msg hook: the commit being made
#   check_claude_attribution.sh <base>..<head>      CI: every commit in the range
set -euo pipefail

pattern='claude|anthropic\.com'

# $1 describes the commit, $2 holds its author line and Co-authored-by lines
check() {
  local hits
  hits="$(grep -iE "$pattern" <<<"$2" || true)"
  if [ -n "$hits" ]; then
    echo "error: Claude is the author or a co-author of $1:" >&2
    sed 's/^/  /' <<<"$hits" >&2
    return 1
  fi
}

co_authors() { grep -i '^co-authored-by:' || true; }

if [ -f "$1" ]; then
  check "this commit" "$(git var GIT_AUTHOR_IDENT)
$(co_authors <"$1")"
  exit
fi

fail=0
for commit in $(git rev-list "$1"); do
  check "$(git log -1 --format='%h "%s"' "$commit")" "$(git log -1 --format='%an <%ae>' "$commit")
$(git log -1 --format=%B "$commit" | co_authors)" || fail=1
done
exit "$fail"
