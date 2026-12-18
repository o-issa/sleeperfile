# A hook is a script that Git starts by itself.
PLACE=.git/hooks/pre-commit
COMMAND="git commit"
RUNS=.git/hooks/pre-commit
setup() {
    write_script .git/hooks/pre-commit
}
