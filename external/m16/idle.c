// One Niri seat. Wayland handles visible-surface inhibitors, logind handles jobs.
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <systemd/sd-bus.h>
#include <wayland-client.h>
#include "idle.h"

#define LOGIN "org.freedesktop.login1"
#define PATH "/org/freedesktop/login1"
#define MANAGER LOGIN ".Manager"

static struct wl_display *display;
static struct wl_seat *seat;
static struct ext_idle_notifier_v1 *notifier;
static struct ext_idle_notification_v1 *timer;
static sd_bus *bus;
static unsigned seconds = 300;
static bool blanked, blocked;

static void bind_global(void *data, struct wl_registry *registry, uint32_t name,
                        const char *interface, uint32_t version) {
    (void)data;
    (void)version;
    if (!strcmp(interface, wl_seat_interface.name) && !seat)
        seat = wl_registry_bind(registry, name, &wl_seat_interface, 1);
    if (!strcmp(interface, ext_idle_notifier_v1_interface.name))
        notifier = wl_registry_bind(registry, name, &ext_idle_notifier_v1_interface, 1);
}

static void removed(void *data, struct wl_registry *registry, uint32_t name) {
    (void)data;
    (void)registry;
    (void)name;
}

static bool inhibited(void) {
    char *what = NULL;
    if (sd_bus_get_property_string(bus, LOGIN, PATH, MANAGER, "BlockInhibited", NULL, &what) < 0)
        return true; // Keep the screen on if we cannot verify a blocker.
    bool active = strstr(what, "idle") != NULL;
    free(what);
    return active;
}

static void idle_hint(int idle) {
    // Only the Niri session owns this hint. IdleAction is opt-in in logind.
    sd_bus_call_method(bus, LOGIN, PATH "/session/self", LOGIN ".Session",
                       "SetIdleHint", NULL, NULL, "b", idle);
}

static void idled(void *data, struct ext_idle_notification_v1 *notification) {
    (void)data;
    (void)notification;
    blocked = inhibited();
    if (!blocked) {
        blanked = system("/usr/bin/niri msg action power-off-monitors") == 0;
        if (blanked)
            idle_hint(true);
    }
}

static void resumed(void *data, struct ext_idle_notification_v1 *notification) {
    (void)data;
    (void)notification;
    if (blanked) {
        idle_hint(false);
        if (system("/usr/bin/niri msg action power-on-monitors") == 0)
            blanked = false;
    }
}

static void reset(void) {
    static const struct ext_idle_notification_v1_listener events = {idled, resumed};
    resumed(NULL, timer);
    if (timer)
        ext_idle_notification_v1_destroy(timer);
    timer = ext_idle_notifier_v1_get_idle_notification(notifier, seconds * 1000, seat);
    ext_idle_notification_v1_add_listener(timer, &events, NULL);
    wl_display_flush(display);
}

static int changed(sd_bus_message *message, void *data, sd_bus_error *error) {
    (void)data;
    (void)error;
    if (sd_bus_message_is_signal(message, MANAGER, "PrepareForSleep")) {
        int sleeping;
        if (sd_bus_message_read(message, "b", &sleeping) > 0 && !sleeping)
            reset();
    } else if (blocked != inhibited()) {
        blocked = !blocked;
        reset(); // Give the user a full idle interval when a job finishes.
    }
    return 0;
}

static int dispatch(sd_event_source *source, int fd, uint32_t events, void *data) {
    (void)fd;
    (void)events;
    (void)data;
    if (wl_display_dispatch(display) < 0)
        return sd_event_exit(sd_event_source_get_event(source), 1);
    return 0;
}

int main(int argc, char **argv) {
    if (argc == 2) {
        char *end;
        unsigned long value = strtoul(argv[1], &end, 10);
        if (*end || !value || value > UINT32_MAX / 1000)
            return 2;
        seconds = value;
    } else if (argc != 1) {
        return 2;
    }
    static const struct wl_registry_listener globals = {bind_global, removed};
    display = wl_display_connect(NULL);
    if (!display)
        return 1;
    wl_registry_add_listener(wl_display_get_registry(display), &globals, NULL);
    sd_event *event;
    if (wl_display_roundtrip(display) < 0 || !notifier || !seat ||
        sd_event_default(&event) < 0 || sd_bus_open_system(&bus) < 0 ||
        sd_bus_match_signal(bus, NULL, LOGIN, PATH, MANAGER, "PrepareForSleep", changed, NULL) < 0 ||
        sd_bus_match_signal(bus, NULL, LOGIN, PATH, "org.freedesktop.DBus.Properties",
                            "PropertiesChanged", changed, NULL) < 0 ||
        sd_bus_attach_event(bus, event, 0) < 0 ||
        sd_event_add_io(event, NULL, wl_display_get_fd(display), EPOLLIN, dispatch, NULL) < 0) {
        fputs("power-idle: cannot subscribe to Niri or logind\n", stderr);
        return 1;
    }
    blocked = inhibited();
    idle_hint(false);
    reset();
    return sd_event_loop(event) != 0;
}
