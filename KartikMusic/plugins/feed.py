# All rights reserved.

from pyrogram import enums, filters, types

from KartikMusic import app, db

FEED_OPTIONS = ("Religious", "Normal", "VIP")


async def _set_feed_safe(chat_id: int, feed_type: str) -> str:
    setter = getattr(db, "set_group_feed", None)
    if callable(setter):
        res = await setter(chat_id, feed_type)
        if res in FEED_OPTIONS:
            return res
    return feed_type


async def get_explicit_group_feed(chat_id: int) -> str | None:
    if hasattr(db, "group_feed") and chat_id in db.group_feed:
        val = db.group_feed[chat_id]
        if val in FEED_OPTIONS:
            return val

    chatsdb = getattr(db, "chatsdb", None)
    if chatsdb is not None:
        try:
            doc = await chatsdb.find_one({"_id": chat_id})
            feed = doc.get("feed") if doc else None
            if feed in FEED_OPTIONS:
                if hasattr(db, "group_feed"):
                    db.group_feed[chat_id] = feed
                return feed
        except Exception:
            pass

    return None


def _feed_keyboard(chat_id: int) -> types.InlineKeyboardMarkup:
    return types.InlineKeyboardMarkup(
        [
            [
                types.InlineKeyboardButton(
                    "Religious", callback_data=f"feedset:{chat_id}:Religious"
                ),
                types.InlineKeyboardButton(
                    "Normal", callback_data=f"feedset:{chat_id}:Normal"
                ),
            ],
            [
                types.InlineKeyboardButton(
                    "VIP", callback_data=f"feedset:{chat_id}:VIP"
                ),
            ],
        ]
    )


async def send_dm_feed_prompt(
    client: app.__class__, chat_message: types.Message, reason_text: str | None = None
) -> None:
    me = app.me or await client.get_me()
    bot_username = client.username or me.username
    if not bot_username:
        return

    prompt_btn = types.InlineKeyboardMarkup(
        [
            [
                types.InlineKeyboardButton(
                    "Select Feed in DM",
                    url=f"https://t.me/{bot_username}?start=feed_{chat_message.chat.id}",
                )
            ]
        ]
    )
    body = (
        reason_text
        or "Please select a content feed (Religious, Normal, or VIP) for this group using the button below to open DM. Any group admin can choose or change it."
    )
    await chat_message.reply_text(
        body,
        reply_markup=prompt_btn,
        quote=True,
    )


async def require_group_feed(client: app.__class__, message: types.Message) -> bool:
    """Returns True if a feed is configured for the group; otherwise prompts admins and returns False."""
    if not message.chat or message.chat.type == enums.ChatType.PRIVATE:
        return True

    selected = await get_explicit_group_feed(message.chat.id)
    if selected in FEED_OPTIONS:
        return True

    await send_dm_feed_prompt(
        client,
        message,
        reason_text="Feed is not selected for this group yet. The bot will not play until a group admin selects Religious, Normal, or VIP in DM.",
    )
    return False


@app.on_message(filters.command(["feed", "setfeed"]) & filters.group & ~app.bl_users)
async def feed_command(client: app.__class__, message: types.Message):
    if not message.from_user:
        return
    try:
        member = await client.get_chat_member(message.chat.id, message.from_user.id)
        if member.status not in (
            enums.ChatMemberStatus.ADMINISTRATOR,
            enums.ChatMemberStatus.OWNER,
        ):
            return await message.reply_text("Only group admins can select or change the feed.")
    except Exception:
        return await message.reply_text("Unable to verify group admin status.")

    await send_dm_feed_prompt(client, message)


@app.on_callback_query(filters.regex(r"^feedset:(-?\d+):(Religious|Normal|VIP)$"))
async def on_feed_selected(client: app.__class__, query: types.CallbackQuery):
    _, raw_chat_id, feed_choice = query.data.split(":", 2)
    target_chat_id = int(raw_chat_id)

    try:
        member = await client.get_chat_member(target_chat_id, query.from_user.id)
        if member.status not in (
            enums.ChatMemberStatus.ADMINISTRATOR,
            enums.ChatMemberStatus.OWNER,
        ):
            return await query.answer(
                "Only group admins can select or change the feed.", show_alert=True
            )
    except Exception:
        return await query.answer("Unable to verify group admin status.", show_alert=True)

    await _set_feed_safe(target_chat_id, feed_choice)
    await query.message.edit_text(f"Group feed has been set to **{feed_choice}**.")
    try:
        await client.send_message(
            target_chat_id,
            f"Group content feed has been set to **{feed_choice}**.",
        )
    except Exception:
        pass
