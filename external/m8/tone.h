static void check(int err)
{
    if (err < 0) {
        fprintf(stderr, "audio: %s\n", snd_strerror(err));
        exit(1);
    }
}

static void tone(void)
{
    snd_pcm_t *pcm;
    check(snd_pcm_open(&pcm, "default", SND_PCM_STREAM_PLAYBACK, SND_PCM_NONBLOCK));
    check(snd_pcm_nonblock(pcm, 0));
    check(snd_pcm_set_params(pcm, SND_PCM_FORMAT_S16_LE, SND_PCM_ACCESS_RW_INTERLEAVED,
                             2, 48000, 1, 100000));
    int16_t samples[48000][2];
    for (int i = 0; i < 48000; i++) {
        double fade = fmin(1.0, fmin(i, 47999 - i) / 480.0);
        samples[i][0] = samples[i][1] = 4000 * fade * sin(2 * M_PI * 930 * i / 48000);
    }
    int offset = 0;
    while (offset < 48000) {
        int n = snd_pcm_writei(pcm, samples + offset, 48000 - offset);
        check(n);
        if (n == 0)
            check(-EIO);
        offset += n;
    }
    check(snd_pcm_drain(pcm));
    check(snd_pcm_close(pcm));
    puts("Played 930 Hz, stereo, 48000 Hz");
}
