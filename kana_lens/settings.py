"""Local preferences and user-scoped Windows DPAPI credential storage."""

from __future__ import annotations

import ctypes
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
import tempfile

from .i18n import tr


@dataclass(slots=True)
class AppSettings:
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-6-luna"
    remember_key: bool = True
    language: str = "zh"


def _default_config_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "KanaLens"


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _dpapi(data: bytes, *, decrypt: bool) -> bytes:
    """Encrypt/decrypt only for the current Windows user's logon credentials.

    No machine-wide scope or interactive UI is requested. ctypes declarations
    explicitly preserve pointer widths on 64-bit Windows.
    """
    if os.name != "nt":
        raise OSError("DPAPI is available only on Windows.")

    from ctypes import wintypes

    class DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    function = crypt32.CryptUnprotectData if decrypt else crypt32.CryptProtectData
    function.argtypes = [
        ctypes.POINTER(DataBlob),
        ctypes.c_void_p if decrypt else wintypes.LPCWSTR,
        ctypes.POINTER(DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(DataBlob),
    ]
    function.restype = wintypes.BOOL
    buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source = DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    destination = DataBlob()
    description = None if decrypt else "KanaLens API credential"
    success = function(ctypes.byref(source), description, None, None, None, 0x1, ctypes.byref(destination))
    if not success:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(destination.pbData, destination.cbData)
    finally:
        if destination.pbData:
            if decrypt:
                ctypes.memset(destination.pbData, 0, destination.cbData)
            kernel32.LocalFree(ctypes.cast(destination.pbData, ctypes.c_void_p))
        if buffer:
            ctypes.memset(buffer, 0, len(data))


class ConfigStore:
    """Preferences are JSON; credentials are never written in plaintext.

    On non-Windows systems the credential exists only in this ConfigStore
    instance for the current session. ``save_key`` returns False in that case.
    A Windows encryption failure also falls back to session-only storage.
    File-write failures are raised so the UI can report them.
    """

    def __init__(self, config_dir: Path | None = None) -> None:
        self.config_dir = Path(config_dir) if config_dir is not None else _default_config_dir()
        self._settings_path = self.config_dir / "settings.json"
        self._key_path = self.config_dir / "credential.dpapi"
        self._session_key: str | None = None
        self._session_key_endpoint: str | None = None

    def load(self) -> AppSettings:
        defaults = AppSettings()
        try:
            if self._settings_path.stat().st_size > 65536:
                return defaults
            raw = json.loads(self._settings_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, UnicodeError):
            return defaults
        if not isinstance(raw, dict):
            return defaults
        base_url = raw.get("base_url")
        model = raw.get("model")
        # Upgrade the first release's official default. From schema 2 onward,
        # a model explicitly selected by the user remains untouched.
        if (raw.get("version", 1) == 1
                and isinstance(base_url, str)
                and base_url.strip().rstrip("/") == defaults.base_url
                and model == "gpt-4.1-mini"):
            model = defaults.model
        return AppSettings(
            base_url=base_url.strip() if isinstance(base_url, str) and 0 < len(base_url.strip()) <= 2048 else defaults.base_url,
            model=model.strip() if isinstance(model, str) and 0 < len(model.strip()) <= 256 else defaults.model,
            remember_key=raw["remember_key"] if isinstance(raw.get("remember_key"), bool) else defaults.remember_key,
            language=raw["language"] if raw.get("language") in ("zh", "en") else defaults.language,
        )

    def save(self, settings: AppSettings) -> None:
        payload = {"version": 3, **asdict(settings)}
        _atomic_write(self._settings_path, (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

    def load_key(self) -> str:
        endpoint = self.load().base_url.strip().rstrip("/")
        if self._session_key is not None and self._session_key_endpoint == endpoint:
            return self._session_key
        if os.name != "nt":
            return ""
        try:
            if self._key_path.stat().st_size > 131072:
                return ""
            payload = json.loads(_dpapi(self._key_path.read_bytes(), decrypt=True).decode("utf-8"))
        except (OSError, ValueError, UnicodeError):
            return ""
        # A failed credential write after an endpoint edit must never cause an
        # old bearer token to be reused against the new server on next launch.
        if not isinstance(payload, dict) or payload.get("base_url") != endpoint:
            return ""
        key = payload.get("api_key")
        if not isinstance(key, str) or len(key) > 8192:
            return ""
        self._session_key = key
        self._session_key_endpoint = endpoint
        return key

    def save_key(self, key: str) -> bool:
        key = key.strip()
        if len(key) > 8192:
            raise ValueError(tr(self.load().language, "API Key 过长，请检查粘贴的内容。"))
        if not key:
            self.clear_key()
            return os.name == "nt"
        endpoint = self.load().base_url.strip().rstrip("/")
        self._session_key = key
        self._session_key_endpoint = endpoint
        if os.name != "nt":
            return False
        try:
            payload = json.dumps({"version": 1, "base_url": endpoint, "api_key": key}, ensure_ascii=False).encode("utf-8")
            encrypted = _dpapi(payload, decrypt=False)
        except OSError:
            # Remove a previously saved key so the next launch cannot silently
            # revive an outdated credential after this session-only update.
            self._key_path.unlink(missing_ok=True)
            return False
        _atomic_write(self._key_path, encrypted)
        return True

    def clear_key(self) -> None:
        self._key_path.unlink(missing_ok=True)
        self._session_key = ""
        self._session_key_endpoint = self.load().base_url.strip().rstrip("/")
