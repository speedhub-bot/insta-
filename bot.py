import os
import io
import re
import time
import zipfile
import asyncio
import logging
from datetime import datetime

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    filters, ContextTypes, ConversationHandler
)

import database as db
from proxy_manager import proxy_manager
from config import BOT_TOKEN, ADMIN_IDS, INSTAGRAM_REQUEST_DELAY, UPLOAD_DIR

# Logging
logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# States
WAITING_COOKIE = 1
WAITING_PROXY = 2
ADMIN_BROADCAST = 3



# ========== HELPERS ==========

def is_admin(user_id):
    return user_id in ADMIN_IDS


def extract_cookies_from_text(text):
    """Extract session IDs from text content."""
    cookies = []
    for line in text.strip().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        # Support formats: just sessionid, or key:value, or key=value
        if "sessionid" in line.lower():
            match = re.search(r'sessionid[=:]\s*([^\s;,]+)', line, re.IGNORECASE)
            if match:
                cookies.append(match.group(1))
        elif len(line) > 20 and ":" not in line and "=" not in line:
            # Assume raw session ID
            cookies.append(line)
        elif ":" in line:
            parts = line.split(":", 1)
            if len(parts) == 2 and len(parts[1].strip()) > 20:
                cookies.append(parts[1].strip())
    return cookies



def check_instagram_cookie(session_id, proxy_row=None):
    """Check if an Instagram session cookie is valid using proxy."""
    import requests

    session, used_proxy = proxy_manager.get_session_with_proxy(proxy_row)
    session.cookies.set("sessionid", session_id, domain=".instagram.com", path="/")

    try:
        resp = session.get(
            "https://www.instagram.com/accounts/edit/",
            allow_redirects=False,
            timeout=15
        )

        if resp.status_code == 200:
            # Try to extract username
            username = None
            match = re.search(r'"username":\s*"([^"]+)"', resp.text)
            if match:
                username = match.group(1)
            return True, username, used_proxy
        else:
            return False, None, used_proxy

    except Exception as e:
        logger.warning(f"Cookie check failed: {e}")
        if used_proxy:
            db.update_proxy_usage(used_proxy["id"], success=False)
        return False, None, used_proxy



# ========== COMMAND HANDLERS ==========

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Welcome message with main menu."""
    user = update.effective_user
    db.add_user(user.id, user.username, user.first_name)

    if db.is_banned(user.id):
        await update.message.reply_text("You are banned from using this bot.")
        return

    keyboard = [
        [InlineKeyboardButton("Upload Cookies", callback_data="upload_cookies"),
         InlineKeyboardButton("My Cookies", callback_data="my_cookies")],
        [InlineKeyboardButton("Dashboard", callback_data="dashboard"),
         InlineKeyboardButton("Help", callback_data="help")],
    ]

    if is_admin(user.id):
        keyboard.append([
            InlineKeyboardButton("Admin Panel", callback_data="admin_panel")
        ])

    await update.message.reply_text(
        f"Welcome {user.first_name}!\n\n"
        "I check Instagram session cookies via proxies to keep your IP safe.\n\n"
        "Upload a .txt or .zip file with cookies, or paste them directly.",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )



async def dashboard(update: Update, context: ContextTypes.DEFAULT_TYPE, from_callback=False):
    """Show dashboard stats."""
    cookie_stats = db.get_cookie_stats()
    proxy_stats = db.get_proxy_stats()
    user_count = db.get_user_count()

    text = (
        "📊 **DASHBOARD**\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "🍪 **Cookies:**\n"
        f"   Total: `{cookie_stats['total']}`\n"
        f"   ✅ Valid: `{cookie_stats['valid']}`\n"
        f"   ❌ Invalid: `{cookie_stats['invalid']}`\n"
        f"   ⏳ Unchecked: `{cookie_stats['unchecked']}`\n\n"
        "🌐 **Proxies:**\n"
        f"   Total: `{proxy_stats['total']}`\n"
        f"   🟢 Active: `{proxy_stats['active']}`\n"
        f"   🔴 Dead: `{proxy_stats['dead']}`\n\n"
        "👥 **Users:** `{}`\n"
        "━━━━━━━━━━━━━━━━━━━━"
    ).format(user_count)

    keyboard = [[InlineKeyboardButton("🔄 Refresh", callback_data="dashboard"),
                 InlineKeyboardButton("🔙 Back", callback_data="back_main")]]

    if from_callback:
        await update.callback_query.edit_message_text(
            text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard)
        )
    else:
        await update.message.reply_text(
            text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard)
        )



async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin panel menu."""
    query = update.callback_query
    user_id = query.from_user.id

    if not is_admin(user_id):
        await query.answer("Not authorized!", show_alert=True)
        return

    keyboard = [
        [InlineKeyboardButton("👥 Users", callback_data="admin_users"),
         InlineKeyboardButton("🌐 Proxies", callback_data="admin_proxies")],
        [InlineKeyboardButton("🍪 All Cookies", callback_data="admin_cookies"),
         InlineKeyboardButton("📋 Logs", callback_data="admin_logs")],
        [InlineKeyboardButton("➕ Add Proxy", callback_data="admin_add_proxy"),
         InlineKeyboardButton("🔍 Check Proxies", callback_data="admin_check_proxies")],
        [InlineKeyboardButton("📢 Broadcast", callback_data="admin_broadcast"),
         InlineKeyboardButton("🔙 Back", callback_data="back_main")],
    ]

    await query.edit_message_text(
        "⚙️ **ADMIN PANEL**\n━━━━━━━━━━━━━━━━━━━━\n\nSelect an option:",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )



