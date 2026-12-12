# All rights reserved.

import asyncio

from pyrogram import enums, filters, types

from KartikMusic import app, config, db, lang
from KartikMusic.helpers import buttons, utils
from KartikMusic.plugins.feed import (
    FEED_OPTIONS,
    _feed_keyboard,
    get_explicit_group_feed,
    send_dm_feed_prompt,
)

ALL_COMMANDS_HELP_TEXT = (
    "<b>Bot Commands</b>\n\n"
    "• <code>/feed</code> or <code>/setfeed</code> — Open the button prompt to select or change the group feed (Religious, Normal, VIP) in DM. Any group admin can update it.\n"
    "• <code>/sync</code> — Ping and refresh saved groups from the Logs Group before broadcasting.\n"
    "• <code>/livegroups</code> — Scan and list active groups where the bot is currently present.\n"
    "• <code>/cleanchats</code> — Remove dead or invalid group IDs from the database.\n"
    "• <code>/leavechat &lt;chat_id&gt;</code> — Leave a specific group and remove it from the database."
)


@app.on_message(filters.command(["help"]) & filters.private & ~app.bl_users)
@lang.language()
async def _help(_, m: types.Message):
    help_body = f"{m.lang['help_menu']}\n\n{ALL_COMMANDS_HELP_TEXT}"
    await m.reply_text(
        text=help_body,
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
                    "Only group admins can select or change the feed."
                )
        except Exception:
            return await message.reply_text(
                "Unable to verify group. Make sure the bot is in the group."
            )

        current_feed = await get_explicit_group_feed(target_chat_id)
        status_label = current_feed if current_feed in FEED_OPTIONS else "Not Selected"
        return await message.reply_text(
            f"Select a content feed for the group (Current: **{status_label}**):",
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
        if not await db.is_chat(message.chat.id):
            await utils.send_log(message, True)
            await db.add_chat(message.chat.id)
        if await get_explicit_group_feed(message.chat.id) not in FEED_OPTIONS:
            try:
                await send_dm_feed_prompt(client, message)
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
