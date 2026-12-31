# 从零完整复刻《挪威的牢唐·从未诋毁版》教程

本文面向**从未做过这首歌、甚至第一次做 AI 翻唱/改词歌**的人。只要按顺序执行，就能从一首自备的原曲音频走到最终的 1080p 字幕视频。

建议把所有大文件都放在剩余空间充足的数据盘（例如 D 盘），不要把大量中间 WAV 和模型堆在系统盘。

## 0. 硬件、软件与账号准备

- **操作系统**：Windows 10 或 Windows 11（64 位），需要有可交互的桌面会话（X Studio 导出期间不能锁屏）。
- **GPU**：建议 NVIDIA 显卡（12GB 级显存即可流畅跑 TiFA、GAME 与 RMVPE；RMVPE 用 FP16 CUDA，TiFA 用 PyTorch，GAME 运行时包使用 Vulkan 后端 `ggml-vulkan.dll`）。
- **磁盘空间**：模型 + 3 个 Python 环境 + 中间 WAV 建议预留 35–50GB 可用空间。单首全曲立体声 WAV 约 68MB，48kHz 导出约 37MB，中间产物总数较多时做好空间余量。
- **账号**：可正常登录网易云音乐并进入网易云音乐·X Studio 的账号；声库选择内置 AI 歌手 **「崔璨」**。首次使用前在 X Studio 里确认「崔璨」声库已可用（云端声库可能需要先在客户端内试听一次触发加载）。

工具链固定版本（下载地址与哈希全在 [tools_and_models.md](tools_and_models.md)）：

- NetEase X Studio **1.2.7**
- `xstudio-mcp` **1.0.0**（commit `123c1804c13307abda5f450fd062df058ee0244c`）
- `Vocal2Midi`（GAME 模型与 Python API）commit `1f12dd11d0e55cf37d50b5513b134d759aa50d29`，GAME ggml runtime tag `v0.2.0`（FP32 非量化版）
- `openvpi/TIFA` commit `61e1318566eec85551821fbc3176c2b3a54520c9`，权重 `TIFA-1.0.zip`（v1.0.0）
- `rmvpe.pt`（来自 Hugging Face `lj1995/VoiceConversionWebUI`）
- Praat **7.0.04**、FFmpeg **8.1.2**

## 1. 下载源码与第三方仓库

在 PowerShell 中执行（路径可按需修改）：

```powershell
$WorkRoot = "D:\song_build"
New-Item -ItemType Directory -Force -Path "$WorkRoot\third_party" | Out-Null
Set-Location $WorkRoot

git clone https://github.com/limdx9706/laotang-never-cover.git
$RepoDir = "$WorkRoot\laotang-never-cover"
Set-Location $RepoDir

git clone https://github.com/XiuyuanD/xstudio-mcp.git "$WorkRoot\third_party\xstudio-mcp"
git -C "$WorkRoot\third_party\xstudio-mcp" checkout 123c1804c13307abda5f450fd062df058ee0244c

git clone https://github.com/Xiantaidu/Vocal2Midi.git "$WorkRoot\third_party\Vocal2Midi"
git -C "$WorkRoot\third_party\Vocal2Midi" checkout 1f12dd11d0e55cf37d50b5513b134d759aa50d29

git clone https://github.com/openvpi/TIFA.git "$WorkRoot\third_party\TIFA"
git -C "$WorkRoot\third_party\TIFA" checkout 61e1318566eec85551821fbc3176c2b3a54520c9
```

## 2. 下载并校验模型与权重（不放进 Git）

所有模型放在 `third_party` 或 RVC 自带 `assets` 目录里即可，本仓库 `.gitignore` 已默认忽略它们。

### 2.1 RMVPE 基频模型 `rmvpe.pt` 与 UVR5 分离模型

RVC 仓库（`https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI`）提供 `infer/rmvpe.py` 和 `tools/uvr5/vr.py` 代码。你可以下载 RVC 官方整合包（自带 `runtime/python.exe` 和 CUDA 环境），或者解压源码后用 Python 3.12 虚拟环境安装其推理依赖。

下载模型（安装 `huggingface_hub` 后使用 `hf` 命令）：

