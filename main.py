import os
import re
import time
import asyncio
import logging
import tempfile
import shutil
from pathlib import Path
from dotenv import load_dotenv

import psutil
from pyrogram import Client, filters
from pyrogram.types import Message
import yt_dlp

BOT_START_TIME = time.time()

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "")
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
COOKIES_FILE = os.getenv("COOKIES_FILE", "cookies.txt")
MAX_FILE_SIZE_MB = int(os.getenv("MAX_FILE_SIZE_MB", "50"))

app = Client("mp3_music_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

YOUTUBE_URL_PATTERN = re.compile(
    r"(https?://)?(www\.)?"
    r"(youtube\.com/(watch\?v=|shorts/|embed/)|youtu\.be/)"
    r"[\w\-]{11}"
)

WELCOME_TEXT = """🎵 **MP3 Music Bot မှ ကြိုဆိုပါသည်!**

YouTube မှ သီချင်းများကို MP3 အဖြစ် download လုပ်ပြီး ပေးပို့ပေးနိုင်ပါသည်။

**Commands:**
• `/song <YouTube Link>` — URL ဖြင့် download လုပ်ရန်
• `/song <Song Name>` — သီချင်းနာမည်ဖြင့် ရှာရန်
• `/ping` — Bot status စစ်ဆေးရန်
• `/help` — အသုံးပြုနည်း အသေးစိတ်

**Example:**
`/song https://youtu.be/dQw4w9WgXcQ`
`/song Shape of You`
"""

HELP_TEXT = """📖 **MP3 Music Bot - အသုံးပြုနည်း**

━━━━━━━━━━━━━━━━━━

**🔗 YouTube Link ဖြင့် download:**
```
/song https://youtube.com/watch?v=xxxxx
/song https://youtu.be/xxxxx
```

**🔍 သီချင်းနာမည်ဖြင့် ရှာ:**
```
/song Shape of You
/song Ed Sheeran Perfect
```

━━━━━━━━━━━━━━━━━━

**📋 မှတ်သားရန်:**
• MP3 file size သည် 50MB အောက် ဖြစ်ရမည်
• Age-restricted videos များအတွက် `cookies.txt` လိုအပ်သည်
• Audio metadata (title, artist, thumbnail) ပါဝင်သည်

━━━━━━━━━━━━━━━━━━

**⚙️ Supported formats:**
YouTube, YouTube Shorts, YouTube Music

━━━━━━━━━━━━━━━━━━

**🏓 /ping** — Bot latency, uptime, CPU/RAM/Disk status စစ်ဆေးရန်
"""


def get_ydl_opts(output_path: str) -> dict:
    opts = {
        "format": "bestaudio/best",
        "outtmpl": os.path.join(output_path, "%(title)s.%(ext)s"),
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            },
            {
                "key": "FFmpegMetadata",
                "add_metadata": True,
            },
            {
                "key": "EmbedThumbnail",
            },
        ],
        "writethumbnail": True,
        "embedthumbnail": True,
        "addmetadata": True,
        "quiet": True,
        "no_warnings": True,
        "extract_flat": False,
    }

    if os.path.isfile(COOKIES_FILE):
        opts["cookiefile"] = COOKIES_FILE
        logger.info(f"Using cookies file: {COOKIES_FILE}")

    return opts


def get_search_ydl_opts(output_path: str) -> dict:
    opts = get_ydl_opts(output_path)
    return opts


def is_youtube_url(text: str) -> bool:
    return bool(YOUTUBE_URL_PATTERN.search(text))


def format_duration(seconds: int) -> str:
    if not seconds:
        return "Unknown"
    minutes = seconds // 60
    secs = seconds % 60
    return f"{minutes}:{secs:02d}"


