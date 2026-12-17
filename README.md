# EchoPair · 英中听译

用 Windows 电脑把英文视频、音频或麦克风录音转换成带时间标记的中英文对照稿。可复制全文，导出 TXT、HTML 或双语 SRT。模型准备好后可断网运行，无需 API 密钥。

## 使用

1. 如果拿到的是便携版，请完整解压，在同一目录保留 `models` 和 `_internal`，双击 `EchoPair.exe`。如果下载的是源码，请按下方步骤安装。
2. 选择 **本地文件 → 浏览文件 → 开始翻译**。支持常见 MP4、MOV、MKV、WebM、MP3、WAV、M4A、FLAC 等，实际取决于编码，默认读取第一条音轨。
3. 也可以选择 **麦克风 → 开始录音**。看到红色录音标记后再播放英语，用音量条确认有声音。点击 **停止录音并翻译** 后开始处理。麦克风收听环境声，建议放在扬声器附近。戴耳机播放时请直接导入文件。
4. 处理完成后点击 **复制全文** 或 **导出**。TXT 适合编辑，HTML 可在浏览器中打印成 PDF，SRT 可加载到播放器中。仅在用户选择导出时保存结果。

示例输出

```text
[00:00:04]
How do I get to the train station?
去火车站怎么走？
```

## 从源码运行

推荐 Windows 10/11 x64、Python 3.12（含 Tk）、8 GB 以上内存，预留 3 GB 可用空间。使用 CPU 推理。首次安装需要联网，下载约 555 MB 模型文件及 Python 依赖。以下命令在项目根目录用 PowerShell 执行。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe setup_models.py
.\.venv\Scripts\python.exe app.py
```

`setup_models.py` 从 ModelScope 或 Hugging Face 下载 Whisper small.en，并从 Argos 下载英中模型，使用 SHA-256 校验，重复运行会跳过校验通过的文件。若某个服务不可达，可在能联网的电脑上运行脚本，然后复制完整的 `models` 文件夹。

### 命令行

```powershell
.\.venv\Scripts\python.exe app.py --transcribe "lesson.mp4" "lesson.txt"
```

目标路径的父目录需存在，扩展名为 .txt、.html 或 .srt。已存在的文件不会被覆盖。退出码 0 表示成功，1 表示处理失败，2 表示输出路径冲突或格式错误。

### 测试和构建

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.22.3
.\.venv\Scripts\python.exe build.py
```

构建结果在 `dist/EchoPair/`。请从干净的虚拟环境构建，只在 dist 中分发完整的便携目录。发布 GitHub 源码时提交本目录的源文件、测试、许可证和文档。模型、虚拟环境、构建产物和个人媒体应留在仓库外。若另行分发二进制包，请先核对 [NOTICE.md](NOTICE.md) 及依赖和模型的再分发条款。

## 原理与限制

- PyAV 按第一条音轨解码为 16 kHz 单声道。长文件约每五分钟在低音量位置分段，逐段处理，减少内存占用。
- faster-whisper 使用 Whisper small.en、语音活动检测和词级时间戳。程序按标点与停顿组句，使用 Argos OPUS-MT 英中模型逐段翻译。没有说话人识别或自动答题功能。
- 仅适合英文语音。多人重叠、噪声、口音、背景音乐和很长的连续发言可能引起漏词、重复或分句错误。时间相对解码后的音轨起点，字幕时间为估算值。请复核重要内容、术语和数字。
- 麦克风模式仅在手动开始后采集，最长三小时。请先取得录音许可。录音以临时 WAV 存在本机，每小时约 350 MB（48 kHz）。任务正常完成、取消或报错退出时清理临时文件。强制结束进程或断电可能在系统临时目录留下 echopair- 前缀的文件夹。
- 没有输入时检查 Windows 的麦克风权限、默认输入设备与音量，接入新设备后重启应用。回声消除可能会过滤同一台电脑播放的声音，优先直接导入本地文件。
- 暂不提供边录边译。取消时程序需等待当前推理批次返回。

## 许可

EchoPair 源码采用 [MIT](LICENSE) 许可证。第三方模型和库请参阅 [NOTICE.md](NOTICE.md)。
