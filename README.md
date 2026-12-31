# 挪威的牢唐（从未诋毁版）制作全链路

本仓库完整记录并脚本化了改编歌曲《挪威的牢唐·从未诋毁版》的制作流程。原曲旋律来自伍佰《挪威的森林》，演唱声线为网易云音乐 X Studio 的 AI 歌手「崔璨」，成品时长 **388.82 秒**（约 6 分 28.8 秒），包含 53 行歌词、552 个旋律音符（其中 488 个挂字音符，其余为延音符 `'-'`）和 9043 个精细音高曲线控制点。

这里只保留最终成片实际使用的技术、脚本、工具版本和中间产物规格。所有代码脚本都可直接运行，模型权重和原曲音频不随仓库分发，仓库提供了准确的下载地址、版本锁定、文件哈希以及放置方式。

## 1. 一眼看懂：这首歌是怎么做出来的

核心思路是 **「借原唱的呼吸与旋律骨架，让崔璨唱改编后的词」**：

1. **拿到干净的伴奏与参考人声**：将原曲分离成 44.1 kHz 立体声 `vocals.wav`（参考人声）和 `no_vocals.wav`（伴奏），并用 RMVPE 提取 10ms 一帧的原唱基频曲线 F0。
2. **把原唱对齐成「逐字时间 + 逐字音符」**：把原唱按乐句呼吸缝切成 17 个段落，用 **TiFA** 做中文逐字强制对齐得到每个字的起唱、元音、收尾时间，再用 **Vocal2Midi（GAME 1.0）** 提取每个字的原唱音符和一字多音（延音）分段。
3. **把 53 句改词映射到原唱骨架上**：逐句对照表给出每句字幕文本和适合中文声库发音的唱法文本（英文词转成汉字谐音），脚本按 17 个乐段的字数容量分配唱法音节，算出每个音的起止时间与音高，再结合原唱 F0 生成平滑的绝对音高曲线，并嵌入第 30 句低音桥段的独立音符与曲线。
4. **写入 X Studio 工程并云端合成**：用开源库 `xstudio-mcp` 直接读写 `.svip3` 的 protobuf 工程文件，把音符写进 `note_List`、把音高线写进 `edited_pitch_line`，再驱动 X Studio GUI 导出 **48 kHz 单声道 WAV**（保留 `ai_label=True` 的 AI 标识音频）。
5. **桥段单独精做与整体混音**：第 30 句低八度桥段由单独的 `.svip3` 工程导出后塑形为 `Cui_dry.wav`，按精确交叉淡化窗口叠回整曲干声；整曲做原曲动态包络对齐、伴奏增益平衡和 FFmpeg EQ/压缩/回声/loudnorm 混音。
6. **局部音高精修与无损拼接**：用 RMVPE 复测干声与参考旋律的偏差，只对偏离原曲的 5 个微小片段用 **Praat 7.0.04（PSOLA）** 按目标 F0 重合成，再拼回原干声和原混音——非拼接区域与修音前**逐样本一致**。
7. **合成字幕视频**：由 SRT 生成居中白字 ASS（第 30 句英文长句自动折两行），用 FFmpeg 的 `libass` 在 1920x1080、25fps 黑底画面上烧录字幕并编码成片。

```mermaid
flowchart LR
  A[原曲音频] --> S0[人声/伴奏分离]
  S0 --> V[stems/vocals.wav]
  S0 --> B[stems/no_vocals.wav]
  V --> R[02 RMVPE 提取原唱 F0]
  V --> AL[03 TiFA 逐字对齐 + GAME 音符提取]
  R --> SC
  AL --> SC[04 生成 score.json / SRT / 映射CSV / MIDI]
  L[改词与唱法 CSV] --> SC
  SC --> X1[05a 主工程 laotang_never.svip3]
  SC --> X2[05b 桥段工程 bridge_line30.svip3]
  X1 --> E1[06 X Studio 云端合成导出 48k WAV]
  X2 --> E2[06 桥段导出 WAV]
  E2 --> BD[07 桥段干声塑形 Cui_dry.wav]
  E1 --> M[08 干声对齐 + 动态包络 + 总混音]
  BD --> M
  B --> M
  V --> M
  M --> P[09 Praat PSOLA 局部修音 + 局部拼接]
  B --> P
  P --> SV[10 ASS 字幕 + 1080p 字幕视频]
```

## 2. 现在就能试：30 秒验证仓库复现能力（不需要模型、GPU 或原曲音频）

仓库在 `reference_data/` 附带了一整套小型参考数据（最终谱面 JSON、SRT、落字映射 CSV、原唱逐字时间与音符 CSV、桥段音符/曲线 JSON、10ms F0 数组）。克隆后直接运行：

