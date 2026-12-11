# All rights reserved.

import asyncio

from pyrogram import enums, errors, filters, types

from KartikMusic import app, config, db

syncing = asyncio.Lock()


def _get_logs_chat_id() -> int | None:
    for attr in ("LOGGER_ID", "LOG_GROUP_ID", "LOGS_GROUP_ID"):
        val = getattr(config, attr, None)
        if isinstance(val, int) and val != 0:
            return val
    return None


async def _cleanup_stale_group(chat_id: int) -> None:
    try:
        if hasattr(db, "remove_chat"):
            await db.remove_chat(chat_id)
    except Exception:
        pass


async def run_group_sync() -> tuple[int, int]:
    groups = list(set(await db.get_chats()))
    active_count = 0
    removed_count = 0

    for chat_id in groups:
        for attempt in range(2):
            try:
                await app.send_chat_action(chat_id, enums.ChatAction.TYPING)
                active_count += 1
                await asyncio.sleep(0.25)
                break
            except errors.FloodWait as fw:
                await asyncio.sleep(fw.value + 3)
            except (
                errors.ChannelInvalid,
                errors.PeerIdInvalid,
                errors.ChannelPrivate,
                errors.ChatWriteForbidden,
            ):
                await _cleanup_stale_group(chat_id)
                removed_count += 1
                break
            except Exception:
                if attempt == 0:
                    await asyncio.sleep(1.0)
                    continue
                removed_count += 1
                break

    return active_count, removed_count


@app.on_message(filters.command(["sync"]) & app.sudoers)
async def _sync_groups(_, message: types.Message):
    logs_id = _get_logs_chat_id()
    if logs_id and message.chat.id != logs_id:
        return await message.reply_text(
            "Ye command sirf designated Logs Group mein hi kaam karegi."
        )

    if syncing.locked():
        return await message.reply_text(
            "⏳ Abhi group sync chal raha hai, thoda intezar karein."
        )

    status = await message.reply_text(
        "🔄 Sabhi groups ko ping aur sync kiya ja raha hai..."
    )
    async with syncing:
        active_count, removed_count = await run_group_sync()

    await status.edit_text(
        f"✅ **Group Sync Complete!**\n"
        f"• Active & Refreshed Groups: `{active_count}`\n"
        f"• Inactive/Removed Cleaned: `{removed_count}`\n\n"
        f"Ab aap `/broadcast` chala sakte hain."
    )
