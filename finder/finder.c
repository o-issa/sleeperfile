/*
 * finder: reads what strace wrote about a command and says what the command
 * did with the files of one project.
 *
 *   finder /path/to/project < trace.txt
 *
 * It prints one line per file:
 *   RUN      the file was started as a program or a script
 *   READ     the file was opened and read
 *   MISSING  the command looked for this file, but it does not exist.
 *            (Interesting: somebody could create it!)
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>

#define PATH_SIZE 8192

/* ---------- a list of lines that grows, without duplicates ---------- */

typedef struct {
    char **items;
    int count;
    int capacity;
} List;

static int list_has(const List *list, const char *text)
{
    for (int i = 0; i < list->count; i++) {
        if (strcmp(list->items[i], text) == 0) {
            return 1;
        }
    }
    return 0;
}

static void list_add(List *list, const char *text)
{
    if (list_has(list, text)) {
        return;
    }
    if (list->count == list->capacity) {
        int capacity = list->capacity == 0 ? 16 : list->capacity * 2;
        char **items = realloc(list->items, capacity * sizeof *items);
        if (items == NULL) {
            perror("finder");
            exit(1);
        }
        list->items = items;
        list->capacity = capacity;
    }
    list->items[list->count] = strdup(text);
    if (list->items[list->count] == NULL) {
        perror("finder");
        exit(1);
    }
    list->count++;
}

static void list_free(List *list)
{
    for (int i = 0; i < list->count; i++) {
        free(list->items[i]);
    }
    free(list->items);
}

/* ---------- processes whose call was cut in two by strace ---------- */

typedef struct Process {
    int pid;
    char *unfinished;          /* first half of a call, or NULL */
    char folder[PATH_SIZE];    /* the folder this process works in */
    struct Process *next;
} Process;

static Process *processes = NULL;

static Process *get_process(int pid, const char *project)
{
    for (Process *p = processes; p != NULL; p = p->next) {
        if (p->pid == pid) {
            return p;
        }
    }
    Process *p = calloc(1, sizeof *p);
    if (p == NULL) {
        perror("finder");
        exit(1);
    }
    p->pid = pid;
    snprintf(p->folder, sizeof p->folder, "%s", project);
    p->next = processes;
    processes = p;
    return p;
}

/* ---------- small text helpers ---------- */

/* Copy the next "quoted text" into out. Returns where it ended, or NULL. */
static const char *read_quoted(const char *text, char *out, size_t size)
{
    size_t n = 0;

    text = strchr(text, '"');
    if (text == NULL) {
        return NULL;
    }
    text++;
    while (*text != '\0' && *text != '"') {
        int c = (unsigned char)*text++;
        if (c == '\\' && *text != '\0') {
            if (*text >= '0' && *text <= '7') {       /* \303 = one byte */
                c = 0;
                for (int i = 0; i < 3 && *text >= '0' && *text <= '7'; i++) {
                    c = c * 8 + (*text++ - '0');
                }
            } else {
                c = (unsigned char)*text++;
                if (c == 'n') c = '\n';
                if (c == 't') c = '\t';
            }
        }
        if (n + 1 < size) {
            out[n++] = (char)c;
        }
    }
    out[n] = '\0';
    return *text == '"' ? text + 1 : NULL;
}

/* Turn "folder" + "path" into one full path, and remove "." and "..". */
static void full_path(const char *folder, const char *path, char *out)
{
    char joined[PATH_SIZE * 2];
    size_t n = 0;

    if (path[0] == '/') {
        snprintf(joined, sizeof joined, "%s", path);
    } else {
        snprintf(joined, sizeof joined, "%s/%s", folder, path);
    }
    out[0] = '\0';
    for (char *part = strtok(joined, "/"); part != NULL; part = strtok(NULL, "/")) {
        if (strcmp(part, ".") == 0) {
            continue;
        }
        if (strcmp(part, "..") == 0) {
            char *slash = strrchr(out, '/');
            if (slash != NULL) {
                *slash = '\0';
                n = strlen(out);
            }
            continue;
        }
        if (n + strlen(part) + 2 > PATH_SIZE) {
            return;
        }
        n += snprintf(out + n, PATH_SIZE - n, "/%s", part);
    }
}

/* If the path is inside the project, return the part after the project. */
static const char *inside_project(const char *path, const char *project)
{
    size_t n = strlen(project);

    if (strncmp(path, project, n) == 0 && path[n] == '/' && path[n + 1] != '\0') {
        return path + n + 1;
    }
    return NULL;
}

static int is_interpreter(const char *program)
{
    static const char *names[] = {
        "sh", "bash", "dash", "zsh", "node", "nodejs", "python", "python3", "perl", "ruby"
    };
    const char *slash = strrchr(program, '/');
    const char *name = slash != NULL ? slash + 1 : program;

    for (size_t i = 0; i < sizeof names / sizeof names[0]; i++) {
        if (strcmp(name, names[i]) == 0) {
            return 1;
        }
    }
    return 0;
}

/* ---------- one finished system call ---------- */

