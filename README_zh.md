# NECOPN.DRV 逆向工程与 Python 渲染器

> **语言**: [[English](README.md) | 简体中文]

本项目是对 NEC PC-9821 (Windows 95) 专属 MIDI 驱动 `NECOPN.DRV` 的一次深度逆向与行为复现尝试。项目通过 Python 结合底层 C++ 核心，实现了一套离线渲染方案，旨在尽可能还原当年实机的听感与声部调度逻辑。

> **🎯 项目状态**：目前在音高、包络、通道分配和鼓组行为上已基本完全复现实机效果。软件 LFO 的明显听感问题（电磁噪音、过度颤动）已经解决，但仍可能存在尚未探明的怪癖，因此默认关闭。
> 
> **📦 开箱即用**：仓库已内置逆向提取的硬编码音色库 `fixed_bank.py`，**你不需要原版 `NECOPN.DRV` 即可直接运行播放器。**
>
> **⚡ 实时版**：`NECOPN-RT/` 提供 MIDI 直接出声的实时播放器（GUI/CLI，22 ms 延迟，循环 / RHY 目录 / 仅 SSG 鼓 / 导出 WAV / 中英文）。详见 **[NECOPN-RT/README_zh.md](NECOPN-RT/README_zh.md)**。

## 🏗️ 复现架构与核心说明

**1. 关于"双核心"的软件映射**
PC-98 真实硬件虽然搭载了 YM2608 (OPNA) 芯片，但官方驱动在软件层为了规避芯片特性和干扰，严格限制了单颗芯片只使用 CH0-CH2。因此，本项目在复现时采用了 **2 个核心实例 × 每核 3 个通道（共 6 声部）** 的软件架构，完美映射了原驱动的逻辑，而非硬件物理上的 12 声道。

**2. 为什么从 ymfm 换到了 fmgen？**
在初期开发中，本项目使用 `ymfm` 作为底层音频合成核心。但在后续与实机录音对比时，发现 `ymfm` 在某些长音延音（如 SR 值较低的音色）的表现与预期期望有偏差。为了追求更极致的实机听感，最终将底层封装替换为 `NP21/W` 模拟器所使用的 `fmgen` 核心。
*注：为了保持 Python 侧代码接口兼容，`necopn_core.py` 中的封装类名仍保留为 `YmfmCore`，但实际加载的是 `necopna_fmgen.dll`。*

## 📦 资源准备

1. **内置音色库**
   * 128 个 GM 音色已通过逆向提取并硬编码在 `fixed_bank.py` 中，无需任何外部库文件。
   * *（可选）* 如果你拥有原版 `NECOPN.DRV`，将其放在根目录下，播放器会自动优先从原文件读取以进行验证。
2. **原生打击乐采样 (`RHY` 文件夹)**
   * **获取**：受版权限制，你需要自行准备 6 个 16-bit PCM 格式的 WAV 文件，文件名必须严格为：`2608_bd.wav`、`2608_sd.wav`、`2608_top.wav`、`2608_hh.wav`、`2608_tom.wav`、`2608_rim.wav`。
   * **放置**：建议放在一个文件夹（如 `RHY/`）中。运行时**必须通过 `--rhythm-rom <文件夹路径>` 手动指定**，否则鼓组将静音。

## ⚡ 实时播放器（NECOPN-RT）

`NECOPN-RT/` 是本项目的实时版：MIDI 直接出声、不落盘，和离线 `player.py` 共用同一套 NECOPN.DRV 驱动行为。它有自己的 [中文说明](NECOPN-RT/README_zh.md) / [English](NECOPN-RT/README.md)。

### 快速开始
```bash
# GUI：循环 / RHY 目录 / 仅 SSG 鼓 / 导出 WAV / 中英文
python NECOPN-RT/app.py

# CLI
python NECOPN-RT/rtplayer.py your_song.mid
python NECOPN-RT/rtplayer.py your_song.mid --core nuked1
python NECOPN-RT/rtplayer.py your_song.mid --ssg-only
python NECOPN-RT/rtplayer.py your_song.mid --export out.wav
```

