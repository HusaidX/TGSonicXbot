# All rights reserved.

import asyncio
import random
import time
from collections import defaultdict

from ntgcalls import (
    ConnectionError,
    ConnectionNotFound,
    RTMPStreamingUnsupported,
    TelegramServerError,
)
from pyrogram import errors
from pyrogram.types import InputMediaPhoto, Message
from pytgcalls import PyTgCalls, exceptions, types
from pytgcalls.pytgcalls_session import PyTgCallsSession

from KartikMusic import app, config, db, lang, logger, queue, thumb, userbot, yt
from KartikMusic.helpers import Media, Track, buttons
from KartikMusic.plugins.feed import FEED_OPTIONS, is_content_allowed

FEED_QUERIES: dict[str, list[str]] = {
    "Hindu": [
        "Hindu bhajan aarti devotional songs",
        "Krishna Shiv Hanuman bhajan",
        "Sanatan devotional music",
    ],
    "Muslim": [
        "Islamic nasheed naat devotional",
        "Calm islamic vocals recitation",
        "Spiritual islamic nasheeds",
    ],
    "Christian": [
        "Christian worship hymns gospel songs",
        "Peaceful christian praise music",
        "Gospel choir songs",
    ],
    "Sikh": [
        "Sikh shabad kirtan gurbani",
        "Amrit kirtan gurbani tracks",
        "Devotional shabad kirtan",
    ],
    "Buddhist": [
        "Buddhist chants meditation music",
        "Peaceful dharma chants",
        "Mindfulness buddhist music",
    ],
    "Jain": [
        "Jain bhajan stavan devotional",
        "Navkar mantra bhajan",
        "Peaceful jain stavan",
    ],
    "Parsi": [
        "Zoroastrian monajat prayer music",
        "Parsi devotional songs",
        "Peaceful zoroastrian chants",
    ],
    "Other": [
        "Peaceful acoustic instrumental music",
        "Relaxing ambient melodies",
        "Soothing classical instrumental",
    ],
}

SEARCH_TIMEOUT = 10.0
DOWNLOAD_TIMEOUT = 25.0