```powershell
$RvcDir = "D:\AI\apps\RVC"
hf download lj1995/VoiceConversionWebUI rmvpe.pt --revision main --local-dir "$RvcDir\assets\rmvpe"
hf download lj1995/VoiceConversionWebUI --revision main --include "uvr5_weights/HP2_all_vocals.pth" --local-dir "$RvcDir\assets"
```

核对哈希（PowerShell `Get-FileHash`）：

- `rmvpe.pt`（181,184,272 字节）SHA256 应为 `6D62215F4306E3CA278246188607209F09AF3DC77ED4232EFDD069798C4EC193`。
- `HP2_all_vocals.pth`（63,454,827 字节）SHA256 应为 `39796CAA5DB18D7F9382D8AC997AC967BFD85F7761014BB807D2543CC844EF05`。

### 2.2 GAME 1.0 ggml FP32 运行时与模型

Vocal2Midi 自带官方下载脚本，会自动下载对应平台、带哈希校验的全精度 FP32 包并解压到 `Vocal2Midi/models/GAME-1.0-medium-ggml`（不要用 Q8 量化包，官方脚本也会主动拒绝）：

```powershell
python "$WorkRoot\third_party\Vocal2Midi\scripts\download_game_runtime.py"
```

Windows x64 下载的归档文件 `game_ggml-windows-x64-vulkan.oudep` SHA256 应为 `0efa037aa0bbdac635dbd7ecb0b1710a2fd87fdadc48e8624855f1787d24e14a`。解压后目录内应包含 `game_ggml_cli.exe`、`game_medium.gguf`（198,802,944 字节）、`ggml-vulkan.dll` 等文件。

### 2.3 TiFA 1.0 权重

```powershell
$TifaZip = "$WorkRoot\third_party\TIFA-1.0.zip"
Invoke-WebRequest -Uri "https://github.com/openvpi/TIFA/releases/download/v1.0.0/TIFA-1.0.zip" -OutFile $TifaZip
Expand-Archive -Path $TifaZip -DestinationPath "$WorkRoot\third_party\tifa_weights"
```

期望哈希与路径：

- `TIFA-1.0.zip` SHA256：`36595B2746F0D1183346FD448C7B99DF9D7C51FD403BC45025438C3EBF439396`
- 解压后权重文件 `third_party/tifa_weights/TIFA-1.0/model.pt`（158,588,551 字节）SHA256：`20A0BF2ED21DD2D7160BEA76E1805DB5365E0339739EFD2ADA50F83EEC879057`

### 2.4 X Studio 1.2.7 客户端与 Praat 7.0.04

1. 下载 X Studio 1.2.7 官方安装包并安装（81,402,096 字节）：

```powershell
$XsInstaller = "$WorkRoot\XStudio_1.2.7_official.exe"
Invoke-WebRequest -Uri "https://d2.music.126.net/dmusic/xstudio-public/online/production/45/XStudio_Singer_1.2.7_Windows_x86_64_production_45.exe?download=XStudio_Windows_x86_64_1.2.7.exe" -OutFile $XsInstaller
(Get-FileHash $XsInstaller -Algorithm SHA256).Hash
Start-Process $XsInstaller
```

上面 `Get-FileHash` 期望值：`6DCCD296F7AEC8894A0414BE94CFAE5924698A7835D57DBC988AE681915479F7`。

2. 安装后启动一次 X Studio，登录网易云账号，确认默认安装路径为 `C:\Program Files\NetEase Cloud Music XStudio\NetEase Cloud Music XStudio.exe`（或记下你的自定义路径）。`xstudio-mcp` 首次运行会自动从该可执行文件提取 protobuf 描述符缓存，用于无损读写 `.svip3`。
3. 下载 Praat 7.0.04 Windows 64 位压缩包并解压（例如解压到 `D:\tools\praat\Praat.exe`）：
   - 官方主页：`https://www.fon.hum.uva.nl/praat/`
   - 直链：`https://github.com/praat/praat.github.io/releases/download/v7.0.04/praat7004_win-x64v1.zip`（54,404,238 字节，SHA256 `EAC75A10FD5B4425A5D507012D90C6C6E443FB021ACAB5DCA3FE33852F8996D8`）。
4. 安装 FFmpeg 8.1.2 并把 `bin` 目录加入 `PATH`（下载页：`https://www.gyan.dev/ffmpeg/builds/`，使用 full build 以包含 `libass`、`libx264`）。命令行运行 `ffmpeg -version` 确认可用。

