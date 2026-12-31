# 工具、模型与技术清单（版本、下载地址、SHA256 与用法）

本文只列出最终歌曲实际使用的工具、模型与技术。所有模型权重均需在本地自行下载，仓库不上传也不附带权重文件。

## 1. 软件与运行环境

| 软件 | 锁定/实测版本 | 在流程中的作用 | 官方获取与校验 |
|---|---|---|---|
| Windows | Windows 10 / 11 x64（桌面交互会话） | 运行 X Studio GUI、pywinauto 自动化、全部 Python 脚本 | 本机系统；字幕烧录用 `ass` 滤镜时由脚本传入相对文件名以避免盘符冒号转义问题 |
| 网易云音乐·X Studio | **1.2.7**（注册表显示名：`网易云音乐·X Studio 版本 1.2.7`，Publisher `NetEase Cloud Music`） | 提供 AI 歌手「崔璨」声库、云端歌声合成、WAV 导出 | 官方 CDN 安装包：<https://d2.music.126.net/dmusic/xstudio-public/online/production/45/XStudio_Singer_1.2.7_Windows_x86_64_production_45.exe?download=XStudio_Windows_x86_64_1.2.7.exe>；大小 81,402,096 字节；SHA256 `6DCCD296F7AEC8894A0414BE94CFAE5924698A7835D57DBC988AE681915479F7`。官方站点入口 <https://music.163.com/> |
| FFmpeg | **8.1.2**（`ffmpeg version 8.1.2-full_build-www.gyan.dev`） | `highpass`、`equalizer`、`acompressor`、`aecho`、`pan`、`amix`、`loudnorm`、`aresample`、`ebur128`、`ass` 字幕、`libx264` 编码、`aac` 编码 | <https://www.gyan.dev/ffmpeg/builds/>（选 full 构建以获得 libass/libx264），或 <https://ffmpeg.org/download.html> |
| Praat | **7.0.04**（版本输出 `Praat 7.0.04 (December 23 2026)`） | 命令行局部 PSOLA 重合成；由 Python 写 `.PitchTier` 后调用 CLI | 官网 <https://www.fon.hum.uva.nl/praat/> 或 GitHub Release 直链 <https://github.com/praat/praat.github.io/releases/download/v7.0.04/praat7004_win-x64v1.zip>；zip 大小 54,404,238 字节；SHA256 `EAC75A10FD5B4425A5D507012D90C6C6E443FB021ACAB5DCA3FE33852F8996D8` |
| 字体 | `Microsoft YaHei`（微软雅黑） | ASS 字幕字体，字号 58，白字居中 | Windows 自带，无需下载 |

## 2. 开源代码仓库（精确 commit）

| 仓库 | 锁定 commit / 版本 | 许可证 | 在最终流程中的角色 | 获取命令 |
|---|---|---|---|---|
| `XiuyuanD/xstudio-mcp` | `1.0.0`，commit `123c1804c13307abda5f450fd062df058ee0244c`（已用 git blob 哈希核对本地 9 个核心文件 9/9 一致） | MIT | 读写 `.svip3` protobuf 音符、`edited_pitch_line` 音高线、控制 X Studio GUI 打开工程与导出 | `git clone https://github.com/XiuyuanD/xstudio-mcp.git` 后 `git checkout 123c1804c13307abda5f450fd062df058ee0244c`；或 `pip install "git+https://github.com/XiuyuanD/xstudio-mcp.git@123c1804c13307abda5f450fd062df058ee0244c"` |
| `Xiantaidu/Vocal2Midi` | commit `1f12dd11d0e55cf37d50b5513b134d759aa50d29`（README 标识 v2.0.0） | Apache-2.0（以仓库 LICENSE 为准） | 提供 `inference.API.game_api`（GAME 加载与音符对齐）和 `scripts/download_game_runtime.py` | `git clone https://github.com/Xiantaidu/Vocal2Midi.git` 后 checkout 该 commit |
| `KakaruHayate/game.cpp`（GAME ggml 推理运行时） | release tag `v0.2.0`，资产 `game_ggml-windows-x64-vulkan.oudep` | 以仓库 LICENSE 为准 | GAME 1.0 模型 `game_medium.gguf`（全精度 FP32）与 `game_ggml_cli.exe`、Vulkan 后端 DLL | 由 Vocal2Midi 的 `scripts/download_game_runtime.py` 自动下载并校验；归档 URL <https://github.com/KakaruHayate/game.cpp/releases/download/v0.2.0/game_ggml-windows-x64-vulkan.oudep>；SHA256 `0efa037aa0bbdac635dbd7ecb0b1710a2fd87fdadc48e8624855f1787d24e14a` |
| `openvpi/TIFA` | commit `61e1318566eec85551821fbc3176c2b3a54520c9` | 以仓库 LICENSE 为准 | `infer.py` 中文逐字/音素强制对齐，输出 TextGrid | `git clone https://github.com/openvpi/TIFA.git` 后 checkout 该 commit |
| RVC（`Retrieval-based-Voice-Conversion-WebUI`） | Windows 运行环境（Python 3.12.10，torch 2.7.1+cu128） | MIT | 提供本流程使用的 `infer.rmvpe.RMVPE` 基频提取模块与 `tools.uvr5.vr.AudioPre` UVR5 人声分离模块 | <https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI>（安装后直接使用其自带 `runtime/python.exe` 运行 `01` 和 `02` 脚本） |

## 3. 模型与权重（版本、大小、SHA256、放置位置）

