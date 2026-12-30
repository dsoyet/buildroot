// Observe only fixed UI strings. Never send keystrokes or log terminal data.
#define _GNU_SOURCE
#include <poll.h>
#include <pty.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc != 2 || getuid() != 1000 || geteuid() != 1000)
        return 2;
    int device = strcmp(argv[1], "device") == 0;
    if (!device && strcmp(argv[1], "tui") != 0)
        return 2;
    const char *want = device ? "Enterthisone-timecode" : "SigninwithDeviceCode";
    struct winsize size = {.ws_row = 40, .ws_col = 120};
    int fd;
    pid_t child = forkpty(&fd, NULL, NULL, &size);
    if (child < 0) {
        perror("forkpty");
        return 1;
    }
    if (child == 0) {
        if (device)
            execlp("codex", "codex", "login", "--device-auth", (char *)NULL);
        else
            execlp("codex", "codex", (char *)NULL);
        _exit(127);
    }

    struct pollfd p = {.fd = fd, .events = POLLIN};
    time_t end = time(NULL) + 45;
    int escape = 0;
    size_t matched = 0;
    while (want[matched] && time(NULL) < end) {
        int ready = poll(&p, 1, 500);
        if (ready < 0)
            break;
        if (!ready)
            continue;
        unsigned char bytes[4096];
        ssize_t count = read(fd, bytes, sizeof bytes);
        if (count <= 0)
            break;
        for (ssize_t i = 0; i < count && want[matched]; i++) {
            unsigned char c = bytes[i];
            // Ratatui uses cursor moves in place of blank cells.
            if (c == 27)
                escape = 1;
            else if (escape == 1)
                escape = c == '[' ? 2 : 0;
            else if (escape == 2)
                escape = c >= 0x40 && c <= 0x7e ? 0 : 2;
            else if (c > ' ' && c < 127)
                matched = c == want[matched] ? matched + 1 : (size_t)(c == want[0]);
        }
    }

    // Stop the PTY session before any authentication can complete.
    if (kill(-child, SIGKILL) < 0)
        kill(child, SIGKILL);
    close(fd);
    waitpid(child, NULL, 0);
    if (want[matched]) {
        fprintf(stderr, "Codex %s prompt was not observed\n", argv[1]);
        return 1;
    }
    puts(device ? "Device authorization prompt observed" : "Codex TUI login menu rendered");
    return 0;
}
