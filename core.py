"""Core backend logic for MultiChat.

Handles configuration persistence (atomic writes), cross-platform Chromium
browser auto-detection, isolated profile directory management, app-mode launch
command building, process lifecycle tracking, stale lock cleanup, safe cache
cleanup, safe profile reset, and a local prompt scratchpad.

Zero external dependencies — Python 3.9+ standard library only.
"""

from __future__ import annotations

import json
import ntpath
import os
import platform
import posixpath
import shutil
import signal
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

APP_NAME = "MultiChat"
APP_SLUG = "multichat"
WM_CLASS = "multichat"
CONFIG_VERSION = 1

MIN_PROFILES = 1
MAX_PROFILES = 20
DEFAULT_PROFILE_COUNT = 3
RAM_WARNING_THRESHOLD = 4
MAX_LABEL_LENGTH = 48

CONFIG_FILENAME = "config.json"
SCRATCHPAD_FILENAME = "scratchpad.txt"

SERVICES: Dict[str, Tuple[str, str]] = {
    "claude": ("Claude", "https://claude.ai"),
    "chatgpt": ("ChatGPT", "https://chatgpt.com"),
}

STALE_LOCK_FILES: Tuple[str, ...] = (
    "SingletonLock",
    "SingletonSocket",
    "SingletonCookie",
)

# Relative paths inside browser-data/ that are safe to remove without touching
# cookies, sessions, Local Storage, IndexedDB, or saved logins.
CACHE_RELATIVE_DIRS: Tuple[str, ...] = (
    "ShaderCache",
    "GrShaderCache",
    "GraphiteDawnCache",
    "GPUPersistentCache",
    "BrowserMetrics",
    "Crashpad/reports",
    "Default/Cache",
    "Default/Code Cache",
    "Default/GPUCache",
    "Default/Media Cache",
    "Default/ShaderCache",
    "Default/DawnCache",
    "Default/DawnGraphiteCache",
    "Default/DawnWebGPUCache",
    "Default/Service Worker/CacheStorage",
    "Default/Service Worker/ScriptCache",
)


def default_profiles_root() -> Path:
    """Return the default root directory for MultiChat profile data."""
    return Path.home() / f".{APP_SLUG}-profiles"


def default_profile_label(profile_id: int) -> str:
    """Return the default human-friendly label for a profile ID."""
    return f"Profile {profile_id}"


def sanitize_label(label: str, fallback: str) -> str:
    """Clean and bound a user-entered profile label."""
    cleaned = " ".join(label.strip().split())
    if not cleaned:
        return fallback
    return cleaned[:MAX_LABEL_LENGTH]


@dataclass
class Profile:
    """Represents one isolated MultiChat profile."""

    id: int
    label: str

    def to_dict(self) -> Dict[str, object]:
        return {"id": self.id, "label": self.label}

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> Optional["Profile"]:
        raw_id = raw.get("id")
        if not isinstance(raw_id, int) or isinstance(raw_id, bool):
            return None
        if not (MIN_PROFILES <= raw_id <= MAX_PROFILES):
            return None
        raw_label = raw.get("label")
        label_str = raw_label if isinstance(raw_label, str) else ""
        return cls(id=raw_id, label=sanitize_label(label_str, default_profile_label(raw_id)))


@dataclass
class AppConfig:
    """Persistent application configuration (never stores credentials)."""

    profiles: List[Profile] = field(default_factory=list)
    browser_path: Optional[str] = None
    version: int = CONFIG_VERSION

    def to_dict(self) -> Dict[str, object]:
        data: Dict[str, object] = {
            "version": self.version,
            "profiles": [p.to_dict() for p in self.profiles],
        }
        if self.browser_path:
            data["browser_path"] = self.browser_path
        return data

    @classmethod
    def default(cls, count: int = DEFAULT_PROFILE_COUNT) -> "AppConfig":
        clamped = max(MIN_PROFILES, min(MAX_PROFILES, count))
        return cls(
            profiles=[
                Profile(id=i, label=default_profile_label(i))
                for i in range(1, clamped + 1)
            ]
        )

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> "AppConfig":
        seen_ids = set()
        profiles: List[Profile] = []
        raw_profiles = raw.get("profiles")
        if isinstance(raw_profiles, list):
            for item in raw_profiles:
                if isinstance(item, Mapping):
                    prof = Profile.from_dict(item)
                    if prof and prof.id not in seen_ids:
                        seen_ids.add(prof.id)
                        profiles.append(prof)
        profiles.sort(key=lambda p: p.id)
        if not profiles:
            return cls.default()

        raw_browser = raw.get("browser_path")
        browser_path = raw_browser.strip() if isinstance(raw_browser, str) and raw_browser.strip() else None
        raw_version = raw.get("version")
        version = raw_version if isinstance(raw_version, int) and not isinstance(raw_version, bool) else CONFIG_VERSION
        return cls(profiles=profiles, browser_path=browser_path, version=version)


