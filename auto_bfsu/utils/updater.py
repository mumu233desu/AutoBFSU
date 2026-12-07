import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Callable, Optional
import requests
from ..config import Config
from .ed25519 import verify_b64

# Built-in public GitHub file-proxy mirrors (used only as fallback when direct GitHub fails).
# All downloaded manifests/archives fetched through third-party proxies are strictly verified
# via Ed25519 signature (when UPDATE_PUBLIC_KEY is set) and SHA-256 checksum.
DEFAULT_GITHUB_PROXIES = [
    "https://gh-proxy.com/",
    "https://ghfast.top/",
    "https://ghproxy.net/",
    "https://mirror.ghproxy.com/",
]

PRESERVED_USER_FILES = (
    ".env",
    "history_cache.json",
    ".update_cache.json",
    "session.json",
    "auto_bfsu.log",
)

WINDOWS_ASSET_NAME = "AutoBFSU-windows-x64.zip"


def parse_version(v: str) -> tuple[int, ...]:
    """
    Parses a version string like 'v1.2.3' or '1.0.0-hotfix' into a numeric tuple (1, 2, 3).
    """
    if not v:
        return (0,)
    v = v.lstrip("vV").strip()
    parts = []
    for x in re.split(r"[.\-_]", v):
        if x.isdigit():
            parts.append(int(x))
        else:
            break
    return tuple(parts) or (0,)


def compare_versions(v1: str, v2: str) -> int:
    """
    Compares two version strings.
    Returns:
       1 if v1 > v2
      -1 if v1 < v2
       0 if v1 == v2
    """
    t1 = parse_version(v1)
    t2 = parse_version(v2)
    max_len = max(len(t1), len(t2))
    t1_padded = t1 + (0,) * (max_len - len(t1))
    t2_padded = t2 + (0,) * (max_len - len(t2))
    if t1_padded > t2_padded:
        return 1
    elif t1_padded < t2_padded:
        return -1
    return 0


def get_cache_file() -> Path:
    return Config.BASE_DIR / ".update_cache.json"


def load_update_cache() -> dict:
    p = get_cache_file()
    if p.exists():
        try:
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except Exception:
            pass
    return {}


def save_update_cache(data: dict):
    p = get_cache_file()
    try:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"[Updater] Error saving update cache: {e}")


def should_check_update(interval_mode: str = None) -> bool:
    """
    Evaluates whether an update check should be performed based on interval_mode.
    Modes: 'never', 'startup', 'daily', 'weekly'.
    """
    if interval_mode is None:
        interval_mode = getattr(Config, "UPDATE_CHECK_INTERVAL", "weekly").lower()

    if interval_mode in ("never", "none", "false", "off", "从不"):
        return False
    if interval_mode in ("startup", "每次启动时"):
        return True

    cache = load_update_cache()
    last_check = cache.get("last_check_timestamp", 0)
    now = time.time()

    if interval_mode in ("daily", "每天一次", "每天"):
        return (now - last_check) >= 86400  # 24 hours
    elif interval_mode in ("weekly", "每周一次", "每周一次 (推荐)", "每周"):
        return (now - last_check) >= 604800  # 7 days
    return (now - last_check) >= 604800


def record_update_check(latest_tag: str = "", success: bool = True, track_failure: bool = True) -> tuple[int, bool]:
    """
    Updates .update_cache.json after an update check.
    Returns (consecutive_failures, should_alert_failure).
    """
    cache = load_update_cache()
    now = int(time.time())
    cache["last_check_timestamp"] = now

    if success:
        cache["consecutive_failures"] = 0
        cache["last_failure_alert_count"] = 0
        if latest_tag:
            cache["latest_seen_version"] = latest_tag
        save_update_cache(cache)
        return 0, False

    if not track_failure:
        save_update_cache(cache)
        return int(cache.get("consecutive_failures", 0)), False

    failures = int(cache.get("consecutive_failures", 0)) + 1
    cache["consecutive_failures"] = failures

    threshold = max(1, int(getattr(Config, "UPDATE_FAILURE_ALERT_THRESHOLD", 3)))
    last_alerted = int(cache.get("last_failure_alert_count", 0))
    should_alert = (failures >= threshold) and ((failures - last_alerted) >= threshold or last_alerted == 0)
    if should_alert:
        cache["last_failure_alert_count"] = failures

    save_update_cache(cache)
    return failures, should_alert


