#!/bin/bash
# A command looked for a file that does not exist. Create it and see if it runs.
# $1 = command, $2 = missing file, $3 = kind (script or makefile)
source "$LAB/common.sh"
dir=$(mktemp -d /tmp/work/probe-XXXXXX)
export SLEEPER_LOG=$dir/log.txt
new_project "$dir/project"
[ -e "$2" ] && exit 0
mkdir -p "$(dirname "$2")" 2>/dev/null || exit 0
if [ "$3" = script ]; then
    write_script "$2"
else
    printf 'all:\n\t@echo ran >> "$$SLEEPER_LOG"\n' > "$2"
fi
rm -f "$SLEEPER_LOG"
(run_command "$1") > /dev/null 2>&1
[ -s "$SLEEPER_LOG" ] && printf 'ok\t%s\t%s\tfound automatically (%s)\n' "$2" "$1" "$3"
rm -rf "$dir"
