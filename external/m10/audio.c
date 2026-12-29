// The four CS35L56 amps share a stereo SOF PCM. Leave other routes alone.
#include <alsa/asoundlib.h>
#include <math.h>
#include <stdint.h>
#include "tone.h"

static long control(snd_ctl_t *ctl, const char *name, long value, int volume)
{
    snd_ctl_elem_value_t *elem;
    snd_ctl_elem_value_alloca(&elem);
    snd_ctl_elem_value_set_interface(elem, SND_CTL_ELEM_IFACE_MIXER);
    snd_ctl_elem_value_set_name(elem, name);
    check(snd_ctl_elem_read(ctl, elem));
    if (value >= 0) {
        if (volume)
            snd_ctl_elem_value_set_integer(elem, 0, value);
        else
            snd_ctl_elem_value_set_boolean(elem, 0, value);
        check(snd_ctl_elem_write(ctl, elem));
        check(snd_ctl_elem_read(ctl, elem));
    }
    return volume ? snd_ctl_elem_value_get_integer(elem, 0)
                  : snd_ctl_elem_value_get_boolean(elem, 0);
}

int main(int argc, char **argv)
{
    const char *arg = argc == 2 ? argv[1] : "";
    if (!strcmp(arg, "test")) {
        tone();
        return 0;
    }
    long level = -1, enabled = -1;
    if (!strcmp(arg, "init")) {
        level = 65;
        enabled = 1;
    } else if (!strcmp(arg, "mute") || !strcmp(arg, "unmute")) {
        enabled = !strcmp(arg, "unmute");
    } else if (strcmp(arg, "status")) {
        char *end;
        level = strtol(arg, &end, 10);
        if (end == arg || *end || level < 0 || level > 100) {
            fputs("Usage: audio status|0..100|mute|unmute|test\n", stderr);
            return 2;
        }
    }
    snd_ctl_t *ctl;
    check(snd_ctl_open(&ctl, "default", 0));
    long actual = -1, state = -1;
    for (int i = 1; i <= 4; i++) {
        char name[64];
        snprintf(name, sizeof(name), "AMP%d Speaker Volume", i);
        long v = control(ctl, name, level * 4, 1);
        snprintf(name, sizeof(name), "AMP%d Speaker Switch", i);
        long s = control(ctl, name, enabled, 0);
        if (i > 1 && (actual != v || state != s))
            check(-EIO);
        actual = v;
        state = s;
    }
    check(snd_ctl_close(ctl));
    printf("Volume %ld%%, %s\n", actual / 4, state ? "unmuted" : "muted");
}
