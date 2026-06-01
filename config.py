import os

# Bot Configuration
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()]

# Database
DB_PATH = "data/bot.db"

# Proxy Settings
PROXY_TIMEOUT = 10  # seconds
PROXY_HEALTH_CHECK_INTERVAL = 300  # 5 minutes
MAX_RETRIES_PER_PROXY = 3
ROTATE_ON_FAIL = True

# Instagram Settings
INSTAGRAM_REQUEST_DELAY = 2  # seconds between requests
MAX_COOKIES_PER_FILE = 500

# File upload
ALLOWED_EXTENSIONS = [".txt", ".zip"]
UPLOAD_DIR = "data/uploads"