static void handle_call(Process *process, const char *call, const char *result,
                        const char *project, List *run, List *read, List *missing)
{
    char name[64];
    char path[PATH_SIZE];
    char full[PATH_SIZE];
    char folder[PATH_SIZE];
    const char *inside;
    size_t n = strcspn(call, "(");
    int worked = strncmp(result, "-1", 2) != 0;

    if (n == 0 || n >= sizeof name || call[n] != '(') {
        return;
    }
    memcpy(name, call, n);
    name[n] = '\0';

    /* Calls like openat() start with a folder: openat(AT_FDCWD</work>, "a") */
    const char *args = call + n + 1;
    const char *quote = strchr(args, '"');
    const char *open = strchr(args, '<');
    snprintf(folder, sizeof folder, "%s", process->folder);
    if (open != NULL && quote != NULL && open < quote) {
        const char *close = strstr(open, ">, \"");
        if (close != NULL && (size_t)(close - open) < sizeof folder) {
            memcpy(folder, open + 1, close - open - 1);
            folder[close - open - 1] = '\0';
            if (strncmp(args, "AT_FDCWD", 8) == 0) {
                strcpy(process->folder, folder);
            }
        }
    }

    const char *after = read_quoted(args, path, sizeof path);
    if (after == NULL || path[0] == '\0') {
        return;
    }
    full_path(folder, path, full);

    if (strcmp(name, "chdir") == 0) {
        if (worked) {
            strcpy(process->folder, full);
        }
        return;
    }

    inside = inside_project(full, project);
    if (!worked) {
        if (inside != NULL && strstr(result, "ENOENT") != NULL) {
            list_add(missing, inside);
        }
        return;
    }

    if (strcmp(name, "execve") == 0 || strcmp(name, "execveat") == 0) {
        if (inside != NULL) {
            list_add(run, inside);
        }
        /* "node setup.js": the program is node, but setup.js is what runs. */
        if (is_interpreter(path)) {
            char word[PATH_SIZE];
            const char *next = read_quoted(after, word, sizeof word);  /* skip "node" */
            while (next != NULL && (next = read_quoted(next, word, sizeof word)) != NULL) {
                if (strcmp(word, "-c") == 0 || strcmp(word, "-e") == 0) {
                    break;                       /* the code is on the command line */
                }
                if (word[0] != '-') {
                    full_path(folder, word, full);
                    inside = inside_project(full, project);
                    if (inside != NULL) {
                        list_add(run, inside);
                    }
                    break;
                }
            }
        }
        return;
    }

    if (strncmp(name, "open", 4) == 0 && inside != NULL
        && strstr(after, "O_WRONLY") == NULL && strstr(after, "O_DIRECTORY") == NULL) {
        list_add(read, inside);
    }
}

/* ---------- reading the trace ---------- */

static void handle_line(char *line, const char *project,
                        List *run, List *read, List *missing)
{
    int pid = 0;
    char *text = line;

    line[strcspn(line, "\n")] = '\0';
    if (isdigit((unsigned char)*text)) {
        pid = (int)strtol(text, &text, 10);
    }
    while (*text == ' ') {
        text++;
    }
    Process *process = get_process(pid, project);

    /* The second half of a call that was cut in two. */
    if (strncmp(text, "<... ", 5) == 0) {
        char *result = strstr(text, ") = ");
        if (process->unfinished != NULL && result != NULL) {
            handle_call(process, process->unfinished, result + 4,
                        project, run, read, missing);
        }
        free(process->unfinished);
        process->unfinished = NULL;
        return;
    }

    char *cut = strstr(text, " <unfinished ...>");
    if (cut != NULL) {
        *cut = '\0';
        free(process->unfinished);
        process->unfinished = strdup(text);
        return;
    }

    /* The result is after the last ") = ". strace may add spaces before "=". */
    char *result = NULL;
    for (char *p = strchr(text, ')'); p != NULL; p = strchr(p + 1, ')')) {
        char *q = p + 1;
        while (*q == ' ') {
            q++;
        }
        if (q > p + 1 && q[0] == '=' && q[1] == ' ') {
            result = q + 2;
        }
    }
    if (result != NULL) {
        handle_call(process, text, result, project, run, read, missing);
    }
}

static void print_list(const char *label, const List *list)
{
    for (int i = 0; i < list->count; i++) {
        printf("%s\t%s\n", label, list->items[i]);
    }
}

int main(int argc, char **argv)
{
    char project[PATH_SIZE];
    char *line = NULL;
    size_t size = 0;
    List run = {0}, read = {0}, missing = {0};

    if (argc != 2 || argv[1][0] != '/') {
        fprintf(stderr, "usage: finder /full/path/to/project < trace.txt\n");
        return 2;
    }
    full_path("/", argv[1], project);

    while (getline(&line, &size, stdin) != -1) {
        handle_line(line, project, &run, &read, &missing);
    }
    free(line);

    print_list("RUN", &run);
    print_list("READ", &read);
    print_list("MISSING", &missing);

    list_free(&run);
    list_free(&read);
    list_free(&missing);
    while (processes != NULL) {
        Process *next = processes->next;
        free(processes->unfinished);
        free(processes);
        processes = next;
    }
    return 0;
}
