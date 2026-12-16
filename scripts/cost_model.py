# Cost model for a Windows voice + screen computer-control agent.
# All prices USD per 1M tokens unless noted. Access date 2026-12-16.

FX = 5.7868  # BCB PTAX sell rate, 2026-12-15 (latest published at access time)
DAYS = 30
DURATIONS = [("15 min", 15), ("30 min", 30), ("1 h", 60), ("4 h", 240), ("8 h", 480), ("24 h", 1440)]
M = 1e6

# ---------------- price cards ----------------
OA_RT = {
    "gpt-realtime-2.1": dict(t=4.00, tc=0.40, to=24.00, a=32.00, ac=0.40, ao=64.00, i=5.00, ic=0.50),
    "gpt-realtime-2.1-mini": dict(t=0.60, tc=0.06, to=2.40, a=10.00, ac=0.30, ao=20.00, i=0.80, ic=0.08),
}
GEM_LIVE = dict(t=0.75, a=3.00, i=1.00, to=4.50, ao=12.00)  # gemini-4-live paid tier, no caching

# text/vision models: base input, cache write, cache read, output
TXT = {
    "gpt-6.1-terra": dict(i=1.00, w=1.25, r=0.05, o=5.00, img=692, img720=1104),
    "gpt-6-luna": dict(i=0.10, w=0.125, r=0.01, o=0.50, img=692, img720=1104),
    "claude-haiku-5-5": dict(i=0.10, w=0.125, r=0.01, o=0.50, img=777, img720=1196),
    "claude-sonnet-5-5": dict(i=2.00, w=2.50, r=0.10, o=10.00, img=777, img720=1196),
    "claude-opus-5-5": dict(i=4.00, w=5.00, r=0.20, o=20.00, img=777, img720=1196),
    "gemini-3.8-flash (2027 price)": dict(i=1.50, w=1.50, r=0.15, o=7.50, img=560, img720=1120),
    "gemini-3.5-flash-lite": dict(i=0.30, w=0.30, r=0.03, o=2.50, img=560, img720=1120),
}


# ---------------- (a) OpenAI Realtime ----------------
def oa_rt_min(
    p,
    fps,
    d_u,
    d_a,
    R,
    C_text,
    W_audio_min,
    W_img_s,
    h,
    h_img,
    I,
    mode,
    O_text=80,
    new_text=100,
    ctx_cap=120_000,
):
    ua = 10 * 60 * d_u  # user audio tokens/min (1 token / 100 ms)
    oa = 20 * 60 * d_a  # assistant audio tokens/min (1 token / 50 ms)
    if mode == "stream":
        new_frames = 60 * fps
        retained = fps * W_img_s
    else:  # frame-on-turn: one fresh frame per response, keep previous 2
        new_frames = R
        retained = 2
    C_audio = W_audio_min * (ua + oa)
    C_img = min(retained * I, max(0, ctx_cap - C_text - C_audio))
    ctx = (
        R
        * (
            C_text * (h * p["tc"] + (1 - h) * p["t"])
            + C_audio * (h * p["ac"] + (1 - h) * p["a"])
            + C_img * (h_img * p["ic"] + (1 - h_img) * p["i"])
        )
        / M
    )
    new = (ua * p["a"] + new_frames * I * p["i"] + R * new_text * p["t"]) / M
    out = (oa * p["ao"] + R * O_text * p["to"]) / M
    return ctx + new + out, dict(ctx=ctx, new=new, out=out, frames=new_frames * I * p["i"] / M)


OA_BASE = dict(d_u=0.30, d_a=0.30, R=4, C_text=3000, W_audio_min=2, W_img_s=10, h=0.8, h_img=0.3, I=1100)
OA_WORST = dict(d_u=1.00, d_a=0.50, R=6, C_text=6000, W_audio_min=10, W_img_s=60, h=0.5, h_img=0.1, I=1100)


