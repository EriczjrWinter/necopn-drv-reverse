# -*- coding: utf-8 -*-
"""PC-98 蜂鸣器（8253 / 1-bit）风格的 MIDI 合成器。

原理：
  - 蜂鸣器只有一个 1-bit 方波；音高来自 8253 定时器：
        f = 1193182 / divisor
  - 复音靠**高速琶音**：把当前所有旋律音符按音高排序，以 --arpeggio-hz
    的速度循环切换，耳朵会把快速琶音融合成和弦。
  - 音量靠**脉冲密度（sigma-delta）**：每个采样把 gate 开/关，
    开的时间比例 = velocity；扬声器低通后就是音量。
  - 鼓组默认关闭；--drums noise 会用短噪声/低频方波做打击乐（混合成分，
    不是纯蜂鸣器）。

用法：
    python beeper_synth.py song.mid -o out.wav
    python beeper_synth.py song.mid -o out.wav --arpeggio-hz 80
    python beeper_synth.py song.mid -o out.wav --arpeggio-hz 0   # 只弹最高音
    python beeper_synth.py song.mid -o out.wav --drums noise
"""
from __future__ import annotations

import argparse
import math
import os
import random
import struct
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from smf import parse_smf  # noqa: E402

PIT_CLOCK = 1193182.0
DRUM_CHANNELS = (9, 15)


def note_hz(note: float) -> float:
    return 440.0 * 2.0 ** ((note - 69.0) / 12.0)


def pit_quantize(hz: float) -> float:
    if hz <= 0:
        return 0.0
    div = max(1, min(65535, int(round(PIT_CLOCK / hz))))
    return PIT_CLOCK / div


def build_segments(events, total_sec: float, arpeggio_hz: float,
                   bend_range: float):
    """返回 (segments, drums)。

    segment = (t0, t1, note_or_None, velocity, bend_semitones)
    """
    tick_hz = arpeggio_hz if arpeggio_hz > 0 else 200.0
    dt = 1.0 / tick_hz
    n_ticks = int(total_sec * tick_hz) + 2
    active = {}                  # (midi_ch, note) -> velocity
    bends = [8192] * 16
    drums = []
    segs = []
    ei = 0
    ar_idx = 0
    n = len(events)

    for k in range(n_ticks):
        t = k * dt
        while ei < n and events[ei].t <= t + 1e-9:
            e = events[ei]
            ch = e.ch & 0x0F
            if e.kind == "on":
                if ch in DRUM_CHANNELS:
                    if e.d2 > 0:
                        drums.append((e.t, e.d1, e.d2))
                elif e.d2 > 0:
                    active[(ch, e.d1)] = e.d2
                else:
                    active.pop((ch, e.d1), None)
            elif e.kind == "off":
                if ch not in DRUM_CHANNELS:
                    active.pop((ch, e.d1), None)
            elif e.kind == "bend":
                bends[ch] = ((e.d2 & 0x7F) << 7) | (e.d1 & 0x7F)
            ei += 1

        notes = sorted({note for (_ch, note) in active})
        if not notes:
            segs.append((t, t + dt, None, 0, 0.0))
            continue
        if arpeggio_hz > 0:
            note = notes[ar_idx % len(notes)]
            ar_idx += 1
        else:
            note = notes[-1]

        # 选一个拥有该音高的通道；多个通道同音时取最大力度
        best_ch = 0
        best_vel = 0
        for (ch, nn), vel in active.items():
            if nn == note and vel > best_vel:
                best_ch, best_vel = ch, vel
        bend = (bends[best_ch] - 8192) * bend_range / 8192.0
        segs.append((t, t + dt, note, best_vel, bend))

    return segs, drums


def _drum_burst(rng: random.Random, note: int, vel: int, sr: int):
    """返回 (duration_sec, 采样函数)。不是纯蜂鸣器，只是可选的鼓层。"""
    v = max(0.0, min(1.0, vel / 127.0)) * 0.35
    if note in (35, 36):          # kick
        dur = 0.09
        def gen(j):
            t = j / sr
            f = 55.0 * (1.0 + 2.5 * math.exp(-t * 35.0))
            return (1.0 if math.sin(2 * math.pi * f * t) >= 0 else -1.0) * \
                   math.exp(-t / 0.035) * v
    elif note in (38, 40):        # snare
        dur = 0.12
        def gen(j):
            t = j / sr
            return rng.uniform(-1.0, 1.0) * math.exp(-t / 0.045) * v
    elif note in (42, 44, 46):    # hat
        dur = 0.045
        def gen(j):
            t = j / sr
            return rng.uniform(-1.0, 1.0) * math.exp(-t / 0.012) * v * 0.7
    elif note in (49, 51, 52, 55, 57):  # cymbal
        dur = 0.22
        def gen(j):
            t = j / sr
            return rng.uniform(-1.0, 1.0) * math.exp(-t / 0.08) * v * 0.6
    else:                         # toms / other
        dur = 0.10
        def gen(j):
            t = j / sr
            f = 130.0 * (1.0 + 1.5 * math.exp(-t * 25.0))
            return (1.0 if math.sin(2 * math.pi * f * t) >= 0 else -1.0) * \
                   math.exp(-t / 0.04) * v
    return dur, gen


