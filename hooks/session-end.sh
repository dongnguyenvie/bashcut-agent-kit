#!/bin/sh
# SessionEnd hook: remove this session's correction quotes (correction.sh keeps them for after-compact.sh, which
# removes them only when a compaction happens). Silent; always exits 0.
dir=$(dirname "$0")
. "$dir/lib.sh"
input=$(cat)
session=$(json_word session_id "$input")
[ -n "$session" ] || exit 0
file=$(state_file "$session.corrections") || exit 0
rm -f "$file" "$file.held"
exit 0
