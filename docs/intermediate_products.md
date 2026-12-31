# 中间产物清单与数据格式详解

本文列出完整跑完一遍流水线会在工作目录中产生的所有中间产物：每个文件是什么格式、精度、单位、由哪一步生成、交给哪一步使用，以及哪些小型参考件放在仓库 `reference_data/` 中。

## 1. 推荐工作目录树与对应脚本参数

脚本的输出目录通过命令行参数（或 `config.json` 的 `project_dir`）指定。以下假设工程目录为 `project/`：

```text
project/
├── input/
│   └── source.m4a                         # 自备的原曲音频（用户提供）
├── stems/
│   ├── vocals.wav                         # 01 输出：原唱参考人声（44.1kHz 立体声 PCM_16）
│   └── no_vocals.wav                      # 01 输出：纯伴奏（44.1kHz 立体声 PCM_16）
├── work/
│   ├── vocals_rmvpe_f0.npy                # 02 输出：原唱 RMVPE F0（.npy）
│   └── aligned/                           # 03 输出：对齐中间产物目录
│       ├── v00.wav ... v16.wav            #    prepare：17 段单声道参考人声切片
│       ├── v00.txt ... v16.txt            #    prepare：17 段参考原文
│       ├── parts.json                     #    prepare：17 段 [start, end, text] 定义
│       ├── v00.TextGrid ... v16.TextGrid  #    tifa：TiFA 逐字/音素强制对齐网格
│       ├── timings.csv                    #    extract：逐字时间（start / vowel / end）
│       ├── source_notes.csv               #    extract：GAME 音符（含 '-' 延音符）
│       ├── source.mid                     #    extract：原唱音符标准 MIDI（BPM 70）
│       ├── source.ustx                    #    extract：带 RMVPE F0 的 OpenUtau 格式工程
│       └── flags.json                     #    extract：对齐边界提示记录
├── score/                                 # 04 输出：乐谱与工程目录
│   ├── lyrics_lines.csv                   #    输入：53 行改词与唱法对照表
│   ├── score.json                         #    输出：最终乐谱（notes + curve）
│   ├── laotang_never.srt                  #    输出：53 条时间轴字幕
│   ├── lyrics_map.csv                     #    输出：逐音符落字映射 CSV
│   ├── laotang_never.mid                  #    输出：乐谱 MIDI 文件（BPM 70）
│   └── xstudio_projects/
│       ├── laotang_never.svip3            # 05 输出：主工程（崔璨，115 小节）
│       ├── bridge_line30.svip3            # 05 输出：第 30 句桥段工程（崔璨，6 小节）
│       └── project_manifest.json          # 05 输出：工程写入与回读校验摘要
├── synth/
│   ├── laotang_never_export.wav           # 06 输出：主工程 48kHz 单声道导出（含 2.832s 前缀）
│   ├── laotang_never_export.export.json   # 06 输出：导出回执与 ffprobe 校验信息
│   └── exports_staging/<随机串>/          # 06 自动创建：本次导出的隔离工程副本与结果
├── bridge/
│   ├── bridge_export.wav                  # 06 输出：桥段工程 48kHz 单声道导出
│   └── Cui_dry.wav                        # 07 输出：8.000s 44.1kHz 单声道桥段干声（PCM_16）
├── mix/
│   ├── untuned/                           # 08 输出目录
│   │   ├── laotang_never_dry.wav          #    整曲修音前干声（44.1k 单声道 24bit）
│   │   ├── tag.wav                        #    提取出的 2.832s AI 标识提示音（48k 单声道 24bit）
│   │   ├── laotang_never.wav              #    初混立体声母带（44.1k 24bit）
│   │   ├── laotang_never.mp3              #    初混 MP3（320 kbps）
│   │   └── mix_qc.json                    #    弱音符计数、伴奏增益、响度/真峰值报告
│   └── tuned/                             # 09 输出目录
│       ├── laotang_never_dry_tuned.wav    #    局部修音后的整曲干声（44.1k 单声道 24bit）
│       ├── laotang_never_tuned.wav        #    最终修音混音 WAV（44.1k 立体声 24bit）
│       ├── laotang_never_tuned.mp3        #    最终修音混音 MP3（320 kbps）
│       ├── tune_qc.json                   #    修音拼接/响度/参考 F0 对照 QC 报告
│       └── pitch_work/                    #    5 个局部块的中间 WAV、PitchTier、Praat 脚本
└── video_tuned/                           # 10 输出目录
    ├── lyrics.ass                         #    烧录用字幕（UTF-8 BOM，CRLF）
    ├── lyrics_clean.srt                   #    清洁版字幕 SRT
    └── laotang_never_1080p.mp4            #    最终字幕视频
```

## 2. 关键中间产物规格表

