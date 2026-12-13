# All rights reserved.

import asyncio
from pathlib import Path

from pyrogram import filters, types

from KartikMusic import Kartik, app, config, db, lang, queue, tg, yt
from KartikMusic.helpers import buttons, utils
from KartikMusic.helpers._play import checkUB
from KartikMusic.plugins.feed import (
    get_explicit_group_feed,
    is_content_allowed,
    require_group_feed,
)

SERVER_BUSY_MSG = (
    "⚠️ **Server Busy**\n\n"
    "The bot is currently busy serving active streams on the server. "
    "Please try again after a little while."
)


async def _is_server_at_capacity(chat_id: int) -> bool:
    max_calls = getattr(config, "MAX_ACTIVE_CALLS", 5)
    if not max_calls or max_calls <= 0:
        return False

    active_ids: set[int] = set()
    if hasattr(queue, "get_active_chats"):
        try:
            raw_active = queue.get_active_chats()
            if isinstance(raw_active, dict):
                active_ids.update(raw_active.keys())
            elif isinstance(raw_active, (list, set, tuple)):
                active_ids.update(raw_active)
        except Exception:
            pass

    if not active_ids and hasattr(queue, "active"):
        raw_map = getattr(queue, "active", {})
        if isinstance(raw_map, dict):
            active_ids.update(raw_map.keys())

    if chat_id in active_ids:
        return False

    return len(active_ids) >= max_calls


def playlist_to_queue(
    chat_id: int, tracks: list, feed_type: str | None = None
) -> tuple[str, int]:
    text = "<blockquote expandable>"
    added_count = 0
    for track in tracks:
        title = getattr(track, "title", "") or ""
        allowed, _ = is_content_allowed(feed_type, title)
        if not allowed:
            continue
        pos = queue.add(chat_id, track)
        added_count += 1
        text += f"<b>{pos}.</b> {track.title}\n"
    text = text[:1948] + "</blockquote>"
    return text, added_count


@app.on_message(
    filters.command(["play", "playforce", "vplay", "vplayforce"])
    & filters.group
    & ~app.bl_users
)
@lang.language()
@checkUB
async def play_hndlr(
    client: app.__class__,
    m: types.Message,
    force: bool = False,
    m3u8: bool = False,
    video: bool = False,
    url: str | None = None,
) -> None:
    if not await require_group_feed(client, m):
        return

    selected_feed = await get_explicit_group_feed(m.chat.id)

    cmd = m.command[0].lower() if m.command else "play"
    if cmd.endswith("force"):
        force = True
    if cmd.startswith("v"):
        video = True

    try:
        sent = await m.reply_text(m.lang["play_searching"])
    except Exception:
        sent = await app.send_message(m.chat.id, m.lang["play_searching"])

    if not await db.get_call(m.chat.id) and await _is_server_at_capacity(m.chat.id):
        return await sent.edit_text(SERVER_BUSY_MSG)

    del_cmd_task = (
        asyncio.create_task(m.delete())
        if await db.get_cmd_delete(m.chat.id)
        else None
    )

    file = None
    mention = m.from_user.mention if m.from_user else "User"
    media = tg.get_media(m.reply_to_message) if m.reply_to_message else None
    tracks = []
    search_query_text: str | None = None

    if media:
        sent.lang = m.lang
        file = await tg.download(m.reply_to_message, sent)

    elif m3u8:
        search_query_text = url
        file = await tg.process_m3u8(url, sent.id, video)

    elif url:
        search_query_text = url
        if "playlist" in url:
            await sent.edit_text(m.lang["playlist_fetch"])
            tracks = await yt.playlist(config.PLAYLIST_LIMIT, mention, url, video)

            if not tracks:
                return await sent.edit_text(m.lang["playlist_error"])

            filtered_tracks = []
            for item in tracks:
                item_title = getattr(item, "title", "") or ""
                ok, _ = is_content_allowed(selected_feed, item_title)
                if ok:
                    filtered_tracks.append(item)

            if not filtered_tracks:
                return await sent.edit_text(
                    f"No tracks in this playlist match the selected **{selected_feed}** feed filter."
                )

            tracks = filtered_tracks
            file = tracks[0]
            tracks.remove(file)
            file.message_id = sent.id
        else:
            file = await yt.search(url, sent.id, video=video)

        if not file:
            return await sent.edit_text(
                m.lang["play_not_found"].format(config.SUPPORT_CHAT)
            )

    elif len(m.command) >= 2:
        query = " ".join(m.command[1:])
        search_query_text = query
        allowed_query, reason = is_content_allowed(selected_feed, query)
        if not allowed_query:
            return await sent.edit_text(reason)

        file = await yt.search(query, sent.id, video=video)
        if not file:
            return await sent.edit_text(
                m.lang["play_not_found"].format(config.SUPPORT_CHAT)
            )

    if not file:
        return await sent.edit_text(m.lang["play_usage"])

    track_title = getattr(file, "title", "") or ""
    allowed_track, reason = is_content_allowed(
        selected_feed, f"{search_query_text or ''} {track_title}".strip()
    )
    if not allowed_track:
        return await sent.edit_text(reason)

    duration_limit = getattr(config, "DURATION_LIMIT", 0)
    if duration_limit and file.duration_sec and file.duration_sec > duration_limit:
        return await sent.edit_text(
            m.lang["play_duration_limit"].format(duration_limit // 60)
        )

    if await db.is_logger():
        asyncio.create_task(utils.play_log(m, sent.link, file.title, file.duration))

    file.user = mention
    file.video = video
    if force:
        current = queue.get_current(m.chat.id)
        if current and current.message_id:
            try:
                await app.delete_messages(m.chat.id, current.message_id)
            except Exception:
                pass
        queue.force_add(m.chat.id, file)
    else:
        position = queue.add(m.chat.id, file)

        if position != 0 or await db.get_call(m.chat.id):
            await sent.edit_text(
                m.lang["play_queued"].format(
                    position,
                    file.url,
                    file.title,
                    file.duration,
                    mention,
                ),
                reply_markup=buttons.play_queued(
                    m.chat.id, file.id, m.lang["play_now"]
                ),
            )
            if tracks:
                added, count = playlist_to_queue(m.chat.id, tracks, selected_feed)
                if count:
                    await app.send_message(
                        chat_id=m.chat.id,
                        text=m.lang["playlist_queued"].format(count) + added,
                    )
            return

    if not file.file_path:
        fname = f"downloads/{file.id}.{'mp4' if video else 'webm'}"
        if Path(fname).exists():
            file.file_path = fname
        else:
            file.file_path = await yt.download(file.id, video=video)

    await Kartik.play_media(chat_id=m.chat.id, message=sent, media=file)

    if del_cmd_task:
        try:
            await del_cmd_task
        except Exception:
            pass

    if not tracks:
        return
    added, count = playlist_to_queue(m.chat.id, tracks, selected_feed)
    if count:
        await app.send_message(
            chat_id=m.chat.id,
            text=m.lang["playlist_queued"].format(count) + added,
        )