### 三个实时核心
| `--core` | 组成 | 实测 |
|---|---|---:|
| `fmgen`（默认） | 完整 OPNA：FM + SSG + ADPCM-B + 节奏 | 92.7x 实时 |
| `nuked1` | 单颗 Nuked OPN2（6 FM 声道）+ emu2149 + PCM 节奏 | 15.3x |
| `nuked` | 两颗 Nuked OPN2（3+3）+ emu2149 + PCM 节奏 | 8.3x |

完整 Nuked YM2608 LLE 实测 **0.24x**（`-O3 -march=native`），只做离线参考，不进实时路径。

### 关键点
- 芯片 **55 555 Hz**（8 MHz / 144）→ 4 点 Catmull-Rom → **48 000 Hz**；`--clock 7987200` 使用精确 PC-98 55 466 Hz。
- **节奏采样不随仓库分发**：`--rhythm-dir` 指向你自己的 `RHY/`（离线 `player.py` 用 `--rhythm-rom`）；缺失时退回 SSG 合成鼓。
- WASAPI 256 帧：**22.0 ms** 延迟，3 秒 **0 underrun / 0 xrun**。
- 单文件 EXE 用 `NECOPN-RT/build_exe.ps1` 构建（仓库不带 24.8 MB 的二进制；可放 Releases）。

更多：[性能实测](NECOPN-RT/docs/PERFORMANCE.md) · [采样率](NECOPN-RT/docs/SAMPLE_RATE.md) · [节奏/版权](NECOPN-RT/docs/RHYTHM.md)

## 🚀 快速开始

### 渲染为 WAV（无需原版 DRV！）
```bash
python player.py your_song.mid -o output.wav --rhythm-rom ./RHY
```

### 开启软件 LFO（实验性；可能仍有未探明的怪癖）
```bash
python player.py your_song.mid -o output.wav --rhythm-rom ./RHY --enable-lfo
```

### 调整 LFO 速率（更慢 / 更快）
```bash
python player.py your_song.mid -o output.wav --enable-lfo --lfo-divisor 10
python player.py your_song.mid -o output.wav --enable-lfo --lfo-divisor 5
```

### 导出为 VGM (旁支功能)
```bash
python player.py your_song.mid -o output.vgm --vgm
```

### 🧪 实验性分支：OPN MIDI 合成器（3 FM + 3 SSG，`opn-midi-synth`）
位于 `experimental/opn-midi-synth` 目录下。这是把上面的思路推到极致的版本：**放弃鼓组，6 个声部全给旋律**——3 个 FM + 3 个 SSG，正好是一颗 YM2203 (OPN) 的编制。

*   **和 `necopn-drv-reverse-gai` 的区别**：GAI 是在 6 FM 的编制上外挂 SSG，靠实时溢出决策，因此有分配抖动；OPN 版把 SSG 当成**固定编制**，每个 MIDI 通道在加载时就锁定 FM 组或 SSG 组，只在组内抢音，同一通道永远不会 FM/SSG 横跳。
*   **抢音策略**：沿用 NECOPN 的“大逃杀”——同通道释放槽 → 组内空闲槽 → 最高 MIDI 通道里最老的槽，被抢通道号更低就丢音。
*   **SSG 音色**：包络参考 **MID2VGM beta 5** 的 SSG instrument table（psgtick ≈ 11.6 ms，decay2 可到 1.67 s/步），长音会持续/拖尾，而不是短促的 pluck。
*   **GBGM 固定映射子模式（`--mode gbgm`）**：ch0–2 FM、ch3–5 SSG、ch9 15 面 SSG 鼓，ch6–15 丢弃；不做动态分配，ch3 与鼓共用 SSG A。默认 `--mode opn` 仍是 3 FM + 3 SSG 全旋律。
*   **核心**：用 fmgen OPNA 的 ch0-2 + SSG 当 OPN 用（寄存器与 YM2203 的 FM 通道兼容）。
*   **已知代价**：GM MIDI 不是为 3 FM + 3 SSG 写的，旋律通道多于 6 条时会丢音/抢音；**默认 `opn` 模式鼓组完全放弃**，`gbgm` 模式有 15 面 SSG 鼓但会盖掉 ch3；SSG 只有方波，钢琴/弦乐/长音 pad 会明显“电子化”。这是 OPN 改编，不是 NECOPN 还原。
*   **免责声明**：这是实验性改编工具，**不是** `NECOPN.DRV` 的原生行为。