| 产物 | 规格（实测/设计值） | 大小量级 | 生成者 -> 消费者 | 仓库内参考件 |
|---|---|---|---|---|
| `stems/vocals.wav` / `no_vocals.wav` | WAV PCM_16，44,100 Hz，2 声道，时长 `388.821338s`（各 17,147,021 帧，逐样本对齐） | 各约 68.6 MB（实测 68,588,128 字节） | 01（或自备分轨） -> 02、03、08 | 不附带（原曲分轨，本地生成） |
| `vocals_rmvpe_f0.npy` / `dry_pretune_rmvpe_f0.npy` | NumPy float64，一维形状 `(38883,)`，单位 Hz，每 10ms 一帧（16kHz 下 hop=160 样本），无声处为 `0` | 各 311,192 字节 | 02 -> 03、04（参考 F0 曲线）、09（修音目标与参考对照） | `reference_data/original_rmvpe_f0.npy`、`dry_pretune_rmvpe_f0.npy` |
| 17 段切片与 TextGrid | `vXX.wav` 为 44.1k 单声道 PCM_24 乐句切片；`.TextGrid` 为 Praat TextGrid 文本（`words` 与 `phones` 层） | 每个 WAV 约 1.8–2.1MB | 03 `prepare` / `tifa` -> 03 `extract` | 切分定义见 `data/source_parts.json` |
| `timings.csv` | UTF-8 BOM CSV，列为 `part,index,text,pron,start,vowel,end`（时间单位秒，保留 5 位小数） | 约 16KB（16,434 字节） | 03 `extract` -> 04 | `reference_data/timings.csv` |
| `source_notes.csv` | UTF-8 BOM CSV，列为 `start,end,pitch,lyric`；`pitch` 为 MIDI 浮点音高；`lyric` 非 `'-'` 开启一个新字的音符组 `g[i]` | 约 27KB（26,672 字节） | 03 `extract` -> 04 | `reference_data/source_notes.csv` |
| `score.json` | UTF-8 无 BOM JSON：`{"notes": [...552项], "curve": [[tick, value], ...9043项]}` | 216,438 字节 | 04 -> 05（主工程）、08、09 | `reference_data/score.json` |
| `laotang_never.srt` | UTF-8 BOM SRT，53 条字幕 | 3,686 字节 | 04 -> 10（字幕烧录） | `reference_data/laotang_never.srt` |
| `bridge_notes.json` / `bridge_curve.json` | 32 个音符字典 / 568 个 `[tick, value]` 数组点 | 2,048 / 11,359 字节 | 桥段谱设计 -> 04、05 | 已附带在 `reference_data/` |
| 主/桥段 `.svip3` | X Studio protobuf 工程文件，含歌手 `崔璨`、`reverb_db=-70`、`note_List` 与 `edited_pitch_line` | 数十 KB 级二进制 | 05 -> 06 | 不附带（生成参数已与生产工程核对一致） |
| X Studio 导出 WAV | 48,000 Hz、单声道、PCM_24；前 2.832s 为 AI 标识音频，随后紧接 `t=0` 的歌唱内容 | 主工程约 55 MB | 06 -> 07（桥段导出）、08（主导出） | 不附带（云端合成产物） |
| `Cui_dry.wav`（桥段塑形干声） | 44,100 Hz、单声道、PCM_16，精确 8.000 秒（352,800 帧） | 705,644 字节 | 07 -> 08 | 不附带（脚本可精确重建） |
| 初混与终混 WAV | 44,100 Hz、立体声、PCM_24，17,147,021 帧（`388.821338s`） | 各 102,882,170 字节 | 08 / 09 -> 10 | 不附带（可脚本精确重建） |
| 混音 MP3 / 字幕 MP4 | MP3 320kbps；MP4 为 H.264（`crf 18`）1920x1080@25fps + AAC 320kbps | MP3 约 15.5MB；MP4 约 17MB | 08 / 09 / 10 | 不附带 |

## 3. 时间与音高的核心单位约定

### 3.1 `score.json` 的 tick 时间单位

- `BPM = 70`，`ticks_per_beat = 480`，所以 **每秒 tick 数 = `480 * 70 / 60 = 560`**（即 `1 tick = 1/560 秒`）。
- 秒转 tick：`round(t_seconds * 560)`；tick 转秒：`tick / 560`。
- tick 转 10ms F0 帧号：`frame_index = round(tick / 5.6)`（一帧 10ms 对应 5.6 tick）。
- `notes[i]` 字段：`start`/`end` 为整数 tick 起止时间（严格满足前一个 `end <= 后一个 start`，最短音符 `> 65` tick 即约 116ms）；`key` 为 MIDI 整数（本曲范围 43–74）；`lyric` 为演唱汉字或 `'-'`（延音/连音段）；`part` 为 0–16 乐段号；`line` 为 0–52 行索引（第 30 句是 `line == 29`）；`ref` 为对应 `timings.csv` 的原唱字索引。
- `curve[i]` 格式为 `[tick, value]`：正常点 `value = round(midi_float + 0.5, 4)`（本工程音高线统一采用 `midi + 0.5` 约定，X Studio 工程写入与成片沿用同一约定）；`value == -1` 为曲线分段边界标记。写入 `edited_pitch_line` 时按原顺序原值写入；主工程最终写入 9043 个点，已与生产工程逐点核对一致。