# ---------------- (a) Gemini Live ----------------
def gem_live_min(fps, d_u, d_a, R, C_text, W_min, Tv, O_text=80):
    fps = min(fps, 1.0)  # Live API max 1 FPS
    ua = 25 * 60 * d_u
    oa = 25 * 60 * d_a
    vid = 60 * fps * Tv
    p = GEM_LIVE
    per_turn = (C_text * p["t"] + W_min * (ua + oa) * p["a"] + W_min * vid * p["i"]) / M
    out = (oa * p["ao"] + R * O_text * p["to"]) / M
    return R * per_turn + out


GEM_BASE = dict(d_u=0.30, d_a=0.30, R=4, C_text=3000, W_min=2, Tv=70)
GEM_BASE_HI = dict(GEM_BASE, Tv=280)
GEM_WORST = dict(d_u=1.00, d_a=0.50, R=6, C_text=6000, W_min=5, Tv=280)


def gem_listprice_min(fps, d_u=0.30, d_a=0.30):
    # naive per-minute list price, no per-turn context re-billing
    return 0.005 * d_u + (0.002 if fps > 0 else 0) + 0.018 * d_a


# ---------------- (b) hybrid ----------------
def call_cost(m, cached=5000, new_text=800, p_img=0.4, img=None, out=120, think=100):
    img = m["img"] if img is None else img
    new = new_text + p_img * img
    return (cached * m["r"] + new * m["w"] + (out + think) * m["o"]) / M


HYB_BASE_L = 3  # LLM calls per active minute
HYB_HEAVY_L = 8


def hybrid_min(m, L=HYB_BASE_L, **kw):
    return L * call_cost(m, **kw)


# optional cloud STT/TTS add-ons per active minute (speech-gated by local VAD)
DEEPGRAM_NOVA3 = 0.0048 * 0.30  # $/min streamed, 30% user speech
ELEVEN_FLASH = (
    0.04 / 1000 * 1000 * 0.30
)  # $0.04/1K chars, ~1,000 chars per spoken minute, 30% assistant speech

# GPT-Live-1.1 voice layer + backend
GPT_LIVE = 0.05  # $/min active connected session


# ---------------- per-task ----------------
def task_cu(m, steps=15, prefix=5520, keep=3, step_text=150, tool_result=100, out=300, first_write=True):
    total = 0.0
    I = m["img720"]
    for k in range(1, steps + 1):
        cached = (prefix if k > 1 else 0) + step_text * (k - 1) + min(k - 1, keep) * I
        new = I + tool_result + (prefix if k == 1 else 0)
        total += (cached * m["r"] + new * m["w"] + out * m["o"]) / M
    return total


def task_oa_rt(p, steps=15, minutes=2, d_u=0.3, d_a=0.3, C_text=3000, I=1100, h=0.8, h_img=0.3):
    ua = 10 * 60 * d_u * minutes
    oa = 20 * 60 * d_a * minutes
    total = (ua * p["a"] + oa * p["ao"]) / M
    for k in range(1, steps + 1):
        frac = (k - 1) / steps
        C_audio = (ua + oa) * frac
        C_img = min(k - 1, 2) * I
        total += (
            C_text * (h * p["tc"] + (1 - h) * p["t"])
            + C_audio * (h * p["ac"] + (1 - h) * p["a"])
            + C_img * (h_img * p["ic"] + (1 - h_img) * p["i"])
            + I * p["i"]
            + 100 * p["t"]
            + 80 * p["to"]
        ) / M
    return total


def task_gem_live(steps=15, minutes=2, d_u=0.3, d_a=0.3, C_text=3000, Tv=280):
    p = GEM_LIVE
    ua = 25 * 60 * d_u * minutes
    oa = 25 * 60 * d_a * minutes
    total = oa * p["ao"] / M
    for k in range(1, steps + 1):
        frac = k / steps
        ctx = (
            C_text * p["t"] + (ua + oa) * frac * p["a"] + k * Tv * p["i"]
        )  # all frames so far stay in context
        total += (ctx + 80 * p["to"]) / M
    return total


# ---------------- output helpers ----------------
def row(name, per_min):
    usd = [per_min * mins * DAYS for _, mins in DURATIONS]
    return name, per_min, usd