def render(segs, drums, total_sec: float, sr: int, pit: bool,
           drums_mode: str, filter_hz: float = 18000.0, onoff: bool = False):
    n = int(total_sec * sr)
    if n <= 0:
        return b"", 0, 0.0
    buf = [0.0] * n

    # 一阶低通，滤掉 48k 的 sigma-delta 载波；蜂鸣器本身还是方的
    alpha = 1.0
    if filter_hz and filter_hz < sr * 0.49:
        alpha = 1.0 - math.exp(-2.0 * math.pi * filter_hz / sr)

    phase = 0.0
    acc = 0.0
    lp = 0.0
    for (t0, t1, note, vel, bend) in segs:
        i0 = max(0, int(t0 * sr))
        i1 = min(n, int(t1 * sr))
        if note is None or i1 <= i0:
            for i in range(i0, i1):
                lp += alpha * (0.0 - lp)
                buf[i] = lp
            continue
        hz = note_hz(note + bend)
        if pit:
            hz = pit_quantize(hz)
        if hz <= 0:
            continue
        v = 1.0 if onoff else max(0.0, min(1.0, vel / 127.0))
        step = hz / sr
        for i in range(i0, i1):
            phase += step
            if phase >= 1.0:
                phase -= int(phase)
            sq = 1.0 if phase < 0.5 else -1.0
            acc += v
            if acc >= 1.0:
                acc -= 1.0
                gate = 1.0
            else:
                gate = 0.0
            x = sq * gate * 0.55
            lp += alpha * (x - lp)
            buf[i] = lp

    if drums_mode == "noise" and drums:
        rng = random.Random(0xBEEF)
        for (t, note, vel) in drums:
            i0 = int(t * sr)
            if i0 >= n:
                continue
            dur, gen = _drum_burst(rng, note, vel, sr)
            i1 = min(n, i0 + int(dur * sr))
            for j, i in enumerate(range(i0, i1)):
                buf[i] += gen(j)

    peak = max((abs(x) for x in buf), default=0.0)
    scale = (0.9 / peak) if peak > 0 else 1.0
    out = bytearray()
    rms = 0.0
    for x in buf:
        y = int(max(-1.0, min(1.0, x * scale)) * 32767)
        rms += (y / 32767.0) ** 2
        out += struct.pack("<h", y)
    rms = math.sqrt(rms / max(1, len(buf)))
    return bytes(out), int(min(1.0, peak * scale) * 32767), rms


def build_intervals(events, total_sec: float, voices: int, bend_range: float):
    """多蜂鸣器模式：真正的多声部方波，每个 note 占一个 voice。

    返回 intervals = [(t0, t1, note, velocity, midi_ch, voice_index, bend)]。
    声部满了就抢“开始最早、力度最低”的那个，被抢的音符在抢音时刻结束。
    """
    active = [None] * voices       # (midi_ch, note, start, velocity, bend)
    bends = [8192] * 16
    drums = []
    intervals = []
    for e in events:
        ch = e.ch & 0x0F
        t = e.t
        if e.kind == "on":
            if ch in DRUM_CHANNELS:
                if e.d2 > 0:
                    drums.append((t, e.d1, e.d2))
                continue
            if e.d2 == 0:
                _close_note(active, intervals, ch, e.d1, t)
                continue
            idx = -1
            for i in range(voices):
                if active[i] is None:
                    idx = i
                    break
            if idx < 0:
                idx = min(range(voices),
                          key=lambda i: (active[i][2], active[i][3]))
                old = active[idx]
                intervals.append((old[2], t, old[1], old[3], old[0], idx,
                                  old[4]))
            bend = (bends[ch] - 8192) * bend_range / 8192.0
            active[idx] = (ch, e.d1, t, e.d2, bend)
        elif e.kind == "off":
            if ch not in DRUM_CHANNELS:
                _close_note(active, intervals, ch, e.d1, t)
        elif e.kind == "bend":
            bends[ch] = ((e.d2 & 0x7F) << 7) | (e.d1 & 0x7F)

    for i, a in enumerate(active):
        if a is not None:
            intervals.append((a[2], total_sec, a[1], a[3], a[0], i, a[4]))
    return intervals, drums


def _close_note(active, intervals, midi_ch, note, t):
    for i, a in enumerate(active):
        if a is not None and a[0] == midi_ch and a[1] == note:
            intervals.append((a[2], t, a[1], a[3], a[0], i, a[4]))
            active[i] = None
            return


