import logging
import asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder, CommandHandler, ContextTypes,
    CallbackQueryHandler, MessageHandler, filters
)
from telegram.request import HTTPXRequest

# -------------------------------
# Logging Setup
# -------------------------------
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# -------------------------------
# Bot Token
# -------------------------------
BOT_TOKEN = "8230154021:AAFIfsqvEC5A6duORVobDPgvb0sENZzRGBE"  # <-- replace with your bot token

# -------------------------------
# User Data Store
# -------------------------------
user_data = {}  # {user_id: {"message": str, "interval": int, "job": job}}

# -------------------------------
# Helper: Dynamic Add to Group Button
# -------------------------------
async def get_add_to_group_button(context: ContextTypes.DEFAULT_TYPE):
    bot_user = await context.bot.get_me()
    bot_username = bot_user.username
    return InlineKeyboardMarkup(
        [[
            InlineKeyboardButton(
                "➕ Add to Group",
                url=f"https://t.me/{bot_username}?startgroup=true"
            )
        ]]
    )

# -------------------------------
# /start Command
# -------------------------------
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "👋 नमस्ते / Hello!\n\n"
        "मैं आपका Reminder Bot हूँ.\n\n"
        "👉 Step 1: /addmsg भेजें और वो मैसेज लिखें "
        "जो आप ग्रुप में ऑटोमैटिक भेजना चाहते हैं।\n\n"
        "मैं हर स्टेप को हिंदी और English दोनों में गाइड करूँगा ✅"
    )
    await update.message.reply_text(text)

# -------------------------------
# /addmsg Command
# -------------------------------
async def cmd_addmsg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text(
            "❌ कृपया मैसेज भी लिखें.\n\nउदाहरण: `/addmsg Hello Everyone!`"
        )
        return

    msg_text = " ".join(context.args)
    user_id = update.effective_user.id

    if user_id not in user_data:
        user_data[user_id] = {}

    user_data[user_id]["message"] = msg_text

    keyboard = [
        [
            InlineKeyboardButton("⏱ 5 मिनट", callback_data="interval_300"),
            InlineKeyboardButton("⏱ 10 मिनट", callback_data="interval_600"),
        ],
        [
            InlineKeyboardButton("⏱ 1 घंटा", callback_data="interval_3600"),
            InlineKeyboardButton("⏱ 3 घंटे", callback_data="interval_10800"),
        ],
        [
            InlineKeyboardButton("⚙️ Custom Time Set", callback_data="interval_custom"),
        ],
    ]

    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(
        f"✅ आपका मैसेज सेव हो गया है:\n\n👉 {msg_text}\n\n"
        "अब चुनें कि कितने समय बाद-बाद ये मैसेज भेजा जाए ⏳",
        reply_markup=reply_markup
    )

# -------------------------------
# Interval Choice Callback
# -------------------------------
async def interval_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    data = query.data

    if user_id not in user_data:
        await query.edit_message_text("⚠️ पहले /addmsg भेजकर मैसेज सेट करें।")
        return

    if data == "interval_custom":
        await query.edit_message_text(
            "✍️ कृपया custom time (सेकंड में) भेजें.\n\n"
            "उदाहरण: `300` (मतलब 5 मिनट)"
        )
        context.user_data["waiting_custom_time"] = True
        return

    interval = int(data.split("_")[1])
    user_data[user_id]["interval"] = interval

    reply_markup = await get_add_to_group_button(context)

    await query.edit_message_text(
        f"✅ Interval सेट हो गया है: हर {interval} सेकंड पर\n\n"
        "👉 अब कृपया मुझे अपने ग्रुप में **Admin** बना दें, "
        "ताकि मैं वहाँ मैसेज भेज सकूँ।\n\n"
        "⬇️ नीचे बटन दबाकर ग्रुप में ऐड करें:",
        reply_markup=reply_markup
    )

# -------------------------------
# Handle Custom Interval
# -------------------------------
async def handle_custom_time(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.user_data.get("waiting_custom_time"):
        try:
            interval = int(update.message.text)
            user_id = update.effective_user.id

            if user_id not in user_data:
                user_data[user_id] = {}

            user_data[user_id]["interval"] = interval
            context.user_data["waiting_custom_time"] = False

            reply_markup = await get_add_to_group_button(context)

            await update.message.reply_text(
                f"✅ Custom interval सेट हो गया है: {interval} सेकंड\n\n"
                "👉 अब मुझे अपने ग्रुप में **Admin** बना दें.\n\n"
                "⬇️ नीचे बटन दबाकर ग्रुप में ऐड करें:",
                reply_markup=reply_markup
            )

        except ValueError:
            await update.message.reply_text("❌ Invalid input. कृपया केवल नंबर भेजें।")

# -------------------------------
# /go Command → Start Sending Messages
# -------------------------------
async def cmd_start_sending(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Sirf group me allow kare
    if update.effective_chat.type not in ["group", "supergroup"]:
        await update.message.reply_text("⚠️ ये command सिर्फ ग्रुप में इस्तेमाल करें।")
        return

    user_id = update.effective_user.id
    if user_id not in user_data or "message" not in user_data[user_id] or "interval" not in user_data[user_id]:
        await update.message.reply_text("⚠️ पहले /addmsg और interval सेट करें।")
        return

    # Delete /go message so it won't show
    try:
        await update.message.delete()
    except:
        pass

    msg = user_data[user_id]["message"]
    interval = user_data[user_id]["interval"]

    async def send_job(context: ContextTypes.DEFAULT_TYPE):
        try:
            await context.bot.send_message(chat_id=update.effective_chat.id, text=msg)
        except Exception as e:
            logger.error(f"Error sending message: {e}")

    # Start 30 seconds later
    job = context.job_queue.run_repeating(send_job, interval=interval, first=30)
    user_data[user_id]["job"] = job

# -------------------------------
# /stop Command
# -------------------------------
async def cmd_stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id in user_data and "job" in user_data[user_id]:
        job = user_data[user_id]["job"]
        job.schedule_removal()
        del user_data[user_id]["job"]
        await update.message.reply_text("🛑 Auto messaging बंद हो गया है।")
    else:
        await update.message.reply_text("⚠️ कोई active job नहीं मिला।")

# -------------------------------
# Startup Message
# -------------------------------
async def on_startup(app):
    logger.info("🚀 Bot Started Successfully!")

# -------------------------------
# Main Function
# -------------------------------
def main():
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    request = HTTPXRequest(
        connection_pool_size=100,
        read_timeout=30.0,
        write_timeout=30.0,
        connect_timeout=30.0,
        pool_timeout=30.0,
    )

    app = (
        ApplicationBuilder()
        .token(BOT_TOKEN)
        .request(request)
        .post_init(on_startup)
        .build()
    )

    # Handlers
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("addmsg", cmd_addmsg))
    app.add_handler(CallbackQueryHandler(interval_choice, pattern="^interval_"))
    app.add_handler(CommandHandler("go", cmd_start_sending))
    app.add_handler(CommandHandler("stop", cmd_stop))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_custom_time))

    logger.info("Bot running...")
    app.run_polling()

# -------------------------------
# Run Script
# -------------------------------
if __name__ == "__main__":
    main()
