/* Ephemeral uinput keyboard for the physical smoke test. */
#include <fcntl.h>
#include <linux/uinput.h>
#include <stdio.h>
#include <unistd.h>

static int emit(int fd, int type, int code, int value) {
    struct input_event event = {.type = type, .code = code, .value = value};
    return write(fd, &event, sizeof event) == sizeof event;
}

int main(void) {
    struct uinput_setup setup = {
        .id = {.bustype = BUS_USB, .vendor = 1, .product = 1},
        .name = "Buildroot smoke keyboard"
    };
    int fd = open("/dev/uinput", O_WRONLY);
    if (fd < 0 || ioctl(fd, UI_SET_EVBIT, EV_KEY)) return 1;
    for (int code = KEY_ESC; code <= KEY_COMPOSE; ++code)
        if (ioctl(fd, UI_SET_KEYBIT, code)) return 1;
    if (ioctl(fd, UI_DEV_SETUP, &setup) || ioctl(fd, UI_DEV_CREATE)) return 1;
    usleep(600000);
    int key;
    while (scanf("%d", &key) == 1) {
        if (!key) {
            puts("ok");
            fflush(stdout);
            continue;
        }
        if (!emit(fd, EV_KEY, key > 0 ? key : -key, key > 0) ||
            !emit(fd, EV_SYN, SYN_REPORT, 0)) return 1;
        usleep(18000);
    }
    return ioctl(fd, UI_DEV_DESTROY);
}
