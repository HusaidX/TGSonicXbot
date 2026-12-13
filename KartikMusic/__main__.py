# All rights reserved.

import asyncio
import importlib
import os
import signal
from contextlib import suppress

from aiohttp import web

from KartikMusic import Kartik, app, config, db, logger, stop, thumb, userbot, yt
from KartikMusic.plugins import all_modules


async def idle():
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGABRT):
        with suppress(NotImplementedError):
            loop.add_signal_handler(sig, stop_event.set)
    await stop_event.wait()


async def start_web_server():
    port = int(os.environ.get("PORT", 8080))

    async def health_check(request):
        return web.Response(text="OK", status=200)

    web_app = web.Application()
    web_app.router.add_get("/", health_check)
    web_app.router.add_get("/health", health_check)

    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info(f"Web server started on port {port}.")
    return runner


async def run_startup_sync_if_available():
    sync_fn = getattr(db, "sync_all_groups", None)
    if callable(sync_fn):
        with suppress(Exception):
            await sync_fn()
            logger.info("Background group sync completed.")


async def main():
    runner = None
    sync_task = None
    try:
        runner = await start_web_server()
        await db.connect()
        await thumb.start()
        await app.boot()
        await userbot.boot()
        await Kartik.boot()

        for module in all_modules:
            importlib.import_module(f"KartikMusic.plugins.{module}")
        logger.info(f"Loaded {len(all_modules)} modules.")

        if config.COOKIES_URL:
            await yt.save_cookies(config.COOKIES_URL)

        sudoers = await db.get_sudoers()
        app.sudoers.update(sudoers)
        app.bl_users.update(await db.get_blacklisted())
        logger.info(f"Loaded {len(app.sudoers)} sudo users.")

        sync_task = asyncio.create_task(run_startup_sync_if_available())
        await idle()
    finally:
        if sync_task and not sync_task.done():
            sync_task.cancel()
            with suppress(asyncio.CancelledError):
                await sync_task
        with suppress(Exception):
            await stop()
        with suppress(Exception):
            await db.close()
        if runner:
            with suppress(Exception):
                await runner.cleanup()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
