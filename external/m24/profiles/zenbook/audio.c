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

// ALSA uses hundredths of a dB. All four amps have the same TLV scale.
static long percent(snd_ctl_t *ctl, const snd_ctl_elem_id_t *id, double floor_gain, long raw)
{
    long db;
    check(snd_ctl_convert_to_dB(ctl, id, raw, &db));
    return lround(100 * (pow(10, fmin(db, 0) / 6000) - floor_gain) / (1 - floor_gain));
}

static long volume(snd_ctl_t *ctl, const snd_ctl_elem_id_t *id, double floor_gain, long level)
{
    double gain = floor_gain + (1 - floor_gain) * level / 100;
    long raw;
    check(snd_ctl_convert_from_dB(ctl, id, lround(6000 * log10(gain)), &raw, 0));
    return raw > 400 ? 400 : raw;
}

int main(int argc, char **argv)
{
    const char *arg = argc == 2 ? argv[1] : "";
    if (!strcmp(arg, "test")) {
        tone();
        return 0;
    }
    long level = -1, enabled = -1;
    int delta = !strcmp(arg, "up") ? 5 : !strcmp(arg, "down") ? -5 : 0;
    int toggle = !strcmp(arg, "toggle");
    if (!strcmp(arg, "init")) {
        level = 65;
        enabled = 1;
    } else if (!strcmp(arg, "mute") || !strcmp(arg, "unmute")) {
        enabled = !strcmp(arg, "unmute");
    } else if (!delta && !toggle && strcmp(arg, "status")) {
        char *end;
        level = strtol(arg, &end, 10);
        if (end == arg || *end || level < 0 || level > 100) {
            fputs("Usage: audio init|status|0..100|up|down|toggle|mute|unmute|test\n", stderr);
            return 2;
        }
    }
    snd_ctl_t *ctl;
    check(snd_ctl_open(&ctl, "default", 0));
    snd_ctl_elem_id_t *id;
    snd_ctl_elem_id_alloca(&id);
    snd_ctl_elem_id_set_interface(id, SND_CTL_ELEM_IFACE_MIXER);
    snd_ctl_elem_id_set_name(id, "AMP1 Speaker Volume");
    long min_db, cap_db;
    check(snd_ctl_convert_to_dB(ctl, id, 0, &min_db));
    check(snd_ctl_convert_to_dB(ctl, id, 400, &cap_db));
    if (min_db >= 0 || cap_db != 0)
        check(-ERANGE);
    double floor_gain = pow(10, min_db / 6000.0);
    if (delta) {
        long raw = control(ctl, "AMP1 Speaker Volume", -1, 1);
        level = percent(ctl, id, floor_gain, raw) + delta;
        level = level < 0 ? 0 : level > 100 ? 100 : level;
    }
    if (toggle)
        enabled = !control(ctl, "AMP1 Speaker Switch", -1, 0);
    long target = level < 0 ? -1 : volume(ctl, id, floor_gain, level);
    long actual = -1, state = -1;
    for (int i = 1; i <= 4; i++) {
        char name[64];
        snprintf(name, sizeof(name), "AMP%d Speaker Volume", i);
        long v = control(ctl, name, target, 1);
        snprintf(name, sizeof(name), "AMP%d Speaker Switch", i);
        long s = control(ctl, name, enabled, 0);
        if (i > 1 && (actual != v || state != s))
            check(-EIO);
        actual = v;
        state = s;
    }
    level = percent(ctl, id, floor_gain, actual);
    check(snd_ctl_close(ctl));
    printf("Volume %ld%%, %s\n", level, state ? "unmuted" : "muted");
}
