import numpy as np

from wingover.audio.vad import EnergyVad, Segment, Segmenter, SpeechStart
from wingover.core.config import VadSettings

FRAME = 512
RATE = 16000
FRAME_MS = FRAME * 1000 / RATE  # 32 ms


def run(probs: list[float], seg: Segmenter) -> list[SpeechStart | Segment]:
    events: list[SpeechStart | Segment] = []
    for i, p in enumerate(probs):
        frame = np.full(FRAME, i, dtype=np.int16)  # frame index encoded in samples
        events += seg.process(frame, p, i * FRAME / RATE)
    return events


def test_segment_with_hysteresis_and_padding() -> None:
    s = VadSettings(threshold=0.5, min_speech_ms=160, min_silence_ms=320, speech_pad_ms=96)
    seg = Segmenter(s, RATE, FRAME)
    probs = [0.0] * 10 + [0.9] * 20 + [0.0] * 15
    ev = run(probs, seg)
    starts = [e for e in ev if isinstance(e, SpeechStart)]
    segs = [e for e in ev if isinstance(e, Segment)]
    assert len(starts) == 1 and len(segs) == 1
    st = starts[0]
    assert st.onset_t == 10 * FRAME / RATE
    # confirmed after min_speech_ms (5 frames of 32 ms = 160 ms) -> end of frame 14
    assert round(st.latency_ms) == round(5 * FRAME_MS)
    frames_in_segment = segs[0].pcm.reshape(-1, FRAME)[:, 0].tolist()
    assert frames_in_segment[0] == 7  # 3 frames (96 ms) of pre-roll
    assert 29 in frames_in_segment
    assert frames_in_segment[-1] <= 29 + 3  # trailing pad ~96 ms
    assert not seg.in_speech


def test_short_blip_is_ignored_and_dips_do_not_split() -> None:
    s = VadSettings(threshold=0.5, min_speech_ms=160, min_silence_ms=320)
    seg = Segmenter(s, RATE, FRAME)
    blip = [0.0] * 5 + [0.9] * 2 + [0.0] * 10
    assert run(blip, seg) == []
    seg.reset()
    speech_with_dip = [0.9] * 10 + [0.2] * 4 + [0.9] * 10 + [0.0] * 12
    ev = run(speech_with_dip, seg)
    assert sum(isinstance(e, Segment) for e in ev) == 1


def test_barge_in_mode_is_stricter() -> None:
    s = VadSettings(threshold=0.5, min_speech_ms=96, barge_in_threshold=0.8, barge_in_min_speech_ms=224)
    seg = Segmenter(s, RATE, FRAME)
    seg.barge_in_mode = True
    # moderate probability (echo-like) never triggers a barge-in
    assert run([0.7] * 30, seg) == []
    seg.reset()
    ev = run([0.95] * 12, seg)
    starts = [e for e in ev if isinstance(e, SpeechStart)]
    assert starts and starts[0].barge_in
    assert round(starts[0].latency_ms) == round(7 * FRAME_MS)


def test_max_length_forces_segment_end() -> None:
    seg = Segmenter(VadSettings(min_speech_ms=64), RATE, FRAME, max_segment_s=1.0)
    ev = run([0.9] * 60, seg)
    segs = [e for e in ev if isinstance(e, Segment)]
    assert segs and segs[0].forced


def test_energy_vad_separates_noise_and_tone() -> None:
    rng = np.random.default_rng(0)
    vad = EnergyVad(RATE, FRAME)
    noise = [(rng.normal(0, 30, FRAME)).astype(np.int16) for _ in range(40)]
    probs_noise = [vad(f) for f in noise]
    t = np.arange(FRAME) / RATE
    loud = (np.sin(2 * np.pi * 200 * t) * 8000).astype(np.int16)
    assert max(probs_noise[10:]) < 0.5
    assert vad(loud) > 0.9
