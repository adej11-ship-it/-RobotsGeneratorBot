"""
@RobotsGeneratorBot — a Telegram bot that generates robots.txt files
through a step-by-step wizard, similar to popular web-based
"Robots.txt Generator" tools.

Run locally:
    export TELEGRAM_BOT_TOKEN=xxxx
    python main.py
"""

import logging
import os

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ConversationHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

(
    DEFAULT_RULE,
    CUSTOMIZE_CHOICE,
    CUSTOMIZE_BOTS,
    CRAWL_DELAY,
    SITEMAP,
    DISALLOW_PATHS,
    ALLOW_PATHS,
) = range(7)

COMMON_BOTS = [
    "Googlebot",
    "Googlebot-Image",
    "Bingbot",
    "Slurp",
    "DuckDuckBot",
    "Baiduspider",
    "YandexBot",
    "Applebot",
]

CRAWL_DELAY_OPTIONS = ["No delay", "5", "10", "20", "60", "120"]


def _bots_keyboard(selected: dict) -> InlineKeyboardMarkup:
    rows = []
    for bot in COMMON_BOTS:
        state = selected.get(bot)
        if state is True:
            label = f"✅ Allow — {bot}"
        elif state is False:
            label = f"⛔ Disallow — {bot}"
        else:
            label = f"⚪ Default — {bot}"
        rows.append([InlineKeyboardButton(label, callback_data=f"bot:{bot}")])
    rows.append([InlineKeyboardButton("✔️ Done", callback_data="bots:done")])
    return InlineKeyboardMarkup(rows)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("✅ Allow all robots (recommended)", callback_data="default:allow")],
            [InlineKeyboardButton("⛔ Disallow all robots", callback_data="default:disallow")],
        ]
    )
    await update.message.reply_text(
        "👋 *Welcome to RobotsGeneratorBot!*\n\n"
        "I'll walk you through generating a `robots.txt` file for your site, "
        "step by step.\n\n"
        "*Step 1/6 — Default rule*\n"
        "Should search engines be allowed to crawl your site by default?",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboard,
    )
    return DEFAULT_RULE


async def default_rule(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    context.user_data["default"] = query.data.split(":")[1]

    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("Yes, customize", callback_data="customize:yes")],
            [InlineKeyboardButton("No, skip", callback_data="customize:no")],
        ]
    )
    await query.edit_message_text(
        "*Step 2/6 — Per-bot rules*\n"
        "Do you want to set custom rules for specific search engine crawlers "
        "(Googlebot, Bingbot, etc.)?",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=keyboard,
    )
    return CUSTOMIZE_CHOICE


async def customize_choice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    choice = query.data.split(":")[1]

    if choice == "no":
        return await ask_crawl_delay(update, context)

    context.user_data.setdefault("bots", {})
    await query.edit_message_text(
        "*Step 2/6 — Per-bot rules*\n"
        "Tap a crawler to cycle between Default / Allow / Disallow, "
        "then press *Done*.",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=_bots_keyboard(context.user_data["bots"]),
    )
    return CUSTOMIZE_BOTS


async def toggle_bot(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "bots:done":
        return await ask_crawl_delay(update, context)

    bot_name = data.split(":", 1)[1]
    bots = context.user_data.setdefault("bots", {})
    current = bots.get(bot_name)
    if current is None:
        bots[bot_name] = True
    elif current is True:
        bots[bot_name] = False
    else:
        del bots[bot_name]

    await query.edit_message_reply_markup(reply_markup=_bots_keyboard(bots))
    return CUSTOMIZE_BOTS


async def ask_crawl_delay(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    keyboard = InlineKeyboardMarkup(
        [[InlineKeyboardButton(opt, callback_data=f"delay:{opt}") for opt in CRAWL_DELAY_OPTIONS[:3]],
         [InlineKeyboardButton(opt, callback_data=f"delay:{opt}") for opt in CRAWL_DELAY_OPTIONS[3:]]]
    )
    text = (
        "*Step 3/6 — Crawl delay*\n"
        "How many seconds should crawlers wait between requests?"
    )
    query = update.callback_query
    if query:
        await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard)
    else:
        await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard)
    return CRAWL_DELAY