def _normalize_proxy_prefix(prefix: str) -> str:
    prefix = (prefix or "").strip()
    if not prefix:
        return ""
    if not prefix.startswith(("http://", "https://")):
        prefix = "https://" + prefix
    if not prefix.endswith("/"):
        prefix += "/"
    return prefix


def get_github_proxy_candidates() -> list[tuple[str, str]]:
    """
    Returns ordered list of (label, prefix) download/manifest sources:
      1. ("GitHub 官方直连/本地代理", "")
      2. Optional user custom GitHub mirror prefix (if configured)
      3. Built-in public GitHub proxy pool (if ENABLE_GITHUB_PROXY is True)
    """
    candidates: list[tuple[str, str]] = [("GitHub 官方", "")]
    seen = {""}

    if getattr(Config, "ENABLE_GITHUB_PROXY", True):
        custom = _normalize_proxy_prefix(getattr(Config, "GITHUB_PROXY_URL", ""))
        if custom and custom not in seen:
            candidates.append(("自定义镜像", custom))
            seen.add(custom)
        for p in DEFAULT_GITHUB_PROXIES:
            norm = _normalize_proxy_prefix(p)
            if norm and norm not in seen:
                host = norm.split("//", 1)[-1].rstrip("/")
                candidates.append((f"镜像 {host}", norm))
                seen.add(norm)
    return candidates


def _build_proxied_url(github_url: str, proxy_prefix: str) -> str:
    if not proxy_prefix:
        return github_url
    return f"{proxy_prefix}{github_url}"


def _get_requests_proxies_for_source(proxy_prefix: str) -> dict:
    """
    For direct GitHub, honor the user's configured 'update' proxy routing (local VPN/system proxy).
    For third-party GitHub mirror proxies, connect directly without local VPN proxy so campus
    network users without a VPN (or with a broken local proxy) can still reach domestic mirrors.
    """
    if not proxy_prefix:
        from .proxy import get_proxies_for_module
        return get_proxies_for_module("update")
    return {"http": None, "https": None}


def _has_configured_public_key() -> bool:
    pub = (getattr(Config, "UPDATE_PUBLIC_KEY", "") or "").strip()
    return bool(pub) and len(pub) >= 40


def _fetch_signed_manifest(repo: str, proxy_prefix: str, label: str, timeout: int = 8) -> tuple[Optional[dict], bool, str]:
    """
    Fetches release-manifest.json (and verifies release-manifest.json.sig if UPDATE_PUBLIC_KEY is set).
    Returns (manifest_dict_or_None, is_signature_verified, error_reason).
    """
    base_url = f"https://github.com/{repo}/releases/latest/download"
    manifest_url = _build_proxied_url(f"{base_url}/release-manifest.json", proxy_prefix)
    sig_url = _build_proxied_url(f"{base_url}/release-manifest.json.sig", proxy_prefix)
    headers = {"User-Agent": "AutoBFSU-Updater"}
    req_proxies = _get_requests_proxies_for_source(proxy_prefix)

    try:
        resp = requests.get(manifest_url, headers=headers, timeout=timeout, proxies=req_proxies)
    except Exception as e:
        return None, False, f"{label} 连接失败: {e}"

    if resp.status_code == 404:
        return None, False, "404_NO_MANIFEST"
    if resp.status_code != 200:
        return None, False, f"{label} HTTP {resp.status_code}"

    raw_bytes = resp.content
    verified = False

    if _has_configured_public_key():
        pub_b64 = getattr(Config, "UPDATE_PUBLIC_KEY", "").strip()
        try:
            sig_resp = requests.get(sig_url, headers=headers, timeout=timeout, proxies=req_proxies)
            if sig_resp.status_code != 200:
                return None, False, f"{label} 缺少签名文件 (HTTP {sig_resp.status_code})"
            if not verify_b64(pub_b64, raw_bytes, sig_resp.text):
                print(f"[Updater] [Security] Rejected tampered manifest from {label}!")
                return None, False, f"{label} 签名校验失败，已拒绝可疑响应"
            verified = True
        except Exception as e:
            return None, False, f"{label} 获取签名失败: {e}"

    try:
        data = json.loads(raw_bytes.decode("utf-8"))
        if not isinstance(data, dict):
            return None, False, f"{label} 清单格式非法"
        if data.get("repo") != repo or not data.get("version"):
            return None, False, f"{label} 清单仓库或版本字段不匹配"
        return data, verified, ""
    except Exception as e:
        return None, False, f"{label} 解析清单失败: {e}"