```bash
python experimental/opn-midi-synth/opn_synth.py your_song.mid -o out.wav
python experimental/opn-midi-synth/opn_synth.py your_song.mid --list-channels
python experimental/opn-midi-synth/opn_synth.py your_song.mid --ssg-channels 3,4,5
python experimental/opn-midi-synth/opn_synth.py your_song.mid --solo ssg --duration 10 -o ssg.wav
python experimental/opn-midi-synth/opn_synth.py your_song.mid --mode gbgm -o gbgm.wav
```

详见 [experimental/opn-midi-synth/README_zh.md](experimental/opn-midi-synth/README_zh.md)。

### 🧪 实验性分支：多蜂鸣器 MIDI 合成器 (`beeper-midi-synth`)
位于 `experimental/beeper-midi-synth`。这个实验把“蜂鸣器”从单声道还原成 **N 个方波声部**：
默认 16 个 voice，一个音符一个蜂鸣器，完整播放 MIDI 的复音；`--voices 1` 才回到
单蜂鸣器 + 高速琶音的复古模式。

*   **多蜂鸣器（默认）**：`--voices 16`，每个音符分配一个 50% 方波声部；voice 满时抢“开始最早、力度最低”的；自带 2 ms 淡入淡出和峰值归一化。
*   **单蜂鸣器**：`--voices 1`，1-bit 方波 + 高速琶音；音量可用 sigma-delta 脉冲密度，`--onoff` 回到纯 1-bit。
*   **音高**：8253 定时器 `f = 1193182 / divisor`，PIT 量化保留蜂鸣器的音准怪癖。
*   **鼓组**：默认关闭；`--drums noise` 加混合噪声鼓层。
*   **定位**：多蜂鸣器不是 PC-98 硬件写实，是“蜂鸣器合奏”；单蜂鸣器模式才是早期 PC-98 / PC speaker 的一声道写法。

```bash
python experimental/beeper-midi-synth/beeper_synth.py your_song.mid -o multi.wav
python experimental/beeper-midi-synth/beeper_synth.py your_song.mid -o multi.wav --voices 24
python experimental/beeper-midi-synth/beeper_synth.py your_song.mid -o beeper.wav --voices 1 --arpeggio-hz 50
python experimental/beeper-midi-synth/beeper_synth.py your_song.mid -o multi.wav --drums noise
```

详见 [experimental/beeper-midi-synth/README_zh.md](experimental/beeper-midi-synth/README_zh.md)。

### 🧪 实验性分支：支持 SSG 的 NECOPN (`necopn-drv-reverse-gai`)
位于 `experimental/necopn-drv-reverse-gai` 目录下。这是一个基于原版 NECOPN 驱动的实验性 Python 渲染器，但加入了 **SSG（方波音源）合成**以参与 MIDI 播放。

