import os
import logging
import instaloader
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, ConversationHandler

# Enable logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# Bot token from environment variable
BOT_TOKEN = os.getenv("BOT_TOKEN")

# Conversation states
WAITING_FOR_COOKIE = 1


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send welcome message."""
    await update.message.reply_text(
        "Welcome to Instagram Login Checker Bot!\n\n"
        "Commands:\n"
        "/login - Login to Instagram using your session cookie\n"
        "/help - Show this help message\n\n"
        "Use /login to get started."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show help."""
    await update.message.reply_text(
        "How to get your Instagram sessionid cookie:\n\n"
        "1. Open Instagram in your browser\n"
        "2. Open Developer Tools (F12)\n"
        "3. Go to Application > Cookies > instagram.com\n"
        "4. Find 'sessionid' and copy its value\n"
        "5. Send it to this bot using /login\n\n"
        "Your cookie is NOT stored anywhere."
    )


async def login_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Start the login process."""
    await update.message.reply_text(
        "Please send me your Instagram `sessionid` cookie value.\n\n"
        "Send /cancel to abort.",
        parse_mode="Markdown"
    )
    return WAITING_FOR_COOKIE


async def receive_cookie(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Receive cookie and attempt Instagram login."""
    session_id = update.message.text.strip()

    await update.message.reply_text("Checking your session cookie... Please wait.")

    try:
        # Create instaloader instance
        L = instaloader.Instaloader()

        # Load session using the sessionid cookie
        L.context._session.cookies.set("sessionid", session_id, domain=".instagram.com", path="/")

        # Test the session by getting the logged-in user's username
        L.context.username = L.test_login()

        if L.context.username:
            await update.message.reply_text(
                f"SUCCESS! Logged in as: `{L.context.username}`\n\n"
                f"Your session cookie is valid and working!",
                parse_mode="Markdown"
            )
        else:
            await update.message.reply_text(
                "FAILED! The session cookie is invalid or expired.\n\n"
                "Please get a fresh sessionid from your browser and try again with /login"
            )

    except instaloader.exceptions.ConnectionException as e:
        await update.message.reply_text(
            f"FAILED! Connection error:\n`{str(e)}`\n\n"
            "The cookie may be invalid or expired. Try again with /login",
            parse_mode="Markdown"
        )
    except Exception as e:
        await update.message.reply_text(
            f"FAILED! Error:\n`{str(e)}`\n\n"
            "Something went wrong. Try again with /login",
            parse_mode="Markdown"
        )

    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancel the conversation."""
    await update.message.reply_text("Cancelled. Use /login to try again.")
    return ConversationHandler.END


def main() -> None:
    """Run the bot."""
    if not BOT_TOKEN:
        print("ERROR: Set BOT_TOKEN environment variable!")
        print("Example: export BOT_TOKEN='your-telegram-bot-token'")
        return

    # Build application
    app = Application.builder().token(BOT_TOKEN).build()

    # Conversation handler for login flow
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("login", login_start)],
        states={
            WAITING_FOR_COOKIE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_cookie)
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    # Add handlers
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(conv_handler)

    # Run the bot
    print("Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
