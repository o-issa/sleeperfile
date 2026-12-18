# Shared by the lab scripts. Every test gets its own throwaway project.
export HOME=/tmp/home GIT_CONFIG_NOSYSTEM=1
export npm_config_offline=true npm_config_audit=false npm_config_fund=false
export npm_config_update_notifier=false

# A planted file is harmless: it only writes one word to a log.
write_script() {
    mkdir -p "$(dirname "$1")"
    printf '#!/bin/sh\necho ran >> "$SLEEPER_LOG"\n' > "$1"
    chmod +x "$1"
}

# Make a clean project in $1 and go into it.
new_project() {
    mkdir -p "$1" "$HOME" && cd "$1" || exit 1
    git init -q -b main .
    git config user.name lab
    git config user.email lab@example.invalid
    echo hello > a.txt
    echo '{"name":"demo","version":"1.0.0"}' > package.json
    printf 'all:\n\t@echo built\n' > Makefile
    git add .
    git commit -q -m first
}

# The everyday commands we study.
run_command() {
    case "$1" in
        "git status")  git status ;;
        "git commit")  git commit --allow-empty -m test ;;
        "npm install") npm install ;;
        "make")        make ;;
        *) echo "unknown command: $1" >&2; return 1 ;;
    esac
}

# Run a command while strace writes down what it does, then ask the finder.
# $1 = command, $2 = folder for the results
watch_command() {
    export -f run_command
    strace -f -y -s 4096 -e trace=%file -o "$2/trace.txt" \
        bash -c 'run_command "$1"' bash "$1" > "$2/output.txt" 2>&1
    "$FINDER" "$PWD" < "$2/trace.txt" > "$2/found.txt"
}