### 3.2 `.svip3` 工程内的音高线坐标

- `service.create_project(..., bpm=70, bars=bars)` 的输入音符拍数为 `beat=(start-base)/480`、`beats=(end-start)/480`。
- 写入后 protobuf `note_List` 中存储的 `start_pos` 与 `width_pos` 满足：`start_pos + base == score['start']`、`width_pos == end - start`（同样的 1/560 秒 tick 单位）。
- `edited_pitch_line` 每个点写成 `pos = offset - base`、`value = value`。主工程 `base = 0`（115 小节），桥段工程 `base = 107300`（`191.607s`，6 小节）。

## 4. 桥段塑形与混音链参数细节

### 4.1 `timings.csv` 的三个时间字段

TiFA 给出每个字的词级边界 `[start, end]` 和音素层；GAME 的 `_find_word_nucleus_start` 在音素序列中找到韵母/元音起始位置映射为 `vowel`（找不到时回退到字起点并记入 `flags.json`）。首字「让」约为 `start=36.01 / vowel=36.24 / end=36.60s`。

### 4.2 第 07 步桥段干声 `Cui_dry.wav` 的生成步骤

1. 去掉桥段 48k 导出前 `135936` 个样本（`2.832 * 48000`），用 `resample_poly(x, 147, 160)` 精确重采样到 44.1kHz（`48000 * 147 / 160 = 44100`）。
2. 取前 8.0 秒基底，在 `t=6.55s` 处混入取自导出后段 `15.83–15.978s` 的 148ms 收尾片段，窗函数 `[0,.022,.104,.148]` -> `[0,1,1,0]`，混入权重 `0.68*(1-w)` 与 `0.75*w`。
3. 乘分段线性振幅包络：时间点 `[0,.70,.86,1.45,1.70,3.1,3.8,4.1,5.4,6.2,6.5,6.75,6.87,7.2,7.35]` 对应增益 `[.3,.4,.94,1,1,1,.94,1.18,1,1.14,1.38,1,1.45,1.19,0]`。
4. 过 68Hz 二阶高通（`butter(2, 68, fs=44100, btype='highpass', output='sos')`）；叠加 `0.15` 倍的 2300Hz 高通分量；用 `tanh(0.16 * v / std(v))` 软饱和，按默认 `PCM_16` 写出。

### 4.3 第 08 步整曲干声拼装与动态包络匹配

- 从主工程 48k 导出中截取 `[2.832s, 2.832 + score_end + 0.08s]` 作为主唱干声，末尾 480 个样本线性淡出，放到 48k 时间轴 `t=0`；前 2.832s 另存为 `tag.wav`。
- `resample_poly(y, 147, 160)` 降到 44.1kHz，按伴奏帧数 `17,147,021` 截齐。
- 10ms（441 样本）窗计算干声与原唱参考人声的 RMS，计算平滑包络差 `delta = gaussian_filter1d(clip((shape(ref) - shape(synth)) * 0.60, -3.2, 3.2), 14)`，按样本序号除以 `441` 插值到每个采样点乘到干声上（限幅在正负 3.2dB 内微调句读强弱）。
- 桥段叠加：把 `Cui_dry.wav` 放在 `107300 / 560 = 191.607143s` 处，淡入淡出权重 `w(t) = interp(t, [192.405, 192.492, 198.947, 199.125], [0, 1, 1, 0])`，在 `192.56–198.80s` 区间将桥段干声 RMS 匹配到被替换段干声后混入；最后整曲峰值限制到不超过 `0.95`。

### 4.4 FFmpeg 混音链完整参数

```text
[1:a] highpass=f=85
      -> equalizer=f=3000:t=q:w=1:g=1.5
      -> volume=<gain>dB
      -> acompressor=threshold=0.26:ratio=1.65:attack=23:release=135:makeup=1.12
      -> aecho=0.95:0.98:42|73|111:0.058|0.041|0.028
      -> pan=stereo|c0=c0|c1=c0  => [v]
[2:a] aresample=44100 -> pan=stereo|c0=c0|c1=c0 => [tag]
[0:a]（伴奏）+ [v] + [tag] -> amix=inputs=3:duration=first:normalize=0
      -> loudnorm=I=-15:TP=-1.8:LRA=11
      -> aresample=44100
```

