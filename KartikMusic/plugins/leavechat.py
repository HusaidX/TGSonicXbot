# All rights reserved.

from pyrogram import errors, filters, types

from KartikMusic import app, db


@app.on_message(filters.command(["leavechat", "removegroup"]) & app.sudoers)
async def _leave_chat(_, message: types.Message):
    if len(message.command) < 2:
        return await message.reply_text(
            "Usage: <code>/leavechat -100xxxxxxxxxx</code>"
        )

    raw_id = message.command[1].strip()
    try:
        target_id = int(raw_id)
    except ValueError:
        return await message.reply_text(
            "Please provide a valid numeric Chat ID (for example: <code>-1001234567890</code>)."
        )

    chat_title = f"<code>{target_id}</code>"
    try:
        chat_obj = await app.get_chat(target_id)
        if chat_obj and chat_obj.title:
            chat_title = f"{chat_obj.title} (<code>{target_id}</code>)"
    except Exception:
        pass

    try:
        await app.leave_chat(target_id)
    except errors.UserNotParticipant:
        pass
    except Exception as ex:
        return await message.reply_text(
            f"Failed to leave chat {chat_title}:\n"
            f"<code>{type(ex).__name__}: {ex}</code>"
        )

    try:
        await db.rm_chat(target_id)
    except Exception:
        pass

    await message.reply_text(
        f"Bot has left and removed {chat_title}."
    )
