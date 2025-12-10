from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
import yt_dlp
import os
import asyncio

API_ID = 26514816
API_HASH = "a853e553875a7903bdc49016085825ca"
BOT_TOKEN = "8583785725:AAFqDR4axnK2uoLNb8pIexQcRsu0aoX0mhE"

app = Client("downloader", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

user_links = {}
user_formats = {}

MAX_CONCURRENT_DOWNLOADS = 3
download_semaphore = asyncio.Semaphore(MAX_CONCURRENT_DOWNLOADS)

# Create download folder
if not os.path.exists("downloads"):
    os.mkdir("downloads")

# ---------------------------- DOWNLOADER ----------------------------
def run_downloader(url, fmt):
    """ run yt_dlp sync but safely inside thread """
    ydl_opts = {
        "format": fmt,
        "outtmpl": "downloads/%(title)s.%(ext)s",
        "quiet": True,
        "noprogress": True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        file_path = ydl.prepare_filename(info)
        return file_path, info.get("title", "Video")


async def download(url, fmt, msg):
    async with download_semaphore:
        await msg.edit("⏳ **Downloading… Please wait…**")
        return await asyncio.to_thread(run_downloader, url, fmt)

# ---------------------------- START ----------------------------
@app.on_message(filters.command("start"))
async def start(_, msg):
    await msg.reply(
        "👋 **Welcome!**\nSend any YouTube / Instagram / Facebook link to download videos."
    )

# ---------------------------- URL RECEIVED ----------------------------
@app.on_message(filters.text)
async def get_link(_, msg):
    url = msg.text.strip()
    if not any(s in url for s in ["youtu", "fb", "instagram"]):
        return await msg.reply("❌ Unsupported link")

    status = await msg.reply("🔍 **Fetching formats…**")

    try:
        with yt_dlp.YoutubeDL({"quiet": True}) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:
        return await status.edit(f"❌ Error: {e}")

    user_links[msg.from_user.id] = url

    qualities = []
    for f in info.get("formats", []):
        h = f.get("height")
        if h and h >= 144:
            qualities.append(h)

    qualities = sorted(list(set(qualities)))

    btns = [[InlineKeyboardButton("🎵 Audio Only", callback_data="aud")]]
    for q in qualities:
        btns.append([InlineKeyboardButton(f"{q}p", callback_data=str(q))])

    if not btns:
        return await status.edit("❌ No quality formats found.")

    await status.edit(
        "📌 **Available Qualities:**",
        reply_markup=InlineKeyboardMarkup(btns),
    )

# ---------------------------- BUTTON HANDLER ----------------------------
@app.on_callback_query()
async def callback(client, call: CallbackQuery):
    user_id = call.from_user.id
    url = user_links.get(user_id)

    if not url:
        return await call.answer("Expired! Send link again.", show_alert=True)

    q = call.data

    if q == "aud":
        fmt = "bestaudio/best"
    else:
        q = int(q)
        fmt = f"bestvideo[height={q}]+bestaudio/best"

    status = await call.message.reply("⏳ **Preparing download…**")

    try:
        file_path, title = await download(url, fmt, status)

        size = os.path.getsize(file_path) / (1024 * 1024)

        if size <= 48:
            await call.message.reply_video(
                video=file_path,
                caption=f"✔ **Done!**\n🎬 *{title}*"
            )
        else:
            await call.message.reply_document(
                document=file_path,
                caption=f"✔ **Done!**\n🎬 *{title}*\n📦 (Sent as File due to size)"
            )

        os.remove(file_path)
        await status.delete()

    except Exception as e:
        await status.edit(f"❌ Error: `{e}`")

# ---------------------------- RUN ----------------------------
app.run()
