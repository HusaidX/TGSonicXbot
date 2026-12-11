# All rights reserved.

from pyrogram import enums, filters, types

from KartikMusic import app, db

FEED_OPTIONS = ("Religious", "Normal", "VIP")


async def _set_feed_safe(chat_id: int, feed_type: str) -> None:
    setter = getattr(db, "set_group_feed", None)
    if callable(setter):
        await setter(chat_id, feed_type)


async def _get_feed_safe(chat_id: int) -> str:
    getter = getattr(db, "get_group_feed", None)
    if callable(getter):
        feed = await getter(chat_id)
        if feed in FEED_OPTIONS:
            return feed
    return "Normal"


def _feed_keyboard(chat_id: int) -> types.InlineKeyboardMarkup:
    return types.InlineKeyboardMarkup(
        [
            [
                types.InlineKeyboardButton(
                    "🕌 Religious", callback_data=f"feedset:{chat_id}:Religious"
                ),
                types.InlineKeyboardButton(
                    "🎵 Normal", callback_data=f"feedset:{chat_id}:Normal"
                ),
            ],
            [
                types.InlineKeyboardButton(
                    "👑 VIP", callback_data=f"feedset:{chat_id}:VIP"
                ),
            ],
        ]
    )


async def send_dm_feed_prompt(client: app.__class__, chat_message: types.Message) -> None:
    me = await client.get_me()
    bot_username = client.username or me.username
    if not bot_username:
        return

    prompt_btn = types.InlineKeyboardMarkup(
        [
            [
                types.InlineKeyboardButton(
                    "⚙️ Personal Chat mein Feed Chunein",
                    url=f"https://t.me/{bot_username}?start=feed_{chat_message.chat.id}",
                )
            ]
        ]
    )
    await chat_message.reply_text(
        "Group ke liye **Content Feed** (`Religious`, `Normal`, `VIP`) set karne ke liye "
        "niche button par click karke personal chat mein option chunein:",
        reply_markup=prompt_btn,
        quote=True,
    )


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
            return await message.reply_text("Sirf group ke Admins feed set kar sakte hain.")
    except Exception:
        return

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
                "Sirf group ke Admins feed badal sakte hain.", show_alert=True
            )
    except Exception:
        return await query.answer("Group verify nahi ho paya.", show_alert=True)

    await _set_feed_safe(target_chat_id, feed_choice)
    await query.message.edit_text(
        f"✅ Group ke liye **{feed_choice}** feed set kar di gayi hai!"
    )
    try:
        await client.send_message(
            target_chat_id,
            f"📢 Admin ne is group ki feed **{feed_choice}** par set kar di hai.",
        )
    except Exception:
        pass