```bash
# 需要 Python 3.12 + numpy + scipy + mido + soundfile（纯 CPU，几秒内完成）
python -m pip install numpy==1.26.4 scipy soundfile mido

# 1. 直接生成最终 score.json、SRT、落字映射 CSV、MIDI
python scripts/04_build_score.py --out-dir build/score

# 2. 跑离线复现测试：字节级核对谱面、SRT、映射表、ASS，并检查仓库不含模型和音频
python tests/test_reproduction.py
```

预期输出包含：

```text
notes=552 curve_points=9043
PASS: score.json / SRT / lyrics_map.csv byte-identical to reference
PASS: ASS / clean SRT byte-identical to reference
PASS: repo hygiene ...
ALL OFFLINE TESTS PASSED
```

## 3. 从零完整复刻这首歌（10 步总览）

详细的软件安装、模型下载链接与哈希、环境创建命令和逐行可复制的 PowerShell 命令见 **[docs/quickstart_reproduce.md](docs/quickstart_reproduce.md)**。以下是主干路线（脚本名按执行顺序编号）：

| 步骤 | 脚本 | 运行环境 | 核心输入 | 主要输出中间产物 |
|---|---|---|---|---|
| 01 | `scripts/01_separate_stems.py` | RVC runtime Python | 自备原曲音频 + UVR5 人声分离权重 | `stems/vocals.wav`、`stems/no_vocals.wav`（44.1k 立体声 16bit） |
| 02 | `scripts/02_extract_rmvpe.py` | RVC runtime Python | `stems/vocals.wav` + `rmvpe.pt` | 原唱 F0 `.npy`（float64 Hz，10ms 帧移，约 38883 帧） |
| 03 | `scripts/03_align_source.py`（`prepare`/`tifa`/`extract`） | 分析 Python（3.12）+ TiFA + Vocal2Midi GAME | 参考人声 + 17 段原文 `data/source_parts.json` | `timings.csv`、`source_notes.csv`、`source.mid`、`source.ustx`、17 个 TextGrid |
| 04 | `scripts/04_build_score.py` | 分析 Python（3.12） | 逐句对照 CSV + 上述对齐数据 + 桥段谱 JSON | `score.json`、`laotang_never.srt`、`lyrics_map.csv`、`laotang_never.mid` |
| 05 | `scripts/05_build_xstudio_projects.py` | xstudio-mcp Python（3.11） | `score.json` + 桥段 notes/curve JSON | 主工程 `laotang_never.svip3`、桥段工程 `bridge_line30.svip3` |
| 06 | `scripts/06_export_xstudio.py` | xstudio-mcp Python + X Studio 1.2.7 GUI | 两个 `.svip3`（登录网易云账号、网络可达云服务） | 两份 48kHz 单声道导出 WAV（含 2.832s AI 标识前缀）及 `.export.json` 回执 |
| 07 | `scripts/07_build_bridge_dry.py` | 分析 Python | 桥段导出 WAV | 8 秒 44.1kHz 单声道桥段干声 `Cui_dry.wav` |
| 08 | `scripts/08_mix_and_master.py` | 分析 Python + FFmpeg | 主工程导出干声 + 桥段干声 + 伴奏 + 参考人声 + `score.json` | 整曲干声、AI 标识 `tag.wav`、初混 WAV/MP3、`mix_qc.json` |
| 09 | `scripts/09_refine_local_pitch.py` | 分析 Python + Praat 7.0.04 + FFmpeg | 初混干声/混音 + 局部修音配置 JSON + F0 数组 | 修音后干声、`laotang_never_tuned.wav/.mp3` 最终混音、`tune_qc.json` |
| 10 | `scripts/10_make_subtitle_video.py` | Python + FFmpeg（含 libass/libx264） | 最终混音 WAV + SRT | `lyrics.ass`、清理版 SRT、1080p 黑底字幕视频 MP4 |

## 4. 最终歌曲用到的工具、技术与模型版本