@dataclass(frozen=True)
class BrowserInfo:
    """Metadata for a detected or user-selected Chromium-based browser."""

    name: str
    path: str


@dataclass(frozen=True)
class LaunchResult:
    """Result of attempting to launch a service window for a profile."""

    ok: bool
    message: str
    pid: Optional[int] = None


def atomic_write_text(path: Path, content: str, encoding: str = "utf-8") -> None:
    """Atomically write text to *path* using a same-directory temp file + replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding=encoding) as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
        raise


def atomic_write_json(path: Path, data: Mapping[str, object]) -> None:
    """Atomically write JSON data to *path* with deterministic formatting."""
    atomic_write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _windows_candidate_paths(env: Mapping[str, str]) -> List[Tuple[str, str]]:
    roots = [
        env.get("ProgramFiles", ""),
        env.get("ProgramFiles(x86)", ""),
        env.get("LOCALAPPDATA", ""),
    ]
    relative_candidates = [
        ("Google Chrome", r"Google\Chrome\Application\chrome.exe"),
        ("Brave", r"BraveSoftware\Brave-Browser\Application\brave.exe"),
        ("Chromium", r"Chromium\Application\chrome.exe"),
        ("Microsoft Edge", r"Microsoft\Edge\Application\msedge.exe"),
    ]
    out: List[Tuple[str, str]] = []
    for name, rel in relative_candidates:
        for root in roots:
            if root:
                out.append((name, ntpath.join(root, rel)))
    return out


def _macos_candidate_paths() -> List[Tuple[str, str]]:
    home = str(Path.home())
    apps = [
        ("Google Chrome", "Google Chrome.app/Contents/MacOS/Google Chrome"),
        ("Brave", "Brave Browser.app/Contents/MacOS/Brave Browser"),
        ("Chromium", "Chromium.app/Contents/MacOS/Chromium"),
        ("Microsoft Edge", "Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
    ]
    out: List[Tuple[str, str]] = []
    for name, rel in apps:
        out.append((name, posixpath.join("/Applications", rel)))
        out.append((name, posixpath.join(home, "Applications", rel)))
    return out


def _linux_command_candidates() -> List[Tuple[str, Tuple[str, ...]]]:
    return [
        ("Google Chrome", ("google-chrome", "google-chrome-stable")),
        ("Brave", ("brave-browser", "brave")),
        ("Chromium", ("chromium", "chromium-browser")),
        ("Microsoft Edge", ("microsoft-edge", "microsoft-edge-stable")),
    ]


def _windows_command_candidates() -> List[Tuple[str, Tuple[str, ...]]]:
    return [
        ("Google Chrome", ("chrome.exe", "chrome")),
        ("Brave", ("brave.exe", "brave")),
        ("Chromium", ("chromium.exe", "chromium")),
        ("Microsoft Edge", ("msedge.exe", "msedge")),
    ]


def infer_browser_name(browser_path: str) -> str:
    """Return a clean, user-friendly browser name from an executable path."""
    lower = Path(browser_path).name.lower()
    if "brave" in lower:
        return "Brave"
    if "edge" in lower or "msedge" in lower:
        return "Microsoft Edge"
    if "chromium" in lower:
        return "Chromium"
    if "chrome" in lower:
        return "Google Chrome"
    return "Custom Browser"


def detect_browsers(
    system: Optional[str] = None,
    which_fn: Callable[[str], Optional[str]] = shutil.which,
    exists_fn: Callable[[str], bool] = lambda p: os.path.isfile(p) and os.access(p, os.X_OK),
    env: Optional[Mapping[str, str]] = None,
) -> List[BrowserInfo]:
    """Auto-detect installed Chromium-based browsers in priority order."""
    sys_name = (system or platform.system()).lower()
    environ = os.environ if env is None else env
    found: List[BrowserInfo] = []
    seen_paths = set()

    def add(name: str, path: Optional[str]) -> None:
        if not path:
            return
        norm = os.path.normpath(path)
        if norm not in seen_paths:
            seen_paths.add(norm)
            found.append(BrowserInfo(name=name, path=path))

    if sys_name == "darwin":
        for name, candidate in _macos_candidate_paths():
            if exists_fn(candidate):
                add(name, candidate)
        for name, cmds in _linux_command_candidates():
            for cmd in cmds:
                resolved = which_fn(cmd)
                if resolved:
                    add(name, resolved)
    elif sys_name == "windows":
        for name, cmds in _windows_command_candidates():
            for cmd in cmds:
                resolved = which_fn(cmd)
                if resolved:
                    add(name, resolved)
        for name, candidate in _windows_candidate_paths(environ):
            if os.path.isfile(candidate) if exists_fn is None else exists_fn(candidate):
                add(name, candidate)
    else:
        for name, cmds in _linux_command_candidates():
            for cmd in cmds:
                resolved = which_fn(cmd)
                if resolved:
                    add(name, resolved)

    return found


def resolve_browser(
    configured_path: Optional[str] = None,
    system: Optional[str] = None,
    which_fn: Callable[[str], Optional[str]] = shutil.which,
    exists_fn: Callable[[str], bool] = lambda p: os.path.isfile(p) and os.access(p, os.X_OK),
    env: Optional[Mapping[str, str]] = None,
) -> Optional[BrowserInfo]:
    """Return the user-configured browser if valid, otherwise the best detected browser."""
    if configured_path:
        if exists_fn(configured_path):
            return BrowserInfo(name=infer_browser_name(configured_path), path=configured_path)
        resolved = which_fn(configured_path)
        if resolved:
            return BrowserInfo(name=infer_browser_name(resolved), path=resolved)

    detected = detect_browsers(system=system, which_fn=which_fn, exists_fn=exists_fn, env=env)
    return detected[0] if detected else None


def is_wayland_session(env: Optional[Mapping[str, str]] = None) -> bool:
    """Detect whether the current Linux session is running under Wayland."""
    environ = os.environ if env is None else env
    session_type = environ.get("XDG_SESSION_TYPE", "").lower()
    if session_type == "wayland":
        return True
    return bool(environ.get("WAYLAND_DISPLAY"))


def build_launch_command(
    browser_path: str,
    data_dir: Path,
    service_url: str,
    system: Optional[str] = None,
    env: Optional[Mapping[str, str]] = None,
) -> List[str]:
    """Build the isolated Chromium app-mode launch command."""
    sys_name = (system or platform.system()).lower()
    environ = os.environ if env is None else env

    cmd = [
        browser_path,
        f"--user-data-dir={data_dir}",
        "--new-window",
        f"--app={service_url}",
        "--no-first-run",
        "--no-default-browser-check",
    ]

    # On Linux Wayland sessions with XWayland available, using X11 avoids
    # known Chromium window-freeze / input-lag issues in app mode.
    if sys_name == "linux" and is_wayland_session(environ) and environ.get("DISPLAY"):
        cmd.append("--ozone-platform=x11")

    return cmd


def _is_within_directory(target: Path, parent: Path) -> bool:
    """Return True if *target* resolves strictly inside *parent*."""
    try:
        resolved_target = target.resolve()
        resolved_parent = parent.resolve()
        return resolved_target != resolved_parent and resolved_parent in resolved_target.parents
    except OSError:
        return False


class ProfileManager:
    """Manages MultiChat profiles, configuration, processes, and maintenance."""

    def __init__(
        self,
        root_dir: Optional[Path] = None,
        popen_fn: Callable[..., subprocess.Popen] = subprocess.Popen,
    ) -> None:
        self.root_dir: Path = Path(root_dir) if root_dir is not None else default_profiles_root()
        self.config_path: Path = self.root_dir / CONFIG_FILENAME
        self.scratchpad_path: Path = self.root_dir / SCRATCHPAD_FILENAME
        self._popen_fn = popen_fn
        self._processes: Dict[int, List[subprocess.Popen]] = {}
        self.config: AppConfig = self.load_config()

    def ensure_root(self) -> None:
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def load_config(self) -> AppConfig:
        """Load config.json safely; fall back to defaults if missing or corrupt."""
        if not self.config_path.exists():
            return AppConfig.default()
        try:
            raw = json.loads(self.config_path.read_text(encoding="utf-8"))
            if isinstance(raw, Mapping):
                return AppConfig.from_dict(raw)
        except (OSError, json.JSONDecodeError, ValueError):
            pass
        return AppConfig.default()

    def save_config(self) -> None:
        """Atomically persist config.json (never stores credentials or secrets)."""
        self.ensure_root()
        atomic_write_json(self.config_path, self.config.to_dict())

    def load_scratchpad(self) -> str:
        """Load the local Notes / Prompt Scratchpad text."""
        if not self.scratchpad_path.exists():
            return ""
        try:
            return self.scratchpad_path.read_text(encoding="utf-8")
        except OSError:
            return ""

    def save_scratchpad(self, content: str) -> None:
        """Atomically save the local Notes / Prompt Scratchpad text."""
        self.ensure_root()
        atomic_write_text(self.scratchpad_path, content)

    def profile_dir(self, profile_id: int) -> Path:
        return self.root_dir / f"profile_{profile_id}"

    def profile_data_dir(self, profile_id: int) -> Path:
        return self.profile_dir(profile_id) / "browser-data"

    def get_profile(self, profile_id: int) -> Optional[Profile]:
        for profile in self.config.profiles:
            if profile.id == profile_id:
                return profile
        return None

    def sync_profile_count(self, count: int) -> List[Profile]:
        """Set the active profile count (clamped to 1..20), preserving existing labels."""
        clamped = max(MIN_PROFILES, min(MAX_PROFILES, int(count)))
        by_id: Dict[int, Profile] = {p.id: p for p in self.config.profiles}
        updated: List[Profile] = []
        for i in range(1, clamped + 1):
            if i in by_id:
                updated.append(by_id[i])
            else:
                updated.append(Profile(id=i, label=default_profile_label(i)))
        self.config.profiles = updated
        self.save_config()
        return list(updated)

    def set_profile_label(self, profile_id: int, label: str) -> str:
        """Update and persist a profile's custom label."""
        profile = self.get_profile(profile_id)
        if profile is None:
            raise KeyError(f"Profile {profile_id} not found")
        cleaned = sanitize_label(label, default_profile_label(profile_id))
        profile.label = cleaned
        self.save_config()
        return cleaned

    def set_browser_path(self, browser_path: Optional[str]) -> None:
        """Persist a user-selected browser override (or clear it with None)."""
        self.config.browser_path = browser_path.strip() if browser_path and browser_path.strip() else None
        self.save_config()

    def get_browser(self) -> Optional[BrowserInfo]:
        """Resolve the browser that will be used for launching profiles."""
        return resolve_browser(configured_path=self.config.browser_path)

    def _prune_processes(self, profile_id: Optional[int] = None) -> None:
        ids = [profile_id] if profile_id is not None else list(self._processes.keys())
        for pid in ids:
            procs = self._processes.get(pid)
            if not procs:
                continue
            alive = [proc for proc in procs if proc.poll() is None]
            if alive:
                self._processes[pid] = alive
            else:
                self._processes.pop(pid, None)

    def is_running(self, profile_id: int) -> bool:
        """Return True if any tracked browser process for *profile_id* is alive."""
        self._prune_processes(profile_id)
        return bool(self._processes.get(profile_id))

    def running_profile_ids(self) -> List[int]:
        """Return sorted IDs of profiles that currently have a live process."""
        self._prune_processes()
        return sorted(self._processes.keys())

    def cleanup_stale_locks(self, profile_id: int) -> List[str]:
        """Remove leftover Chromium Singleton* lock files when profile is stopped."""
        if self.is_running(profile_id):
            return []
        data_dir = self.profile_data_dir(profile_id)
        removed: List[str] = []
        if not data_dir.exists():
            return removed
        for name in STALE_LOCK_FILES:
            lock_path = data_dir / name
            if lock_path.exists() or lock_path.is_symlink():
                try:
                    lock_path.unlink()
                    removed.append(name)
                except OSError:
                    pass
        return removed

    def launch(self, profile_id: int, service: str) -> LaunchResult:
        """Launch Claude.ai or ChatGPT.com in an isolated window for *profile_id*."""
        service_key = service.strip().lower()
        if service_key not in SERVICES:
            return LaunchResult(ok=False, message=f"Unknown service: {service}")

        profile = self.get_profile(profile_id)
        if profile is None:
            return LaunchResult(ok=False, message=f"Profile {profile_id} does not exist.")

        browser = self.get_browser()
        if browser is None:
            return LaunchResult(
                ok=False,
                message=(
                    "No supported Chromium browser found. Please install Google Chrome, "
                    "Brave, Chromium, or Microsoft Edge, or choose a browser manually."
                ),
            )

        data_dir = self.profile_data_dir(profile_id)
        try:
            data_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return LaunchResult(ok=False, message=f"Could not prepare profile folder: {exc}")

        if not self.is_running(profile_id):
            self.cleanup_stale_locks(profile_id)

        service_name, service_url = SERVICES[service_key]
        cmd = build_launch_command(browser.path, data_dir, service_url)

        popen_kwargs: Dict[str, object] = {
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if platform.system().lower() == "windows":
            popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        else:
            popen_kwargs["start_new_session"] = True

        try:
            proc = self._popen_fn(cmd, **popen_kwargs)
        except OSError as exc:
            return LaunchResult(
                ok=False,
                message=f"Could not start {service_name} for '{profile.label}': {exc}",
            )

        self._processes.setdefault(profile_id, []).append(proc)
        return LaunchResult(
            ok=True,
            message=f"Opened {service_name} for {profile.label}.",
            pid=getattr(proc, "pid", None),
        )

    def _terminate_process(self, proc: subprocess.Popen, timeout: float) -> None:
        if proc.poll() is not None:
            return
        sys_name = platform.system().lower()
        try:
            if sys_name != "windows" and hasattr(os, "killpg") and hasattr(os, "getpgid"):
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                except (ProcessLookupError, PermissionError, OSError):
                    proc.terminate()
            else:
                proc.terminate()
        except OSError:
            return

        try:
            proc.wait(timeout=timeout)
            return
        except subprocess.TimeoutExpired:
            pass
        except OSError:
            return

        try:
            if sys_name != "windows" and hasattr(os, "killpg") and hasattr(os, "getpgid"):
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except (ProcessLookupError, PermissionError, OSError):
                    proc.kill()
            else:
                proc.kill()
            proc.wait(timeout=2.0)
        except (OSError, subprocess.TimeoutExpired):
            pass

    def stop_profile(self, profile_id: int, timeout: float = 4.0) -> bool:
        """Gracefully terminate all browser processes for *profile_id*."""
        self._prune_processes(profile_id)
        procs = self._processes.pop(profile_id, [])
        if not procs:
            return False
        for proc in procs:
            self._terminate_process(proc, timeout=timeout)
        self.cleanup_stale_locks(profile_id)
        return True

    def stop_all(self, timeout: float = 4.0) -> int:
        """Gracefully stop all running profiles. Returns count of profiles stopped."""
        running = self.running_profile_ids()
        stopped = 0
        for profile_id in running:
            if self.stop_profile(profile_id, timeout=timeout):
                stopped += 1
        return stopped

    def clear_cache(self, profile_id: int) -> int:
        """Delete only browser cache directories for *profile_id*, keeping logins intact.

        Raises RuntimeError if the profile is currently running.
        """
        if self.is_running(profile_id):
            raise RuntimeError("Stop this profile before clearing its cache.")

        data_dir = self.profile_data_dir(profile_id)
        if not data_dir.exists():
            return 0

        removed = 0
        for rel in CACHE_RELATIVE_DIRS:
            target = data_dir / rel
            if target.exists() and _is_within_directory(target, data_dir):
                shutil.rmtree(target, ignore_errors=True)
                removed += 1
        return removed

    def reset_profile(self, profile_id: int) -> bool:
        """Delete all saved browser data (logins, cookies, cache) for *profile_id* only.

        Never touches other profiles. Raises RuntimeError if the profile is running.
        """
        if self.is_running(profile_id):
            raise RuntimeError("Stop this profile before resetting it.")

        target = self.profile_dir(profile_id)
        if not target.exists():
            return False
        if not _is_within_directory(target, self.root_dir):
            raise ValueError("Refusing to remove a path outside the profiles root directory.")

        shutil.rmtree(target)
        return True