async def admin_users_view(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """View all users."""
    query = update.callback_query
    users = db.get_all_users()

    if not users:
        await query.edit_message_text("No users yet.", reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("🔙 Back", callback_data="admin_panel")]]
        ))
        return

    text = "👥 **USERS**\n━━━━━━━━━━━━━━━━━━━━\n\n"
    for u in users[:20]:
        status = "🚫" if u["is_banned"] else "✅"
        admin_badge = " 👑" if u["is_admin"] else ""
        text += f"{status} `{u['user_id']}` - @{u['username'] or 'N/A'}{admin_badge}\n"

    if len(users) > 20:
        text += f"\n... and {len(users) - 20} more"

    keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="admin_panel")]]
    await query.edit_message_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))


async def admin_proxies_view(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """View all proxies."""
    query = update.callback_query
    proxies = db.get_all_proxies()

    if not proxies:
        await query.edit_message_text(
            "No proxies added yet.\n\nUse /addproxy to add proxies.",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("➕ Add", callback_data="admin_add_proxy"),
                  InlineKeyboardButton("🔙 Back", callback_data="admin_panel")]]
            )
        )
        return

    text = "🌐 **PROXIES**\n━━━━━━━━━━━━━━━━━━━━\n\n"
    for p in proxies[:15]:
        status = "🟢" if p["is_active"] else "🔴"
        text += f"{status} `{p['proxy_url'][:40]}` | Fails: {p['fail_count']}\n"

    if len(proxies) > 15:
        text += f"\n... and {len(proxies) - 15} more"

    keyboard = [
        [InlineKeyboardButton("➕ Add", callback_data="admin_add_proxy"),
         InlineKeyboardButton("🔍 Check All", callback_data="admin_check_proxies")],
        [InlineKeyboardButton("🔙 Back", callback_data="admin_panel")]
    ]
    await query.edit_message_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))



