"""Short ALSA and Chromium tests with in-memory WASAPI playback loopback."""
from array import array
from base64 import b64encode
from contextlib import contextmanager
from math import cos, pi, sqrt
import subprocess
import time

import pyaudiowpatch as pa


def amplitude(samples, frequency, rate):
    """Goertzel amplitude, scaled to full scale for a sinusoid."""
    coeff = 2 * cos(2 * pi * frequency / rate)
    a = b = 0.0
    for x in samples:
        a, b = x + coeff * a - b, a
    return 2 * sqrt(max(0, a*a + b*b - coeff*a*b)) / len(samples)


def measure(data, channels, rate, tone):
    # The tones are mono or dual-mono. Compare 100 ms of left channel
    # against the expected frequency and its immediate neighbors.
    samples = array("f", data)[::channels]
    width = rate // 10
    peaks = []
    for i in range(0, len(samples) - width + 1, width):
        window = samples[i:i + width]
        rms = sqrt(sum(x*x for x in window) / width)
        peak, hz = max((amplitude(window, f, rate), f)
                       for f in range(tone - 20, tone + 21, 10))
        peaks.append((peak, hz, rms))
    if len(peaks) < 3:
        raise RuntimeError("Insufficient WASAPI loopback samples")
    peak, hz, rms = max(peaks)
    strong = sum(abs(f - tone) <= 10 and p > max(0.00015, r) for p, f, r in peaks)
    return dict(expected_hz=tone, peak_hz=hz, amplitude=round(peak, 7),
                rms=round(rms, 7), windows=len(peaks), tone_windows=strong)


@contextmanager
def loopback(report):
    with pa.PyAudio() as api:
        output = api.get_default_wasapi_loopback()
        rate = int(output["defaultSampleRate"])
        channels = output["maxInputChannels"]
        report.update(endpoint=output["name"], rate=rate, channels=channels)
        data = bytearray()

        def receive(block, frames, timestamp, flags):
            data.extend(block)
            return None, pa.paContinue

        def record(key, tone, play, silent=False):
            data.clear()
            result = play()
            time.sleep(0.35)  # drain QEMU and DirectSound
            stats = measure(bytes(data), channels, rate, tone)
            report[key] = dict(stats, playback=result)
            if not silent and stats["tone_windows"] < 3:
                raise RuntimeError(f"Missing {key} loopback tone: {stats}")
            return stats["amplitude"]

        stream = api.open(input=True, input_device_index=output["index"], format=pa.paFloat32,
                          channels=channels, rate=rate, frames_per_buffer=1024,
                          stream_callback=receive)
        try:
            yield record
        finally:
            stream.close()


def native(run, report):
    info = report["audio_native"] = {"passed": False}
    info["initial"] = run("audio status")
    if "unmuted" not in info["initial"]:
        raise RuntimeError(f"Unexpected boot mixer state: {info}")
    with loopback(info) as record:
        try:
            def play():
                return run("audio test")
            info["high_volume"] = run("audio 80")
            high = record("high", 930, play)
            info["low_volume"] = run("audio 35")
            low = record("low", 930, play)
            info["mute"] = run("audio mute")
            muted = record("muted", 930, play, silent=True)
            info["unmute"] = run("audio unmute")
            restored = record("restored", 930, play)
            if not (low < high * 0.8 and muted < low * 0.1 and 0.75 < restored / low < 1.25):
                raise RuntimeError(f"Unexpected volume response: {info}")
        finally:
            run("audio unmute")
            run("audio 65")
    info["passed"] = True


def media(kind, tone):
    # Produce self-contained local fixtures without storing binary assets.
    command = ["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
               f"sine=frequency={tone}:sample_rate=48000:duration=1.2"]
    if kind == "video":
        command += ["-f", "lavfi", "-i", "testsrc2=s=160x90:r=10:d=1.2",
                    "-c:v", "libvpx", "-c:a", "libopus", "-f", "webm"]
        mime = "video/webm"
    else:
        command += ["-c:a", "libopus", "-f", "webm"]
        mime = "audio/webm"
    raw = subprocess.check_output([*command, "pipe:1"], timeout=10)
    return f"data:{mime};base64," + b64encode(raw).decode("ascii")


def html(cdp, report):
    info = report["audio_html"] = {"passed": False}
    with loopback(info) as record:
        for kind, tone in (("audio", 1210), ("video", 1570)):
            src = media(kind, tone)

            def play():
                return cdp.evaluate(f"""(async () => {{
                  const el = document.createElement('{kind}');
                  document.body.append(el);
                  try {{
                    el.src = '{src}';
                    await new Promise((resolve, reject) => {{
                      const timer = setTimeout(() => reject(Error('playback timeout')), 9000);
                      el.onended = () => {{ clearTimeout(timer); resolve(); }};
                      el.onerror = () => reject(Error(el.error.message));
                      el.play().catch(reject);
                    }});
                    return {{seconds:el.currentTime, frames:el.getVideoPlaybackQuality?.().totalVideoFrames}};
                  }} finally {{ el.remove(); }}
                }})()""", gesture=True)

            record(kind, tone, play)
            result = info[kind]["playback"]
            if result["seconds"] < 1 or (kind == "video" and result["frames"] < 2):
                raise RuntimeError(f"Incomplete {kind} playback: {result}")
    info["passed"] = True
