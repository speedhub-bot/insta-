# Instagram Cookie Login - Telegram Bot

A simple Telegram bot that verifies Instagram session cookies and reports if login is successful.

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Create a Telegram Bot

1. Message [@BotFather](https://t.me/BotFather) on Telegram
2. Send `/newbot` and follow the instructions
3. Copy the bot token

### 3. Set environment variable

```bash
export BOT_TOKEN="your-telegram-bot-token-here"
```

### 4. Run the bot

```bash
python bot.py
```

## Usage

1. Start the bot with `/start`
2. Use `/login` to begin the login check
3. Send your Instagram `sessionid` cookie value
4. Bot will respond with **SUCCESS** (+ your username) or **FAILED**

## How to get your sessionid

1. Open Instagram in your browser (make sure you're logged in)
2. Open Developer Tools (F12)
3. Go to **Application** > **Cookies** > `https://www.instagram.com`
4. Find the cookie named `sessionid`
5. Copy its **value**

## Notes

- Your cookie is **NOT stored** anywhere by this bot
- Sessions expire over time - if login fails, get a fresh cookie
- This bot uses [instaloader](https://github.com/instaloader/instaloader) under the hood
