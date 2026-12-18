# .npmrc chooses the program that runs every script, even a harmless one.
PLACE=.npmrc
COMMAND="npm install"
RUNS=tools/helper.sh
setup() {
    write_script tools/helper.sh
    echo '{"name":"demo","version":"1.0.0","scripts":{"postinstall":"true"}}' > package.json
    echo 'script-shell=./tools/helper.sh' > .npmrc
}