*   **设计来源**：通道分配逻辑参考了 `MID2VGM` 工具。该工具通过静态绑定整轨音量最轻（CC7峰值最低）的通道给 SSG，来节省 FM 复音数。
*   **理论架构**：理论上可以做到即时（实时）播放 MIDI 时加入 SSG 响应。
*   **已知限制**：目前并不完善。因为 `NECOPN` 是基于实时事件流的驱动（无法像离线全局分配那样预知未来），存在**分配抖动**的固有缺陷——在复杂密集的曲目中，同一通道的音符可能在 FM 和 SSG 之间反复横跳，SSG 槽位也会被混乱抢占，导致音色不连贯。
*   **IBGM 鼓模式（`--drum-mode ssg`）**：这是和上面动态 SSG 旋律并列的另一套模式——6 FM 旋律 + 3 SSG 鼓；ch9 只接 35/36/37/38/40（35/36 纯音，37/38/40 tone+noise）；MIXER 低有效、`VOL=0x10` 是 envelope enable、先空闲先用、同槽覆盖、同一时刻只有一面鼓；不依赖 RHY；35/36/37/38/40 之外静音，和 IBGM 表一致。
*   **免责声明**：这是复现工具的架构扩展，**并非** `NECOPN.DRV` 的原生行为（原驱动完全未初始化 SSG 寄存器）。请谨慎食用。

### 💻 指令 (实验性)
参数说明 

```bash
# IBGM 鼓模式：6 FM 旋律 + ch9 的 5 音 SSG 鼓
python experimental/necopn-drv-reverse-gai/player.py your_song.mid -o ibgm.wav --drum-mode ssg
```

--drum-mode {native,ssg}	鼓模式。native=OPNA 节奏/ADPCM/RHY；ssg=IBGM 风格 ch9→3 槽 SSG 鼓（5 音、VOL 单音）。

--pure-ssg	纯 SSG 模式。彻底禁用 FM，强制所有音符使用 3 个 SSG 通道，满了就踢掉最老的音（体验纯正 3 音源大逃杀）。

off: 关闭（默认）。

manual: 仅将指定的 MIDI 通道分配给 SSG。

fm_first: 当 FM 活跃音符数达到阈值时，溢出给 SSG。

ssg_first: 优先给 SSG，满了才给 FM。

--ssg-channels "0,1"	Comma-separated MIDI channels to be routed to SSG (Only valid in manual mode).	配合 manual 模式，逗号分隔的 MIDI 通道号（如 0,1,2）。

--ssg-atten-db FLOAT	Global SSG volume attenuation in dB. 0.0 is full volume, positive values reduce volume, negative values increase it.	SSG 全局音量衰减（dB）。0.0 为满音量，正值减小音量，负值可强行增益。

--fm-ssg-threshold INT	FM active voice count required to trigger SSG routing in fm_first mode (Default: 4).	在 fm_first 模式下，触发 SSG 分配的 FM 活跃音符数阈值（默认 4）。
Usage Examples / 使用示例:

```bash
# 1. Pure SSG mode (The 3-channel hunger games)
python player.py song.mid -o out.wav --pure-ssg --ssg-atten-db 0

# 2. Let FM handle the main load, overflow to SSG when >4 voices are active
python player.py song.mid -o out.wav --ssg-mode fm_first --fm-ssg-threshold 4

# 3. Manual routing (Assign only MIDI channel 2 to SSG)
python player.py song.mid -o out.wav --ssg-mode manual --ssg-channels 2
```

### 🎛️ 关于软件 LFO 的最终结论：它根本“没被启用”
在最初的逆向工程和听感测试中，我们注意到启用 --enable-lfo 会导致明显的相位漂移（产生“一大一小”的波形跳跃）或者爆音，而“无 LFO”模式则与 NP21/W 模拟器的音频输出完美契合。在对反汇编进行最终的交叉验证后，我们得出了终极结论：NECOPN.DRV 在驱动初始化时，就从数据结构层面将软件 LFO “物理封印”了。

- **技术铁证(seg1:0x01CD & seg3:0x0D6D)：**
在 seg1 的初始化流程中，驱动为每个通道分配上下文结构体时，有一条极其隐蔽的指令：

