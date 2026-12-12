# All rights reserved.

from pyrogram import enums, filters, types

from KartikMusic import app, config, db, lang
from KartikMusic.helpers import buttons, utils
from KartikMusic.plugins.feed import (
    FEED_OPTIONS,
    _feed_keyboard,
    get_explicit_group_feed,
    require_group_feed,
    send_dm_feed_prompt,
)


@app.on_message(filters.command(["help"]) & filters.private & ~app.bl_users)
@lang.language()
async def _help(_, m: types.Message):
    await m.reply_text(
        text=m.lang["help_menu"],
        reply_markup=buttons.help_markup(m.lang),
    )


@app.on_message(filters.command(["start"]))
@lang.language()
async def start(client: app.__class__, message: types.Message):
    if (
        message.from_user
        and message.from_user.id in app.bl_users
        and message.from_user.id not in db.notified
    ):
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
                    "Only group admins can select or change the feed."
                )
        except Exception:
            return await message.reply_text(
                "Unable to verify group. Make sure the bot is in the group."
            )

        current_feed = await get_explicit_group_feed(target_chat_id)
        status_label = current_feed if current_feed in FEED_OPTIONS else "Not Selected"
        return await message.reply_text(
            f"Choose feed (<b>{status_label}</b>):",
            reply_markup=_feed_keyboard(target_chat_id),
        )

    if len(message.command) > 1 and message.command[1] == "help":
        return await _help(_, message)

    if message.chat.type != enums.ChatType.PRIVATE:
        if not await db.is_chat(message.chat.id):
            await utils.send_log(message, True)
            await db.add_chat(message.chat.id)
        if not await require_group_feed(client, message):
            return

    private = message.chat.type == enums.ChatType.PRIVATE
    user_name = message.from_user.first_name if message.from_user else "there"
    _text = (
        message.lang["start_pm"].format(user_name, app.name)
        if private
        else message.lang["start_gp"].format(app.name)
    )

    key = buttons.start_key(message.lang, private)
    try:
        await message.reply_photo(
            photo=config.START_IMG,
            caption=_text,
            reply_markup=key,
        )
    except Exception:
        await message.reply_text(
            text=_text,
            reply_markup=key,
        )

    if private and message.from_user:
        if await db.is_user(message.from_user.id):
            return
        await utils.send_log(message)
        await db.add_user(message.from_user.id)


@app.on_message(
    filters.command(["playmode", "settings"]) & filters.group & ~app.bl_users
)
@lang.language()
async def settings(client: app.__class__, message: types.Message):
    if not await require_group_feed(client, message):
        return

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
    )


@app.on_message(filters.new_chat_members, group=7)
@lang.language()
async def _new_member(client: app.__class__, message: types.Message):
    if message.chat.type != enums.ChatType.SUPERGROUP:
        return await message.chat.leave()

    for member in message.new_chat_members:
        if member.id == app.id:
            if not await db.is_chat(message.chat.id):
                await utils.send_log(message, True)
                await db.add_chat(message.chat.id)

            try:
                await send_dm_feed_prompt(client, message)
            except Exception:
                pass
            break
