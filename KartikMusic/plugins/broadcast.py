# All rights reserved.

import asyncio
import os

from pyrogram import enums, errors, filters, types

from KartikMusic import app, config, db, lang, logger

broadcasting = asyncio.Lock()
syncing = asyncio.Lock()


def _get_logs_chat_id() -> int | None:
    for attr in ("LOGGER_ID", "LOG_GROUP_ID", "LOGS_GROUP_ID"):
        val = getattr(config, attr, None)
        if isinstance(val, int) and val != 0:
            return val
    return None


async def _cleanup_stale_chat(chat_id: int, is_group: bool) -> None:
    try:
        if is_group and hasattr(db, "remove_chat"):
            await db.remove_chat(chat_id)
        elif not is_group and hasattr(db, "remove_user"):
            await db.remove_user(chat_id)
    except Exception:
        pass


async def _run_group_sync() -> tuple[int, int]:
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
                await _cleanup_stale_chat(chat_id, is_group=True)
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

    if syncing.locked() or broadcasting.locked():
        return await message.reply_text(
            "⏳ Abhi sync ya broadcast process chal raha hai, thoda intezar karein."
        )

    status = await message.reply_text(
        "🔄 Sabhi groups ko ping aur sync kiya ja raha hai..."
    )
    async with syncing:
        active_count, removed_count = await _run_group_sync()

    await status.edit_text(
        f"✅ **Group Sync Complete!**\n"
        f"• Active & Refreshed Groups: `{active_count}`\n"
        f"• Inactive/Removed Cleaned: `{removed_count}`\n\n"
        f"Ab aap `/broadcast` chala sakte hain."
    )


@app.on_message(filters.command(["broadcast"]) & app.sudoers)
@lang.language()
async def _broadcast(_, message: types.Message):
    logs_id = _get_logs_chat_id()
    if logs_id and message.chat.id != logs_id:
        return await message.reply_text(
            "Broadcast sirf Logs Group se hi bheja ja sakta hai."
        )

    if not message.reply_to_message:
        return await message.reply_text(message.lang["gcast_usage"])

    if broadcasting.locked() or syncing.locked():
        return await message.reply_text(message.lang["gcast_active"])

    msg = message.reply_to_message
    copy = "-copy" in message.command
    count, ucount = 0, 0
    groups, users = set(), set()
    sent = await message.reply_text(message.lang["gcast_start"])

    if "-nochat" not in message.command:
        groups = set(await db.get_chats())
    if "-user" in message.command:
        users = set(await db.get_users())

    chats = list(groups | users)
    failed_lines: list[str] = []

    async with broadcasting:
        for chat in chats:
            is_group = chat in groups
            delivered = False

            for attempt in range(2):
                try:
                    if copy:
                        await msg.copy(chat, reply_markup=msg.reply_markup)
                    else:
                        await msg.forward(chat)

                    if is_group:
                        count += 1
                    else:
                        ucount += 1
                    delivered = True
                    break
                except errors.FloodWait as fw:
                    await asyncio.sleep(fw.value + 5)
                except (
                    errors.ChannelInvalid,
                    errors.PeerIdInvalid,
                    errors.ChannelPrivate,
                    errors.ChatWriteForbidden,
                    errors.UserIsBlocked,
                    errors.InputUserDeactivated,
                ) as perm_err:
                    await _cleanup_stale_chat(chat, is_group)
                    failed_lines.append(f"{chat} - {type(perm_err).__name__}: {perm_err}")
                    break
                except Exception as ex:
                    if attempt == 0:
                        await asyncio.sleep(1.5)
                        continue
                    logger.debug(f"Broadcast failed for {chat}: {ex}")
                    failed_lines.append(f"{chat} - {type(ex).__name__}: {ex}")
                    break

            if delivered:
                await asyncio.sleep(0.25)

    text = message.lang["gcast_end"].format(count, ucount)
    error_file = "errors.txt"

    if failed_lines:
        try:
            with open(error_file, "w", encoding="utf-8") as f:
                f.write("\n".join(failed_lines) + "\n")
            await message.reply_document(
                document=error_file,
                caption=text,
            )
        finally:
            if os.path.exists(error_file):
                try:
                    os.remove(error_file)
                except Exception:
                    pass

    await sent.edit_text(text)