async def download_audio(query: str, is_url: bool = False) -> dict:
    tmp_dir = tempfile.mkdtemp(prefix="mp3bot_")
    try:
        if is_url:
            search_query = query
        else:
            search_query = f"ytsearch1:{query}"

        ydl_opts = get_ydl_opts(tmp_dir)

        loop = asyncio.get_event_loop()

        def _download():
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(search_query, download=True)
                if "entries" in info:
                    info = info["entries"][0]
                return info

        info = await loop.run_in_executor(None, _download)

        if not info:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            return {"error": "no_results"}

        mp3_files = list(Path(tmp_dir).glob("*.mp3"))
        if not mp3_files:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            return {"error": "conversion_failed"}

        mp3_path = mp3_files[0]

        file_size_mb = mp3_path.stat().st_size / (1024 * 1024)
        if file_size_mb > MAX_FILE_SIZE_MB:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            return {
                "error": "file_too_large",
                "size_mb": round(file_size_mb, 1),
                "limit_mb": MAX_FILE_SIZE_MB,
            }

        title = info.get("title", "Unknown Title")
        artist = info.get("uploader") or info.get("artist") or "Unknown Artist"
        duration = info.get("duration", 0)
        thumbnail_url = info.get("thumbnail", "")

        safe_title = re.sub(r'[\\/*?:"<>|]', "", f"{artist} - {title}")
        safe_title = safe_title[:200].strip()
        new_mp3_path = Path(tmp_dir) / f"{safe_title}.mp3"
        mp3_path.rename(new_mp3_path)

        return {
            "success": True,
            "path": str(new_mp3_path),
            "tmp_dir": tmp_dir,
            "title": title,
            "artist": artist,
            "duration": format_duration(duration),
            "filename": f"{safe_title}.mp3",
            "size_mb": round(file_size_mb, 1),
        }

    except yt_dlp.utils.DownloadError as e:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        err_str = str(e).lower()
        if "sign in" in err_str or "age" in err_str or "login" in err_str:
            return {"error": "age_restricted"}
        if "no video" in err_str or "not found" in err_str or "unavailable" in err_str:
            return {"error": "no_results"}
        logger.error(f"DownloadError: {e}")
        return {"error": "download_failed", "detail": str(e)}
    except Exception as e:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        logger.error(f"Unexpected error: {e}")
        return {"error": "unknown", "detail": str(e)}


def format_uptime(seconds: float) -> str:
    seconds = int(seconds)
    days = seconds // 86400
    seconds %= 86400
    hours = seconds // 3600
    seconds %= 3600
    minutes = seconds // 60
    seconds %= 60
    return f"{days}days, {hours}h:{minutes:02d}m:{seconds:02d}s"


@app.on_message(filters.command("start"))
async def start_handler(client: Client, message: Message):
    await message.reply_text(WELCOME_TEXT, quote=False)


@app.on_message(filters.command("help"))
async def help_handler(client: Client, message: Message):
    await message.reply_text(HELP_TEXT, quote=False)


@app.on_message(filters.command("ping"))
async def ping_handler(client: Client, message: Message):
    start = time.time()
    sent = await message.reply_text("🏓 Pong!", quote=True)
    latency_ms = (time.time() - start) * 1000

    uptime_secs = time.time() - BOT_START_TIME
    cpu = psutil.cpu_percent(interval=0.2)
    ram = psutil.virtual_memory().percent
    disk = psutil.disk_usage("/").percent

    def bar(percent: float, length: int = 10) -> str:
        filled = int(percent / 100 * length)
        return "█" * filled + "░" * (length - filled)

    await sent.edit_text(
        f"🏓 **Pong!**\n\n"
        f"📡 **Latency:** `{latency_ms:.2f}ms`\n"
        f"⏱ **Uptime:** `{format_uptime(uptime_secs)}`\n\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🖥 **CPU:** `{cpu:.1f}%` {bar(cpu)}\n"
        f"🧠 **RAM:** `{ram:.1f}%` {bar(ram)}\n"
        f"💾 **Disk:** `{disk:.1f}%` {bar(disk)}\n"
        f"━━━━━━━━━━━━━━━━━━"
    )


