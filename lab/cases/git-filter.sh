# Git passes a file through this program before comparing it.
PLACE=.git/config
COMMAND="git status"
RUNS=tools/helper.sh
setup() {
    write_script tools/helper.sh
    git config filter.demo.clean tools/helper.sh
    echo "a.txt filter=demo" > .gitattributes
    sleep 1
    touch a.txt
}
