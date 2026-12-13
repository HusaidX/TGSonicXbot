# All rights reserved.

import asyncio
import logging
import time
from contextlib import suppress
from logging.handlers import RotatingFileHandler

logging.basicConfig(
    format="[%(asctime)s - %(levelname)s] - %(name)s: %(message)s",
    datefmt="%d-%b-%y %H:%M:%S",
    handlers=[
        # Keep log footprint small for low-storage / 512 MB RAM environments
        RotatingFileHandler("log.txt", maxBytes=2097152, backupCount=1),
        logging.StreamHandler(),
    ],
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.ERROR)
logging.getLogger("ntgcalls").setLevel(logging.CRITICAL)
logging.getLogger("pymongo").setLevel(logging.ERROR)
logging.getLogger("pyrogram").setLevel(logging.ERROR)
logging.getLogger("pytgcalls").setLevel(logging.ERROR)
logger = logging.getLogger(__name__)


__version__ = "3.0.3"

from config import Config

config = Config()
config.check()
tasks = []
boot = time.time()

from KartikMusic.core.bot import Bot

app = Bot()

from KartikMusic.core.dir import ensure_dirs

ensure_dirs()

from KartikMusic.core.userbot import Userbot

userbot = Userbot()

from KartikMusic.core.mongo import MongoDB

db = MongoDB()

from KartikMusic.core.lang import Language

lang = Language()

from KartikMusic.core.telegram import Telegram
from KartikMusic.core.youtube import YouTube

tg = Telegram()
yt = YouTube()

from KartikMusic.helpers import Queue, Thumbnail

queue = Queue()
thumb = Thumbnail()

from KartikMusic.core.calls import TgCall

Kartik = TgCall()


async def stop() -> None:
    logger.info("Stopping...")
    with suppress(Exception):
        await thumb.close()
    for task in tasks:
        task.cancel()
        with suppress(asyncio.exceptions.CancelledError):
            await task

    with suppress(Exception):
        await userbot.exit()
    with suppress(Exception):
        await app.exit()
    with suppress(Exception):
        await db.close()

    logger.info("Stopped.\n")
