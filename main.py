
import os
import requests
import telebot
from flask import Flask, request

TOKEN = os.getenv("BOT_TOKEN")
BASE_URL = "https://api.audius.co/v1"

if not TOKEN:
    raise RuntimeError("BOT_TOKEN is not set")

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

def search_tracks(query):
    response = requests.get(
        f"{BASE_URL}/tracks/search",
        params={
            "query": query,
            "limit": 8,
            "sort_method": "relevant",
            "only_downloadable": "true"
        },
        timeout=25
    )
    response.raise_for_status()
    return response.json().get("data", [])

@bot.message_handler(commands=["start"])
def start(message):
    bot.reply_to(
        message,
        "🎵 به NPV Music خوش آمدی!\n\n"
        "نام آهنگ یا خواننده را بفرست تا جست‌وجو کنم.\n\n"
        "کانال ما: @vpnclientpro3"
    )

@bot.message_handler(func=lambda message: True)
def search(message):
    query = message.text.strip()

    if len(query) < 2:
        bot.reply_to(message, "نام آهنگ را کامل‌تر بفرست.")
        return

    status = bot.reply_to(message, "🔎 در حال جست‌وجو در Audius...")

    try:
        tracks = search_tracks(query)

        if not tracks:
            bot.edit_message_text(
                "آهنگ قابل دانلودی پیدا نشد.",
                message.chat.id,
                status.message_id
            )
            return

        markup = telebot.types.InlineKeyboardMarkup()

        for track in tracks:
            title = track.get("title", "بدون عنوان")
            artist = track.get("user", {}).get("name", "ناشناس")
            track_id = track.get("id")

            if not track_id:
                continue

            button = telebot.types.InlineKeyboardButton(
                f"🎵 {title[:35]} - {artist[:20]}",
                callback_data=f"dl|{track_id}"
            )
            markup.add(button)

        bot.edit_message_text(
            "🎧 نتایج جست‌وجو:\n\nبرای دریافت آهنگ روی آن بزن:",
            message.chat.id,
            status.message_id,
            reply_markup=markup
        )

    except Exception as error:
        print("Search error:", error)
        bot.reply_to(message, "خطا در جست‌وجو؛ دوباره امتحان کن.")

@bot.callback_query_handler(func=lambda call: call.data.startswith("dl|"))
def download(call):
    track_id = call.data.split("|", 1)[1]
    bot.answer_callback_query(call.id, "در حال دریافت آهنگ...")

    try:
        response = requests.get(
            f"{BASE_URL}/tracks/{track_id}",
            timeout=20
        )
        response.raise_for_status()
        data = response.json().get("data")

        if not data or not data.get("is_downloadable"):
            bot.send_message(
                call.message.chat.id,
                "این آهنگ اجازه دانلود ندارد."
            )
            return

        artist = data.get("user", {}).get("name", "ناشناس")
        title = data.get("title", "آهنگ")

        audio_response = requests.get(
            f"{BASE_URL}/tracks/{track_id}/download",
            timeout=60
        )
        audio_response.raise_for_status()

        if len(audio_response.content) > 45 * 1024 * 1024:
            bot.send_message(call.message.chat.id, "حجم فایل بیش از حد مجاز است.")
            return

        filename = f"{track_id}.mp3"

        with open(filename, "wb") as file:
            file.write(audio_response.content)

        try:
            with open(filename, "rb") as audio:
                bot.send_audio(
                    call.message.chat.id,
                    audio,
                    title=title,
                    performer=artist,
                    caption="🎵 NPV Music\n@vpnclientpro3"
                )
        finally:
            if os.path.exists(filename):
                os.remove(filename)

    except Exception as error:
        print("Download error:", error)
        bot.send_message(
            call.message.chat.id,
            "دریافت این آهنگ ناموفق بود. آهنگ دیگری را امتحان کن."
        )

@app.get("/")
def home():
    return "NPV Music Bot is running!"

@app.post("/telegram-webhook")
def webhook():
    secret = os.getenv("WEBHOOK_SECRET", "")
    if secret and request.headers.get("X-Telegram-Bot-Api-Secret-Token") != secret:
        return "Forbidden", 403

    update = telebot.types.Update.de_json(request.get_json(force=True))
    bot.process_new_updates([update])
    return "OK", 200

if __name__ == "__main__":
    render_url = os.getenv("RENDER_EXTERNAL_URL")

    if render_url:
        secret = os.getenv("WEBHOOK_SECRET", "npvmusicsecret123")
        bot.remove_webhook()
        bot.set_webhook(
            url=render_url.rstrip("/") + "/telegram-webhook",
            secret_token=secret
        )

    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 10000)))

