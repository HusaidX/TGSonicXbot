# All rights reserved.


from pyrogram import enums, errors, filters, types

from KartikMusic import app, db


def _is_group_or_channel(chat_type: enums.ChatType) -> bool:
    return chat_type in (
        enums.ChatType.GROUP,
        enums.ChatType.SUPERGROUP,
        enums.ChatType.CHANNEL,
    )


@app.on_message(filters.command(["livegroups", "scanlist"]) & app.sudoers)
async def _live_groups(_, message: types.Message):
    status_msg = await message.reply_text("🔍 Live scan kar raha hoon, thoda rukiye...")

    found_chats: list[tuple[str, int, str]] = []
    try:
        async for dialog in app.get_dialogs():
            chat = dialog.chat
            if not chat or not _is_group_or_channel(chat.type):
                continue
            title = chat.title or "Unnamed Chat"
            ctype = chat.type.name.title()
            found_chats.append((title, chat.id, ctype))
    except Exception as ex:
        return await status_msg.edit_text(
            f"❌ Live scan mein error aaya:\n<code>{type(ex).__name__}: {ex}</code>"
        )

    if not found_chats:
        return await status_msg.edit_text(
            "ℹ️ Live scan mein koi group ya channel nahi mila."
        )

    header = f"📋 <b>Live Groups & Channels List ({len(found_chats)})</b>\n\n"
    lines: list[str] = []
    for idx, (title, cid, ctype) in enumerate(found_chats, start=1):
        lines.append(
            f"{idx}. <b>{title}</b>\n"
            f"    ├ ID: <code>{cid}</code>\n"
            f"    └ Type: <code>{ctype}</code>"
        )

    chunk = header
    first_sent = False
    for line in lines:
        entry = line + "\n\n"
        if len(chunk) + len(entry) > 3900:
            if not first_sent:
                await status_msg.edit_text(chunk.strip())
                first_sent = True
            else:
                await message.reply_text(chunk.strip())
            chunk = entry
        else:
            chunk += entry

    if chunk.strip():
        if not first_sent:
            await status_msg.edit_text(chunk.strip())
        else:
            await message.reply_text(chunk.strip())


@app.on_message(filters.command(["leavechat", "removegroup"]) & app.sudoers)
async def _leave_chat(_, message: types.Message):
    if len(message.command) < 2:
        return await message.reply_text(
            "Istemaal: <code>/leavechat -100xxxxxxxxxx</code>"
        )

    raw_id = message.command[1].strip()
    try:
        target_id = int(raw_id)
    except ValueError:
        return await message.reply_text("❌ Sahi numeric Chat ID dein (jaise <code>-1001234567890</code>).")

    chat_title = str(target_id)
    try:
        chat_obj = await app.get_chat(target_id)
        if chat_obj and chat_obj.title:
            chat_title = f"{chat_obj.title} (<code>{target_id}</code>)"
        else:
            chat_title = f"<code>{target_id}</code>"
    except Exception:
        chat_title = f"<code>{target_id}</code>"

    try:
        await app.leave_chat(target_id)
    except errors.UserNotParticipant:
        pass
    except Exception as ex:
        return await message.reply_text(
            f"⚠️ Chat {chat_title} se leave karne mein error aaya:\n"
            f"<code>{type(ex).__name__}: {ex}</code>"
        )

    try:
        if hasattr(db, "rm_chat"):
            await db.rm_chat(target_id)
        elif hasattr(db, "remove_chat"):
            await db.remove_chat(target_id)
    except Exception:
        pass

    await message.reply_text(
        f"✅ Bot ko {chat_title} se remove/leave kar diya gaya hai."
    )
