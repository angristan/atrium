#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
export BLOOD_OFFLINE=1

# Opt in to just the edited test files. Never turn an empty selection into
# Blood's bare `test` (the entire workspace).
if [[ ${1-} == --changed-tests ]]; then
    shift
    base=${1-HEAD}
    if (( $# > 1 )) || [[ -z $base || $base == -?* ]]; then
        echo "Usage: $0 --changed-tests [commit|-]" >&2
        exit 2
    fi
    if [[ $base == - ]]; then
        paths=$(cat)
    else
        commit=$(git rev-parse --verify "$base^{commit}")
        paths=$(git diff --name-only --no-renames "$commit" -- '*_tests.blood' &&
            git ls-files --others --exclude-standard -- '*_tests.blood')
    fi
    set --
    while IFS= read -r path; do
        [[ -n $path ]] || continue
        if [[ ! $path =~ ^(app|sdk|bench)/[a-zA-Z0-9_]+_tests\.blood$ || ! -f $path || -L $path ]]; then
            echo "Missing or unsupported test file: $path" >&2
            exit 2
        fi
        set -- "$@" "$path"
    done <<< "$paths"
    if (( ! $# )); then
        echo "No *_tests.blood files selected. Specify a test file or --all." >&2
        exit 2
    fi
    printf 'Testing only %s\n' "$@" >&2
    exec blood --frozen test "$@"
fi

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
        app/*.blood|sdk/*.blood|bench/*.blood) ;;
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
