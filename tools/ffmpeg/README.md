# FFmpeg 文件放置说明

请下载 Windows 版 FFmpeg，并将以下两个文件放入本目录下的 `bin` 文件夹：

```text
tools/ffmpeg/bin/ffmpeg.exe
tools/ffmpeg/bin/ffprobe.exe
```

打包脚本 `scripts/build_windows.ps1` 会检查这两个文件是否存在，并通过 PyInstaller 将它们打进最终 exe。

本项目不直接附带 FFmpeg 二进制文件。若要对外分发包含 FFmpeg 的 exe，请确认所使用构建包的 LGPL/GPL 许可要求。