def md_table(rows, title):
    hdr = (
        "| Configuration | $/active min | $/active h | "
        + " | ".join(f"{d} /day" for d, _ in DURATIONS)
        + " |"
    )
    sep = "|---|---:|---:|" + "---:|" * len(DURATIONS)
    lines = [f"**{title}: USD per month (30 days)**", "", hdr, sep]
    for name, pm, usd in rows:
        lines.append(f"| {name} | {pm:.4f} | {pm * 60:.2f} | " + " | ".join(fmt(u) for u in usd) + " |")
    lines += [
        "",
        f"**{title}: BRL per month (30 days, x {FX})**",
        "",
        hdr.replace("$/active", "R$/active"),
        sep,
    ]
    for name, pm, usd in rows:
        lines.append(
            f"| {name} | {pm * FX:.4f} | {pm * 60 * FX:.2f} | " + " | ".join(fmt(u * FX) for u in usd) + " |"
        )
    return "\n".join(lines)


def fmt(x):
    if x >= 1000:
        return f"{x:,.0f}"
    if x >= 100:
        return f"{x:.0f}"
    if x >= 10:
        return f"{x:.1f}"
    return f"{x:.2f}"


out = []
# (a)
rows_a = []
for model in OA_RT:
    for fps in (0.2, 1, 2):
        c, _ = oa_rt_min(OA_RT[model], fps, mode="stream", **OA_BASE)
        rows_a.append(row(f"{model}, {fps} fps streamed, duty 30/30", c))
    c, _ = oa_rt_min(OA_RT[model], 1, mode="turn", **OA_BASE)
    rows_a.append(row(f"{model}, frame-on-turn (any fps), duty 30/30", c))
for label, cfg in (("70 tok/frame", GEM_BASE), ("280 tok/frame", GEM_BASE_HI)):
    for fps in (0.2, 1):
        rows_a.append(row(f"gemini-4-live, {fps} fps, {label}, duty 30/30", gem_live_min(fps, **cfg)))
rows_a.append(row("gemini-4-live, 2 fps -> capped at 1 fps (API max)", gem_live_min(2, **GEM_BASE)))
for fps in (0.2, 1):
    rows_a.append(row(f"gemini-4-live LIST per-min only (no re-billing), {fps} fps", gem_listprice_min(fps)))
gl = GPT_LIVE + hybrid_min(TXT["gpt-6.1-terra"])
rows_a.append(row("gpt-live-1.1 voice + gpt-6.1-terra backend (3 calls/min)", gl))
gl2 = GPT_LIVE + hybrid_min(TXT["gpt-6-luna"])
rows_a.append(row("gpt-live-1.1 voice + gpt-6-luna backend (3 calls/min)", gl2))
out.append(md_table(rows_a, "(a) Cloud speech-to-speech, base duty cycle"))

rows_w = []
for model in OA_RT:
    for fps in (0.2, 1, 2):
        c, _ = oa_rt_min(OA_RT[model], fps, mode="stream", **OA_WORST)
        rows_w.append(row(f"{model}, {fps} fps, always-streaming", c))
for fps in (0.2, 1, 2):
    rows_w.append(
        row(
            f"gemini-4-live, {min(fps, 1)} fps, always-streaming, 280 tok/frame",
            gem_live_min(fps, **GEM_WORST),
        )
    )
out.append(md_table(rows_w, "(a) Cloud speech-to-speech, always-streaming worst case"))

# (b)
rows_b = []
for name, m in TXT.items():
    if name == "claude-opus-5-5":
        continue
    rows_b.append(row(f"{name}, 3 calls/min", hybrid_min(m)))
for name in ("gpt-6-luna", "claude-haiku-5-5", "gpt-6.1-terra", "claude-sonnet-5-5"):
    rows_b.append(row(f"{name}, heavy agentic 8 calls/min", hybrid_min(TXT[name], L=HYB_HEAVY_L)))
