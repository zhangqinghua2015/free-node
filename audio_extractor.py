import os
import re
import sys
import wave
import pathlib
import subprocess
import numpy as np

_WHISPER_MODEL = None

def _get_model():
    global _WHISPER_MODEL
    if _WHISPER_MODEL is None:
        from faster_whisper import WhisperModel
        try:
            _WHISPER_MODEL = WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=2, local_files_only=True)
        except Exception:
            _WHISPER_MODEL = WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=2)
    return _WHISPER_MODEL

def _extract_pwd_from_text(text: str) -> str:
    m = re.search(r"(?:口令|密码|提取码)[^\dA-Za-z]{0,4}([0-9a-zA-Z]{4,8})", text)
    if m:
        return m.group(1)

    ctx = re.search(r"(?:口令|密码|提取码)([^\n，。！？、]{4,12})", text)
    if ctx:
        trans_map = str.maketrans("零一二两三四五六七期八吧九", "0122345677889")
        normalized = ctx.group(1).translate(trans_map)
        m2 = re.search(r"([0-9a-zA-Z]{4,8})", normalized)
        if m2:
            return m2.group(1)
    return ""

def _transcribe_wav(model, media_path: str, wav_path: str, seek_args: list) -> str:
    cmd = ["ffmpeg", "-y"] + seek_args + [
        "-i", media_path, "-vn", "-ar", "16000", "-ac", "1", "-f", "wav", wav_path
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not os.path.exists(wav_path) or os.path.getsize(wav_path) < 1000:
        return ""

    with wave.open(wav_path, "rb") as wf:
        frames = wf.readframes(wf.getnframes())
        audio_np = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0

    segments, _ = model.transcribe(
        audio_np,
        language="zh",
        beam_size=1,
        vad_filter=True,
        initial_prompt="今天的口令是7788，输入今天的口令1039，免费获取最新节点，数字口令：0123456789"
    )
    return "".join([s.text for s in segments])

def fast_audio_password(video_url: str, temp_dir, cookies_file=None):
    try:
        tdir = pathlib.Path(temp_dir)
        raw_media = str(tdir / "fast_audio_src.mp4")
        wav_core = str(tdir / "fast_core.wav")
        wav_extra = str(tdir / "fast_extra.wav")

        cmd = [
            sys.executable, "-m", "yt_dlp",
            "-f", "worst[height>=144]/bestaudio/best",
            "-o", raw_media,
            video_url
        ]
        if cookies_file and os.path.exists(str(cookies_file)):
            cmd.extend(["--cookies", str(cookies_file)])

        print("[AUDIO] 正在尝试极速音频识别...", flush=True)
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if not os.path.exists(raw_media):
            print("[AUDIO] 媒体拉取失败，回退至原版 OCR", flush=True)
            return None

        model = _get_model()

        # 第一段：核心区（倒数 55s 到倒数 8s，覆盖两个频道常见位置）
        text1 = _transcribe_wav(model, raw_media, wav_core, ["-sseof", "-55", "-t", "47"])
        pwd = _extract_pwd_from_text(text1)
        if pwd:
            print(f"[AUDIO] 核心段命中口令: {pwd}", flush=True)
            return pwd

        # 第二段：补扫最后 8s
        text2 = _transcribe_wav(model, raw_media, wav_extra, ["-sseof", "-8"])
        pwd = _extract_pwd_from_text(text2)
        if pwd:
            print(f"[AUDIO] 结尾段命中口令: {pwd}", flush=True)
            return pwd

        print("[AUDIO] 音频未匹配到口令，自动回退至原版 OCR...", flush=True)
        return None
    except Exception as e:
        print(f"[AUDIO] 音频识别异常 ({e})，自动回退至原版 OCR...", flush=True)
        return None
