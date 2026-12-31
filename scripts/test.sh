#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
export BLOOD_OFFLINE=1

# Pass explicit filters and paths straight to Blood, even outside a checkout.
if (( $# )); then
    if [[ $1 == --all ]]; then shift; fi
    exec blood --frozen test "$@"
fi

all_tests() {
    echo "$1; running all tests." >&2
    exec blood --frozen test
}

# Porcelain quotes unusual paths, so they fall through to the full suite.
# Disable rename detection so we see the deletion side of a move.
changes=$(git --no-optional-locks status --porcelain=v1 --no-renames --untracked-files=all 2>/dev/null) \
    || all_tests "Git status unavailable"
while IFS= read -r change; do
    [[ -n $change ]] || continue
    path=${change:3}
    case "$path" in
        *.md|docs/*|LICENSE) continue ;;
        */package.blood) all_tests "Package manifest changed" ;;
        app/*.blood|sdk/matrix/*.blood|bench/*.blood) ;;
        *) all_tests "Changes outside Blood sources" ;;
    esac
    case "${change:0:2}" in
        '??'|' A'|'A '|'AM'|' M'|'M '|'MM') ;;
        *) all_tests "Source removed, replaced or conflicted" ;;
    esac
    [[ -f $path && ! -L $path ]] || all_tests "Missing or linked source"
    set -- "$@" "$path"
done <<< "$changes"

(( $# )) || all_tests "No local Blood edits"
printf 'Testing %s\n' "$@" >&2
exec blood --frozen test "$@"