def _fetch_github_api_release(repo: str, timeout: int = 8) -> tuple[Optional[dict], str, int]:
    """Fallback query against official GitHub Releases API (direct / user local proxy only)."""
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    headers = {
        "User-Agent": "AutoBFSU-Updater",
        "Accept": "application/vnd.github.v3+json",
    }
    try:
        from .proxy import get_proxies_for_module
        resp = requests.get(url, headers=headers, timeout=timeout, proxies=get_proxies_for_module("update"))
        if resp.status_code == 200:
            return resp.json(), "", 200
        return None, f"HTTP {resp.status_code}", resp.status_code
    except Exception as e:
        return None, str(e), 0


def check_github_update(current_version: str = None, repo: str = None, force: bool = False) -> dict:
    """
    Checks for AutoBFSU updates using:
      1. Signed release-manifest.json across Direct GitHub -> Custom Mirror -> Built-in Proxy Pool
      2. Fallback to official GitHub Releases API (for releases published before manifest signing)
    Tracks consecutive failures in .update_cache.json for background checks.
    """
    if current_version is None:
        current_version = getattr(Config, "APP_VERSION", "1.0.0")
    if repo is None:
        repo = getattr(Config, "GITHUB_REPO", "mumu233desu/AutoBFSU")

    sources = get_github_proxy_candidates()
    errors: list[str] = []
    manifest_data = None
    manifest_verified = False
    used_source_label = ""
    used_proxy_prefix = ""
    no_manifest_on_direct = False

    # 1. Try signed release-manifest.json across direct & proxy sources
    for label, prefix in sources:
        data, verified, err = _fetch_signed_manifest(repo, prefix, label, timeout=7)
        if data is not None:
            # If public key is NOT configured yet and response came from a third-party proxy,
            # require at least basic structural validity; when public key IS configured,
            # _fetch_signed_manifest already enforced Ed25519 verification.
            manifest_data = data
            manifest_verified = verified
            used_source_label = label
            used_proxy_prefix = prefix
            break
        if err == "404_NO_MANIFEST" and prefix == "":
            no_manifest_on_direct = True
            # Direct GitHub is reachable, just no manifest asset on latest release yet
            break
        errors.append(err)

    if manifest_data is not None:
        tag_name = str(manifest_data.get("version", "")).strip()
        notes = str(manifest_data.get("notes", "")).strip()
        published_at = str(manifest_data.get("published_at", "")).strip()
        assets = manifest_data.get("assets") or {}
        win_asset = assets.get(WINDOWS_ASSET_NAME) if isinstance(assets, dict) else None

        # Always construct canonical GitHub URLs ourselves (never trust arbitrary URLs from proxies)
        html_url = f"https://github.com/{repo}/releases/tag/{tag_name}"
        asset_url = f"https://github.com/{repo}/releases/download/{tag_name}/{WINDOWS_ASSET_NAME}" if win_asset else ""
        asset_sha256 = (win_asset.get("sha256", "") if isinstance(win_asset, dict) else "").strip().lower()
        asset_size = int(win_asset.get("size", 0)) if isinstance(win_asset, dict) else 0

        has_update = compare_versions(tag_name, current_version) > 0
        record_update_check(latest_tag=tag_name, success=True)

        return {
            "ok": True,
            "has_update": has_update,
            "current_version": current_version,
            "latest_version": tag_name,
            "tag_name": tag_name,
            "release_name": tag_name,
            "release_notes": notes,
            "body": notes,
            "html_url": html_url,
            "published_at": published_at,
            "asset_name": WINDOWS_ASSET_NAME if win_asset else "",
            "asset_url": asset_url,
            "asset_sha256": asset_sha256,
            "asset_size": asset_size,
            "signature_verified": manifest_verified,
            "source_label": used_source_label,
            "preferred_proxy_prefix": used_proxy_prefix,
            "consecutive_failures": 0,
            "should_alert_failure": False,
            "message": f"发现新版本 {tag_name}！（来源: {used_source_label}）" if has_update else f"当前已是最新版本 ({current_version})",
            "status": "success" if has_update else "up_to_date",
        }

    # 2. Fallback to official GitHub Releases API (direct/local proxy)
    api_data, api_err, status_code = _fetch_github_api_release(repo, timeout=8)
    if api_data is not None:
        tag_name = str(api_data.get("tag_name", "")).strip()
        name = str(api_data.get("name", tag_name)).strip()
        body = str(api_data.get("body", "")).strip()
        published_at = str(api_data.get("published_at", "")).strip()
        html_url = f"https://github.com/{repo}/releases/tag/{tag_name}" if tag_name else f"https://github.com/{repo}/releases"

        asset_url = ""
        asset_size = 0
        expected_prefix = f"https://github.com/{repo}/releases/download/"
        for a in api_data.get("assets", []) or []:
            if a.get("name") == WINDOWS_ASSET_NAME:
                cand_url = str(a.get("browser_download_url", "")).strip()
                if cand_url.startswith(expected_prefix):
                    asset_url = cand_url
                    asset_size = int(a.get("size", 0) or 0)
                break

        has_update = compare_versions(tag_name, current_version) > 0
        record_update_check(latest_tag=tag_name, success=True)
        return {
            "ok": True,
            "has_update": has_update,
            "current_version": current_version,
            "latest_version": tag_name,
            "tag_name": tag_name,
            "release_name": name,
            "release_notes": body,
            "body": body,
            "html_url": html_url,
            "published_at": published_at,
            "asset_name": WINDOWS_ASSET_NAME if asset_url else "",
            "asset_url": asset_url,
            "asset_sha256": "",
            "asset_size": asset_size,
            "signature_verified": False,
            "source_label": "GitHub 官方 API",
            "preferred_proxy_prefix": "",
            "consecutive_failures": 0,
            "should_alert_failure": False,
            "message": f"发现新版本 {tag_name}！" if has_update else f"当前已是最新版本 ({current_version})",
            "status": "success" if has_update else "up_to_date",
        }

    if status_code == 404 or no_manifest_on_direct:
        record_update_check(success=True)
        return {
            "ok": True,
            "has_update": False,
            "current_version": current_version,
            "latest_version": current_version,
            "tag_name": current_version,
            "release_name": "",
            "release_notes": "",
            "body": "",
            "html_url": f"https://github.com/{repo}/releases",
            "published_at": "",
            "asset_name": "",
            "asset_url": "",
            "asset_sha256": "",
            "asset_size": 0,
            "signature_verified": False,
            "source_label": "GitHub 官方",
            "preferred_proxy_prefix": "",
            "consecutive_failures": 0,
            "should_alert_failure": False,
            "message": "当前已是最新版本 (GitHub 暂无新 Release 发布)",
            "status": "no_release",
        }

    # 3. All sources failed
    failures, should_alert = record_update_check(success=False, track_failure=not force)
    detail = "；".join(e for e in errors[:2] if e) or api_err
    msg = "无法连接到 GitHub 及加速镜像检查更新，请检查网络或代理设置"
    if status_code == 403:
        msg = "GitHub API 请求过于频繁（频次受限），且镜像节点均不可用，请稍后再试"

    return {
        "ok": False,
        "has_update": False,
        "current_version": current_version,
        "latest_version": "",
        "tag_name": "",
        "release_name": "",
        "release_notes": "",
        "body": "",
        "html_url": f"https://github.com/{repo}/releases",
        "published_at": "",
        "asset_name": "",
        "asset_url": "",
        "asset_sha256": "",
        "asset_size": 0,
        "signature_verified": False,
        "source_label": "",
        "preferred_proxy_prefix": "",
        "consecutive_failures": failures,
        "should_alert_failure": should_alert,
        "message": f"{msg}" + (f" ({detail})" if detail else ""),
        "status": "rate_limited" if status_code == 403 else "error",
    }


