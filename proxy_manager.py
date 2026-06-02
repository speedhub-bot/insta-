import time
import random
import requests
import logging
from threading import Lock
from datetime import datetime
import database as db
from config import PROXY_TIMEOUT, MAX_RETRIES_PER_PROXY, ROTATE_ON_FAIL

logger = logging.getLogger(__name__)


class ProxyManager:
    """Manages proxy rotation and health checking."""

    def __init__(self):
        self._lock = Lock()
        self._current_index = 0

    def get_next_proxy(self):
        """Get next available proxy using round-robin rotation."""
        with self._lock:
            proxies = db.get_active_proxies()
            if not proxies:
                return None

            # Round-robin selection
            proxy = proxies[self._current_index % len(proxies)]
            self._current_index = (self._current_index + 1) % len(proxies)

            return proxy

    def get_random_proxy(self):
        """Get a random active proxy."""
        proxies = db.get_active_proxies()
        if not proxies:
            return None
        return random.choice(proxies)

    def format_proxy(self, proxy_row):
        """Format proxy row into requests-compatible dict."""
        if not proxy_row:
            return None

        url = proxy_row["proxy_url"]
        proxy_type = proxy_row["proxy_type"]

        # Handle different formats
        if not url.startswith(("http://", "https://", "socks")):
            url = f"{proxy_type}://{url}"

        return {
            "http": url,
            "https": url,
        }

    def check_proxy_health(self, proxy_row):
        """Check if a proxy is working."""
        proxies = self.format_proxy(proxy_row)
        if not proxies:
            return False, 0

        try:
            start = time.time()
            response = requests.get(
                "https://www.instagram.com/",
                proxies=proxies,
                timeout=PROXY_TIMEOUT,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
            )
            elapsed = time.time() - start

            if response.status_code == 200:
                db.update_proxy_usage(proxy_row["id"], success=True)
                return True, elapsed
            else:
                db.update_proxy_usage(proxy_row["id"], success=False)
                return False, elapsed

        except Exception as e:
            logger.warning(f"Proxy {proxy_row['proxy_url']} failed: {e}")
            db.update_proxy_usage(proxy_row["id"], success=False)
            return False, 0

    def check_all_proxies(self):
        """Health check all proxies. Returns stats."""
        proxies = db.get_all_proxies()
        results = {"alive": 0, "dead": 0, "total": len(proxies)}

        for proxy in proxies:
            alive, _ = self.check_proxy_health(proxy)
            if alive:
                results["alive"] += 1
            else:
                results["dead"] += 1

        return results

    def get_session_with_proxy(self, proxy_row=None):
        """Create a requests session with proxy configured."""
        session = requests.Session()
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
        })

        if proxy_row is None:
            proxy_row = self.get_next_proxy()

        if proxy_row:
            proxies = self.format_proxy(proxy_row)
            session.proxies.update(proxies)

        return session, proxy_row


# Global instance
proxy_manager = ProxyManager()
