# 视频转 MP3 客户端

一个基于 Python + PySide6 + FFmpeg 的 Windows 桌面客户端，用于预览视频、拖动时间轨选择片段，并将常见视频格式转换为 320kbps CBR MP3。可选择本地图片作为 MP3 封面。

## 功能

- 打开或拖入常见视频文件：MP4、MOV、MKV、AVI、WEBM、FLV、WMV、M4V、TS、MPG、MPEG。
- 在界面中预览视频并拖动时间轨定位。
- 拖动开始/结束手柄选择要转换的音频片段。
- 默认使用 `libmp3lame` 输出 320kbps CBR MP3。
- 可选择 JPG、PNG、WEBP、BMP 图片作为音频封面。
- 支持转换进度显示和取消转换。
- 运行日志写入 `%LOCALAPPDATA%/VideoMp3Client/logs/app.log`。

## 开发运行

需要 Python 3.11+。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m video_mp3_client
```

## FFmpeg 准备

程序需要 `ffmpeg` 和 `ffprobe`。

Windows 推荐把二进制文件放到：

```text
tools/ffmpeg/bin/ffmpeg.exe
tools/ffmpeg/bin/ffprobe.exe
```

也可以把 FFmpeg 加入系统 PATH。程序查找顺序为：

1. PyInstaller 打包资源目录。
2. 项目内 `tools/ffmpeg/bin`。
3. 系统 PATH。

## 测试

```powershell
python -m pytest
```

当前单元测试覆盖时间格式、范围校验、FFmpeg 命令构造和进度解析。

## Windows 打包

在 Windows PowerShell 中执行：

```powershell
.\scripts\build_windows.ps1
```

构建脚本会：

1. 创建 `.venv`。
2. 安装项目和开发依赖。
3. 检查 `tools/ffmpeg/bin/ffmpeg.exe` 和 `tools/ffmpeg/bin/ffprobe.exe`。
4. 运行测试。
5. 调用 PyInstaller 生成 `dist/VideoMp3Client.exe`。

## 验收建议

- 在未安装 Python 的 Windows 10/11 机器上双击 `dist/VideoMp3Client.exe`。
- 用包含中文路径和空格路径的视频测试加载、拖动时间轨、截取转换。
- 分别测试无封面和带封面输出。
- 确认输出 MP3 可播放，码率为 320kbps，封面能在常见播放器中显示。

## 许可注意

本项目不直接包含 FFmpeg 二进制文件。分发 exe 时如果随包附带 FFmpeg，请确认所使用 FFmpeg 构建的 LGPL/GPL 许可要求。
