import numpy as np
import pytest

from wingover.audio.resample import (
    StreamResampler,
    float32_to_int16,
    int16_to_float32,
    resample,
    rms_peak,
)


def tone(freq: float, rate: int, seconds: float = 1.0, amp: float = 0.5) -> np.ndarray:
    t = np.arange(int(rate * seconds)) / rate
    return float32_to_int16(amp * np.sin(2 * np.pi * freq * t))


def dominant_freq(x: np.ndarray, rate: int) -> float:
    spec = np.abs(np.fft.rfft(int16_to_float32(x) * np.hanning(len(x))))
    return float(np.argmax(spec) * rate / len(x))


@pytest.mark.parametrize(
    ("src", "dst"), [(48000, 16000), (16000, 24000), (24000, 48000), (22050, 16000), (16000, 48000)]
)
def test_resample_preserves_tone_and_length(src: int, dst: int) -> None:
    x = tone(440, src)
    y = resample(x, src, dst)
    assert y.dtype == np.int16
    assert abs(len(y) - dst) <= 1
    assert abs(dominant_freq(y, dst) - 440) < 3
    rms_in, _ = rms_peak(x)
    rms_out, _ = rms_peak(y[100:-100])
    assert rms_out == pytest.approx(rms_in, rel=0.03)


def test_downsampling_rejects_aliases() -> None:
    # 10 kHz is above the 8 kHz Nyquist of 16 kHz output: it must be filtered out.
    y = resample(tone(10000, 48000), 48000, 16000)
    rms, _ = rms_peak(y[200:-200])
    assert rms < 0.005  # > 37 dB attenuation relative to 0.35 input RMS


def test_stream_resampler_matches_batch() -> None:
    x = tone(300, 48000) // 2 + tone(1200, 48000) // 2
    batch = resample(x, 48000, 16000)
    s = StreamResampler(48000, 16000)
    out = np.concatenate([s.process(x[i : i + 1000]) for i in range(0, len(x), 1000)])
    n = min(len(out), len(batch))
    assert n > len(batch) - 20  # only the kernel tail is held back
    assert np.max(np.abs(out[:n].astype(int) - batch[:n].astype(int))) <= 1


def test_identity_and_conversions() -> None:
    x = tone(100, 16000, 0.1)
    assert np.array_equal(resample(x, 16000, 16000), x)
    assert np.array_equal(float32_to_int16(int16_to_float32(x)), x)
    assert float32_to_int16(np.array([2.0, -2.0], np.float32)).tolist() == [32767, -32768]