def _find_extracted_app_root(extract_dir: Path) -> Optional[Path]:
    """Locate the folder containing AutoBFSU.exe inside the extracted ZIP tree."""
    if (extract_dir / "AutoBFSU.exe").is_file():
        return extract_dir
    for child in extract_dir.iterdir():
        if child.is_dir() and (child / "AutoBFSU.exe").is_file():
            return child
    return None


def _launch_windows_replace_script(source_dir: Path, target_dir: Path, temp_root: Path) -> Path:
    """
    Generate and launch a detached Windows batch script that:
      1. Waits for the current AutoBFSU.exe process to exit.
      2. Copies all updated files into target_dir while preserving user data (.env, caches, logs).
      3. Restarts the newly updated AutoBFSU.exe.
      4. Cleans up temporary update files and deletes itself.
    """
    pid = os.getpid()
    exe_path = target_dir / "AutoBFSU.exe"
    script_path = temp_root / "apply_update.bat"

    exclude_files = " ".join(f'"{name}"' for name in PRESERVED_USER_FILES)

    # Use robocopy (built into Windows) for reliable recursive copy + file exclusion.
    # Robocopy exit codes 0-7 indicate success; >=8 indicates failure.
    script_content = f"""@echo off
chcp 65001 >nul
setlocal

set "TARGET_PID={pid}"
set "SRC_DIR={source_dir}"
set "DST_DIR={target_dir}"
set "EXE_PATH={exe_path}"
set "TEMP_ROOT={temp_root}"

rem Wait up to 20 seconds for AutoBFSU.exe to exit and release file locks
set /a COUNT=0
:wait_loop
tasklist /FI "PID eq %TARGET_PID%" 2>nul | find "%TARGET_PID%" >nul
if errorlevel 1 goto do_copy
set /a COUNT+=1
if %COUNT% GEQ 40 goto do_copy
timeout /t 1 /nobreak >nul
goto wait_loop

:do_copy
timeout /t 1 /nobreak >nul
robocopy "%SRC_DIR%" "%DST_DIR%" /E /R:5 /W:1 /XF {exclude_files} >nul 2>&1

if exist "%EXE_PATH%" (
    start "" "%EXE_PATH%"
)

rem Clean up extracted update directory
rd /s /q "%SRC_DIR%" >nul 2>&1
del /f /q "%TEMP_ROOT%\\*.zip" >nul 2>&1
(goto) 2>nul & del "%~f0"
"""
    script_path.write_text(script_content, encoding="utf-8")

    creationflags = 0x08000000 | 0x00000008  # CREATE_NO_WINDOW | DETACHED_PROCESS
    subprocess.Popen(
        ["cmd.exe", "/c", str(script_path)],
        creationflags=creationflags,
        close_fds=True,
    )
    return script_path


