"""Turn text into a native WeChat voice message.

Pipeline: TTS (any command you configure) -> ffmpeg resample to
24 kHz mono s16le PCM -> silk_v3_encoder (-tencent) -> .silk file.
24 kHz * 2 bytes = 48 bytes per millisecond, so duration_ms = len(pcm)//48.

The SILK encoder binary is not bundled; get it from
https://github.com/kn007/silk-v3-decoder and point SILK_ENCODER at it.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path


def _run(args, **kw):
    subprocess.run(args, check=True, capture_output=True, **kw)


def audio_to_pcm(src, dst):
    _run([
        "ffmpeg", "-y", "-v", "error", "-i", str(src),
        "-ar", "24000", "-ac", "1", "-f", "s16le", str(dst),
    ])


def pcm_to_silk(pcm, silk, encoder=None):
    encoder = encoder or os.environ.get("SILK_ENCODER", "silk_v3_encoder")
    _run([encoder, str(pcm), str(silk), "-tencent"])


def synthesize_voice(text, tts_command, workdir=None):
    """tts_command: argv list; the text is passed on stdin and the command
    must write audio (mp3/wav/...) to the path given as its placeholder
    "{out}". Returns (silk_path, duration_ms)."""
    if not isinstance(tts_command, list) or not all(isinstance(x, str) for x in tts_command):
        raise ValueError("TTS_COMMAND must be a JSON array of command strings")
    if not tts_command:
        raise ValueError("TTS_COMMAND cannot be empty")
    if not any("{out}" in arg for arg in tts_command):
        raise ValueError("TTS_COMMAND must include '{out}' placeholder for output audio path")

    work = Path(workdir or tempfile.mkdtemp(prefix="wx-voice-"))
    work.mkdir(parents=True, exist_ok=True)
    audio = work / "tts.audio"
    argv = [a.replace("{out}", str(audio)) for a in tts_command]
    subprocess.run(argv, input=text.encode("utf-8"), check=True, capture_output=True)

    pcm = work / "voice.pcm"
    audio_to_pcm(audio, pcm)
    silk = work / "voice.silk"
    pcm_to_silk(pcm, silk)
    duration_ms = pcm.stat().st_size // 48
    return silk, duration_ms


@contextmanager
def synthesized_voice(text, tts_command):
    """Context manager that synthesizes a SILK file and cleans up temp files afterward."""
    tmpdir = Path(tempfile.mkdtemp(prefix="wx-voice-"))
    try:
        yield synthesize_voice(text, tts_command, workdir=tmpdir)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
