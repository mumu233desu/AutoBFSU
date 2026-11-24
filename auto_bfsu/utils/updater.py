import json
import re
import time
from pathlib import Path
import requests
from ..config import Config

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
                return json.load(f)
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
        interval_mode = getattr(Config, 'UPDATE_CHECK_INTERVAL', 'weekly').lower()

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

def record_update_check(latest_tag: str = ""):
    cache = load_update_cache()
    cache["last_check_timestamp"] = int(time.time())
    if latest_tag:
        cache["latest_seen_version"] = latest_tag
    save_update_cache(cache)

def check_github_update(current_version: str = None, repo: str = None, force: bool = False) -> dict:
    """
    Checks GitHub Releases API for updates.
    Returns:
    {
        "ok": bool,
        "has_update": bool,
        "current_version": str,
        "latest_version": str,
        "tag_name": str,
        "release_name": str,
        "release_notes": str,
        "body": str,
        "html_url": str,
        "published_at": str,
        "message": str,
        "status": "success" | "up_to_date" | "no_release" | "rate_limited" | "error"
    }
    """
    if current_version is None:
        current_version = getattr(Config, 'APP_VERSION', '1.0.0')
    if repo is None:
        repo = getattr(Config, 'GITHUB_REPO', 'mumu233desu/AutoBFSU')

    url = f"https://api.github.com/repos/{repo}/releases/latest"
    headers = {
        "User-Agent": "AutoBFSU-Updater",
        "Accept": "application/vnd.github.v3+json"
    }

    try:
        from .proxy import get_proxies_for_module
        update_proxies = get_proxies_for_module("update")
        resp = requests.get(url, headers=headers, timeout=8, proxies=update_proxies)
        record_update_check()

        if resp.status_code == 200:
            data = resp.json()
            tag_name = data.get("tag_name", "").strip()
            name = data.get("name", tag_name)
            body = data.get("body", "").strip()
            html_url = data.get("html_url", f"https://github.com/{repo}/releases")
            published_at = data.get("published_at", "")

            has_update = compare_versions(tag_name, current_version) > 0
            if has_update:
                return {
                    "ok": True,
                    "has_update": True,
                    "current_version": current_version,
                    "latest_version": tag_name,
                    "tag_name": tag_name,
                    "release_name": name,
                    "release_notes": body,
                    "body": body,
                    "html_url": html_url,
                    "published_at": published_at,
                    "message": f"发现新版本 {tag_name}！",
                    "status": "success"
                }
            else:
                return {
                    "ok": True,
                    "has_update": False,
                    "current_version": current_version,
                    "latest_version": tag_name,
                    "tag_name": tag_name,
                    "release_name": name,
                    "release_notes": body,
                    "body": body,
                    "html_url": html_url,
                    "published_at": published_at,
                    "message": f"当前已是最新版本 ({current_version})",
                    "status": "up_to_date"
                }

        elif resp.status_code == 404:
            # No release published yet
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
                "message": "当前已是最新版本 (GitHub 暂无新 Release 发布)",
                "status": "no_release"
            }

        elif resp.status_code == 403:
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
                "message": "GitHub API 请求过于频繁（频次受限），请稍后再试",
                "status": "rate_limited"
            }

        else:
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
                "message": f"检查更新失败 (HTTP {resp.status_code})",
                "status": "error"
            }

    except requests.exceptions.Timeout:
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
            "message": "连接 GitHub 超时，请检查网络或代理",
            "status": "error"
        }
    except Exception as e:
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
            "message": f"检查更新异常: {e}",
            "status": "error"
        }
