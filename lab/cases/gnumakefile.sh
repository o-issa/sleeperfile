# GNUmakefile wins over Makefile, so the normal Makefile looks untouched.
PLACE=GNUmakefile
COMMAND="make"
RUNS=tools/helper.sh
setup() {
    write_script tools/helper.sh
    printf 'all:\n\t./tools/helper.sh\n' > GNUmakefile
}
