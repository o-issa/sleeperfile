# npm starts this script after installing.
PLACE=package.json
COMMAND="npm install"
RUNS=tools/helper.sh
setup() {
    write_script tools/helper.sh
    echo '{"name":"demo","version":"1.0.0","scripts":{"postinstall":"sh tools/helper.sh"}}' > package.json
}
