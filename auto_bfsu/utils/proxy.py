import time
import urllib.request
import requests
from ..config import Config

def detect_system_proxy() -> dict:
    """
    Detects Windows system proxy using urllib.request.getproxies().
    Returns e.g. {'http': 'http://127.0.0.1:10808', 'https': 'http://127.0.0.1:10808'} or {}.
    """
    try:
        proxies = urllib.request.getproxies()
        return proxies if isinstance(proxies, dict) else {}
    except Exception as e:
        print(f"[Proxy] Error detecting system proxy: {e}")
        return {}

def get_detected_system_proxy_url() -> str:
    """
    Returns the first valid detected system proxy URL string, e.g. 'http://127.0.0.1:10808', or ''.
    """
    proxies = detect_system_proxy()
    url = proxies.get("https") or proxies.get("http") or ""
    return url.strip()

def is_proxy_enabled_for(module: str) -> bool:
    """
    Determines whether proxy routing is active for the specified module.
    module: 'campus' (CAS / BB / CS / SIS) | 'llm' (AI Summary & Test) | 'update' (GitHub Releases)
    """
    mode = getattr(Config, "PROXY_MODE", "smart").lower()
    if mode in ("direct", "none", "off", "直连"):
        return False
    elif mode in ("system", "all", "global", "全局代理", "全局"):
        return True
    elif mode in ("smart", "intelligent", "智能", "智能分流"):
        # Campus intranet MUST stay direct to avoid being blocked by school firewall
        if module == "campus":
            return False
        # External cloud services (LLM, GitHub) use proxy
        return True
    elif mode in ("custom", "自定义", "自定义分流"):
        if module == "campus":
            return bool(getattr(Config, "PROXY_CAMPUS", False))
        elif module == "llm":
            return bool(getattr(Config, "PROXY_LLM", True))
        elif module == "update":
            return bool(getattr(Config, "PROXY_UPDATE", True))
    return False

def get_effective_proxy_url() -> str:
    """
    Returns the effective proxy URL:
    1. Returns CUSTOM_PROXY_URL if explicitly configured.
    2. Otherwise falls back to the auto-detected system proxy.
    """
    custom = getattr(Config, "CUSTOM_PROXY_URL", "").strip()
    if custom:
        if not (custom.startswith("http://") or custom.startswith("https://") or custom.startswith("socks5://")):
            custom = f"http://{custom}"
        return custom
    return get_detected_system_proxy_url()

def get_proxies_for_module(module: str) -> dict:
    """
    Returns the proxies mapping to be passed to requests.get/post:
    - If proxy is enabled: {'http': url, 'https': url} (or {} if using default system proxy)
    - If proxy is disabled: {'http': None, 'https': None} (forces direct connection, bypassing system proxy completely)
    """
    if is_proxy_enabled_for(module):
        url = get_effective_proxy_url()
        if url:
            return {"http": url, "https": url}
        return {}
    else:
        # Explicit None forces requests/urllib3 to bypass system proxies
        return {"http": None, "https": None}

def configure_session(session: requests.Session, module: str) -> requests.Session:
    """
    Configures a requests.Session instance according to the routing rules for the given module.
    """
    if is_proxy_enabled_for(module):
        session.trust_env = True
        url = get_effective_proxy_url()
        if url:
            session.proxies.update({"http": url, "https": url})
        else:
            session.proxies.pop("http", None)
            session.proxies.pop("https", None)
    else:
        # Force direct: ignore system env proxies and explicitly clear
        session.trust_env = False
        session.proxies.update({"http": None, "https": None})
    return session

def test_proxy_connection(proxy_url: str = None) -> tuple[bool, str]:
    """
    Tests proxy connectivity using a lightweight query to GitHub API.
    Returns (success: bool, message: str).
    """
    if proxy_url is None:
        proxy_url = get_effective_proxy_url()

    proxies = {}
    if proxy_url:
        proxy_url = proxy_url.strip()
        if not (proxy_url.startswith("http://") or proxy_url.startswith("https://") or proxy_url.startswith("socks5://")):
            proxy_url = f"http://{proxy_url}"
        proxies = {"http": proxy_url, "https": proxy_url}

    target_url = "https://api.github.com"
    headers = {"User-Agent": "AutoBFSU-ProxyCheck"}

    start_time = time.time()
    try:
        resp = requests.get(target_url, headers=headers, proxies=proxies, timeout=8)
        latency_ms = int((time.time() - start_time) * 1000)
        proxy_desc = proxy_url if proxy_url else "系统默认代理/直连"
        if resp.status_code in (200, 403):  # 403 may happen if rate limited, but connection succeeded
            return True, f"代理连通正常！(代理: {proxy_desc}，耗时 {latency_ms}ms)"
        else:
            return True, f"代理连接成功 (HTTP {resp.status_code}，耗时 {latency_ms}ms)"
    except requests.exceptions.Timeout:
        return False, "代理连接超时 (超过 8 秒无响应，请检查代理端口或节点状态)"
    except requests.exceptions.ProxyError as pe:
        return False, f"代理服务器连接拒绝 (请确认代理客户端已启动并监听正确端口: {pe})"
    except requests.exceptions.SSLError as se:
        return False, f"SSL 握手中断或连接重置 (耗时 {int((time.time()-start_time)*1000)}ms: {se})"
    except requests.exceptions.ConnectionError as ce:
        return False, f"无法连接至代理或目标服务器 ({ce})"
    except Exception as e:
        return False, f"测试异常: {e}"
