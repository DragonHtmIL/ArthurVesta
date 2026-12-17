# HEView

A small Windows desktop viewer and converter for HEIC/HEIF images and HEVC videos.

## Start

Run `launch.bat` for the easiest setup. It checks for FFmpeg and the optional Python packages (Pillow, pillow-heif, and tkinterdnd2), then offers to download/install missing components. FFmpeg is also available as a separate Windows program; place its `ffmpeg.exe` in `Tools\FFmpeg` or `Tools\FFmpeg\bin`, or add it to PATH. The app also recognizes a typical extracted FFmpeg folder under `Tools`. You can also run `py -3 Viewer.py` / `py -3 Converter.py` directly.

Use the language selector in the toolbar to switch languages. The selection is saved in `Config.ini`; translations are loaded from `localizations/*.json`. Add another JSON file there to add a language. Missing translations use the English text from `ENGLISH.json`.

To download FFmpeg on Windows, run `Tools\download_ffmpeg.bat` (or `Tools\download_ffmpeg.ps1`). It downloads the latest shared GPL build from FFmpeg-Builds and extracts it to `Tools\ffmpeg`. The scripts detect an existing local FFmpeg or one on `PATH`; use `-Force` to download and install again (for example, `download_ffmpeg.bat -Force`).

## Optional format support

- **HEIC/HEIF preview and conversion:** install Pillow and pillow-heif with `py -3 -m pip install pillow pillow-heif`.
- **Video thumbnails and conversion:** use a Windows FFmpeg build and place its executable in `Tools\FFmpeg` (or `Tools\FFmpeg\bin`) or make sure `ffmpeg.exe` is available on your PATH. The FFmpeg source-code folder is not a runnable Windows build.
- **Drag and drop:** install `tkinterdnd2` with `py -3 -m pip install tkinterdnd2`, then restart HEView. Drop files onto the file list or preview area.

The app can convert HEIC/HEIF to PNG or JPEG, and videos to MP4 with H.264 video and AAC audio. For videos, it has in-app play/pause, five-second skip buttons, a seek bar, and elapsed/total time. In-app audio plays when `ffplay.exe` is included beside FFmpeg; without it, video playback is silent. Double-click a video in the list to open it in the system's default player. Video controls need `ffprobe.exe` beside `ffmpeg.exe` (both are included in Windows FFmpeg builds).