def render_multi(intervals, drums, total_sec: float, sr: int, pit: bool,
                 drums_mode: str, filter_hz: float, onoff: bool,
                 voices: int):
    n = int(total_sec * sr)
    if n <= 0:
        return b"", 0, 0.0
    buf = [0.0] * n
    phases = [(i * 0.37) % 1.0 for i in range(max(1, voices))]
    gain = 0.9 / math.sqrt(max(1, voices))
    fade = max(1, int(sr * 0.002))

    for (t0, t1, note, vel, _ch, vidx, bend) in intervals:
        i0 = max(0, int(t0 * sr))
        i1 = min(n, int(t1 * sr))
        if i1 <= i0:
            continue
        hz = note_hz(note + bend)
        if pit:
            hz = pit_quantize(hz)
        if hz <= 0:
            continue
        amp = 1.0 if onoff else max(0.0, min(1.0, vel / 127.0))
        step = hz / sr
        ph = phases[vidx]
        for i in range(i0, i1):
            ph += step
            if ph >= 1.0:
                ph -= int(ph)
            sq = 1.0 if ph < 0.5 else -1.0
            env = min(1.0, (i - i0 + 1) / fade, (i1 - i) / fade)
            buf[i] += sq * amp * env * gain
        phases[vidx] = ph

    if drums_mode == "noise" and drums:
        rng = random.Random(0xBEEF)
        for (t, note, vel) in drums:
            i0 = int(t * sr)
            if i0 >= n:
                continue
            dur, gen = _drum_burst(rng, note, vel, sr)
            i1 = min(n, i0 + int(dur * sr))
            for j, i in enumerate(range(i0, i1)):
                buf[i] += gen(j)

    if filter_hz and filter_hz < sr * 0.49:
        alpha = 1.0 - math.exp(-2.0 * math.pi * filter_hz / sr)
        lp = 0.0
        for i in range(n):
            lp += alpha * (buf[i] - lp)
            buf[i] = lp

    peak = max((abs(x) for x in buf), default=0.0)
    scale = (0.9 / peak) if peak > 0 else 1.0
    out = bytearray()
    rms = 0.0
    for x in buf:
        y = int(max(-1.0, min(1.0, x * scale)) * 32767)
        rms += (y / 32767.0) ** 2
        out += struct.pack("<h", y)
    rms = math.sqrt(rms / max(1, len(buf)))
    return bytes(out), int(min(1.0, peak * scale) * 32767), rms


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="PC-98 蜂鸣器风格 MIDI 合成器")
    ap.add_argument("midi")
    ap.add_argument("-o", "--out", default="beeper.wav")
    ap.add_argument("--sr", type=int, default=48000)
    ap.add_argument("--voices", type=int, default=16,
                    help="多蜂鸣器声部数；1 = 单声部琶音模式")
    ap.add_argument("--arpeggio-hz", type=float, default=50.0,
                    help="单声部模式的琶音速度；0 = 只弹最高音")
    ap.add_argument("--bend-range", type=float, default=2.0)
    ap.add_argument("--drums", choices=("off", "noise"), default="off")
    ap.add_argument("--onoff", action="store_true",
                    help="纯 1-bit：忽略力度，所有音都满音量（更像真蜂鸣器）")
    ap.add_argument("--no-pit", action="store_false", dest="pit",
                    help="不做 8253 分频量化（默认量化）")
    ap.add_argument("--filter-hz", type=float, default=18000.0)
    ap.add_argument("--tail", type=float, default=1.0)
    ap.add_argument("--duration", type=float, default=None)
    args = ap.parse_args(argv)

    if not os.path.exists(args.midi):
        print(f"找不到 MIDI: {args.midi}", file=sys.stderr)
        return 2

    events, _tpq, total_sec = parse_smf(open(args.midi, "rb").read())
    if args.duration:
        events = [e for e in events if e.t <= args.duration]
        total_sec = min(total_sec, float(args.duration))

    if args.voices <= 1:
        segs, drums = build_segments(events, total_sec, args.arpeggio_hz,
                                     args.bend_range)
        pcm, peak, rms = render(segs, drums, total_sec + args.tail, args.sr,
                                args.pit, args.drums, args.filter_hz,
                                args.onoff)
        mode = "single/arpeggio"
        count = len(segs)
    else:
        intervals, drums = build_intervals(events, total_sec, args.voices,
                                           args.bend_range)
        pcm, peak, rms = render_multi(intervals, drums, total_sec + args.tail,
                                      args.sr, args.pit, args.drums,
                                      args.filter_hz, args.onoff, args.voices)
        mode = f"multi×{args.voices}"
        count = len(intervals)

    with wave.open(args.out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(args.sr)
        w.writeframes(pcm)

    print(f"WAV -> {args.out}  {args.sr}Hz mono / {total_sec + args.tail:.2f}s  "
          f"peak={peak}/32767  rms={rms * 32767:.0f}")
    print(f"{mode}  音符/段 {count}  鼓事件 {len(drums)}  "
          f"PIT {'on' if args.pit else 'off'}  鼓 {args.drums}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
