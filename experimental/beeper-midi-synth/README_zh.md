# PC-98 蜂鸣器 MIDI 合成器（Beeper-MIDI-Synth）

两个模式：

- **多蜂鸣器（默认）**：`--voices 16`，每个音符分到一个独立的方波声部，
  完整播放 MIDI 的复音。不是 PC-98 硬件写实，就是“一堆蜂鸣器一起响”。
- **单蜂鸣器**：`--voices 1`，1-bit 方波 + 高速琶音，模仿早期 PC-98 /
  PC speaker 那种“一个通道也能编出和弦感”的写法。

多蜂鸣器模式里没有琶音：和弦就是多个方波同时响。单蜂鸣器模式才需要琶音
把复音压进一个通道。

## 原理

- **音高**：8253 定时器时钟 1.193182 MHz，
  `f = 1193182 / divisor`，divisor 取整数；高音会有蜂鸣器特有的音准量化。
- **多蜂鸣器**：N 个 voice，每个音符占一个；voice 满时抢“开始最早、力度最低”
  的那个，被抢的音在抢音时刻结束。每个 voice 是 50% 方波，按 velocity 给振幅，
  音符头尾有 2 ms 淡入淡出，最后整体归一化。
- **单蜂鸣器**：当前所有旋律音按音高排序，以 `--arpeggio-hz` 循环切换；
  音量用 **sigma-delta（脉冲密度）**，每个采样按 velocity 决定 gate 开的时间比例。
  `--onoff` 会忽略力度，回到纯 1-bit 满音量。
- **鼓组**：默认关闭；`--drums noise` 用短噪声/低频方波补节奏，这部分是混合成分。

## 用法

```bash
# 默认：16 个蜂鸣器声部，完整复音
python beeper_synth.py song.mid -o multi.wav

# 更多声部（更少抢音）
python beeper_synth.py song.mid -o multi.wav --voices 24
python beeper_synth.py song.mid -o multi.wav --voices 32

# 单蜂鸣器复古模式
python beeper_synth.py song.mid -o beeper.wav --voices 1 --arpeggio-hz 50
python beeper_synth.py song.mid -o beeper.wav --voices 1 --arpeggio-hz 80
python beeper_synth.py song.mid -o beeper.wav --voices 1 --arpeggio-hz 0

# 纯 1-bit / 加鼓 / 试听
python beeper_synth.py song.mid -o beeper.wav --voices 1 --onoff
python beeper_synth.py song.mid -o multi.wav --drums noise
python beeper_synth.py song.mid -o demo.wav --duration 10
```

## 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `--voices` | 16 | 多蜂鸣器声部数；1 = 单声部琶音模式 |
| `--arpeggio-hz` | 50 | 仅单声部模式：琶音速度；0 = 只取最高音 |
| `--bend-range` | 2 | 弯音范围（半音；多声部在 note-on 时取值） |
| `--drums` | off | `off` / `noise` |
| `--onoff` | off | 纯 1-bit，忽略力度 |
| `--no-pit` | 量化开 | 关闭 8253 分频量化 |
| `--filter-hz` | 18000 | 输出低通 |
| `--tail` | 1.0 | 尾部秒数 |
| `--duration` | 全部 | 只渲染前 N 秒 |
| `--sr` | 48000 | 输出采样率 |

## 文件

```
beeper_synth.py  多蜂鸣器 / 单蜂鸣器 两种模式
smf.py           SMF 解析
```

## 已知限制

- 多蜂鸣器不是 PC-98 硬件：它是“N 个方波声部”的合奏；voice 满时会抢音。
- 单蜂鸣器只有一个声部；所有复音都是琶音伪装，密集和弦会变成“嗡嗡”而不是真和弦。
- 音色只有方波，没有包络/滤波/颤音；`--onoff` 最接近真机，但完全没有力度。
- `--drums noise` 的鼓不是蜂鸣器原生能力，只是让节奏完整一点。
- PIT 量化会让高音听起来“偏”；这是真蜂鸣器的特征，不是 bug。
- 多声部模式的弯音只在 note-on 时取一次，音符中途的 pitch bend 不跟踪。

## 许可

MIT（见 `LICENSE`）。不含任何原厂 ROM/采样。