async def admin_cookies_view(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """View all cookies stats."""
    query = update.callback_query
    cookies = db.get_all_cookies()
    stats = db.get_cookie_stats()

    text = (
        "🍪 **ALL COOKIES**\n━━━━━━━━━━━━━━━━━━━━\n\n"
        f"Total: {stats['total']} | ✅ {stats['valid']} | ❌ {stats['invalid']} | ⏳ {stats['unchecked']}\n\n"
    )

    for c in cookies[:15]:
        st = "✅" if c["status"] == "valid" else ("❌" if c["status"] == "invalid" else "⏳")
        ig_user = c["username_ig"] or "unknown"
        text += f"{st} `{c['session_id'][:15]}...` → @{ig_user}\n"

    if len(cookies) > 15:
        text += f"\n... and {len(cookies) - 15} more"

    keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="admin_panel")]]
    await query.edit_message_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))


async def admin_logs_view(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """View recent logs."""
    query = update.callback_query
    logs = db.get_recent_logs(20)

    if not logs:
        await query.edit_message_text("No logs yet.", reply_markup=InlineKeyboardMarkup(
            [[InlineKeyboardButton("🔙 Back", callback_data="admin_panel")]]
        ))
        return

    text = "📋 **RECENT LOGS**\n━━━━━━━━━━━━━━━━━━━━\n\n"
    for log in logs:
        st = "✅" if log["status"] == "valid" else "❌"
        text += f"{st} User `{log['user_id']}` | {log['checked_at'][:16]}\n"

    keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="admin_panel")]]
    await query.edit_message_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))