class TgCall(PyTgCalls):
    def __init__(self):
        self.clients = []
        self.restarting = defaultdict(int)
        self.prefetch_tasks = {}
        self._next_locks = defaultdict(asyncio.Lock)

    async def _fast_related(
        self, query: str, chat_id: int, video: bool = False
    ) -> Media | Track | None:
        try:
            return await asyncio.wait_for(
                yt.get_related(
                    query,
                    chat_id=chat_id,
                    video=video,
                    max_duration=config.DURATION_LIMIT,
                ),
                timeout=SEARCH_TIMEOUT,
            )
        except asyncio.TimeoutError:
            logger.debug(f"Search timed out ({SEARCH_TIMEOUT}s) for: {query}")
            return None
        except Exception as e:
            logger.debug(f"Search error for '{query}': {e}")
            return None

    async def _fast_download(
        self, media_id: str, video: bool = False
    ) -> str | None:
        if not media_id:
            return None
        try:
            return await asyncio.wait_for(
                yt.download(media_id, video=video),
                timeout=DOWNLOAD_TIMEOUT,
            )
        except asyncio.TimeoutError:
            logger.debug(f"Download timed out ({DOWNLOAD_TIMEOUT}s) for: {media_id}")
            return None
        except Exception as e:
            logger.debug(f"Download error for '{media_id}': {e}")
            return None

    async def _get_feed_type(self, chat_id: int) -> str | None:
        if hasattr(db, "group_feed") and chat_id in db.group_feed:
            val = db.group_feed[chat_id]
            if val in FEED_OPTIONS:
                return val

        getter = getattr(db, "get_group_feed", None)
        if callable(getter):
            try:
                feed = await getter(chat_id)
                if feed in FEED_OPTIONS:
                    return feed
            except Exception:
                pass

        chatsdb = getattr(db, "chatsdb", None)
        if chatsdb is not None:
            try:
                doc = await chatsdb.find_one({"_id": chat_id})
                feed = doc.get("feed") if doc else None
                if feed in FEED_OPTIONS:
                    return feed
            except Exception:
                pass

        return None

    def _track_matches_feed(
        self, feed_type: str | None, media: Media | Track | None
    ) -> bool:
        if not media or not feed_type or feed_type not in FEED_OPTIONS:
            return True
        title = (
            getattr(media, "title", None)
            or getattr(media, "name", None)
            or ""
        )
        channel = (
            getattr(media, "channel_name", None)
            or getattr(media, "channel", None)
            or ""
        )
        allowed, _ = is_content_allowed(feed_type, f"{title} {channel}".strip())
        return allowed

    async def _pick_feed_media(
        self, chat_id: int, video: bool = False
    ) -> Media | Track | None:
        feed_type = await self._get_feed_type(chat_id)
        if not feed_type:
            return None

        topics = FEED_QUERIES.get(feed_type, FEED_QUERIES["Other"])
        shuffled_topics = random.sample(topics, k=len(topics))

        for query in shuffled_topics:
            candidate = await self._fast_related(query, chat_id=chat_id, video=video)
            if candidate and self._track_matches_feed(feed_type, candidate):
                return candidate
        return None

    async def pause(self, chat_id: int) -> bool:
        client = await db.get_assistant(chat_id)
        await db.playing(chat_id, paused=True)

        media = queue.get_current(chat_id)
        if media and media.played_at:
            media.time += int(time.time() - media.played_at)
            media.played_at = None

        return await client.pause(chat_id)

    async def resume(self, chat_id: int) -> bool:
        client = await db.get_assistant(chat_id)
        await db.playing(chat_id, paused=False)

        media = queue.get_current(chat_id)
        if media:
            media.played_at = time.time()

        return await client.resume(chat_id)

    async def _safe_delete_message(self, chat_id: int, message_id: int) -> None:
        try:
            await app.delete_messages(chat_id, message_id)
        except (errors.ChannelInvalid, errors.PeerIdInvalid, errors.ChannelPrivate):
            logger.debug(
                f"Ignored invalid/private chat while deleting message in {chat_id}"
            )
        except Exception:
            pass

    async def _safe_send_message(self, chat_id: int, text: str, reply_markup=None):
        try:
            return await app.send_message(
                chat_id=chat_id, text=text, reply_markup=reply_markup
            )
        except (errors.ChannelInvalid, errors.PeerIdInvalid, errors.ChannelPrivate):
            logger.debug(
                f"Ignored invalid/private chat while sending message to {chat_id}"
            )
            return None
        except Exception:
            return None

    async def _safe_edit_text(
        self, message: Message | None, text: str, reply_markup=None
    ):
        if not message:
            return None
        try:
            return await message.edit_text(text=text, reply_markup=reply_markup)
        except (errors.ChannelInvalid, errors.PeerIdInvalid, errors.ChannelPrivate):
            return None
        except Exception:
            return None

    async def _prepare_next(self, chat_id: int) -> None:
        try:
            while await db.get_call(chat_id):
                if not await db.get_autoplay(chat_id):
                    await asyncio.sleep(10)
                    continue

                media = queue.get_current(chat_id)
                if not media or not media.duration_sec:
                    break

                played_sec = media.time
                if media.played_at:
                    played_sec += int(time.time() - media.played_at)

                remaining = media.duration_sec - played_sec

                if remaining <= 20:
                    feed_type = await self._get_feed_type(chat_id)
                    next_media = queue.get_next(chat_id, check=True)
                    if next_media and not self._track_matches_feed(feed_type, next_media):
                        next_media = None

                    if not next_media and await db.get_autoplay(chat_id):
                        target_track = None
                        if isinstance(media, Track):
                            target_track = media.id or media.url
                        else:
                            name = (
                                getattr(media, "name", None)
                                or getattr(media, "title", None)
                                or ""
                            )
                            channel = (
                                getattr(media, "channel_name", None)
                                or getattr(media, "channel", None)
                                or ""
                            )
                            target_track = f"{name} {channel}".strip()

                        if not target_track:
                            target_track = queue.get_last_autoplay_track_id(chat_id)

                        if target_track:
                            related = await self._fast_related(
                                target_track,
                                chat_id=chat_id,
                                video=getattr(media, "video", False),
                            )
                            if related and self._track_matches_feed(feed_type, related):
                                next_media = related

                        if not next_media:
                            next_media = await self._pick_feed_media(
                                chat_id, video=getattr(media, "video", False)
                            )

                        if next_media:
                            queue.add(chat_id, next_media)

                    if next_media and not next_media.file_path:
                        next_media.file_path = await self._fast_download(
                            next_media.id, video=next_media.video
                        )
                    break

                await asyncio.sleep(5)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"Error in prefetch for {chat_id}: {e}")
        finally:
            self.prefetch_tasks.pop(chat_id, None)

    async def stop(self, chat_id: int) -> None:
        if task := self.prefetch_tasks.pop(chat_id, None):
            task.cancel()

        media = queue.get_current(chat_id)
        if media and media.message_id:
            await self._safe_delete_message(chat_id, media.message_id)

        queue.clear(chat_id)
        try:
            await db.remove_call(chat_id)
            await db.set_loop(chat_id, 0)
        except Exception:
            pass
        self.restarting.pop(chat_id, None)

        try:
            client = await db.get_assistant(chat_id)
            if client:
                await client.leave_call(chat_id, close=False)
        except (errors.ChannelInvalid, errors.PeerIdInvalid, errors.ChannelPrivate):
            logger.debug(
                f"Ignored invalid/private chat while leaving call in {chat_id}"
            )
        except Exception:
            pass

    async def _play_with_timeout(
        self,
        client: PyTgCalls,
        chat_id: int,
        stream: types.MediaStream,
        timeout: float = 25.0,
    ) -> None:
        await asyncio.wait_for(client.play(chat_id, stream), timeout=timeout)

    def _build_ffmpeg_params(self, media_path: str, video: bool, seek_time: int) -> str:
        parts = ["-re"]
        if isinstance(media_path, str) and media_path.startswith(("http://", "https://")):
            parts.extend(
                [
                    "-reconnect 1",
                    "-reconnect_streamed 1",
                    "-reconnect_delay_max 5",
                ]
            )
        if seek_time > 1:
            parts.append(f"-ss {seek_time}")
        if not video:
            parts.append("-vn")
        return " ".join(parts)

    async def play_media(
        self,
        chat_id: int,
        message: Message,
        media: Media | Track,
        seek_time: int = 0,
    ) -> None:
        if task := self.prefetch_tasks.pop(chat_id, None):
            task.cancel()

        self.restarting[chat_id] += 1
        try:
            if await db.get_call(chat_id):
                await asyncio.sleep(0.2)
            client = await db.get_assistant(chat_id)
            _lang = await lang.get_lang(chat_id)
            _thumb_mode = await db.get_thumb_mode(chat_id)

            if not media.file_path:
                await self._safe_edit_text(
                    message, _lang["error_no_file"].format(config.SUPPORT_CHAT)
                )
                return await self.play_next(chat_id)

            ffmpeg_params = self._build_ffmpeg_params(
                media.file_path, bool(media.video), seek_time
            )

            stream = types.MediaStream(
                media_path=media.file_path,
                audio_parameters=types.AudioQuality.HIGH,
                video_parameters=types.VideoQuality.HD_720p,
                audio_flags=types.MediaStream.Flags.REQUIRED,
                video_flags=(
                    types.MediaStream.Flags.AUTO_DETECT
                    if media.video
                    else types.MediaStream.Flags.IGNORE
                ),
                ffmpeg_parameters=ffmpeg_params,
            )

            try:
                await self._play_with_timeout(client, chat_id, stream, timeout=25.0)
            except (
                asyncio.TimeoutError,
                TimeoutError,
                ConnectionError,
                ConnectionNotFound,
                TelegramServerError,
            ) as first_err:
                logger.warning(
                    f"Retrying client.play in {chat_id} after {type(first_err).__name__}: {first_err!r}"
                )
                if isinstance(media, Track) and media.id:
                    refreshed = await self._fast_download(media.id, video=media.video)
                    if refreshed:
                        media.file_path = refreshed
                        stream = types.MediaStream(
                            media_path=media.file_path,
                            audio_parameters=types.AudioQuality.HIGH,
                            video_parameters=types.VideoQuality.HD_720p,
                            audio_flags=types.MediaStream.Flags.REQUIRED,
                            video_flags=(
                                types.MediaStream.Flags.AUTO_DETECT
                                if media.video
                                else types.MediaStream.Flags.IGNORE
                            ),
                            ffmpeg_parameters=self._build_ffmpeg_params(
                                media.file_path, bool(media.video), seek_time
                            ),
                        )
                await asyncio.sleep(1.0)
                await self._play_with_timeout(client, chat_id, stream, timeout=25.0)

            media.played_at = time.time()
            if seek_time:
                media.time = seek_time
            else:
                media.time = 1
                await db.add_call(chat_id)
                text = _lang["play_media"].format(
                    media.url,
                    media.title,
                    media.duration,
                    media.user,
                )
                keyboard = buttons.controls(chat_id, lang=_lang)
                _thumb = (
                    (
                        await thumb.generate(media)
                        if isinstance(media, Track)
                        else config.DEFAULT_THUMB
                    )
                    if config.THUMB_GEN and _thumb_mode
                    else None
                )
                try:
                    if _thumb:
                        await message.edit_media(
                            media=InputMediaPhoto(
                                media=_thumb,
                                caption=text,
                            ),
                            reply_markup=keyboard,
                        )
                    else:
                        await message.edit_text(text, reply_markup=keyboard)
                except (
                    errors.ChannelInvalid,
                    errors.PeerIdInvalid,
                    errors.ChannelPrivate,
                ):
                    logger.debug(
                        f"Ignored invalid/private chat while updating UI in {chat_id}"
                    )
                except Exception:
                    if message and getattr(message, "id", None):
                        await self._safe_delete_message(chat_id, message.id)
                    if _thumb:
                        try:
                            sent = await app.send_photo(
                                chat_id=chat_id,
                                photo=_thumb,
                                caption=text,
                                reply_markup=keyboard,
                            )
                        except (
                            errors.ChannelInvalid,
                            errors.PeerIdInvalid,
                            errors.ChannelPrivate,
                        ):
                            sent = None
                        except Exception:
                            sent = None
                    else:
                        sent = await self._safe_send_message(
                            chat_id=chat_id,
                            text=text,
                            reply_markup=keyboard,
                        )
                    if sent:
                        media.message_id = sent.id

            self.prefetch_tasks[chat_id] = asyncio.create_task(
                self._prepare_next(chat_id)
            )
        except (
            errors.ChannelInvalid,
            errors.PeerIdInvalid,
            errors.ChannelPrivate,
        ) as e:
            logger.debug(f"Invalid/private chat in play_media for {chat_id}: {e}")
            await self.stop(chat_id)
        except FileNotFoundError:
            await self._safe_edit_text(
                message, _lang["error_no_file"].format(config.SUPPORT_CHAT)
            )
            await self.play_next(chat_id)
        except exceptions.NoActiveGroupCall:
            await self.stop(chat_id)
            await self._safe_edit_text(message, _lang["error_no_call"])
        except exceptions.NoAudioSourceFound:
            await self._safe_edit_text(message, _lang["error_no_audio"])
            await self.play_next(chat_id)
        except (
            asyncio.TimeoutError,
            TimeoutError,
            ConnectionError,
            ConnectionNotFound,
            TelegramServerError,
        ) as e:
            logger.warning(
                f"Stream/call transient error in {chat_id} [{type(e).__name__}]: {e!r}"
            )
            await self._safe_edit_text(message, _lang["error_tg_server"])
            await self.play_next(chat_id)
        except RTMPStreamingUnsupported:
            await self.stop(chat_id)
            await self._safe_edit_text(message, _lang["error_rtmp"])
        finally:
            await asyncio.sleep(1.5)
            self.restarting[chat_id] = max(0, self.restarting[chat_id] - 1)

    async def replay(self, chat_id: int) -> None:
        if not await db.get_call(chat_id):
            return

        media = queue.get_current(chat_id)
        if not media:
            return
        if media.message_id:
            await self._safe_delete_message(chat_id, media.message_id)
        _lang = await lang.get_lang(chat_id)
        msg = await self._safe_send_message(chat_id=chat_id, text=_lang["play_again"])
        if not msg:
            return
        media.message_id = msg.id
        await self.play_media(chat_id, msg, media)

    async def play_next(self, chat_id: int, skip_user: str | None = None) -> None:
        lock = self._next_locks[chat_id]
        if lock.locked():
            return

        async with lock:
            if task := self.prefetch_tasks.pop(chat_id, None):
                task.cancel()

            if loop := await db.get_loop(chat_id):
                await db.set_loop(chat_id, loop - 1)
                return await self.replay(chat_id)

            _lang = await lang.get_lang(chat_id)
            current = queue.get_current(chat_id)
            if current and current.message_id:
                await self._safe_delete_message(chat_id, current.message_id)

            feed_type = await self._get_feed_type(chat_id)
            media = queue.get_next(chat_id)
            if media and not self._track_matches_feed(feed_type, media):
                media = None

            if not media:
                if not await db.get_autoplay(chat_id):
                    await self._safe_send_message(
                        chat_id=chat_id, text=_lang["queue_finished"]
                    )
                    return

                is_video = getattr(current, "video", False) if current else False
                msg = await self._safe_send_message(
                    chat_id,
                    _lang["autoplay_skip"].format(skip_user)
                    if skip_user
                    else _lang["autoplay_next"],
                )

                media = await self._pick_feed_media(chat_id, video=is_video)
                if not media and current:
                    last_track = (
                        current.id
                        if isinstance(current, Track) and current.id
                        else (getattr(current, "title", None) or "")
                    )
                    if last_track:
                        related = await self._fast_related(
                            last_track, chat_id=chat_id, video=is_video
                        )
                        if related and self._track_matches_feed(feed_type, related):
                            media = related

                if media:
                    queue.add(chat_id, media)
                    media = queue.get_current(chat_id)

                    if media and not media.file_path:
                        media.file_path = await self._fast_download(
                            media.id, video=media.video
                        )

                    if media and media.file_path:
                        if msg:
                            media.message_id = msg.id
                        return await self.play_media(chat_id, msg, media)

                if msg:
                    await self._safe_edit_text(
                        msg,
                        "No matching track found right now; keeping voice chat active.",
                    )
                return

            msg = None
            if media.message_id:
                try:
                    msg = await app.get_messages(chat_id, media.message_id)
                    if not msg or not msg.id or msg.empty:
                        msg = None
                    else:
                        if getattr(media, "user", None) == "Autoplay":
                            text = (
                                _lang["autoplay_skip"].format(skip_user)
                                if skip_user
                                else _lang["autoplay_next"]
                            )
                        else:
                            text = (
                                _lang["play_skipped"].format(skip_user)
                                + "\n\n"
                                + _lang["play_next"]
                                if skip_user
                                else _lang["play_next"]
                            )
                        await self._safe_edit_text(msg, text)
                except (
                    errors.ChannelInvalid,
                    errors.PeerIdInvalid,
                    errors.ChannelPrivate,
                ):
                    await self.stop(chat_id)
                    return
                except Exception:
                    msg = None

            if not msg:
                if getattr(media, "user", None) == "Autoplay":
                    text = (
                        _lang["autoplay_skip"].format(skip_user)
                        if skip_user
                        else _lang["autoplay_next"]
                    )
                else:
                    text = (
                        _lang["play_skipped"].format(skip_user)
                        + "\n\n"
                        + _lang["play_next"]
                        if skip_user
                        else _lang["play_next"]
                    )
                msg = await self._safe_send_message(chat_id=chat_id, text=text)

            if not media.file_path:
                media.file_path = await self._fast_download(media.id, video=media.video)
                if not media.file_path:
                    if msg:
                        await self._safe_edit_text(
                            msg, _lang["error_no_file"].format(config.SUPPORT_CHAT)
                        )
                    return

            if msg:
                media.message_id = msg.id
            await self.play_media(chat_id, msg, media)

    async def ping(self) -> float:
        pings = [client.ping for client in self.clients]
        return round(sum(pings) / len(pings), 2)

    async def _delete_msg(self, message: Message, delay: int = 2):
        await asyncio.sleep(delay)
        try:
            await message.delete()
        except (errors.ChannelInvalid, errors.PeerIdInvalid, errors.ChannelPrivate):
            pass
        except Exception:
            pass

    async def decorators(self, client: PyTgCalls) -> None:
        @client.on_update()
        async def update_handler(_, update: types.Update) -> None:
            if isinstance(update, types.UpdatedGroupCallParticipant):
                if not await db.get_vclogger(update.chat_id):
                    return
                try:
                    user = await app.get_users(update.participant.user_id)
                except Exception:
                    return

                _lang = await lang.get_lang(update.chat_id)
                if update.action == types.GroupCallParticipant.Action.JOINED:
                    text = _lang["vclog_joined"].format(user.mention, user.id)
                elif update.action == types.GroupCallParticipant.Action.LEFT:
                    text = _lang["vclog_left"].format(user.mention, user.id)
                else:
                    return

                sent = await self._safe_send_message(update.chat_id, text)
                if sent:
                    asyncio.create_task(self._delete_msg(sent))

            elif isinstance(update, types.StreamEnded):
                if update.stream_type in (
                    types.StreamEnded.Type.AUDIO,
                    types.StreamEnded.Type.VIDEO,
                ):
                    if self.restarting.get(update.chat_id):
                        return
                    await self.play_next(update.chat_id)
            elif isinstance(update, types.ChatUpdate) and update.status in [
                types.ChatUpdate.Status.KICKED,
                types.ChatUpdate.Status.LEFT_GROUP,
                types.ChatUpdate.Status.CLOSED_VOICE_CHAT,
            ]:
                await self.stop(update.chat_id)

    async def boot(self) -> None:
        PyTgCallsSession.notice_displayed = True
        for ub in userbot.clients:
            client = PyTgCalls(ub)
            await client.start()
            self.clients.append(client)
            await self.decorators(client)
        logger.info("PyTgCalls client(s) started.")