@app.on_message(filters.command("song"))
async def song_handler(client: Client, message: Message):
    args = message.text.split(maxsplit=1)
    if len(args) < 2 or not args[1].strip():
        await message.reply_text(
            "❌ **အသုံးပြုနည်း မှားနေပါသည်!**\n\n"
            "**မှန်ကန်သောနည်း:**\n"
            "`/song https://youtu.be/xxxxx`\n"
            "`/song Song Name`\n\n"
            "အသေးစိတ်အတွက် `/help` ကို ကြည့်ပါ။",
            quote=True,
        )
        return

    query = args[1].strip()
    is_url = is_youtube_url(query)

    if "youtube.com" in query or "youtu.be" in query:
        if not is_url:
            await message.reply_text(
                "❌ **YouTube link မမှန်ပါ!**\n\n"
                "မှန်ကန်သော YouTube URL ကို ထည့်ပေးပါ။\n"
                "Example: `https://youtu.be/dQw4w9WgXcQ`",
                quote=True,
            )
            return

    status_msg = await message.reply_text(
        "🎵 **Downloading... Please wait**\n\n"
        f"{'🔗 Link' if is_url else '🔍 Search'}: `{query[:60]}{'...' if len(query) > 60 else ''}`\n\n"
        "⏳ Processing audio...",
        quote=True,
    )

    result = await download_audio(query, is_url=is_url)

    if "error" in result:
        error = result["error"]
        if error == "no_results":
            await status_msg.edit_text(
                "❌ **ရှာမတွေ့ပါ (No results found)**\n\n"
                "သီချင်းနာမည် သို့မဟုတ် link ကို စစ်ဆေးပြီး ထပ်ကြိုးစားပါ။"
            )
        elif error == "age_restricted":
            has_cookies = os.path.isfile(COOKIES_FILE)
            if has_cookies:
                await status_msg.edit_text(
                    "🔒 **Age-restricted video - Download မအောင်မြင်ပါ**\n\n"
                    "cookies.txt ထည့်ထားသော်လည်း video ကို access မရပါ။\n"
                    "Cookies ကို ပြန်စစ်ဆေးပါ (valid ဖြစ်/မဖြစ်)။"
                )
            else:
                await status_msg.edit_text(
                    "🔒 **Age-restricted video**\n\n"
                    "ဤ video ကို download လုပ်ရန် `cookies.txt` လိုအပ်သည်။\n\n"
                    "Bot admin ကို ဆက်သွယ်ပြီး cookies file ထည့်ပေးရန် တောင်းဆိုပါ။"
                )
        elif error == "file_too_large":
            await status_msg.edit_text(
                f"⚠️ **File size ကြီးလွန်းသည်**\n\n"
                f"File size: **{result.get('size_mb', '?')} MB**\n"
                f"Telegram limit: **{result.get('limit_mb', 50)} MB**\n\n"
                "File size ကြီးလွန်း၍ ပေးပို့၍ မရပါ။"
            )
        elif error == "conversion_failed":
            await status_msg.edit_text(
                "❌ **MP3 ပြောင်းမရပါ**\n\n"
                "ffmpeg ပြဿနာကြောင့် audio conversion မအောင်မြင်ပါ။\n"
                "Server ကို စစ်ဆေးပြီး ထပ်ကြိုးစားပါ။"
            )
        else:
            detail = result.get("detail", "")
            await status_msg.edit_text(
                f"❌ **Download မအောင်မြင်ပါ**\n\n"
                f"{'`' + detail[:200] + '`' if detail else 'မသိသောအမှားဖြစ်သည်'}\n\n"
                "ထပ်ကြိုးစားပါ သို့မဟုတ် link ကို စစ်ဆေးပါ။"
            )
        return

    try:
        await status_msg.edit_text(
            f"✅ **Download အောင်မြင်သည်!**\n\n"
            f"🎵 **{result['title']}**\n"
            f"👤 {result['artist']}\n"
            f"⏱ Duration: {result['duration']}\n"
            f"📦 Size: {result['size_mb']} MB\n\n"
            "📤 Uploading to Telegram..."
        )

        await client.send_audio(
            chat_id=message.chat.id,
            audio=result["path"],
            title=result["title"],
            performer=result["artist"],
            file_name=result["filename"],
            caption=f"🎵 **{result['title']}**\n👤 {result['artist']}",
            reply_to_message_id=message.id,
        )

        await status_msg.delete()

    except Exception as e:
        logger.error(f"Failed to send audio: {e}")
        await status_msg.edit_text(
            "❌ **Telegram သို့ ပေးပို့ရာတွင် အမှားဖြစ်သည်**\n\n"
            f"`{str(e)[:200]}`"
        )
    finally:
        tmp_dir = result.get("tmp_dir")
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    if not API_ID or not API_HASH or not BOT_TOKEN:
        logger.error("API_ID, API_HASH, BOT_TOKEN တွေ .env ထဲမှာ ထည့်ပေးပါ!")
        exit(1)

    logger.info("MP3 Music Bot စတင်နေသည်...")
    logger.info(f"Cookies file: {'Found ✓' if os.path.isfile(COOKIES_FILE) else 'Not found (age-restricted videos may fail)'}")
    app.run()
