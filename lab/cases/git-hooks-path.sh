# One setting moves the hooks to a normal folder.
PLACE=.git/config
COMMAND="git commit"
RUNS=tools/pre-commit
setup() {
    write_script tools/pre-commit
    git config core.hooksPath tools
}
