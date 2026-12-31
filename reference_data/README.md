# `reference_data/` 说明

本目录存放的是《挪威的牢唐·从未诋毁版》的**最终参考数值与文本数据**，作用有两个：

1. 让克隆仓库的人无需下载模型或准备原曲音频，就能立即运行 `04_build_score.py` 和 `tests/test_reproduction.py`，验证乐谱、映射表和字幕文件能否精确重建。
2. 当你自己重跑 TiFA/GAME 对齐或写 `.svip3` 工程时，可以把本目录作为标准参考核对结果是否一致。

| 文件 | 格式与规模 | 内容说明 | 对应流水线阶段 |
|---|---|---|---|
| `lyrics_lines.csv` | UTF-8 BOM CSV，53 行数据，11 列 | 逐句对照表：句号、起唱、收尾、原唱转写、原唱音节、改词及分组、自然读法音节、中文声库唱法及分组、中文音节、分组音节、差值 | 第 04 步直接读取；歌名后缀的英文谐音规则见 `docs/adapting_lyrics.md` |
| `timings.csv` | UTF-8 BOM CSV | 原唱逐字时间：列 `part, index, text, pron, start, vowel, end`（秒，float）。`part` 0–16 共 17 个乐段，`vowel` 为韵母/元音起点 | 第 03 步生成，第 04 步读取 |
| `source_notes.csv` | UTF-8 BOM CSV | 原唱 GAME 音符表：列 `start, end, pitch, lyric`。`lyric` 非 `'-'` 表示一个新字起始，`'-'` 为同一字内的延音符 | 第 03 步生成，第 04 步读取 |
| `original_rmvpe_f0.npy` | NumPy `.npy`（float64，形状 `(38883,)`，约 311KB） | 原唱参考人声的 RMVPE 基频（单位 Hz，10ms 一帧，`0` 表示未发声帧） | 第 02 步可重新提取；第 04、09 步使用 |
| `dry_pretune_rmvpe_f0.npy` | NumPy `.npy`（float64，形状 `(38883,)`，约 311KB） | 初混前整曲干声的 RMVPE 基频（与上方同样规格），作为局部修音的原始 F0 输入 | 用 `02_extract_rmvpe.py` 对第 08 步干声也可生成；第 09 步默认读取本文件 |
| `bridge_notes.json` | JSON，32 个音符对象 | 桥段工程前两组各 16 字低八度音符（`start, end, key, lyric`）。主工程 `score.json` 的第 30 句取前 16 个 | 第 05 步生成桥段工程；第 04 步取前 16 个 |
| `bridge_curve.json` | JSON，`[tick, value]` 数组（568 项） | 桥段音高曲线点（tick 单位 1/560 秒，`value = midi + 0.5`，`-1` 为断句标记） | 第 05 步写桥段工程曲线；第 04 步截取第 30 句有效区间合并进总曲线 |
| `score.json` | JSON（UTF-8 无 BOM），约 211KB | 最终写入 X Studio 主工程的完整乐谱（`notes` + `curve`） | 第 04 步生成标准答案 |
| `lyrics_map_never.csv` | UTF-8 BOM CSV，552 行 | 最终落字映射：`part, line, start_s, end_s, lyric, midi, source_word_index`（时间列单位为秒） | 第 04 步生成 |
| `laotang_never.srt` | UTF-8 BOM SRT，53 条字幕 | 混音时间轴上的最终歌词字幕（未加呼吸衬垫） | 第 04 步生成，第 10 步输入 |
| `laotang_never.ass` | UTF-8 BOM ASS，PlayRes 1920x1080 | 第 10 步生成的烧录用字幕（字距、字号、微软雅黑、第 30 句两行折行、起点 -0.06s 呼吸衬垫） | 第 10 步生成 |
| `lyrics_clean.srt` | UTF-8 BOM SRT，53 条字幕 | 第 10 步同时输出的便于阅读/分发的纯文本字幕（起点不提前 0.06s，第 30 句折行） | 第 10 步生成 |

所有 `.npy` 文件只含浮点基频数值，不是模型权重。运行时 `.gitignore` 会拦截所有 `.pt/.pth/.onnx/.gguf` 模型文件和 `.wav/.mp3/.mp4` 音视频文件，只有本目录列出的参考数据可以进入 Git。
