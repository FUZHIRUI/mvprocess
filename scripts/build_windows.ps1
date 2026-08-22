$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$FFmpeg = Join-Path $Root "tools\ffmpeg\bin\ffmpeg.exe"
$FFprobe = Join-Path $Root "tools\ffmpeg\bin\ffprobe.exe"

if (-not (Test-Path $FFmpeg)) {
    throw "Missing $FFmpeg"
}

if (-not (Test-Path $FFprobe)) {
    throw "Missing $FFprobe"
}

if (-not (Test-Path ".venv")) {
    python -m venv .venv
}

& ".\.venv\Scripts\Activate.ps1"
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m pytest
pyinstaller --clean --noconfirm video_mp3_client.spec

Write-Host "Build complete: dist\VideoMp3Client.exe"