| 类别 | 工具 / 模型 | 最终使用的版本或锁定版本 | 用途 | 下载/获取 |
|---|---|---|---|---|
| 歌声合成（商业免费客户端） | 网易云音乐 X Studio + AI 歌手「崔璨」（歌手 ID `51c83781-5fa9-4bb6-bb35-76e64cf7b433`） | **1.2.7**（`production_45` Windows 安装包） | 中文声库云端歌声合成，导出 48kHz 单声道干声（`ai_label=True`） | 官方 CDN 安装包直链（见模型文档） |
| X Studio 控制与工程读写 | `XiuyuanD/xstudio-mcp`（Python 库，MIT） | `1.0.0`，commit `123c1804c13307abda5f450fd062df058ee0244c` | 写 `.svip3` protobuf 音符与 `edited_pitch_line`、GUI 自动化导出 | `git clone https://github.com/XiuyuanD/xstudio-mcp.git` 后 checkout 指定 commit |
| 基频提取模型 | RMVPE（`rmvpe.pt`） | 模型文件 SHA256 `6D62215F...C193` | 原唱与干声的 10ms 帧移 F0 提取（16kHz 重采样、`thred=0.03`） | Hugging Face `lj1995/VoiceConversionWebUI` |
| 人声/伴奏分离模型 | UVR5 `AudioPre`（RVC 内置工具） | `HP2_all_vocals.pth`（或同等效果的人声分离模型） | 准备参考人声与伴奏分轨 | RVC 自带 `tools/uvr5`，权重在 HF 仓库 `uvr5_weights/` |
| 中文强制对齐 | `openvpi/TIFA` + `TIFA-1.0` 权重 | commit `61e1318566eec85551821fbc3176c2b3a54520c9`，权重 `TIFA-1.0.zip` v1.0.0 | 输出逐字/音素 TextGrid（`--fill SP`） | GitHub Releases `openvpi/TIFA` v1.0.0 |
| 原唱音符提取 | `Xiantaidu/Vocal2Midi` 的 GAME 后端（`game.cpp` ggml FP32） | Vocal2Midi commit `1f12dd11d0e55cf37d50b5513b134d759aa50d29`（v2.0.0），GAME runtime tag `v0.2.0`（模型 `game_medium.gguf` FP32） | 输出带逐字歌词标签的 `(start, end, pitch)` 音符与一字多音 | GitHub `KakaruHayate/game.cpp` release `v0.2.0`（通过官方下载脚本安装） |
| 局部修音 / 语音信号处理 | **Praat**（命令行） | **7.0.04**（2026-12-23） | Manipulation + PitchTier + PSOLA 局部音高替换（基频下限 50Hz） | Praat 官网或 `praat/praat.github.io` release `v7.0.04` |
| 音频处理与混音 | **FFmpeg**（含 libass、libx264） | **8.1.2**（gyan.dev full build） | 高通、EQ、压缩、回声、loudnorm、ebur128、AAC 320k、H.264 编码、字幕烧录 | `https://www.gyan.dev/ffmpeg/builds/` |
| 科学计算栈 | Python / PyTorch / NumPy / SciPy / Librosa / soundfile / mido / textgrid | Python 3.12.13（分析环境）、torch `2.7.1+cu128`、numpy `1.26.4`、scipy `1.17.1`、soundfile `0.14.0`、librosa `0.11.0`、mido `1.3.3`、textgrid `1.6.1` | 信号处理、重采样（`resample_poly` 147/160）、滤波（butter/sosfilt）、包络与格式转换 | PyPI / PyTorch 官方源（精确依赖见 `requirements-analysis.txt`） |
| 字体与视频画面 | Windows 微软雅黑（`Microsoft YaHei`）+ H.264 1080p25 | 58pt、白色字、居中（ASS Alignment=5）、`crf 18`、`veryfast`、`yuv420p` | 黑底白字字幕画面，兼容主流播放器与短视频平台 | Windows 系统自带字体 |

完整下载 URL、文件大小、SHA256 校验值和模型放置目录见 **[docs/tools_and_models.md](docs/tools_and_models.md)**。

## 5. 中间产物：哪些随仓库附带，哪些由脚本生成

**随仓库附带（全部是非模型的小型文本与数值文件，合计不到 2MB）**：放在 `reference_data/`，让任何人都能立即核对最终乐谱、复现总谱与字幕文件，也可作为自己运行时比对的标准答案。

- `lyrics_lines.csv`：53 行逐句对照表（原唱转写、字幕改词、中文声库唱法谐音列）。
- `timings.csv` / `source_notes.csv`：原唱逐字时间与 GAME 音符表。
- `original_rmvpe_f0.npy` / `dry_pretune_rmvpe_f0.npy`：参考原唱与初混干声的 RMVPE F0 数组（float64、10ms 一帧，可用第 02 步脚本自行重新提取验证）。
- `bridge_notes.json` / `bridge_curve.json`：第 30 句桥段音符与音高曲线数据。
- `score.json`、`lyrics_map_never.csv`、`laotang_never.srt`、`laotang_never.ass`、`lyrics_clean.srt`：最终乐谱与字幕文本参考件。