## 3. 创建三个 Python 环境

三个环境职责分离，避免 X Studio 的 GUI 自动化依赖（`pywinauto`、特定版本 `protobuf`）污染深度学习分析环境。

```powershell
uv venv --python 3.12 D:\venvs\song-analysis
$PY_ANALYSIS = "D:\venvs\song-analysis\Scripts\python.exe"
& $PY_ANALYSIS -m pip install torch==2.7.1+cu128 --index-url https://download.pytorch.org/whl/cu128
& $PY_ANALYSIS -m pip install -r "$RepoDir\requirements-analysis.txt"

uv venv --python 3.11 D:\venvs\song-xstudio
$PY_XS = "D:\venvs\song-xstudio\Scripts\python.exe"
& $PY_XS -m pip install "git+https://github.com/XiuyuanD/xstudio-mcp.git@123c1804c13307abda5f450fd062df058ee0244c"
& $PY_XS -m pip install -r "$RepoDir\requirements-xstudio.txt"

$PY_RVC = "$RvcDir\runtime\python.exe"
```

提示：如果不用 `uv`，把 `uv venv --python X.Y 路径` 换成标准 `py -3.12 -m venv 路径` / `py -3.11 -m venv 路径` 即可。验证 PyTorch 能调用 GPU：

```powershell
& $PY_ANALYSIS -c "import torch; print(torch.__version__, torch.cuda.is_available()); assert torch.cuda.is_available()"
```

## 4. 配置 `config.json` 与工作目录

把仓库里的 `config.example.json` 复制为仓库根目录下的 `config.json`，填入刚下载的绝对路径（示例）：

```json
{
  "project_dir": "D:/song_build/project",
  "rvc_dir": "D:/AI/apps/RVC",
  "rmvpe_model": "D:/AI/apps/RVC/assets/rmvpe/rmvpe.pt",
  "uvr5_model": "D:/AI/apps/RVC/assets/uvr5_weights/HP2_all_vocals.pth",
  "vocal2midi_dir": "D:/song_build/third_party/Vocal2Midi",
  "tifa_dir": "D:/song_build/third_party/TIFA",
  "tifa_checkpoint": "D:/song_build/third_party/tifa_weights/TIFA-1.0/model.pt",
  "xstudio_mcp_dir": "D:/song_build/third_party/xstudio-mcp",
  "xstudio_exe": "C:/Program Files/NetEase Cloud Music XStudio/NetEase Cloud Music XStudio.exe",
  "praat_exe": "D:/tools/praat/Praat.exe",
  "ffmpeg": "ffmpeg",
  "ffprobe": "ffprobe",
  "font_name": "Microsoft YaHei",
  "singer": "崔璨"
}
```

在 `project` 目录准备原曲音频与歌词对照表（复刻本曲时直接用仓库附带的 `reference_data/lyrics_lines.csv` 作为逐句对照表）：

```powershell
$ProjDir = "D:\song_build\project"
New-Item -ItemType Directory -Force -Path "$ProjDir\input","$ProjDir\synth","$ProjDir\bridge","$ProjDir\score","$ProjDir\mix" | Out-Null
Copy-Item "$RepoDir\reference_data\lyrics_lines.csv" "$ProjDir\score\lyrics_lines.csv"
```

将你**合法拥有的伍佰《挪威的森林》原曲音频**放到 `$ProjDir\input\source.m4a`。注意：本仓库的对齐切分点与原曲时间轴对应（人声第一字辅音起点约 `36.01s`、总长 `388.821s`）；若你的音源有额外片头静音或剪辑偏移，请先对齐到标准时长与时间轴再往下走，或直接修改 `data/source_parts.json` 的切分时间。

## 5. 第 01–03 步：分离、F0、逐字时间与原唱音符

以下命令都在 `$RepoDir` 根目录下运行。

```powershell
& $PY_RVC scripts\01_separate_stems.py --input "$ProjDir\input\source.m4a" --model "$RvcDir\assets\uvr5_weights\HP2_all_vocals.pth" --rvc-dir $RvcDir --out-dir $ProjDir

& $PY_RVC scripts\02_extract_rmvpe.py --audio "$ProjDir\stems\vocals.wav" --out "$ProjDir\work\vocals_rmvpe_f0.npy" --rvc-dir $RvcDir

& $PY_ANALYSIS scripts\03_align_source.py prepare --project-dir $ProjDir --parts-json data\source_parts.json
& $PY_ANALYSIS scripts\03_align_source.py tifa --project-dir $ProjDir --config config.json
& $PY_ANALYSIS scripts\03_align_source.py extract --project-dir $ProjDir --config config.json --f0 "$ProjDir\work\vocals_rmvpe_f0.npy"
```

