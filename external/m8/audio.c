// Single playback codec on the QEMU test machine.
#include <alsa/asoundlib.h>
#include <math.h>
#include <stdint.h>

#include "tone.h"

int main(int argc, char **argv)
{
    const char *arg = argc == 2 ? argv[1] : "";
    if (!strcmp(arg, "test")) {
        tone();
        return 0;
    }
    int init = !strcmp(arg, "init");
    int mute = !strcmp(arg, "mute");
    int unmute = !strcmp(arg, "unmute");
    char *end;
    long percent = strtol(arg, &end, 10);
    if (init)
        percent = 65;
    else if (mute || unmute || !strcmp(arg, "status"))
        percent = -1;
    else if (end == arg || *end || percent < 0 || percent > 100) {
        fputs("Usage: audio status|0..100|mute|unmute|test\n", stderr);
        return 2;
    }

    snd_mixer_t *mixer;
    check(snd_mixer_open(&mixer, 0));
    check(snd_mixer_attach(mixer, "default"));
    check(snd_mixer_selem_register(mixer, NULL, NULL));
    check(snd_mixer_load(mixer));
    snd_mixer_elem_t *master = NULL;
    for (snd_mixer_elem_t *e = snd_mixer_first_elem(mixer); e; e = snd_mixer_elem_next(e)) {
        if (!snd_mixer_selem_is_active(e))
            continue;
        if (!strcmp(snd_mixer_selem_get_name(e), "Master")) {
            master = e;
        } else if (init) {
            // If a virtual master is present, its subordinate controls start muted.
            if (snd_mixer_selem_has_playback_volume(e)) {
                long lo, hi;
                check(snd_mixer_selem_get_playback_volume_range(e, &lo, &hi));
                check(snd_mixer_selem_set_playback_volume_all(e, hi));
            }
            if (snd_mixer_selem_has_playback_switch(e))
                check(snd_mixer_selem_set_playback_switch_all(e, 1));
        }
    }
    if (!master || !snd_mixer_selem_has_playback_volume(master)
                || !snd_mixer_selem_has_playback_switch(master))
        check(-ENODEV);
    long lo, hi, value;
    int enabled;
    check(snd_mixer_selem_get_playback_volume_range(master, &lo, &hi));
    if (hi <= lo)
        check(-EINVAL);
    if (percent >= 0)
        check(snd_mixer_selem_set_playback_volume_all(master, lo + ((hi - lo) * percent + 50) / 100));
    if (init || mute || unmute)
        check(snd_mixer_selem_set_playback_switch_all(master, !mute));
    check(snd_mixer_selem_get_playback_volume(master, SND_MIXER_SCHN_FRONT_LEFT, &value));
    check(snd_mixer_selem_get_playback_switch(master, SND_MIXER_SCHN_FRONT_LEFT, &enabled));
    printf("Volume %ld%%, %s\n", ((value - lo) * 100 + (hi - lo) / 2) / (hi - lo),
           enabled ? "unmuted" : "muted");
    check(snd_mixer_close(mixer));
    return 0;
}
