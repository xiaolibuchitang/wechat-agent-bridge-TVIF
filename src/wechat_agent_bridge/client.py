"""Local client for a WeChat hook HTTP API (127.0.0.1 only by default).

The hook itself is NOT part of this project. This client talks to a
locally running hook that exposes:
  GET  /WeChatAgent/health
  POST /SendTextMsg    {wxidorgid, msg}
  POST /SendFileMsg    {wxidorgid, path, md5, size}
  POST /SendVoiceMsg   {wxidorgid, path, duration}   (SILK file, ms)
  POST /SendStickerMsg {wxidorgid, path, sticker:{md5, productid, len, type, width, height}}
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
_MAX_FILE_BYTES = 50 * 1024 * 1024  # 50 MB limit enforced by hook


class HookError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def _validate_local_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise HookError(f"Unsupported hook URL scheme: {parsed.scheme!r}")
    allow_remote = os.environ.get("WECHAT_ALLOW_REMOTE_HOOK", "").strip() == "1"
    if not allow_remote and (parsed.hostname or "").lower() not in _LOOPBACK_HOSTS:
        raise HookError(
            f"Refusing non-loopback hook host {parsed.hostname!r} to protect your "
            "Bearer token. Bind hook to 127.0.0.1 or set WECHAT_ALLOW_REMOTE_HOOK=1."
        )
    return url.rstrip("/")


def _default_allowed_dirs() -> list[Path]:
    raw = os.environ.get("WECHAT_ALLOWED_SEND_DIRS", "").strip()
    if raw:
        return [Path(p).resolve() for p in raw.split(os.pathsep) if p.strip()]
    return [Path.cwd().resolve(), Path(tempfile.gettempdir()).resolve()]


def _ensure_allowed_path(src: Path, allowed_dirs: list[Path]) -> Path:
    resolved = src.resolve()
    if not resolved.is_file():
        raise HookError(f"File does not exist or is not a regular file: {src}")
    for root in allowed_dirs:
        try:
            resolved.relative_to(root)
            return resolved
        except ValueError:
            continue
    raise HookError(
        f"Blocked sending file outside allowed directories: {resolved}. "
        "Configure WECHAT_ALLOWED_SEND_DIRS to explicitly allow this directory."
    )


class WeChatHookClient:
    def __init__(self, base_url=None, token=None, state_root=None,
                 timeout=30, allowed_send_dirs=None):
        raw_url = base_url or os.environ.get("WECHAT_HOOK_URL", "http://127.0.0.1:30001")
        self.base_url = _validate_local_url(raw_url)
        self.token = token or os.environ.get("WECHAT_HOOK_TOKEN", "")
        if len(self.token) != 64:
            raise HookError(
                "Hook token must be 64 characters. Set WECHAT_HOOK_TOKEN "
                "or pass token=...; never commit a real token to git."
            )
        self.state_root = Path(
            state_root or os.environ.get("WECHAT_STATE_ROOT", "state")
        ).resolve()
        self.timeout = timeout
        self.allowed_send_dirs = (
            [Path(p).resolve() for p in allowed_send_dirs]
            if allowed_send_dirs is not None
            else _default_allowed_dirs()
        )
        self._account = None

    # -- transport -----------------------------------------------------
    def _request(self, path, body=None, account=None):
        headers = {
            "Authorization": "Bearer " + self.token,
            "Content-Type": "application/json",
        }
        if account:
            headers["X-WeChatAgent-Account"] = account
        req = urllib.request.Request(
            self.base_url + path,
            data=json.dumps(body).encode("utf-8") if body is not None else None,
            headers=headers,
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")
            except Exception:
                pass
            hint = ""
            if exc.code == 409:
                hint = " (WeChat version mismatch with hook)"
            raise HookError(
                f"Hook request {path} failed with HTTP {exc.code}{hint}: {detail}",
                status_code=exc.code,
            ) from exc
        except Exception as exc:
            raise HookError(f"Hook request {path} failed: {exc}") from exc

    def health(self):
        return self._request("/WeChatAgent/health")

    def account(self):
        if self._account is None:
            accounts = self.health().get("databaseAccounts") or []
            if len(accounts) != 1:
                raise HookError(
                    f"Expected exactly one logged-in account, got {accounts!r}. "
                    "Log in to WeChat first."
                )
            self._account = accounts[0]
        return self._account

    # -- staging -------------------------------------------------------
    def _stage_file(self, src, enforce_whitelist=True):
        """Copy src into files/outgoing/<sha256>/<name>; return (path, md5, size)."""
        src_path = Path(src)
        if enforce_whitelist:
            src_path = _ensure_allowed_path(src_path, self.allowed_send_dirs)
        size = src_path.stat().st_size
        if size > _MAX_FILE_BYTES:
            raise HookError(f"File exceeds 50MB hook limit ({size} bytes): {src_path}")
        data = src_path.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        dest_dir = self.state_root / "files" / "outgoing" / sha
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / src_path.name
        if not dest.exists() or dest.read_bytes() != data:
            shutil.copyfile(src_path, dest)
        return dest, hashlib.md5(data).hexdigest(), len(data)

    # -- sends ---------------------------------------------------------
    def send_text(self, wxid, text):
        if not text or not str(text).strip():
            raise HookError("Refusing to send empty text message.")
        return self._request(
            "/SendTextMsg", {"wxidorgid": wxid, "msg": str(text)}, self.account()
        )

    def send_file(self, wxid, path):
        staged, md5, size = self._stage_file(path, enforce_whitelist=True)
        return self._request(
            "/SendFileMsg",
            {
                "wxidorgid": wxid,
                "path": str(staged).replace("\\", "/"),
                "md5": md5,
                "size": size,
            },
            self.account(),
        )

    def send_voice_silk(self, wxid, silk_path, duration_ms):
        staged, _, _ = self._stage_file(silk_path, enforce_whitelist=False)
        return self._request(
            "/SendVoiceMsg",
            {
                "wxidorgid": wxid,
                "path": str(staged).replace("\\", "/"),
                "duration": int(duration_ms),
            },
            self.account(),
        )

    def send_image_as_sticker(self, wxid, gif_path, width=800, height=800):
        """Send a GIF through the sticker channel so it renders as an image."""
        src_path = _ensure_allowed_path(Path(gif_path), self.allowed_send_dirs)
        data = src_path.read_bytes()
        md5 = hashlib.md5(data).hexdigest()
        out = self.state_root / "stickers" / "outgoing"
        out.mkdir(parents=True, exist_ok=True)
        dest = out / (md5 + ".gif")
        if not dest.exists():
            dest.write_bytes(data)
        return self._request(
            "/SendStickerMsg",
            {
                "wxidorgid": wxid,
                "path": str(dest).replace("\\", "/"),
                "sticker": {
                    "md5": md5,
                    "productid": "",
                    "len": len(data),
                    "type": 1,
                    "width": width,
                    "height": height,
                },
            },
            self.account(),
        )