async def admin_check_proxies(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Health check all proxies."""
    query = update.callback_query
    await query.edit_message_text("🔍 Checking all proxies... Please wait.")

    results = proxy_manager.check_all_proxies()

    text = (
        "🔍 **PROXY HEALTH CHECK**\n━━━━━━━━━━━━━━━━━━━━\n\n"
        f"Total: {results['total']}\n"
        f"🟢 Alive: {results['alive']}\n"
        f"🔴 Dead: {results['dead']}\n"
    )

    keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="admin_proxies")]]
    await query.edit_message_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))



# ========== FILE UPLOAD HANDLERS ==========

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle uploaded .txt or .zip files with cookies."""
    user = update.effective_user
    db.add_user(user.id, user.username, user.first_name)

    if db.is_banned(user.id):
        await update.message.reply_text("You are banned.")
        return

    document = update.message.document
    file_name = document.file_name.lower()

    if not (file_name.endswith(".txt") or file_name.endswith(".zip")):
        await update.message.reply_text(
            "Please upload a `.txt` or `.zip` file containing cookies.",
            parse_mode="Markdown"
        )
        return

    await update.message.reply_text("📥 Downloading file...")

    # Download file
    file = await document.get_file()
    file_bytes = await file.download_as_bytearray()

    cookies = []

    if file_name.endswith(".zip"):
        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
                for name in zf.namelist():
                    if name.endswith(".txt"):
                        content = zf.read(name).decode("utf-8", errors="ignore")
                        cookies.extend(extract_cookies_from_text(content))
        except zipfile.BadZipFile:
            await update.message.reply_text("❌ Invalid ZIP file.")
            return
    else:
        content = bytes(file_bytes).decode("utf-8", errors="ignore")
        cookies = extract_cookies_from_text(content)

    if not cookies:
        await update.message.reply_text(
            "❌ No valid cookies found in the file.\n\n"
            "Supported formats:\n"
            "• One sessionid per line\n"
            "• `sessionid=VALUE`\n"
            "• `username:sessionid`"
        )
        return

    # Remove duplicates
    cookies = list(set(cookies))

    await update.message.reply_text(
        f"Found **{len(cookies)}** cookies. Checking via proxies...\n⏳ This may take a moment.",
        parse_mode="Markdown"
    )

    # Check cookies
    valid = 0
    invalid = 0
    results_text = ""

    for i, cookie in enumerate(cookies):
        success, username, proxy_used = check_instagram_cookie(cookie)
        proxy_id = proxy_used["id"] if proxy_used else None

        if success:
            valid += 1
            status = "valid"
            db.add_cookie(user.id, cookie, username, "valid")
            results_text += f"✅ `{cookie[:15]}...` → @{username or 'unknown'}\n"
        else:
            invalid += 1
            status = "invalid"
            db.add_cookie(user.id, cookie, None, "invalid")
            results_text += f"❌ `{cookie[:15]}...` → dead\n"

        db.add_log(user.id, None, proxy_id, status)

        # Rate limiting
        if i < len(cookies) - 1:
            await asyncio.sleep(INSTAGRAM_REQUEST_DELAY)

    # Send results
    summary = (
        f"🍪 **CHECK COMPLETE**\n━━━━━━━━━━━━━━━━━━━━\n\n"
        f"Total: {len(cookies)}\n"
        f"✅ Valid: {valid}\n"
        f"❌ Invalid: {invalid}\n\n"
        f"**Results:**\n{results_text[:3500]}"
    )

    await update.message.reply_text(summary, parse_mode="Markdown")



# ========== TEXT COOKIE HANDLER ==========

async def handle_text_cookie(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle pasted cookies directly in chat."""
    user = update.effective_user
    text = update.message.text.strip()

    # Ignore commands
    if text.startswith("/"):
        return

    db.add_user(user.id, user.username, user.first_name)

    if db.is_banned(user.id):
        await update.message.reply_text("You are banned.")
        return

    # Check if it looks like a cookie (long alphanumeric string)
    cookies = extract_cookies_from_text(text)
    if not cookies and len(text) > 20 and text.replace("%", "").isalnum():
        cookies = [text]

    if not cookies:
        return  # Not a cookie, ignore

    await update.message.reply_text(f"🔍 Checking {len(cookies)} cookie(s) via proxy...")

    valid = 0
    invalid = 0
    results_text = ""

    for i, cookie in enumerate(cookies):
        success, username, proxy_used = check_instagram_cookie(cookie)
        proxy_id = proxy_used["id"] if proxy_used else None

        if success:
            valid += 1
            db.add_cookie(user.id, cookie, username, "valid")
            results_text += f"✅ `{cookie[:15]}...` → @{username or 'unknown'}\n"
        else:
            invalid += 1
            db.add_cookie(user.id, cookie, None, "invalid")
            results_text += f"❌ `{cookie[:15]}...` → dead\n"

        db.add_log(user.id, None, proxy_id, "valid" if success else "invalid")

        if i < len(cookies) - 1:
            await asyncio.sleep(INSTAGRAM_REQUEST_DELAY)

    summary = (
        f"🍪 **RESULT**\n━━━━━━━━━━━━━━━━━━━━\n\n"
        f"✅ Valid: {valid} | ❌ Invalid: {invalid}\n\n"
        f"{results_text[:3500]}"
    )
    await update.message.reply_text(summary, parse_mode="Markdown")



# ========== PROXY COMMANDS ==========

async def addproxy_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Add proxies. Admin only. Usage: /addproxy type://ip:port or paste multiple."""
    user = update.effective_user
    if not is_admin(user.id):
        await update.message.reply_text("Admin only command.")
        return

    if not context.args:
        await update.message.reply_text(
            "Usage: `/addproxy proxy1 proxy2 ...`\n\n"
            "Formats:\n"
            "• `http://ip:port`\n"
            "• `socks5://user:pass@ip:port`\n"
            "• `ip:port` (defaults to http)\n\n"
            "Or upload a .txt file with proxies (one per line).",
            parse_mode="Markdown"
        )
        return

    added = 0
    for proxy in context.args:
        proxy = proxy.strip()
        if not proxy:
            continue

        # Detect proxy type
        if proxy.startswith("socks5://"):
            ptype = "socks5"
        elif proxy.startswith("socks4://"):
            ptype = "socks4"
        else:
            ptype = "http"

        if db.add_proxy(proxy, ptype, user.id):
            added += 1

    await update.message.reply_text(f"✅ Added {added} proxy(ies).")


async def handle_proxy_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle proxy file upload from admin."""
    user = update.effective_user
    if not is_admin(user.id):
        return

    document = update.message.document
    if not document.file_name.lower().endswith(".txt"):
        return

    # Check if message has caption indicating proxy
    caption = (update.message.caption or "").lower()
    if "proxy" not in caption and "prox" not in caption:
        return

    file = await document.get_file()
    file_bytes = await file.download_as_bytearray()
    content = bytes(file_bytes).decode("utf-8", errors="ignore")

    added = 0
    for line in content.strip().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue

        if line.startswith("socks5://"):
            ptype = "socks5"
        elif line.startswith("socks4://"):
            ptype = "socks4"
        else:
            ptype = "http"

        if db.add_proxy(line, ptype, user.id):
            added += 1

    await update.message.reply_text(f"✅ Added {added} proxies from file.")



# ========== USER COMMANDS ==========

async def my_cookies_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE, from_callback=False):
    """Show user's cookies."""
    user_id = update.callback_query.from_user.id if from_callback else update.effective_user.id
    cookies = db.get_cookies_by_user(user_id)

    if not cookies:
        text = "You have no cookies yet. Upload a file or paste a sessionid!"
    else:
        valid = sum(1 for c in cookies if c["status"] == "valid")
        invalid = sum(1 for c in cookies if c["status"] == "invalid")
        text = (
            f"🍪 **YOUR COOKIES**\n━━━━━━━━━━━━━━━━━━━━\n\n"
            f"Total: {len(cookies)} | ✅ {valid} | ❌ {invalid}\n\n"
        )
        for c in cookies[:10]:
            st = "✅" if c["status"] == "valid" else ("❌" if c["status"] == "invalid" else "⏳")
            ig = c["username_ig"] or "unknown"
            text += f"{st} `{c['session_id'][:15]}...` → @{ig}\n"

        if len(cookies) > 10:
            text += f"\n... and {len(cookies) - 10} more"

    keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="back_main")]]

    if from_callback:
        await update.callback_query.edit_message_text(
            text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard)
        )
    else:
        await update.message.reply_text(
            text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard)
        )