**由脚本生成、不放进 Git（体积大、涉及版权音频或模型二进制）**：分离干声、TiFA TextGrid、GAME 中间工程、`.svip3`、X Studio 48k 导出 WAV、桥段塑形干声、混音 WAV/MP3、字幕视频 MP4。每一个产物的规格（采样率、位深、单位、时长、生成者、消费者）都在 **[docs/intermediate_products.md](docs/intermediate_products.md)** 里逐项列出。

## 6. 仓库目录结构

```text
laotang-never-cover/
├── README.md                         # 本文件：一眼看懂整体流程与快速入口
├── NOTICE.md / LICENSE               # 版权边界说明与代码 MIT 许可证
├── .gitignore                        # 默认拦截所有模型权重与音视频文件
├── config.example.json               # 外部工具与模型路径模板（复制为 config.json 后修改）
├── requirements-analysis.txt         # 分析/对齐/修音环境依赖
├── requirements-xstudio.txt          # X Studio 自动化环境依赖
├── configs/
│   └── local_pitch_refinements.json  # 局部修音的 5 段区间、交叉淡化窗口、混音拼接参数与参考指标
├── data/
│   └── source_parts.json             # 原唱 17 个切分乐句的时间与参考文本
├── reference_data/                   # 附带的最终参考谱面/字幕/CSV/F0 数据（无模型无音频）
├── scripts/                          # 按编号 01-10 排列的可执行流水线脚本
├── src/                              # 可复用核心逻辑（谱面构建、混音链、X Studio 工程写入、公共函数）
├── tests/
│   └── test_reproduction.py          # 离线字节级复现测试 + 仓库卫生检查
└── docs/
    ├── quickstart_reproduce.md       # 从零安装到最终成片的逐步复制命令教程
    ├── tools_and_models.md           # 全部软件/模型版本、下载 URL、文件大小、SHA256 与用法
    ├── intermediate_products.md      # 全流程中间产物清单与数据格式详解
    └── adapting_lyrics.md            # 换词/做新歌的原理说明与修改指南
```

## 7. 本仓库脚本已完成的实测验证

仓库脚本均用本曲真实输入跑通并核对过结果：

| 验证项 | 实测结果 |
|---|---|
| `score_core` 生成 `score.json` / `laotang_never.srt` / `lyrics_map.csv` | 与最终工程文件**逐字节一致** |
| 字幕模块生成 `.ass` / 清理版 `.srt` | 与成片所用字幕文件**逐字节一致** |
| `07_build_bridge_dry.py` 生成桥段 `Cui_dry.wav` | 与生产桥段干声 16bit PCM 逐样本 0 差异（文件一致） |
| `08_mix_and_master.py` 生成初混干声与混音 WAV | 与最终采用的原混音 `laotang_never_dry.wav` / `laotang_never.wav` **逐字节一致**，增益 5.68359 dB，响度 -14.7 LUFS，真峰值 -1.8 dBTP |
| `05_build_xstudio_projects.py` 生成主/桥段 `.svip3` | 主工程 552 音符、9043 音高点与生产工程完全一致；桥段工程 33 音符、568 音高点与生产桥段工程完全一致 |
| `09_refine_local_pitch.py` 局部修音与重混 | 修音干声 WAV 与最终采用修音干声**逐字节一致**；最终修音混音 WAV 与交付混音**逐字节一致**（非拼接窗口混音差值 0.0，第 30 句干声差值 0.0） |
| `10_make_subtitle_video.py` 渲染字幕视频 | 输出 H.264 视频流 MD5 与交付字幕视频**完全相同**（`4643d6c8fd4f11bfee6e45b48c7e4711`），视频流时长 388.800s、容器总时长 388.821s |

## 8. 获取、 Fork 与再发布

仓库公开地址：`https://github.com/limdx9706/laotang-never-cover`

```bash
git clone https://github.com/limdx9706/laotang-never-cover.git
cd laotang-never-cover
python -m pip install numpy==1.26.4 scipy soundfile mido
python tests/test_reproduction.py
```

如果你想把修改后的版本发布到自己的 GitHub 账号，直接 `Fork` 或在本地新建仓库后改 `origin` 推送即可。`.gitignore` 和 `tests/test_reproduction.py` 会阻止模型文件和音视频文件被误提交；推送前可以用 `git status` 再次确认待提交内容只有脚本、文档和参考数值/文本数据。

如果 fork 或二次分发，请继续遵守 `NOTICE.md` 的版权与 AI 标识说明：不要把原曲音频、分离出的原曲人声/伴奏或模型权重强行加入 Git 历史。
