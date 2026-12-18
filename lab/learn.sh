#!/bin/bash
# Learn which files can run by themselves. Runs inside the Linux lab.
export LAB=/lab FINDER=/tmp/finder
OUT=/out
JOBS=$(nproc); [ "$JOBS" -gt 6 ] && JOBS=6
source $LAB/common.sh
mkdir -p /tmp/work
${CC:-gcc} -Wall -g -o $FINDER /finder/finder.c || exit 1

echo "1. Clean projects: nothing should run"
bad=0
for command in "git status" "git commit" "npm install" "make"; do
    dir="/tmp/work/clean-${command// /-}"; mkdir -p "$dir"
    ( new_project "$dir/project"; watch_command "$command" "$dir" )
    if grep '^RUN' "$dir/found.txt"; then echo "   FALSE ALARM: $command"; bad=1; fi
    grep '^MISSING' "$dir/found.txt" | cut -f2 | while read -r file; do
        printf '%s\0%s\0script\0%s\0%s\0makefile\0' "$command" "$file" "$command" "$file"
    done >> /tmp/probes
    grep -E '^(READ|MISSING)' "$dir/found.txt" | sed "s/\$/\t$command/"
done > /tmp/clean.txt
grep -E 'RUN|FALSE' /tmp/clean.txt && bad=1 || echo "   ok"

echo "2. Hand-written cases"
ls $LAB/cases | sed 's/\.sh$//' | xargs -P "$JOBS" -I{} bash $LAB/one-case.sh {} | sort -t'	' -k4 > /tmp/cases.txt
sed 's/^/   /' /tmp/cases.txt
grep -qv '^ok' /tmp/cases.txt && bad=1

echo "3. Create each missing file and see if it runs ($(tr -cd '\0' < /tmp/probes | wc -c | awk '{print $1/3}') tries)"
xargs -0 -n 3 -P "$JOBS" bash $LAB/one-probe.sh < /tmp/probes | sort > /tmp/found.txt
sed 's/^/   /' /tmp/found.txt

{
    echo "# place	command	how we know. Made by lab/learn.sh, do not edit by hand."
    cat /tmp/cases.txt /tmp/found.txt | grep '^ok' | cut -f2- | sort -u
} > $OUT/places.tsv
# Files a command uses, but that we have not seen run anything (yet).
{
    echo "# what	file	command. Looked at by a command, never seen running anything."
    awk -F'\t' 'NR==FNR {seen[$1]=1; next} !($2 in seen)' $OUT/places.tsv /tmp/clean.txt | sort -u
} > $OUT/not-proven.tsv
echo "Places proven: $(grep -vc '^#' $OUT/places.tsv). Not proven: $(grep -vc '^#' $OUT/not-proven.tsv)."
exit $bad