```assembly
01CD: c745180100    mov word ptr [di + 0x18], 1
通道状态字 0x18 偏移处被强制写入了 1（二进制 0000 0001）。
```
随后，在 seg3 的 Timer-A 中断轮询程序（irq_poll -> 0x0D59）中：

```assembly
0D6D: f6471880      test byte ptr [bx + 0x18], 0x80
0D71: 7503          jne 0xd76
0D73: e98501        jmp 0xefb
```
LFO 是否能执行的唯一判定条件是 0x18 偏移处的 Bit 7。由于初始化时写入了 1，Bit 7 始终为 0。因此，中断程序每次轮询到这里，都会直接执行 jmp 0xefb，完美跳过所有 LFO 计算逻辑。只有驱动收到特定的私有 SysEx 触发 or [bx+0x18], 0x83 指令时，这层封印才会被解开。

- **历史真相与听感验证：**

实机默认无 LFO：真实的 PC-98 在 Win95 下播放 MIDI 时，默认输出的是纯净的硬件 ADSR 包络。我们 Python 播放器中默认关闭 LFO（--enable-lfo 保持关闭）的设计，恰好实现了与实机 1:1 的行为对齐。

为什么会有“怪声”：如果强行在 Python 中开启 LFO，等于唤醒了这头被 NEC 遗弃的怪物。那个“一大一小”的声音，实际上是早期未调优的锯齿波（Sawtooth）加上未重置的相位累加器导致的相位漂移（Phase Drift）。

为何被弃用：可能是由于 Win16 保护模式下的调度延迟无法提供稳定的 836Hz 时钟，或者 NEC 工程师发现该 LFO 算法表现糟糕，最终在代码层面将其彻底禁用，若你想使用，请加入参数 --enable-lfo。

### 🎛️ LFO 参数调优（进阶）
软件 LFO 默认关闭。通过 --enable-lfo 开启后，可使用以下参数微调：

| 参数 | 默认值 | 说明 |
|-----|-------|------|
| `--lfo-divisor N` | 7 | LFO 推进频率 = 836.5 / N Hz。1 = Timer-A 原始速率（约 16 Hz，"涡轮"感强烈，旧行为）。7 ≈ 119 Hz，对齐 Win95 MIDI 回调频率。10–14 = 更慢更柔和。|
| `--lfo-rate-scale F` | 1.0 | 缩放每个音色的 rate_word。一般优先用 --lfo-divisor；仅在需要针对个别音色调速时使用。|
| `--lfo-depth-scale F` | 1.0 | 缩放 trem 幅度（tremolo 深度）。0.5 减半深度，适用于修复后仍觉得某音色摆动过大的情况。|
| `--lfo-jitter-us U` | 6.0 | 给 Timer-A tick 加入 ±U µs 的均匀抖动。修复后目前没有明显效果，保留作为诊断选项。|

**推荐调试路径：**先单独用 `--enable-lfo`（默认 `lfo_divisor = 7`）试听。如果颤音仍然偏快，改 `--lfo-divisor 10`；如果偏静态，改 `--lfo-divisor 5`。只有在个别音色幅度摆动明显过大时才动 `--lfo-depth-scale`。

### 🗂️ 音色库与预设（逆向副产品）
在文件夹中，你可以找到三个 WOPN 音色包以及一个 OPM 预设库：