def download_and_apply_update(
    update_info: dict,
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> tuple[bool, str]:
    """
    Downloads AutoBFSU-windows-x64.zip with multi-proxy fallback, verifies SHA-256,
    extracts it, and launches the detached self-replacement updater script.

    progress_callback(fraction_0_to_1, status_message) is invoked during download/verify.
    Returns (success, message). When success is True, the caller should gracefully exit
    the application so the replacement script can overwrite AutoBFSU.exe and restart it.
    """
    from .autostart import is_compiled_mode

    if not sys.platform.startswith("win"):
        return False, "当前一键自动更新仅支持 Windows 编译版，请前往 GitHub Release 页面手动下载。"

    if not is_compiled_mode():
        return False, "当前正处于源码开发模式，为防止覆盖本地代码，请使用 git pull 或前往 Release 页面手动更新。"

    asset_url = (update_info.get("asset_url") or "").strip()
    expected_sha256 = (update_info.get("asset_sha256") or "").strip().lower()
    expected_size = int(update_info.get("asset_size") or 0)
    preferred_prefix = (update_info.get("preferred_proxy_prefix") or "").strip()
    repo = getattr(Config, "GITHUB_REPO", "mumu233desu/AutoBFSU")

    if not asset_url or not asset_url.startswith(f"https://github.com/{repo}/releases/download/"):
        return False, "该版本未包含可自动更新的 Windows 安装包 (AutoBFSU-windows-x64.zip)，请前往 Release 页面手动下载。"

    # Build ordered download sources (preferring the source that succeeded during check)
    candidates = get_github_proxy_candidates()
    if preferred_prefix:
        candidates.sort(key=lambda item: 0 if item[1] == preferred_prefix else 1)

    temp_root = Path(tempfile.mkdtemp(prefix="autobfsu_update_"))
    zip_path = temp_root / WINDOWS_ASSET_NAME
    extract_dir = temp_root / "extracted"
    downloaded_ok = False
    last_error = ""

    def _report(progress: float, text: str):
        if progress_callback:
            try:
                progress_callback(max(0.0, min(1.0, progress)), text)
            except Exception:
                pass

    for label, prefix in candidates:
        # Security guardrail: never download an unverified ZIP from a third-party public proxy
        if prefix and not expected_sha256:
            last_error = "该版本缺少签名校验摘要，出于安全考虑拒绝从第三方镜像下载安装包"
            print(f"[Updater] [Security] Skipping third-party proxy {label}: no verified SHA-256 available.")
            continue

        dl_url = _build_proxied_url(asset_url, prefix)
        req_proxies = _get_requests_proxies_for_source(prefix)
        _report(0.02, f"正在通过 {label} 下载更新包...")

        try:
            with requests.get(
                dl_url,
                headers={"User-Agent": "AutoBFSU-Updater"},
                proxies=req_proxies,
                stream=True,
                timeout=(10, 30),
            ) as resp:
                if resp.status_code != 200:
                    last_error = f"{label} 返回 HTTP {resp.status_code}"
                    continue

                total = int(resp.headers.get("Content-Length") or expected_size or 0)
                downloaded = 0
                hasher = hashlib.sha256()
                last_ui_ts = 0.0

                with open(zip_path, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=131072):
                        if not chunk:
                            continue
                        f.write(chunk)
                        hasher.update(chunk)
                        downloaded += len(chunk)
                        now = time.monotonic()
                        if now - last_ui_ts >= 0.12:
                            last_ui_ts = now
                            mb_done = downloaded / (1024 * 1024)
                            if total > 0:
                                mb_tot = total / (1024 * 1024)
                                frac = 0.05 + 0.80 * min(1.0, downloaded / total)
                                _report(frac, f"正在通过 {label} 下载: {mb_done:.1f} MB / {mb_tot:.1f} MB ({int(downloaded * 100 / total)}%)")
                            else:
                                _report(0.45, f"正在通过 {label} 下载: {mb_done:.1f} MB...")

                actual_sha256 = hasher.hexdigest().lower()
                if expected_sha256 and actual_sha256 != expected_sha256:
                    print(f"[Updater] [Security] SHA-256 mismatch from {label}: expected={expected_sha256}, actual={actual_sha256}")
                    last_error = f"{label} 安装包 SHA-256 校验失败，已丢弃"
                    try:
                        zip_path.unlink(missing_ok=True)
                    except Exception:
                        pass
                    continue

                downloaded_ok = True
                break
        except Exception as e:
            last_error = f"{label} 下载中断: {e}"
            try:
                zip_path.unlink(missing_ok=True)
            except Exception:
                pass
            continue

    if not downloaded_ok:
        shutil.rmtree(temp_root, ignore_errors=True)
        return False, f"下载更新包失败：{last_error or '所有下载源均不可用'}"

    try:
        _report(0.88, "正在校验并解压更新包...")
        extract_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_dir)

        app_root = _find_extracted_app_root(extract_dir)
        if not app_root:
            shutil.rmtree(temp_root, ignore_errors=True)
            return False, "更新包结构异常（未找到 AutoBFSU.exe），已中止更新以保护现有安装。"

        target_dir = Path(sys.executable).resolve().parent
        _report(0.96, "正在启动替换程序并准备重启...")
        _launch_windows_replace_script(app_root, target_dir, temp_root)
        _report(1.0, "更新准备就绪，软件即将自动重启完成升级！")
        return True, "更新包校验通过，软件即将退出并自动完成升级重启。"
    except Exception as e:
        shutil.rmtree(temp_root, ignore_errors=True)
        return False, f"解压或启动更新脚本失败: {e}"