验收点：

- `$ProjDir\work\aligned\timings.csv` 存在，`part` 列取值 0–16；
- `source_notes.csv` 有 500 行以上的音符记录，首字「让」的 `start` 约 `36.24s`（`timings.csv` 里辅音起点 `start` 约 `36.01s`、`vowel` 约 `36.24s`）；
- `03` 最后打印 `CHECK timings=... source_notes=... flags=...`，`flags` 数量应很少（生产参考为少量短语气核提示）。

## 6. 第 04 步：生成最终谱面与字幕

复刻本曲时，为了让局部修音和桥段替换与生产结果完全一致，建议使用 `reference_data/` 中已对齐好的 `timings.csv`、`source_notes.csv`、`original_rmvpe_f0.npy`（它们也可用来对照你在第 03 步跑出的结果是否吻合）：

```powershell
& $PY_ANALYSIS scripts\04_build_score.py `
  --lyrics-csv "$ProjDir\score\lyrics_lines.csv" `
  --aligned-dir reference_data `
  --f0 reference_data\original_rmvpe_f0.npy `
  --bridge-notes reference_data\bridge_notes.json `
  --bridge-curve reference_data\bridge_curve.json `
  --out-dir "$ProjDir\score"
```

验收点：输出打印 `notes=552 curve_points=9043`，`$ProjDir\score` 下生成 `score.json`、`laotang_never.srt`（53 条）、`lyrics_map.csv`、`laotang_never.mid`。

## 7. 第 05–06 步：写入 X Studio 工程并导出干声（云端合成）

```powershell
& $PY_XS scripts\05_build_xstudio_projects.py `
  --config config.json `
  --score-json "$ProjDir\score\score.json" `
  --reference-dir reference_data `
  --out-dir "$ProjDir\score\xstudio_projects"

& $PY_XS scripts\06_export_xstudio.py --config config.json `
  --project "$ProjDir\score\xstudio_projects\laotang_never.svip3" `
  --output "$ProjDir\synth\laotang_never_export.wav" --check

& $PY_XS scripts\06_export_xstudio.py --config config.json `
  --project "$ProjDir\score\xstudio_projects\laotang_never.svip3" `
  --output "$ProjDir\synth\laotang_never_export.wav" --timeout 600

& $PY_XS scripts\06_export_xstudio.py --config config.json `
  --project "$ProjDir\score\xstudio_projects\bridge_line30.svip3" `
  --output "$ProjDir\bridge\bridge_export.wav" --timeout 600
```

**导出实操要点**：

- `xstudio-mcp` 会自动处理导出设置对话框（格式 WAV、采样率 `48.000 kHz`、单声道、全部范围）以及 AI 标识提示弹窗（脚本固定传 `ai_label=True`，对应「直接导出」保留 AI 标识选项）。
- 每次导出会复制一份带唯一随机文件名（`Cui<随机串>.svip3`）的工程到 `exports_staging` 子目录再打开，防止把桌面上旧工程的同名导出文件误认为本次结果。
- 导出器通过 `ffprobe` 强制检查输出必须是 **48,000 Hz、1 声道、时长覆盖最后一个音符结束时间**。同时把 `.export.json` 回执写在目标 WAV 旁边。
- 网络直连：X Studio 云端合成与拉取结果走网易云服务。如果你开着 Clash Verge 等代理，而导出/云端请求因代理路由失败，可给脚本额外传入 Clash 配置文件和外部控制地址（仅在你显式传参时，脚本才会临时切到 `direct` 并在 `finally` 中恢复原模式）：

```powershell
& $PY_XS scripts\06_export_xstudio.py ... `
  --clash-config "$env:APPDATA\io.github.clash-verge-rev.clash-verge-rev\clash-verge.yaml" `
  --clash-api "http://127.0.0.1:9097"
```

更稳妥的做法是平时就在系统里为 X Studio 配置好直连规则。

## 8. 第 07–08 步：桥段塑形与整曲初混

