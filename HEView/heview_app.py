"""HEIC/HEIF image and HEVC video viewer/converter."""
from __future__ import annotations

import os
import json
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from Settings import Settings


IMAGE_EXTS = {".heic", ".heif"}
VIDEO_EXTS = {".hevc", ".h265", ".mp4", ".mov", ".mkv", ".m4v", ".avi"}
_IMAGE_MODULES = None

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except ImportError:
    DND_FILES, TkinterDnD = None, None


def image_modules():
    global _IMAGE_MODULES
    if _IMAGE_MODULES is not None:
        return _IMAGE_MODULES
    try:
        from PIL import Image, ImageTk
        import pillow_heif
        pillow_heif.register_heif_opener()
        _IMAGE_MODULES = (Image, ImageTk)
    except ImportError:
        _IMAGE_MODULES = (None, None)
    return _IMAGE_MODULES


class HEViewApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.settings = Settings()
        self.tr = self.settings.text
        root.title(self.tr("app_title"))
        root.geometry("900x650")
        root.minsize(700, 500)
        self.files: list[Path] = []
        self.current_image = None
        self.preview_path: Path | None = None
        self.video_path: Path | None = None
        self.video_duration = 0.0
        self.video_position = 0.0
        self.video_fps = 24.0
        self.video_generation = 0
        self.video_process = None
        self.audio_process = None
        self.video_playing = False
        self.slider_dragging = False
        self.resume_after_seek = False
        self.selected_info = ""
        self.ffmpeg = shutil.which("ffmpeg")
        self.ffprobe = shutil.which("ffprobe")
        self.ffplay = shutil.which("ffplay")
        if self.ffmpeg is None:
            tools_dir = Path(__file__).resolve().parent / "Tools"
            local_candidates = [
                tools_dir / "FFmpeg" / "ffmpeg.exe",
                tools_dir / "FFmpeg" / "bin" / "ffmpeg.exe",
                tools_dir / "ffmpeg" / "ffmpeg.exe",
                tools_dir / "ffmpeg" / "bin" / "ffmpeg.exe",
            ]
            local_candidates.extend(tools_dir.glob("*/ffmpeg.exe"))
            local_candidates.extend(tools_dir.glob("*/bin/ffmpeg.exe"))
            local_ffmpeg = next((path for path in local_candidates if path.is_file()), None)
            if local_ffmpeg is not None:
                self.ffmpeg = str(local_ffmpeg)
        if self.ffmpeg and not self.ffprobe:
            local_ffprobe = Path(self.ffmpeg).with_name("ffprobe.exe")
            if local_ffprobe.is_file():
                self.ffprobe = str(local_ffprobe)
        if self.ffmpeg and not self.ffplay:
            local_ffplay = Path(self.ffmpeg).with_name("ffplay.exe")
            if local_ffplay.is_file():
                self.ffplay = str(local_ffplay)

        bar = ttk.Frame(root, padding=(12, 10))
        bar.pack(fill="x")
        self.open_button = ttk.Button(bar, text=self.tr("open_files"), command=self.open_files)
        self.open_button.pack(side="left")
        self.add_button = ttk.Button(bar, text=self.tr("add_files"), command=self.add_files)
        self.add_button.pack(side="left", padx=6)
        self.remove_button = ttk.Button(bar, text=self.tr("remove_selected"), command=self.remove_selected)
        self.remove_button.pack(side="left")
        self.convert_button = ttk.Button(bar, text=self.tr("convert_selected"), command=self.convert_selected)
        self.convert_button.pack(side="right")
        self.language_label = ttk.Label(bar, text=self.tr("language_label"))
        self.language_label.pack(side="right", padx=(10, 4))
        self.language_choices = self.get_language_choices()
        self.language_var = tk.StringVar(value=self.language_label_for(self.settings.language))
        self.language_combo = ttk.Combobox(bar, textvariable=self.language_var, values=[label for label, _ in self.language_choices], state="readonly", width=11)
        self.language_combo.pack(side="right")
        self.language_combo.bind("<<ComboboxSelected>>", self.change_language)

        pane = ttk.Panedwindow(root, orient="horizontal")
        pane.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        left = ttk.Frame(pane, width=300)
        right = ttk.Frame(pane)
        pane.add(left, weight=1)
        pane.add(right, weight=3)
        self.files_label = ttk.Label(left, text=self.tr("files_heading"), font=("Segoe UI", 11, "bold"))
        self.files_label.pack(anchor="w", pady=(4, 7))
        self.listbox = tk.Listbox(left, selectmode="extended", activestyle="dotbox")
        self.listbox.pack(fill="both", expand=True)
        self.listbox.bind("<<ListboxSelect>>", self.show_selected)
        self.listbox.bind("<Double-Button-1>", self.open_external)
        self.preview = ttk.Label(right, text=self.tr("initial_prompt"), anchor="center", justify="center")
        self.preview.pack(fill="both", expand=True, padx=8, pady=(8, 0))
        controls = ttk.Frame(right, padding=(8, 8, 8, 10))
        controls.pack(fill="x")
        self.back_button = ttk.Button(controls, text=self.tr("seek_back"), command=lambda: self.seek_video(-5), state="disabled")
        self.back_button.pack(side="left")
        self.play_button = ttk.Button(controls, text=self.tr("play"), command=self.toggle_video, state="disabled")
        self.play_button.pack(side="left", padx=5)
        self.forward_button = ttk.Button(controls, text=self.tr("seek_forward"), command=lambda: self.seek_video(5), state="disabled")
        self.forward_button.pack(side="left")
        self.time_text = tk.StringVar(value="00:00 / 00:00")
        self.time_label = ttk.Label(controls, textvariable=self.time_text, width=13, anchor="e")
        self.time_label.pack(side="right")
        self.seek_scale = ttk.Scale(controls, from_=0, to=1, orient="horizontal", command=self.on_seek_change, state="disabled")
        self.seek_scale.pack(side="left", fill="x", expand=True, padx=10)
        self.seek_scale.bind("<ButtonPress-1>", self.on_seek_press)
        self.seek_scale.bind("<ButtonRelease-1>", self.on_seek_release)
        if DND_FILES is not None:
            for widget in (self.listbox, self.preview):
                widget.drop_target_register(DND_FILES)
                widget.dnd_bind("<<Drop>>", self.drop_files)
        self.status = tk.StringVar(value=self.dependency_status())
        self.status_label = ttk.Label(root, textvariable=self.status, relief="sunken", anchor="w", padding=(8, 5))
        self.status_label.pack(fill="x", side="bottom")

    def change_language(self, _event=None):
        selected = self.language_var.get()
        language = next((code for label, code in self.language_choices if label == selected), selected)
        self.settings.set_language(language)
        self.apply_language()

    def get_language_choices(self):
        choices = []
        for code in self.settings.languages:
            key = f"language_name_{code.lower()}"
            label = self.tr(key)
            choices.append((code if label == key else label, code))
        return choices

    def language_label_for(self, language):
        return next((label for label, code in self.language_choices if code == language), language)

    def apply_language(self):
        self.root.title(self.tr("app_title"))
        self.open_button.configure(text=self.tr("open_files"))
        self.add_button.configure(text=self.tr("add_files"))
        self.remove_button.configure(text=self.tr("remove_selected"))
        self.convert_button.configure(text=self.tr("convert_selected"))
        self.files_label.configure(text=self.tr("files_heading"))
        self.language_label.configure(text=self.tr("language_label"))
        self.language_choices = self.get_language_choices()
        self.language_combo.configure(values=[label for label, _ in self.language_choices])
        self.language_var.set(self.language_label_for(self.settings.language))
        self.back_button.configure(text=self.tr("seek_back"))
        self.play_button.configure(text=self.tr("pause") if self.video_playing else self.tr("play"))
        self.forward_button.configure(text=self.tr("seek_forward"))
        selected = self.selected_paths()
        if not selected:
            self.preview.configure(image="", text=self.tr("initial_prompt"))
            self.status.set(self.dependency_status())
        elif selected[0].suffix.lower() in IMAGE_EXTS:
            self.show_selected()
        elif self.video_path and self.seek_scale.cget("state") != "disabled":
            if self.video_playing:
                key = "playing" if self.ffplay else "playing_silent"
                self.status.set(self.tr(key, name=self.video_path.name))
            else:
                self.status.set(self.tr("video_ready", name=self.video_path.name, audio_note="" if self.ffplay else self.tr("audio_silent_note")))
        else:
            self.show_selected()

    def dependency_status(self):
        missing = []
        if image_modules()[0] is None:
            missing.append(self.tr("dependency_heic"))
        if not self.ffmpeg:
            missing.append(self.tr("dependency_ffmpeg"))
        elif not self.ffprobe:
            missing.append(self.tr("dependency_ffprobe"))
        if DND_FILES is None:
            missing.append(self.tr("dependency_dragdrop"))
        return self.tr("ready") if not missing else self.tr("dependency_missing", items=" | ".join(missing))

    def drop_files(self, event):
        added = 0
        unsupported = []
        try:
            dropped = self.root.tk.splitlist(event.data)
        except tk.TclError:
            dropped = (event.data,)
        for name in dropped:
            path = Path(name)
            if not path.is_file() or path.suffix.lower() not in IMAGE_EXTS | VIDEO_EXTS:
                unsupported.append(path.name or str(path))
                continue
            if path not in self.files:
                self.files.append(path)
                self.listbox.insert(tk.END, path.name)
                added += 1
        if self.files:
            index = max(0, len(self.files) - added)
            self.listbox.selection_clear(0, tk.END)
            self.listbox.selection_set(index)
            self.listbox.activate(index)
            self.show_selected()
        if unsupported:
            self.status.set(self.tr("skipped_items", items=", ".join(unsupported[:4])))
        elif added:
            self.status.set(self.tr("added_files", count=added))

    def open_files(self):
        self.halt_video()
        self.video_path = None
        self.files.clear()
        self.listbox.delete(0, tk.END)
        self.add_files()

    def add_files(self):
        names = filedialog.askopenfilenames(title=self.tr("file_dialog_title"), filetypes=[
            (self.tr("file_type_supported"), "*.heic *.heif *.hevc *.h265 *.mp4 *.mov *.mkv *.m4v *.avi"),
            (self.tr("file_type_all"), "*.*")])
        for name in names:
            path = Path(name)
            if path not in self.files:
                self.files.append(path)
                self.listbox.insert(tk.END, path.name)
        if self.files:
            self.listbox.selection_clear(0, tk.END)
            self.listbox.selection_set(0)
            self.show_selected()

    def selected_paths(self):
        indices = self.listbox.curselection()
        return [self.files[i] for i in indices]

    def remove_selected(self):
        self.halt_video()
        self.video_path = None
        self.set_video_controls(False)
        for i in reversed(self.listbox.curselection()):
            self.files.pop(i)
            self.listbox.delete(i)
        self.preview.configure(image="", text=self.tr("select_file"))
        self.current_image = None

    def show_selected(self, _event=None):
        paths = self.selected_paths()
        if not paths:
            return
        path = paths[0]
        suffix = path.suffix.lower()
        if suffix in IMAGE_EXTS:
            self.halt_video()
            self.set_video_controls(False)
            self.video_path = None
            Image, ImageTk = image_modules()
            if Image is None:
                self.preview.configure(image="", text=self.tr("image_support_missing"))
                return
            try:
                with Image.open(path) as im:
                    dimensions = im.size
                    im = im.convert("RGB")
                    im.thumbnail((650, 500))
                    self.current_image = ImageTk.PhotoImage(im.copy())
                self.preview.configure(image=self.current_image, text="")
                self.status.set(self.tr("image_dimensions", name=path.name, width=dimensions[0], height=dimensions[1]))
            except Exception as exc:
                self.preview.configure(image="", text=self.tr("image_read_error", error=exc))
        elif suffix in VIDEO_EXTS:
            self.preview_video(path)
        else:
            self.halt_video()
            self.set_video_controls(False)
            self.video_path = None
            self.preview.configure(image="", text=self.tr("choose_supported_file"))

    def preview_video(self, path):
        self.halt_video()
        self.set_video_controls(False)
        self.video_path = path
        self.video_duration = 0.0
        self.video_position = 0.0
        self.time_text.set("00:00 / 00:00")
        if not self.ffmpeg:
            self.preview.configure(image="", text=self.tr("video_ffmpeg_missing"))
            self.status.set(self.tr("video_not_found"))
            return
        if not self.ffprobe:
            self.preview.configure(image="", text=self.tr("video_ffprobe_missing"))
            self.status.set(self.tr("ffprobe_not_found"))
            return
        Image, _ = image_modules()
        if Image is None:
            self.preview.configure(image="", text=self.tr("video_pillow_missing"))
            self.status.set(self.tr("pillow_not_found"))
            return
        self.preview.configure(image="", text=self.tr("reading_video"))
        generation = self.video_generation
        def worker():
            try:
                probe = subprocess.run([
                    self.ffprobe, "-v", "error", "-select_streams", "v:0",
                    "-show_entries", "stream=width,height,avg_frame_rate,r_frame_rate,duration:format=duration",
                    "-of", "json", str(path),
                ], capture_output=True, text=True, timeout=30, check=True)
                info = json.loads(probe.stdout)
                stream = info["streams"][0]
                duration = float(info.get("format", {}).get("duration") or stream.get("duration") or 0)
                if duration <= 0:
                    raise ValueError(self.tr("video_duration_error"))
                raw_fps = stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "24/1"
                try:
                    numerator, denominator = raw_fps.split("/", 1)
                    fps = min(30.0, max(1.0, float(numerator) / float(denominator)))
                except (ValueError, ZeroDivisionError):
                    fps = 24.0
                self.root.after(0, lambda: self._video_ready(path, duration, fps, generation))
                self.decode_video_frame(path, 0.0, generation, single=True)
            except Exception as exc:
                error_text = str(exc)
                self.root.after(0, lambda error_text=error_text: self._video_error(path, error_text, generation))
        threading.Thread(target=worker, daemon=True).start()

    def _video_ready(self, path, duration, fps, generation):
        if self.video_path != path or self.video_generation != generation:
            return
        self.video_duration = duration
        self.video_fps = fps
        self.video_position = 0.0
        self.seek_scale.configure(to=duration)
        self.seek_scale.set(0)
        self.time_text.set(f"00:00 / {self.format_time(duration)}")
        self.set_video_controls(True)
        audio_note = "" if self.ffplay else " · silent (ffplay.exe not found)"
        self.status.set(self.tr("video_ready", name=path.name, audio_note=audio_note))

    def _video_error(self, path, error_text, generation=None):
        if self.video_path == path and (generation is None or generation == self.video_generation):
            self.halt_video()
            self.set_video_controls(False)
            self.preview.configure(image="", text=self.tr("video_error", error=error_text))
            self.status.set(self.tr("video_error_status"))

    def set_video_controls(self, enabled):
        state = "normal" if enabled else "disabled"
        self.back_button.configure(state=state)
        self.play_button.configure(state=state)
        self.forward_button.configure(state=state)
        self.seek_scale.configure(state=state)

    @staticmethod
    def format_time(seconds):
        seconds = max(0, int(seconds))
        hours, remainder = divmod(seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes:02d}:{seconds:02d}"

    def halt_video(self):
        self.video_generation += 1
        self.video_playing = False
        process = self.video_process
        self.video_process = None
        if process is not None and process.poll() is None:
            process.terminate()
        audio_process = self.audio_process
        self.audio_process = None
        if audio_process is not None and audio_process.poll() is None:
            audio_process.terminate()
        if hasattr(self, "play_button"):
            self.play_button.configure(text=self.tr("play"))

    def toggle_video(self):
        if not self.video_path:
            return
        if self.video_playing:
            self.halt_video()
            self.status.set(self.tr("paused", name=self.video_path.name))
        else:
            if self.video_position >= self.video_duration:
                self.video_position = 0
            self.start_video_stream(self.video_position)

    def seek_video(self, offset):
        if not self.video_path:
            return
        self.move_video_to(self.video_position + offset, self.video_playing)

    def on_seek_press(self, _event):
        self.slider_dragging = True
        self.resume_after_seek = self.video_playing
        if self.video_playing:
            self.halt_video()

    def on_seek_change(self, value):
        if self.slider_dragging:
            position = min(self.video_duration, max(0.0, float(value)))
            self.time_text.set(f"{self.format_time(position)} / {self.format_time(self.video_duration)}")

    def on_seek_release(self, _event):
        if not self.slider_dragging:
            return
        self.slider_dragging = False
        self.move_video_to(float(self.seek_scale.get()), self.resume_after_seek)

    def move_video_to(self, position, resume):
        position = min(self.video_duration, max(0.0, position))
        self.halt_video()
        self.video_position = position
        self.seek_scale.set(position)
        self.time_text.set(f"{self.format_time(position)} / {self.format_time(self.video_duration)}")
        if resume:
            self.start_video_stream(position)
        elif self.video_path:
            self.decode_video_frame(self.video_path, position, self.video_generation, single=True)

    def start_video_stream(self, position):
        if not self.video_path:
            return
        self.video_generation += 1
        generation = self.video_generation
        self.video_playing = True
        self.play_button.configure(text=self.tr("pause"))
        self.status.set(self.tr("playing", name=self.video_path.name) if self.ffplay else self.tr("playing_silent", name=self.video_path.name))
        if self.ffplay:
            try:
                self.audio_process = subprocess.Popen([
                    self.ffplay, "-nodisp", "-autoexit", "-loglevel", "error", "-vn",
                    "-ss", f"{position:.3f}", str(self.video_path),
                ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError:
                self.audio_process = None
        threading.Thread(target=self.decode_video_frame, args=(self.video_path, position, generation, False), daemon=True).start()

    def decode_video_frame(self, path, position, generation, single=False):
        Image, _ = image_modules()
        if Image is None:
            self.root.after(0, lambda: self._video_error(path, self.tr("install_pillow_frame"), generation))
            return
        width, height = 640, 360
        command = [
            self.ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", f"{position:.3f}",
            "-i", str(path), "-an", "-sn", "-vf",
            f"fps={self.video_fps},scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2",
            "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1",
        ]
        process = None
        try:
            process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            if not single:
                self.video_process = process
            frame_size = width * height * 3
            frame_index = 0
            started = time.monotonic()
            while generation == self.video_generation:
                chunks = bytearray()
                while len(chunks) < frame_size:
                    chunk = process.stdout.read(frame_size - len(chunks))
                    if not chunk:
                        break
                    chunks.extend(chunk)
                if len(chunks) != frame_size:
                    break
                frame = Image.frombytes("RGB", (width, height), bytes(chunks))
                timestamp = min(self.video_duration, position + frame_index / self.video_fps)
                self.root.after(0, lambda frame=frame, timestamp=timestamp, gen=generation, p=path: self.display_video_frame(p, frame, timestamp, gen))
                frame_index += 1
                if single:
                    break
                delay = started + frame_index / self.video_fps - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                if timestamp >= self.video_duration:
                    break
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=3)
            if not single and generation == self.video_generation:
                self.root.after(0, lambda gen=generation: self.finish_video(gen))
        except Exception as exc:
            error_text = str(exc)
            self.root.after(0, lambda error_text=error_text: self._video_error(path, error_text, generation))
        finally:
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()

    def display_video_frame(self, path, frame, timestamp, generation):
        if generation != self.video_generation or path != self.video_path:
            return
        _, ImageTk = image_modules()
        photo = ImageTk.PhotoImage(frame)
        self.current_image = photo
        self.preview.configure(image=photo, text="")
        if not self.slider_dragging:
            self.video_position = timestamp
            self.seek_scale.set(timestamp)
            self.time_text.set(f"{self.format_time(timestamp)} / {self.format_time(self.video_duration)}")

    def finish_video(self, generation):
        if generation != self.video_generation:
            return
        self.video_playing = False
        self.video_process = None
        audio_process = self.audio_process
        self.audio_process = None
        if audio_process is not None and audio_process.poll() is None:
            audio_process.terminate()
        self.play_button.configure(text=self.tr("play"))
        if self.video_position >= self.video_duration - 1 / self.video_fps:
            self.video_position = self.video_duration
            self.seek_scale.set(self.video_duration)
            self.time_text.set(f"{self.format_time(self.video_duration)} / {self.format_time(self.video_duration)}")

    def open_external(self, _event=None):
        paths = self.selected_paths()
        if paths:
            if paths[0].suffix.lower() in VIDEO_EXTS:
                if self.video_duration > 0:
                    self.toggle_video()
                    return
            try:
                os.startfile(paths[0])
            except OSError as exc:
                messagebox.showerror(self.tr("file_open_title"), self.tr("file_open_error", error=exc))

    def convert_selected(self):
        paths = self.selected_paths()
        if not paths:
            messagebox.showinfo(self.tr("convert_title"), self.tr("convert_select_prompt"))
            return
        image_paths = [p for p in paths if p.suffix.lower() in IMAGE_EXTS]
        video_paths = [p for p in paths if p.suffix.lower() in VIDEO_EXTS]
        if image_paths and video_paths:
            messagebox.showinfo(self.tr("convert_title"), self.tr("mixed_selection"))
            return
        if image_paths:
            self.convert_images(image_paths)
        elif video_paths:
            self.convert_videos(video_paths)
        else:
            messagebox.showinfo(self.tr("convert_title"), self.tr("no_supported_files"))

    def convert_images(self, paths):
        Image, _ = image_modules()
        if Image is None:
            messagebox.showerror(self.tr("image_missing_title"), self.tr("image_missing_message"))
            return
        fmt = simpledialog.askstring(self.tr("image_format_title"), self.tr("image_format_prompt"), initialvalue="JPEG", parent=self.root)
        if not fmt or fmt.upper() not in {"PNG", "JPEG", "JPG"}:
            if fmt:
                messagebox.showerror(self.tr("image_format_title"), self.tr("image_format_error"))
            return
        fmt = "JPEG" if fmt.upper() in {"JPEG", "JPG"} else "PNG"
        folder = filedialog.askdirectory(title=self.tr("output_folder_images"), initialdir=str(paths[0].parent))
        if not folder:
            return
        ext = ".jpg" if fmt == "JPEG" else ".png"
        done, errors = [], []
        for path in paths:
            target = Path(folder) / (path.stem + ext)
            try:
                with Image.open(path) as im:
                    if fmt == "JPEG":
                        im.convert("RGB").save(target, "JPEG", quality=95)
                    else:
                        im.save(target, "PNG")
                done.append(target.name)
            except Exception as exc:
                errors.append(self.tr("conversion_error", name=path.name, error=exc))
        self.report_conversion(done, errors)

    def convert_videos(self, paths):
        if not self.ffmpeg:
            messagebox.showerror(self.tr("ffmpeg_missing_title"), self.tr("ffmpeg_missing_message"))
            return
        folder = filedialog.askdirectory(title=self.tr("output_folder_videos"), initialdir=str(paths[0].parent))
        if not folder:
            return
        done, errors = [], []
        for path in paths:
            target = Path(folder) / (path.stem + ".mp4")
            if target.exists() and not messagebox.askyesno(self.tr("replace_title"), self.tr("replace_prompt", name=target.name)):
                continue
            self.status.set(self.tr("converting", name=path.name))
            self.root.update_idletasks()
            proc = subprocess.run([self.ffmpeg, "-y", "-hide_banner", "-i", str(path), "-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-movflags", "+faststart", str(target)], capture_output=True, text=True)
            if proc.returncode == 0:
                done.append(target.name)
            else:
                errors.append(self.tr("conversion_error", name=path.name, error=proc.stderr[-700:]))
        self.report_conversion(done, errors)

    def report_conversion(self, done, errors):
        self.status.set(self.tr("converted_status", count=len(done)))
        text = self.tr("created_files", files="\n".join(done)) if done else self.tr("nothing_converted")
        if errors:
            text += self.tr("conversion_errors", errors="\n".join(errors))
        messagebox.showinfo(self.tr("conversion_complete"), text)


def main():
    root = TkinterDnD.Tk() if TkinterDnD is not None else tk.Tk()
    HEViewApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
