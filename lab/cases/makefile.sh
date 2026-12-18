# The commands in a Makefile run when you type make.
PLACE=Makefile
COMMAND="make"
RUNS=tools/helper.sh
setup() {
    write_script tools/helper.sh
    printf 'all:\n\t./tools/helper.sh\n' > Makefile
}
