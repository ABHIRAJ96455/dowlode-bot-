from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
import yt_dlp
import os
import asyncio

# ---------------- YOUR TELEGRAM KEYS ----------------
API_ID = 26514816
API_HASH = "a853e553875a7903bdc49016085825ca"
BOT_TOKEN = "8583785725:AAFqDR4axnK2uoLNb8pIexQcRsu0aoX0mhE"

app = Client("downloader", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

user_links = {}
user_formats = {}

MAX_CONCURRENT_DOWNLOADS = 3
download_semaphore = asyncio.Semaphore(MAX_CONCURRENT_DOWNLOADS)


# ---------------- PROGRESS HOOK ----------------
async def progress_hook(d, message):
    if d['status'] == 'downloading':
        try:
            downloaded = d.get('downloaded_bytes', 0)
            total = d.get('total_bytes') or d.get('total_bytes_estimate', 0)
            percent = (downloaded / total * 100) if total else 0
            speed = d.get('_speed_str', "0 KB/s")
            eta = d.get('_eta_str', "N/A")

            downloaded_mb = downloaded / (1024 * 1024)
            total_mb = total / (1024 * 1024) if total else 0
            size_text = f"{downloaded_mb:.2f} MB"
            if total_mb:
                size_text += f" / {total_mb:.2f} MB"

            bar_length = 15
            filled_length = int(bar_length * percent // 100)
            bar = "█" * filled_length + "—" * (bar_length - filled_length)

            txt = (
                f"⏳ **Downloading...**\n\n"
                f"📥 Progress: [{bar}] `{percent:.1f}%`\n"
                f"💾 Downloaded: `{size_text}`\n"
                f"⚡ Speed: `{speed}`\n"
                f"⏱ ETA: `{eta}`"
            )

            await message.edit(txt)
        except:
            pass


# ---------------- DOWNLOAD FUNCTION ----------------
async def download(url, quality_format, status_msg):
    async with download_semaphore:
        ydl_opts = {
            "format": quality_format,
            "outtmpl": "downloads/%(title)s.%(ext)s",
            "progress_hooks": [lambda d: asyncio.create_task(progress_hook(d, status_msg))]
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            file_path = ydl.prepare_filename(info)
            return file_path, info.get("title", "Video")


# ---------------- START COMMAND ----------------
@app.on_message(filters.command("start"))
async def start(_, msg):
    await msg.reply("👋 **Welcome!**\nSend any YouTube / Facebook / Instagram link to download.")


# ---------------- URL HANDLER ----------------
@app.on_message(filters.text)
async def get_link(_, msg):
    if not msg.text:
        return await msg.reply("❌ Invalid message.")

    # Render-safe cleaning
    url = msg.text.strip().lower().replace(" ", "").replace("\n", "")

    SUPPORTED = [
        "youtu.be", "youtube.com",
        "instagram.com", "instagr.am", "ig.me",
        "facebook.com", "m.facebook.com", "fb.watch"
    ]

    if not any(s in url for s in SUPPORTED):
        return await msg.reply("❌ Unsupported URL")

    msg_reply = await msg.reply("🔍 Fetching available qualities...")

    try:
        with yt_dlp.YoutubeDL({"quiet": True}) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:
        return await msg_reply.edit(f"❌ Failed to fetch info.\nError: {e}")

    user_links[msg.from_user.id] = url

    # Get quality list
    qualities = sorted(
        list(
            set([f["height"] for f in info["formats"] if f.get("height") and f.get("height") > 144])
        )
    )

    buttons = [[InlineKeyboardButton("🎵 Audio", callback_data="audio")]]

    for q in qualities:
        buttons.append([InlineKeyboardButton(f"{q}p", callback_data=str(q))])

    if len(buttons) == 1:
        return await msg_reply.edit("❌ No downloadable formats found.")

    user_formats[msg.from_user.id] = qualities
    await msg_reply.edit("📌 **Available Qualities:**", reply_markup=InlineKeyboardMarkup(buttons))


# ---------------- CALLBACK HANDLER ----------------
@app.on_callback_query()
async def callback(client: Client, call: CallbackQuery):
    quality = call.data
    user_id = call.from_user.id
    url = user_links.get(user_id)

    if not url:
        return await call.answer("⚠ URL expired! Send again.", show_alert=True)

    if quality == "audio":
        fmt = "bestaudio"
    else:
        fmt = f"bestvideo[height={int(quality)}]+bestaudio/best[height={int(quality)}]"

    status_msg = await call.message.reply("⏳ **Starting download...**")

    try:
        file_path, title = await download(url, fmt, status_msg)

        await call.message.reply_video(
            video=file_path,
            caption=f"✔ **Download Complete!**\n🎬 Title: **{title}**\n📌 Quality: **{quality}p**"
        )

        await status_msg.delete()

        if os.path.exists(file_path):
            os.remove(file_path)

    except Exception as e:
        await status_msg.edit(f"❌ **Error:** `{e}`")


# ---------------- RUN BOT ----------------
app.run()