rows_b.append(
    row(
        "router: 80% gpt-6-luna + 20% claude-sonnet-5-5, 3 calls/min",
        0.8 * hybrid_min(TXT["gpt-6-luna"]) + 0.2 * hybrid_min(TXT["claude-sonnet-5-5"]),
    )
)
rows_b.append(row("add-on: Deepgram Nova-3 STT (speech-gated 30%)", DEEPGRAM_NOVA3))
rows_b.append(row("add-on: ElevenLabs Flash TTS (30% speaking)", ELEVEN_FLASH))
out.append(md_table(rows_b, "(b) Hybrid: local VAD/STT/TTS + cloud LLM on turns"))

# per-call breakdown
lines = ["| Model | cost per call (USD) | per 1,000 calls (USD) |", "|---|---:|---:|"]
for name, m in TXT.items():
    c = call_cost(m)
    lines.append(f"| {name} | {c:.6f} | {c * 1000:.2f} |")
out.append("**(b) per-call cost**\n\n" + "\n".join(lines))

# per task
lines = ["| Configuration | USD per task | BRL per task | tasks per US$10 |", "|---|---:|---:|---:|"]
for name in (
    "claude-haiku-5-5",
    "claude-sonnet-5-5",
    "claude-opus-5-5",
    "gpt-6-luna",
    "gpt-6.1-terra",
    "gemini-3.8-flash (2027 price)",
    "gemini-3.5-flash-lite",
):
    c = task_cu(TXT[name])
    lines.append(f"| Hybrid, {name}, 15 steps x 1280x720 | {c:.4f} | {c * FX:.4f} | {10 / c:,.0f} |")
for name in ("claude-haiku-5-5", "claude-sonnet-5-5", "gpt-6.1-terra"):
    m = dict(TXT[name])
    m["img720"] = m["img"]
    c = task_cu(m)
    lines.append(f"| Hybrid, {name}, 15 steps x 1024x576 | {c:.4f} | {c * FX:.4f} | {10 / c:,.0f} |")
for model in OA_RT:
    c = task_oa_rt(OA_RT[model])
    lines.append(
        f"| Realtime S2S, {model}, 2 min voice + 15 frames on turns | {c:.4f} | {c * FX:.4f} | {10 / c:,.0f} |"
    )
c = task_gem_live()
lines.append(
    f"| Realtime S2S, gemini-4-live, 2 min voice + 15 frames (280 tok) | {c:.4f} | {c * FX:.4f} | {10 / c:,.0f} |"
)
c = GPT_LIVE * 2 + task_cu(TXT["gpt-6.1-terra"])
lines.append(
    f"| gpt-live-1.1 (2 min) + gpt-6.1-terra computer use backend | {c:.4f} | {c * FX:.4f} | {10 / c:,.0f} |"
)
lines.append("| Fully local | 0 | 0 | unlimited |")
out.append("**Per-task cost (2-minute task, ~15 screenshots)**\n\n" + "\n".join(lines))

# electricity
lines = ["| Daily use | kWh/month @120 W | BRL/month @R$1.10/kWh | USD/month |", "|---|---:|---:|---:|"]
for d, mins in DURATIONS:
    kwh = 0.120 * mins / 60 * DAYS
    lines.append(f"| {d} | {kwh:.1f} | {kwh * 1.10:.2f} | {kwh * 1.10 / FX:.2f} |")
out.append("**(c) Local electricity (incremental)**\n\n" + "\n".join(lines))

# component breakdown for 1 fps base
lines = [
    "| Config (1 fps, base) | context re-bill | new input | of which new frames | output |",
    "|---|---:|---:|---:|---:|",
]
for model in OA_RT:
    for mode in ("stream", "turn"):
        c, b = oa_rt_min(OA_RT[model], 1, mode=mode, **OA_BASE)
        lines.append(
            f"| {model} {mode} | {b['ctx']:.4f} | {b['new']:.4f} | {b['frames']:.4f} | {b['out']:.4f} |"
        )
out.append("**Breakdown $/active minute**\n\n" + "\n".join(lines))

print("\n\n".join(out))
