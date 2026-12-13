# All rights reserved.

from pyrogram import Client

from KartikMusic import config, logger


class Userbot:
    def __init__(self):
        """
        Initializes a single assistant client to keep 512 MB RAM usage low.
        """
        self.clients = []
        self.one = Client(
            name="KartikUB1",
            api_id=config.API_ID,
            api_hash=config.API_HASH,
            session_string=config.SESSION1,
        )

    async def boot_client(self, num: int, ub: Client):
        """
        Boot the single assistant client and perform initial setup.
        """
        await ub.start()
        try:
            await ub.send_message(config.LOGGER_ID, "Assistant Started")
        except Exception:
            raise SystemExit(f"Assistant {num} failed to send message in log group.")

        ub.id = ub.me.id
        ub.name = ub.me.first_name
        ub.username = ub.me.username
        ub.mention = ub.me.mention
        self.clients = [ub]
        try:
            await ub.join_chat("fallenx")
        except Exception:
            pass
        logger.info(f"Assistant {num} started as @{ub.username}")

    async def boot(self):
        """
        Asynchronously starts the single assistant.
        """
        if config.SESSION1:
            await self.boot_client(1, self.one)

    async def exit(self):
        """
        Asynchronously stops the assistant.
        """
        if config.SESSION1 and getattr(self.one, "is_connected", False):
            await self.one.stop()
        logger.info("Assistant stopped.")