- `<gain>` 公式：在音符活跃掩码区间，取伴奏左右声道 10ms RMS 功率均值的 dB 减去干声 10ms RMS 的 dB 再加 `1.6`。本曲为 `5.68358978028966` dB，断言范围 `-22 < gain < 32`。
- `tag` 在 `t=0` 与伴奏同时进入 `amix`，前奏约 34 秒纯伴奏，`tag` 叠在前奏开头；总时长由伴奏 `duration=first` 决定。
- `loudnorm` 目标 `-15 LUFS / TP -1.8 / LRA 11`，实测输出 `-14.7 LUFS`、`-1.8 dBTP`、LRA `3.7 LU`；脚本自动用 `ebur128=peak=true` 复测写入 QC JSON。

## 5. 第 09 步局部音高精修区间与参数

参数在 `configs/local_pitch_refinements.json` 中。5 个 Praat 处理块：

| 块名称 | 块范围（秒） | 修改区间（秒） | 目标 F0 规则 | 交叉淡化窗（进 / 出） |
|---|---|---|---|---|
| `seg1_line21_huoxu` | 123.20–123.95 | 123.286–123.883 | `half`：RMVPE 干声 F0 × 0.5（降 12 半音） | `[123.255,123.282]` / `[123.90,123.925]` |
| `seg2_line25_ying` | 137.10–138.00 | 137.315–137.705 | `half` | `[137.275,137.305]` / `[137.69,137.715]` |
| `seg3_line38_huo` | 239.20–240.00 | 239.315–239.66 | `half` | `[239.285,239.31]` / `[239.665,239.74]` |
| `seg4_line42_ying` | 253.05–253.90 | 253.365–253.72 | `half` | `[253.33,253.358]` / `[253.72,253.745]` |
| `seg5_line49_leadin` | 281.10–281.70 | 281.375–281.478 | `orig`：参考原唱 F0 插值 | `[281.345,281.368]` / `[281.48,281.488]` |

Praat 与 PitchTier 规则：

- CLI：`Praat.exe --run --no-pref-files --FULL-TRUST --utf8 <脚本.praat>`，工作目录设为 `pitch_work/`（脚本内使用相对文件名）。
- 脚本流程：`Read from file` -> `To Manipulation: 0.01, 50, 600`（步长 10ms，基频下限设 50Hz 以保证降八度到约 196Hz 后周期标记稳定）-> `Replace pitch tier` -> `Get resynthesis (PSOLA)` -> `Write to WAV file`。
- PitchTier 生成：10ms 网格取干声 RMVPE F0，保留有声且局部 20ms RMS 高于 `-42 dBFS` 的点，对不超过 45ms 的短间隙线性桥接；修改区间改为目标 Hz，其余保持干声原 F0；文件格式为 `PitchTier` 的 `number = t` / `value = hz`。
- 重合成块与原始干声在指定余弦窗内交叉淡化，窗口外保留原始样本；块长度必须与输入样本数一致。

混音阶段局部拼接窗口（`[淡入起点, 满权重起点, 满权重终点, 淡出终点]`）：

- `[123.05, 123.25, 124.40, 124.65]`
- `[137.05, 137.25, 137.82, 137.95]`
- `[239.05, 239.25, 239.72, 239.85]`
- `[253.05, 253.25, 253.80, 254.00]`
- `[281.05, 281.25, 281.52, 281.65]`

这样修音后的重混只在这些局部窗口内替换进原母带，其余区域与初混母带逐样本一致（母带整体响度与压缩器状态不被其他段落牵连）。每个修音区间内部都会检查确实有新信号混入。

## 6. 第 10 步字幕与视频编码参数

- ASS 样式：`Fontname=Microsoft YaHei, Fontsize=58, PrimaryColour=&H00FFFFFF`（纯白），`Outline=0, Shadow=0, BorderStyle=1`，`Spacing=1.5, ScaleX=100, ScaleY=100, Alignment=5`（水平垂直居中），`MarginL=80, MarginR=80, MarginV=0`，`PlayResX=1920, PlayResY=1080`。
- 时间规则：ASS 中每条起点提前 `0.06s`（`max(0, start - 0.06)`）作呼吸衬垫，终点不变；`lyrics_clean.srt` 保留原 SRT 起止时间。第 30 句检测前缀 `开 Low 接近 Gemini High` 后自动折为两行（`\N`）。
- 编码参数：`-f lavfi -i color=c=black:s=1920x1080:r=25:d=388.821338` 加混音 WAV，`-vf ass=lyrics.ass`（工作目录切到输出目录、使用相对文件名），`-map 0:v:0 -map 1:a:0 -c:v libx264 -threads 8 -preset veryfast -crf 18 -pix_fmt yuv420p -c:a aac -b:a 320k -ar 44100 -shortest -movflags +faststart`，并写入 `title` 和 `artist` 元数据。
