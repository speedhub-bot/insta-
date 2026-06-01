# Instagram Cookie Checker - Telegram Bot

Advanced Telegram bot that verifies Instagram session cookies through rotating proxies. Features admin panel, user management, dashboard, and file upload support.

## Features

- **Cookie Upload**: Upload `.txt` or `.zip` files with session cookies
- **Paste Support**: Paste cookies directly in chat
- **Proxy Rotation**: All requests go through rotating proxies to protect your IP
- **Admin Panel**: Full control panel with inline buttons
- **User Management**: Ban/unban users, view all users
- **Dashboard**: Live stats for cookies, proxies, and users
- **Proxy Health Check**: Auto-disable dead proxies, health check all at once
- **Broadcast**: Send messages to all bot users
- **Logging**: All checks are logged for audit

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Set environment variables

```bash
export BOT_TOKEN="your-telegram-bot-token"
export ADMIN_IDS="123456789,987654321"  # comma-separated admin Telegram IDs
```

### 3. Run

```bash
python bot.py
```

## Commands

### User Commands
| Command | Description |
|---------|-------------|
| `/start` | Main menu with buttons |
| `/dashboard` | View stats |
| `/mycookies` | View your checked cookies |

### Admin Commands
| Command | Description |
|---------|-------------|
| `/addproxy url1 url2` | Add proxies |
| `/ban user_id` | Ban a user |
| `/unban user_id` | Unban a user |
| `/broadcast message` | Message all users |

## Cookie File Formats

The bot accepts these formats in `.txt` files:

```
# One sessionid per line:
64324329524%3AfGcVoL...

# Key:value format:
username:64324329524%3AfGcVoL...

# sessionid= format:
sessionid=64324329524%3AfGcVoL...
```

## Proxy Formats

```
# HTTP
http://ip:port
http://user:pass@ip:port

# SOCKS5
socks5://ip:port
socks5://user:pass@ip:port

# Plain (defaults to HTTP)
ip:port
```

Upload a `.txt` file with caption "proxy" to bulk-add proxies.

## Proxy Rotation

- Round-robin rotation across all active proxies
- Auto-disable after 5 consecutive failures
- Health check all proxies from admin panel
- Each cookie check uses a different proxy

## Architecture

```
bot.py           - Main bot logic, handlers, inline menus
proxy_manager.py - Proxy rotation, health checking
database.py      - SQLite storage for users/cookies/proxies/logs
config.py        - Configuration and environment variables
data/bot.db      - SQLite database (auto-created)
```

## Security

- Your IP is never used for Instagram requests
- Cookies are stored locally in SQLite (not shared)
- Proxies rotate automatically per request
- Dead proxies are auto-disabled
