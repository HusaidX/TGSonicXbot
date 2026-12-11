# All rights reserved.

import asyncio

from pyrogram import enums, filters, types

from KartikMusic import app, config, db, lang
from KartikMusic.helpers import buttons, utils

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


@app.on_message(filters.command(["help"]) & filters.private & ~app.bl_users)
@lang.language()
async def _help(_, m: types.Message):
    await m.reply_text(
        text=m.lang["help_menu"],
        reply_markup=buttons.help_markup(m.lang),
        quote=True,
    )


@app.on_message(filters.command(["start"]))
@lang.language()
async def start(client: app.__class__, message: types.Message):
    if message.from_user.id in app.bl_users and message.from_user.id not in db.notified:
        return await message.reply_text(message.lang["bl_user_notify"])

    if (
        message.chat.type == enums.ChatType.PRIVATE
        and len(message.command) > 1
        and message.command[1].startswith("feed_")
    ):
        try:
            target_chat_id = int(message.command[1].split("_", 1)[1])
        except ValueError:
            return await message.reply_text("Invalid group link.")

        try:
            member = await client.get_chat_member(target_chat_id, message.from_user.id)
            if member.status not in (
                enums.ChatMemberStatus.ADMINISTRATOR,
                enums.ChatMemberStatus.OWNER,
            ):
                return await message.reply_text(
                    "Sirf group ke Admins hi feed select kar sakte hain."
                )
        except Exception:
            return await message.reply_text(
                "Group verify nahi ho paya. Ensure karein ki bot group mein maujood hai."
            )

        current_feed = await _get_feed_safe(target_chat_id)
        return await message.reply_text(
            f"Group ke liye **Content Feed** chunein (Current: **{current_feed}**):",
            reply_markup=_feed_keyboard(target_chat_id),
        )

    if len(message.command) > 1 and message.command[1] == "help":
        return await _help(_, message)

    private = message.chat.type == enums.ChatType.PRIVATE
    _text = (
        message.lang["start_pm"].format(message.from_user.first_name, app.name)
        if private
        else message.lang["start_gp"].format(app.name)
    )

    key = buttons.start_key(message.lang, private)
    await message.reply_photo(
        photo=config.START_IMG,
        caption=_text,
        reply_markup=key,
    )

    if private:
        if await db.is_user(message.from_user.id):
            return
        await utils.send_log(message)
        await db.add_user(message.from_user.id)
    else:
        if await db.is_chat(message.chat.id):
            return
        await utils.send_log(message, True)
        await db.add_chat(message.chat.id)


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


@app.on_message(
    filters.command(["playmode", "settings"]) & filters.group & ~app.bl_users
)
@lang.language()
async def settings(_, message: types.Message):
    admin_only = await db.get_play_mode(message.chat.id)
    cmd_delete = await db.get_cmd_delete(message.chat.id)
    thumbnail = await db.get_thumb_mode(message.chat.id)
    autoplay = await db.get_autoplay(message.chat.id)
    _language = await db.get_lang(message.chat.id)
    await message.reply_text(
        text=message.lang["start_settings"].format(message.chat.title),
        reply_markup=buttons.settings_markup(
            message.lang,
            admin_only,
            cmd_delete,
            autoplay,
            thumbnail,
            _language,
            message.chat.id,
        ),
        quote=True,
    )


@app.on_message(filters.new_chat_members, group=7)
@lang.language()
async def _new_member(client: app.__class__, message: types.Message):
    if message.chat.type != enums.ChatType.SUPERGROUP:
        return await message.chat.leave()

    await asyncio.sleep(3)
    for member in message.new_chat_members:
        if member.id == app.id:
            if not await db.is_chat(message.chat.id):
                await utils.send_log(message, True)
                await db.add_chat(message.chat.id)

            bot_username = client.username or (await client.get_me()).username
            if bot_username:
                prompt_btn = types.InlineKeyboardMarkup(
                    [
                        [
                            types.InlineKeyboardButton(
                                "⚙️ Personal Chat mein Feed Chunein",
                                url=f"https://t.me/{bot_username}?start=feed_{message.chat.id}",
                            )
                        ]
                    ]
                )
                try:
                    await message.reply_text(
                        "Shukriya mujhe add karne ke liye! Kripya personal chat mein jaakar group ke liye **Feed** (`Religious`, `Normal`, `VIP`) chunein:",
                        reply_markup=prompt_btn,
                    )
                except Exception:
                    pass