async def crawl_delay(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    value = query.data.split(":", 1)[1]
    if value != "No delay":
        context.user_data["crawl_delay"] = value

    await query.edit_message_text(
        "*Step 4/6 — Sitemap*\n"
        "Send me your sitemap URL (e.g. `https://example.com/sitemap.xml`), "
        "or type `skip`.",
        parse_mode=ParseMode.MARKDOWN,
    )
    return SITEMAP


async def sitemap(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    if text.lower() != "skip":
        context.user_data["sitemap"] = text

    await update.message.reply_text(
        "*Step 5/6 — Restricted directories*\n"
        "Send the paths you want to *block* (Disallow), one per line "
        "(e.g. `/admin/`, `/private/`), or type `skip`.",
        parse_mode=ParseMode.MARKDOWN,
    )
    return DISALLOW_PATHS


async def disallow_paths(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    if text.lower() != "skip":
        paths = [p.strip() for p in text.splitlines() if p.strip()]
        context.user_data["disallow_paths"] = paths

    await update.message.reply_text(
        "*Step 6/6 — Allowed directories*\n"
        "Send any paths you want to explicitly *allow* (Allow), one per line, "
        "or type `skip`.",
        parse_mode=ParseMode.MARKDOWN,
    )
    return ALLOW_PATHS


async def allow_paths(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    if text.lower() != "skip":
        paths = [p.strip() for p in text.splitlines() if p.strip()]
        context.user_data["allow_paths"] = paths

    return await generate(update, context)


async def generate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    content = build_robots_txt(context.user_data)

    await update.message.reply_text(
        f"✅ *Here's your robots.txt:*\n\n```\n{content}\n```",
        parse_mode=ParseMode.MARKDOWN,
    )

    file_path = "/tmp/robots.txt"
    with open(file_path, "w") as f:
        f.write(content)
    with open(file_path, "rb") as f:
        await update.message.reply_document(document=f, filename="robots.txt")

    await update.message.reply_text("Run /start any time to generate another one.")
    context.user_data.clear()
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    await update.message.reply_text("Cancelled. Send /start to begin again.")
    return ConversationHandler.END


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "I generate `robots.txt` files.\n\n"
        "/start — begin the wizard\n"
        "/cancel — cancel the current wizard",
        parse_mode=ParseMode.MARKDOWN,
    )


def build_robots_txt(data: dict) -> str:
    lines = []

    for bot, allowed in data.get("bots", {}).items():
        lines.append(f"User-agent: {bot}")
        lines.append("Disallow:" if allowed else "Disallow: /")
        lines.append("")

    lines.append("User-agent: *")
    if data.get("default") == "disallow":
        lines.append("Disallow: /")
    else:
        disallow = data.get("disallow_paths", [])
        if disallow:
            for p in disallow:
                lines.append(f"Disallow: {p}")
        else:
            lines.append("Disallow:")
        for p in data.get("allow_paths", []):
            lines.append(f"Allow: {p}")

    if data.get("crawl_delay"):
        lines.append(f"Crawl-delay: {data['crawl_delay']}")

    lines.append("")

    if data.get("sitemap"):
        lines.append(f"Sitemap: {data['sitemap']}")

    return "\n".join(lines).strip() + "\n"


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN environment variable is not set")

    application = Application.builder().token(token).build()

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            DEFAULT_RULE: [CallbackQueryHandler(default_rule, pattern="^default:")],
            CUSTOMIZE_CHOICE: [CallbackQueryHandler(customize_choice, pattern="^customize:")],
            CUSTOMIZE_BOTS: [CallbackQueryHandler(toggle_bot, pattern="^(bot:|bots:done)")],
            CRAWL_DELAY: [CallbackQueryHandler(crawl_delay, pattern="^delay:")],
            SITEMAP: [MessageHandler(filters.TEXT & ~filters.COMMAND, sitemap)],
            DISALLOW_PATHS: [MessageHandler(filters.TEXT & ~filters.COMMAND, disallow_paths)],
            ALLOW_PATHS: [MessageHandler(filters.TEXT & ~filters.COMMAND, allow_paths)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )

    application.add_handler(conv_handler)
    application.add_handler(CommandHandler("help", help_command))

    logger.info("Bot starting (polling)...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
