#!/bin/bash
# Run one hand-written case. Prints: result <tab> place <tab> command <tab> case
source "$LAB/common.sh"
source "$LAB/cases/$1.sh"
dir=/tmp/work/case-$1
mkdir -p "$dir"
export SLEEPER_LOG=$dir/log.txt
new_project "$dir/project"
setup
rm -f "$SLEEPER_LOG"              # setup itself may have set something off
watch_command "$COMMAND" "$dir"

result=ok
[ -s "$SLEEPER_LOG" ] || result="DID NOT RUN"
[ "$result" = ok ] && ! grep -qxF "RUN	$RUNS" "$dir/found.txt" && result="FINDER MISSED IT"
printf '%s\t%s\t%s\t%s\n' "$result" "$PLACE" "$COMMAND" "$1"