# ========== ADMIN COMMANDS ==========

async def ban_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Ban a user. /ban user_id"""
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: /ban <user_id>")
        return
    try:
        uid = int(context.args[0])
        db.ban_user(uid)
        await update.message.reply_text(f"🚫 User `{uid}` banned.", parse_mode="Markdown")
    except ValueError:
        await update.message.reply_text("Invalid user ID.")


async def unban_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Unban a user. /unban user_id"""
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: /unban <user_id>")
        return
    try:
        uid = int(context.args[0])
        db.unban_user(uid)
        await update.message.reply_text(f"✅ User `{uid}` unbanned.", parse_mode="Markdown")
    except ValueError:
        await update.message.reply_text("Invalid user ID.")


async def broadcast_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Broadcast message to all users. /broadcast <message>"""
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: /broadcast <message>")
        return

    message = " ".join(context.args)
    users = db.get_all_users()
    sent = 0
    failed = 0

    for user in users:
        try:
            await context.bot.send_message(user["user_id"], f"📢 **Broadcast:**\n\n{message}", parse_mode="Markdown")
            sent += 1
        except Exception:
            failed += 1

    await update.message.reply_text(f"📢 Broadcast sent to {sent} users. Failed: {failed}")



# ========== CALLBACK QUERY HANDLER ==========

async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle all inline button callbacks."""
    query = update.callback_query
    await query.answer()

    data = query.data

    if data == "dashboard":
        await dashboard(update, context, from_callback=True)
    elif data == "my_cookies":
        await my_cookies_cmd(update, context, from_callback=True)
    elif data == "upload_cookies":
        await query.edit_message_text(
            "📤 **Upload Cookies**\n\n"
            "Send me a `.txt` or `.zip` file with session cookies.\n\n"
            "Or paste cookie(s) directly in chat.\n\n"
            "**Supported formats:**\n"
            "• One sessionid per line\n"
            "• `sessionid=VALUE`\n"
            "• `username:sessionid`",
            parse_mode="Markdown"
        )
    elif data == "help":
        await query.edit_message_text(
            "❓ **HELP**\n━━━━━━━━━━━━━━━━━━━━\n\n"
            "**How to get your Instagram sessionid:**\n"
            "1. Open Instagram in browser\n"
            "2. Press F12 → Application → Cookies\n"
            "3. Find `sessionid` and copy its value\n\n"
            "**Commands:**\n"
            "/start - Main menu\n"
            "/dashboard - View stats\n"
            "/mycookies - Your cookies\n\n"
            "**Upload:**\n"
            "• Send .txt file (one cookie per line)\n"
            "• Send .zip with .txt files inside\n"
            "• Or just paste a cookie directly\n\n"
            "All checks go through rotating proxies 🛡️",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 Back", callback_data="back_main")]]
            )
        )
    elif data == "admin_panel":
        await admin_panel(update, context)
    elif data == "admin_users":
        await admin_users_view(update, context)
    elif data == "admin_proxies":
        await admin_proxies_view(update, context)
    elif data == "admin_cookies":
        await admin_cookies_view(update, context)
    elif data == "admin_logs":
        await admin_logs_view(update, context)
    elif data == "admin_check_proxies":
        await admin_check_proxies(update, context)
    elif data == "admin_add_proxy":
        await query.edit_message_text(
            "➕ **Add Proxies**\n\n"
            "Use command:\n`/addproxy http://ip:port`\n\n"
            "Or upload a .txt file with caption `proxy`\n\n"
            "Supported: HTTP, SOCKS4, SOCKS5",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 Back", callback_data="admin_proxies")]]
            )
        )
    elif data == "admin_broadcast":
        await query.edit_message_text(
            "📢 **Broadcast**\n\nUse: `/broadcast Your message here`",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("🔙 Back", callback_data="admin_panel")]]
            )
        )
    elif data == "back_main":
        user = query.from_user
        keyboard = [
            [InlineKeyboardButton("📤 Upload Cookies", callback_data="upload_cookies"),
             InlineKeyboardButton("🍪 My Cookies", callback_data="my_cookies")],
            [InlineKeyboardButton("📊 Dashboard", callback_data="dashboard"),
             InlineKeyboardButton("❓ Help", callback_data="help")],
        ]
        if is_admin(user.id):
            keyboard.append([InlineKeyboardButton("⚙️ Admin Panel", callback_data="admin_panel")])

        await query.edit_message_text(
            f"Welcome back, {user.first_name}!\n\nSelect an option:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )



# ========== MAIN ==========

def main():
    """Run the bot."""
    if not BOT_TOKEN:
        print("ERROR: Set BOT_TOKEN environment variable!")
        print("  export BOT_TOKEN='your-telegram-bot-token'")
        print("  export ADMIN_IDS='your-telegram-user-id'")
        return

    # Initialize database
    db.init_db()

    # Create upload directory
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    # Build app
    app = Application.builder().token(BOT_TOKEN).build()

    # Command handlers
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("dashboard", lambda u, c: dashboard(u, c)))
    app.add_handler(CommandHandler("mycookies", lambda u, c: my_cookies_cmd(u, c)))
    app.add_handler(CommandHandler("addproxy", addproxy_cmd))
    app.add_handler(CommandHandler("ban", ban_cmd))
    app.add_handler(CommandHandler("unban", unban_cmd))
    app.add_handler(CommandHandler("broadcast", broadcast_cmd))

    # Callback handler for inline buttons
    app.add_handler(CallbackQueryHandler(callback_handler))

    # File upload handler
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))

    # Text message handler (for pasted cookies)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_cookie))

    print("Bot is running...")
    print(f"Admin IDs: {ADMIN_IDS}")
    print(f"Proxies loaded: {db.get_proxy_stats()['active']}")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