```powershell
& $PY_ANALYSIS scripts\07_build_bridge_dry.py `
  --export-wav "$ProjDir\bridge\bridge_export.wav" `
  --out "$ProjDir\bridge\Cui_dry.wav"

& $PY_ANALYSIS scripts\08_mix_and_master.py `
  --backing "$ProjDir\stems\no_vocals.wav" `
  --reference-vocal "$ProjDir\stems\vocals.wav" `
  --vocal-export "$ProjDir\synth\laotang_never_export.wav" `
  --bridge-dry "$ProjDir\bridge\Cui_dry.wav" `
  --score-json "$ProjDir\score\score.json" `
  --out-dir "$ProjDir\mix\untuned"
```

验收点：

- `$ProjDir\bridge\Cui_dry.wav`：44.1kHz 单声道 16bit PCM，时长精确 `8.000s`。
- `untuned` 目录下生成 `laotang_never_dry.wav`（44.1k 单声道 24bit）、`tag.wav`（48k 单声道，导出的前 2.832s AI 标识）、`laotang_never.wav`（44.1k 立体声 24bit）、`laotang_never.mp3`（320k）。
- `mix_qc.json` 中 `gain_db` 应接近 `5.68359`（`assert -22 < gain < 32` 已通过）；综合响度约 **-14.7 LUFS**，真峰值 **-1.8 dBTP**。

## 9. 第 09 步：局部音高精修（Praat PSOLA）与最终修音混音

先用 RMVPE 提取未修音整曲干声的 F0（也可以直接传仓库附带的 `reference_data/dry_pretune_rmvpe_f0.npy`）：

```powershell
& $PY_RVC scripts\02_extract_rmvpe.py `
  --audio "$ProjDir\mix\untuned\laotang_never_dry.wav" `
  --out "$ProjDir\mix\untuned\dry_pretune_rmvpe_f0.npy" `
  --rvc-dir $RvcDir

& $PY_ANALYSIS scripts\09_refine_local_pitch.py `
  --praat (Get-Content config.json | ConvertFrom-Json).praat_exe `
  --dry-in "$ProjDir\mix\untuned\laotang_never_dry.wav" `
  --untuned-mix "$ProjDir\mix\untuned\laotang_never.wav" `
  --backing "$ProjDir\stems\no_vocals.wav" `
  --tag "$ProjDir\mix\untuned\tag.wav" `
  --dry-f0 "$ProjDir\mix\untuned\dry_pretune_rmvpe_f0.npy" `
  --ref-f0 reference_data\original_rmvpe_f0.npy `
  --out-dir "$ProjDir\mix\tuned"
```

`09` 会自动执行三层断言保护：

1. 5 个 Praat 处理块输出样本数必须与输入块完全一致；
2. 拼接窗口以外的干声不得改变（24bit 量化容差 2e-7 以内），且 `192.4–199.0s` 的第 30 句低音区间最大样本差必须为 0；
3. 最终混音在非混音拼接窗口外与原混音 0 差异，且每个修音区间内部必须真实混入了新信号（防止静默漏混），真峰值必须不高于 -1.0 dBTP。

## 10. 第 10 步：生成字幕视频

```powershell
& $PY_ANALYSIS scripts\10_make_subtitle_video.py `
  --srt "$ProjDir\score\laotang_never.srt" `
  --audio "$ProjDir\mix\tuned\laotang_never_tuned.wav" `
  --out-dir "$ProjDir\video_tuned" `
  --video-name "laotang_never_tuned_1080p.mp4"
```

验收点（用 `ffprobe` 查看）：

- 视频流：`h264`，1920x1080，25fps，时长 `388.800s`；
- 音频流：`aac`，44.1kHz，时长 `388.820998s`（容器时长 `388.820998s`）；
- 字幕共 53 条：黑底、白色微软雅黑居中白字，每条起点提前 0.06 秒作呼吸衬垫，第 30 句「开 Low 接近 Gemini High / 准确性也不输 Astra」分两行显示。

如果后续只替换等时长音频、不改画面，也可以在保留原 MP4 的前提下只复制视频流换音轨：

```powershell
ffmpeg -y -i 原字幕视频.mp4 -i 新混音.wav -map 0:v:0 -map 1:a:0 -c:v copy -c:a aac -b:a 320k 新字幕视频.mp4
```
