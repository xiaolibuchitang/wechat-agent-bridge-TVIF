"""Command line interface.

  wechat-agent-bridge doctor   check hook / token / contacts / ffmpeg / silk
  wechat-agent-bridge init     create contacts.json + aliases.json templates
  wechat-agent-bridge health
  wechat-agent-bridge text  <target> <text...>
  wechat-agent-bridge file  <target> <path>
  wechat-agent-bridge image <target> <image>   (sent as sticker GIF)
  wechat-agent-bridge voice <target> <text...> (needs TTS_COMMAND)

Configuration via environment:
  WECHAT_HOOK_TOKEN        64-char hook token (required)
  WECHAT_HOOK_URL          default http://127.0.0.1:30001
  WECHAT_STATE_ROOT        staging dir root (default ./state)
  WECHAT_CONTACTS          contacts.json path (default ./contacts.json)
  WECHAT_ALIASES           aliases.json path (default ./aliases.json)
  WECHAT_ALLOWED_SEND_DIRS optional os.pathsep-separated allowed dirs for send_file
  TTS_COMMAND              JSON argv list; text on stdin, "{out}" = audio path
  SILK_ENCODER             path to silk_v3_encoder
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .client import HookError, WeChatHookClient
from .contacts import ContactBook
from .voice import synthesized_voice


def _client_and_book():
    client = WeChatHookClient(
        base_url=os.environ.get("WECHAT_HOOK_URL", "http://127.0.0.1:30001")
    )
    book = ContactBook.from_files(
        os.environ.get("WECHAT_CONTACTS", "contacts.json"),
        os.environ.get("WECHAT_ALIASES", "aliases.json"),
    )
    return client, book


def doctor():
    """Print a plain-language checklist; return 0 if text sending is ready."""
    ok = True

    def check(label, good, hint=""):
        nonlocal ok
        print(f"{'OK  ' if good else 'MISS'} {label}" + (f"  -> {hint}" if hint and not good else ""))
        ok = ok and good

    token = os.environ.get("WECHAT_HOOK_TOKEN", "")
    check("WECHAT_HOOK_TOKEN is 64 chars", len(token) == 64,
          "set it from your hook token file, see docs/setup-hook.md")
    contacts = Path(os.environ.get("WECHAT_CONTACTS", "contacts.json"))
    check(f"contacts file exists ({contacts})", contacts.is_file(),
          "run: wechat-agent-bridge init, then fill in your contacts")
    if len(token) == 64:
        try:
            health = WeChatHookClient().health()
            ready = bool(health.get("databaseAccounts"))
            check("hook reachable and WeChat logged in", ready,
                  "start WeChat 4.1.10.27 and log in")
            if ready:
                print(f"     hook version={health.get('version')} "
                      f"voice={health.get('nativeVoiceSend')} "
                      f"file={health.get('nativeFileSend')} "
                      f"image={health.get('nativeStickerSend')}")
        except Exception as exc:
            check("hook reachable and WeChat logged in", False, str(exc))
    # Optional, only needed for voice/image:
    print(f"{'OK  ' if shutil.which('ffmpeg') else 'MISS'} ffmpeg (voice/image only)")
    silk = os.environ.get("SILK_ENCODER", "silk_v3_encoder")
    print(f"{'OK  ' if shutil.which(silk) or Path(silk).is_file() else 'MISS'} "
          f"silk encoder (voice only): {silk}")
    print("Ready to send text/file." if ok else "Fix the MISS items above first.")
    return 0 if ok else 1


def init_files():
    created = []
    for name, content in (
        ("contacts.json", '[{"username": "wxid_example", "displayName": "张三", "initials": "zs"}]\n'),
        ("aliases.json", "{}\n"),
    ):
        path = Path(name)
        if path.exists():
            print(f"keep existing {name}")
        else:
            path.write_text(content, encoding="utf-8")
            created.append(name)
            print(f"created {name} - edit it with your real contacts")
    return 0


def send_image(client, wxid, image_path):
    with tempfile.TemporaryDirectory(prefix="wx-img-") as tmpdir:
        gif = Path(tmpdir) / "image.gif"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(image_path),
             "-vf", "scale=800:-1", str(gif)],
            check=True, capture_output=True)
        return client.send_image_as_sticker(wxid, gif)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 2

    mode, rest = argv[0], argv[1:]
    if mode == "doctor":
        return doctor()
    if mode == "init":
        return init_files()
    try:
        client, book = _client_and_book()
        if mode == "health":
            print(json.dumps(client.health(), ensure_ascii=False))
            return 0
        if len(rest) < 2:
            print(__doc__)
            return 2

        target, payload = rest[0], rest[1:]
        wxid = book.resolve(target)["username"]

        if mode == "text":
            result = client.send_text(wxid, " ".join(payload))
        elif mode == "file":
            result = client.send_file(wxid, payload[0])
        elif mode == "image":
            result = send_image(client, wxid, payload[0])
        elif mode == "voice":
            tts = json.loads(os.environ.get("TTS_COMMAND", "[]"))
            if not tts:
                raise HookError("Set TTS_COMMAND (JSON argv list) to use voice mode")
            with synthesized_voice(" ".join(payload), tts) as (silk, duration):
                result = client.send_voice_silk(wxid, silk, duration)
        else:
            print(__doc__)
            return 2

        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (HookError, LookupError, subprocess.CalledProcessError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
