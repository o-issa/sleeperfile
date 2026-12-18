# make also accepts a lowercase name, and prefers it over Makefile.
PLACE=makefile
COMMAND="make"
RUNS=tools/helper.sh
setup() {
    write_script tools/helper.sh
    printf 'all:\n\t./tools/helper.sh\n' > makefile
}
