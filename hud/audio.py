import math
import struct
import threading
import winsound

SAMPLE_RATE = 22050


def synth_sound(
    segments: list[tuple[float, float, float, float, str, str]]
) -> bytes:
    """Synthesize 16-bit mono PCM WAV audio in memory from frequency segments."""
    frames = bytearray()
    phase = 0.0

    for f_start, f_end, duration_sec, volume, wave_type, env_type in segments:
        n = int(SAMPLE_RATE * duration_sec)
        for i in range(n):
            t = i / max(1, n - 1)
            freq = f_start + (f_end - f_start) * t

            if wave_type == "sine":
                raw_sample = math.sin(phase)
            elif wave_type == "square":
                raw_sample = 1.0 if math.sin(phase) >= 0 else -1.0
            elif wave_type == "tri":
                raw_sample = 2.0 * abs(2.0 * ((phase / (2.0 * math.pi)) % 1.0) - 1.0) - 1.0
            else:
                raw_sample = 0.0

            if env_type == "swell":
                env = math.sin(math.pi * t) ** 0.5
            else:
                env = (1.0 - t) ** 2.0

            val = int(max(-32767, min(32767, raw_sample * volume * env * 32767)))
            frames.extend(struct.pack("<h", val))
            phase += (2.0 * math.pi * freq) / SAMPLE_RATE

    data_size = len(frames)
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,
        1,
        1,
        SAMPLE_RATE,
        SAMPLE_RATE * 2,
        2,
        16,
        b"data",
        data_size,
    )

    return header + bytes(frames)


def play_async(wav_bytes: bytes) -> None:
    """Play in-memory WAV bytes on a background daemon thread."""
    if not wav_bytes:
        return
    threading.Thread(
        target=winsound.PlaySound,
        args=(wav_bytes, winsound.SND_MEMORY | winsound.SND_NODEFAULT),
        daemon=True,
    ).start()


# Pre-baked sound effect bank for HUD interactions
sfx_bank: dict[str, bytes] = {
    "success": synth_sound([
        (1046.50, 1046.50, 0.09, 0.85, "tri", "swell"),
        (1318.51, 1318.51, 0.09, 0.85, "tri", "swell"),
        (1567.98, 1567.98, 0.32, 0.90, "tri", "decay"),
    ]),
    "boost": synth_sound([(65.0, 110.0, 0.35, 0.6, "tri", "swell")]),
    "scan": synth_sound([(880.0, 1760.0, 0.06, 0.5, "sine", "swell")]),
    "gyro": synth_sound([
        (523.25, 659.25, 0.09, 0.4, "tri", "decay"),
        (659.25, 783.99, 0.15, 0.45, "tri", "decay"),
    ]),
    "alert": synth_sound([
        (440.0, 440.0, 0.10, 0.45, "square", "decay"),
        (0.0, 0.0, 0.05, 0.0, "sine", "decay"),
        (440.0, 440.0, 0.14, 0.45, "square", "decay"),
    ] * 2),
}
