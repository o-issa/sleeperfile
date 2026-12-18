# Git asks this program which files changed.
PLACE=.git/config
COMMAND="git status"
RUNS=tools/helper.sh
setup() {
    write_script tools/helper.sh
    git config core.fsmonitor tools/helper.sh
}
