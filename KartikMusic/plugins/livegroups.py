# All rights reserved.


import asyncio

from pyrogram import enums, errors, filters, types

from KartikMusic import app, db


async def _collect_all_known_chat_ids() -> list[int]:
    chat_ids: set[int] = set()

    for cid in await db.get_chats():
        if isinstance(cid, int) and cid < 0:
            chat_ids.add(cid)

    for coll_name in ("chatsdb", "assistantdb", "langdb", "authdb"):
        coll = getattr(db, coll_name, None)
        if coll is None:
            continue
        try:
            async for doc in coll.find({}, {"_id": 1}):
                cid = doc.get("_id")
                if isinstance(cid, int) and cid < 0:
                    chat_ids.add(cid)
        except Exception:
            pass

    return sorted(chat_ids)


@app.on_message(filters.command(["livegroups", "scanlist"]) & app.sudoers)
async def _live_groups(_, message: types.Message):
    status_msg = await message.reply_text(
        "🔍 Telegram par live check kar raha hoon ke bot kin-kin groups mein maujood hai..."
    )

    candidate_ids = await _collect_all_known_chat_ids()
    if not candidate_ids:
        return await status_msg.edit_text(
            "ℹ️ Koi chat ID nahi mili. Jis group mein bot add hai wahan ek baar koi command (jaise /ping) chalayein."
        )

    me = app.me or await app.get_me()
    active_chats: list[tuple[str, int, str, str]] = []
    dead_ids: list[int] = []

    for cid in candidate_ids:
        try:
            chat = await app.get_chat(cid)
            member = await app.get_chat_member(cid, me.id)
            if member.status in (
                enums.ChatMemberStatus.LEFT,
                enums.ChatMemberStatus.BANNED,
            ):
                dead_ids.append(cid)
                continue

            title = chat.title or "Unnamed Chat"
            ctype = chat.type.name.title()
            role = member.status.name.title()
            active_chats.append((title, cid, ctype, role))
        except (
            errors.ChannelInvalid,
            errors.PeerIdInvalid,
            errors.ChannelPrivate,
            errors.UserNotParticipant,
            errors.ChatIdInvalid,
        ):
            dead_ids.append(cid)
        except errors.FloodWait as fw:
            await asyncio.sleep(fw.value + 2)
        except Exception:
            dead_ids.append(cid)

        await asyncio.sleep(0.15)

    if not active_chats:
        return await status_msg.edit_text(
            f"ℹ️ Live check poora hua: <b>0</b> active groups mile (Dead/Invalid: <b>{len(dead_ids)}</b>)."
        )

    header = (
        f"📋 <b>Live Active Groups ({len(active_chats)})</b>\n"
        f"❌ <b>Dead/Left IDs:</b> <code>{len(dead_ids)}</code> "
        f"(saaf karne ke liye <code>/cleanchats</code> bhejein)\n\n"
    )

    lines: list[str] = []
    for idx, (title, cid, ctype, role) in enumerate(active_chats, start=1):
        lines.append(
            f"{idx}. <b>{title}</b>\n"
            f"    ├ ID: <code>{cid}</code>\n"
            f"    ├ Type: <code>{ctype}</code> | Role: <code>{role}</code>\n"
            f"    └ Leave: <code>/leavechat {cid}</code>"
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


@app.on_message(filters.command(["cleanchats"]) & app.sudoers)
async def _clean_dead_chats(_, message: types.Message):
    status_msg = await message.reply_text("🧹 Dead/Invalid groups clean kar raha hoon...")
    candidate_ids = await _collect_all_known_chat_ids()
    me = app.me or await app.get_me()
    removed = 0

    for cid in candidate_ids:
        try:
            member = await app.get_chat_member(cid, me.id)
            if member.status in (
                enums.ChatMemberStatus.LEFT,
                enums.ChatMemberStatus.BANNED,
            ):
                await db.rm_chat(cid)
                removed += 1
        except (
            errors.ChannelInvalid,
            errors.PeerIdInvalid,
            errors.ChannelPrivate,
            errors.UserNotParticipant,
            errors.ChatIdInvalid,
        ):
            await db.rm_chat(cid)
            removed += 1
        except errors.FloodWait as fw:
            await asyncio.sleep(fw.value + 2)
        except Exception:
            pass
        await asyncio.sleep(0.15)

    await status_msg.edit_text(
        f"✅ Cleanup complete: <b>{removed}</b> dead/invalid group IDs database se hata di gayi hain."
    )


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
        return await message.reply_text(
            "❌ Sahi numeric Chat ID dein (jaise <code>-1001234567890</code>)."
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
            f"⚠️ Chat {chat_title} se leave karne mein error aaya:\n"
            f"<code>{type(ex).__name__}: {ex}</code>"
        )

    try:
        await db.rm_chat(target_id)
    except Exception:
        pass

    await message.reply_text(
        f"✅ Bot ko {chat_title} se remove/leave kar diya gaya hai."
    )
