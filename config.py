# All rights reserved.

from os import getenv

from dotenv import load_dotenv

load_dotenv()


def _get_int(name: str, default: int) -> int:
    val = getenv(name)
    if val is None or not str(val).strip():
        return default
    try:
        return int(str(val).strip())
    except ValueError:
        return default


class Config:
    def __init__(self):
        self.API_ID = _get_int("API_ID", 0)
        self.API_HASH = getenv("API_HASH")

        self.BOT_TOKEN = getenv("BOT_TOKEN")
        self.MONGO_URL = getenv("MONGO_URL")

        self.LOGGER_ID = _get_int("LOGGER_ID", 0)
        self.OWNER_ID = _get_int("OWNER_ID", 0)

        self.DURATION_LIMIT = _get_int("DURATION_LIMIT", 180) * 60
        self.QUEUE_LIMIT = _get_int("QUEUE_LIMIT", 30)
        self.PLAYLIST_LIMIT = _get_int("PLAYLIST_LIMIT", 25)
        self.AUTO_PLAY_LIMIT = _get_int("AUTO_PLAY_LIMIT", 15)
        self.MAX_ACTIVE_CALLS = _get_int("MAX_ACTIVE_CALLS", 5)

        # Single assistant session only to keep 512 MB RAM usage low
        self.SESSION1 = getenv("SESSION", None)

        self.SUPPORT_CHANNEL = getenv("SUPPORT_CHANNEL", "https://t.me/SonicX_Robot")
        self.SUPPORT_CHAT = getenv("SUPPORT_CHAT", "https://t.me/SonicXSupport")

        self.AUTO_LEAVE: bool = getenv("AUTO_LEAVE", "False").lower() == "true"
        self.AUTO_END: bool = getenv("AUTO_END", "False").lower() == "true"

        self.THUMB_GEN: bool = getenv("THUMB_GEN", "True").lower() == "true"
        self.VIDEO_PLAY: bool = getenv("VIDEO_PLAY", "True").lower() == "true"

        self.LANG_CODE = getenv("LANG_CODE", "en")

        # Keep at most one cookie URL
        self.COOKIES_URL = [
            url for url in (getenv("COOKIES_URL") or "").split(" ") if url
        ][:1]

        self.DEFAULT_THUMB = getenv(
            "DEFAULT_THUMB", "https://te.legra.ph/file/3e40a408286d4eda24191.jpg"
        )
        self.PING_IMG = getenv("PING_IMG", "https://files.catbox.moe/po5tim.jpg")
        self.START_IMG = getenv("START_IMG", "https://files.catbox.moe/np0eaw.png")

    def check(self):
        missing = [
            var
            for var in [
                "API_ID",
                "API_HASH",
                "BOT_TOKEN",
                "MONGO_URL",
                "LOGGER_ID",
                "OWNER_ID",
                "SESSION1",
            ]
            if not getattr(self, var)
        ]
        if missing:
            raise SystemExit(
                f"Missing required environment variables: {', '.join(missing)}"
            )