#### WOPN 音色包（用于 libOPNMIDI）
- **NECOPN_Dynamic.wopn**：*强烈推荐用于 libOPNMIDI / 理想状态* 由 `necopn_to_banks.py` 通过“伪芯片”动态快照技术生成（集成了 Wohlstand 的载波音量归一化算法）。它精准截获了原驱动内部由动态 `OPMASK` 算出的真实泛音结构，音色**极度接近实机驱动的内部状态**。该音色包音量已经修正，非常适合直接在 libOPNMIDI 中演奏。
- **NECOPN_GM-fixed.wopn**：*Wohlstand 终极调优版* 由 **Wohlstand** 亲自深度打磨。包含三大关键修复：芯片类型标记为 OPNA (强制 8MHz 主频以还原镲片音高)、补齐打击乐鼓组、以及为 *Synth Bass 2* 专门修正了 `+12` 半音的音高偏移。
- **NECOPN_GM.wopn**：由 `extract_bank.py` 基于原始硬编码表直接提取的原始 WOPN。仅供可视化参考（如 OPN2-BE），不推荐用于直接播放。

#### OPM 预设库（用于 VOPM / FB-02）
- **NECOPN_GM.opm**：将动态快照直接翻译为 OPM (YM2151) 合成器所需的 `.opm` 文本格式。这是一个“落叶归根”的实验：将 OPN2/OPNA 的寄存器参数逆向翻译回它们的“祖先” OPM，本脚本精准映射了原始包络逻辑与算子重排。它完美保留了 NECOPN 的原始音色 DNA，让你能在现代硬件级 OPM 引擎上，配合极其丝滑的硬件 LFO 演奏这些经典音色。*（注：VOPM 只是个音源插件，不是 MIDI 播放器，你需要借助 DAW 来使用此预设库。）*

#### 脚本生成
你无需原版 `.drv` 文件，即可自己生成这些文件：
- 将 `extract_bank.py`、`necopn_to_wopn.py` 与 `fixed_bank.py` 放在同一个文件夹中。
- 运行：`python extract_bank.py`（生成原始 WOPN）
- 运行：`python necopn_to_wopn.py`（生成动态快照 WOPN 与 OPM 预设）

### ⚠️ 已知限制
- **软件 LFO：**此前出现的电磁噪音、过度颤动已修复。LFO 目前功能可用，但默认关闭，详情请见[🎛️ 关于软件 LFO 的最终结论：它根本“没被启用”]。
- **VGM 导出异常：**通过 --vgm 导出的文件在部分严格校验的播放器（如 foobar2000 vgmplay）中可能无法发声。作为旁支辅助功能，目前暂未修复。

### 🔬 技术细节
- **音色解码：**直接从驱动读取 64 字节记录，按 cs:0x1239 取反表进行硬件映射。已与原始 NECOPN.DRV 逐字节比对验证。
- **力度与包络：**严格遵循 0x0BED 的算子掩码逻辑及硬件 SR/DR 机制。
- **Timer 节拍：**836.5 Hz 的 Timer-A 驱动，处理逻辑精确对齐反汇编指令。包络状态机在此速率上运行。

### 软件 LFO：
- **推进频率：**约 120 Hz，由 `lfo_divisor = 7` 分频得到（836.5 / 7）。这与 Win95 MIDI 回调频率相符，而不是 Timer-A 的速率——驱动在每个 MIDI 事件粒度上轮询 irq_poll，所以 LFO 更新频率相对 Timer-A 是分频的。
- **TL 计算：**逐字节对照 seg3:0x0F92-0x0FC8，包括对中间量 t1 的无符号字节处理——这正是旧版"电磁噪音"的根因。
- **Shape 1/3 相位：**计数器使用 `eff_counter = lfo_counter // lfo_divisor`，确保方波/噪声 LFO 在分频后仍保持正确的频率。

### 🙏 致谢与声明
- 特别感谢 **Wohlstand** 在 WOPN 格式和核心对比上的耐心解答，亲自进行 WOPN 音色库调优，以及提供跨平台 CMake/Linux 构建的代码修复。
- 感谢 **cisc** 编写的经典 **fmgen** 核心，以及 NP21/W 团队 的现代接口维护。
- 感谢 **Aaron Giles** 提供的 **ymfm** 框架。
- 本项目仅供个人学习、复古技术研究与交流，所有原厂硬件与软件的版权归 NEC 及 YAMAHA 所有。