| 模型/权重 | 用途与调用方式 | 大小 | SHA256 | 官方下载与放置目录 |
|---|---|---|---|---|
| `rmvpe.pt`（RMVPE） | `from infer.rmvpe import RMVPE`；`RMVPE(str(path), is_half=True, device="cuda").infer_from_audio(x16k, thred=0.03)`；输入 16kHz 单声道 float32，输出 10ms 帧移的 Hz 数组（无声帧为 0） | 181,184,272 字节 | `6D62215F4306E3CA278246188607209F09AF3DC77ED4232EFDD069798C4EC193` | RVC 官方文档命令：`hf download lj1995/VoiceConversionWebUI rmvpe.pt --revision main --local-dir <RVC根目录>/assets/rmvpe`；Hugging Face 页面 <https://huggingface.co/lj1995/VoiceConversionWebUI> |
| `HP2_all_vocals.pth`（UVR5 人声分离） | RVC `tools.uvr5.vr.AudioPre(10, model_path, device, is_half)` 分离原曲为人声与伴奏（`01_separate_stems.py` 直接生成 44.1k 立体声 `vocals.wav` 与 `no_vocals.wav`） | 63,454,827 字节 | `39796CAA5DB18D7F9382D8AC997AC967BFD85F7761014BB807D2543CC844EF05` | `hf download lj1995/VoiceConversionWebUI --revision main --include "uvr5_weights/HP2_all_vocals.pth" --local-dir <RVC根目录>/assets`；下载后位于 `<RVC根目录>/assets/uvr5_weights/HP2_all_vocals.pth`。同目录另有 `HP5_only_main_vocal.pth` 等其他可选人声分离权重 |
| `TIFA-1.0/model.pt`（TiFA 中文对齐权重） | 解压 `TIFA-1.0.zip` 后传给 `TIFA/infer.py -m <model.pt>`，参数 `-l zh --num-workers 0 --batch-size 2 --fill SP` | `model.pt` 158,588,551 字节 | zip SHA256 `36595B2746F0D1183346FD448C7B99DF9D7C51FD403BC45025438C3EBF439396`；内部 `model.pt` SHA256 `20A0BF2ED21DD2D7160BEA76E1805DB5365E0339739EFD2ADA50F83EEC879057` | `https://github.com/openvpi/TIFA/releases/download/v1.0.0/TIFA-1.0.zip`，解压到 `tifa_weights/` 目录，保持 `TIFA-1.0/model.pt` 相对结构 |
| GAME `game_medium.gguf`（FP32） | 由 `Vocal2Midi` 的 `game.load_game_model(<Vocal2Midi>/models/GAME-1.0-medium-ggml)` 加载 | 198,802,944 字节（包含在 `.oudep` 运行时包中） | 外层 `.oudep` 包哈希见上表（FP32 非量化校验） | 运行 `Vocal2Midi/scripts/download_game_runtime.py`，自动下载到 `Vocal2Midi/models/GAME-1.0-medium-ggml/` |

## 4. 歌手与合成参数

- 声库名称：**崔璨**
- `xstudio-mcp` 内置歌手目录信息：ID `51c83781-5fa9-4bb6-bb35-76e64cf7b433`，轨道默认色 `#8C9882`，目录索引 3。
- 工程参数：`bpm=70`，`reverb_db=-70`（在 X Studio 内保持干声，混响放到后期 FFmpeg `aecho` 统一添加）。
- 导出参数：`fmt="wav"`、`sample_rate="48.000 kHz"`、`channels="mono"`、`scope="all"`、`ai_label=True`。
- 导出文件开头含 **2.832 秒**的 X Studio AI 标识提示音（48kHz 下为 `135,936` 个采样点）。混音阶段先切除这段得到对齐 `t=0` 的干声，再把这段提示音作为 `tag.wav` 在 `t=0` 混回伴奏里，因此成片中 AI 标识完整保留、歌曲人声位置与原曲严格对齐。

## 5. Python 包与运行时版本（实测环境快照）

### 5.1 分析 / 乐谱 / 对齐 / 修音环境

运行环境为 Python **3.12.13**，核心包实测版本：

- `torch` `2.7.1+cu128`（CUDA 12.8，`torch.cuda.is_available() == True`）
- `numpy` `1.26.4`
- `scipy` `1.17.1`
- `soundfile` `0.14.0`（libsndfile 读写 WAV PCM_16 / PCM_24 / FLOAT）
- `librosa` `0.11.0`（`librosa.load` 重采样至 16kHz 单声道）
- `mido` `1.3.3`
- `textgrid` `1.6.1`
- `praat-parselmouth` `0.4.7`（分析工具；局部重合成由独立 Praat 7.0.04 CLI 完成）
- `pypinyin` `0.56.0`

TiFA 与 Vocal2Midi 在导入时还会用到 `g2pflow==0.5.0`、`colorednoise`、`omegaconf`、`lightning`、`einops`、`h5py`、`loguru`、`pydantic>=2.11,<3`、`pypinyin`、`jieba`、`opencc-python-reimplemented` 等，已全部写入 `requirements-analysis.txt`。安装时先装 `torch==2.7.1+cu128`（官方 cu128 wheel 源），再装该 requirements 文件。

### 5.2 xstudio-mcp 环境

Python **3.11.9**，`pywinauto 0.6.9`、`protobuf 7.37.1`、`Pillow 13.0.0`（另安装 `xstudio-mcp` 声明的 `mcp>=2.0`、`comtypes>=1.4`）。这个环境只跑 `05`（构造 `.svip3`）和 `06`（GUI 导出），不加载 PyTorch。

### 5.3 RVC runtime 环境

Python **3.12.10**，`torch 2.7.1+cu128`，运行 `02_extract_rmvpe.py`（RMVPE）和 `01_separate_stems.py`（UVR5）。这两个脚本会先切换当前工作目录到 `rvc_dir` 并把 `rvc_dir` 加到 `sys.path`，以满足 RVC 代码内部的相对导入约定。
