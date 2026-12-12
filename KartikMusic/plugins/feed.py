# All rights reserved.

import re
from pyrogram import enums, filters, types

from KartikMusic import app, db

FEED_OPTIONS = (
    "Hindu",
    "Muslim",
    "Christian",
    "Sikh",
    "Buddhist",
    "Jain",
    "Parsi",
    "Other",
)

# Cross-feed / sensitive terms to block per selected feed category
_BLOCKED_KEYWORDS_BY_FEED: dict[str, tuple[str, ...]] = {
    "Hindu": (
        "allah",
        "quran",
        "koran",
        "namaz",
        "azan",
        "islamic",
        "muslim",
        "shia",
        "sunni",
        "bible",
        "jesus",
        "christian",
        "church",
        "waheguru",
        "gurbani",
        "guru granth",
        "sikh",
        "buddha",
        "dhamma",
        "buddhist",
        "jain",
        "mahavir",
        "zoroastrian",
        "parsi",
        "ahura",
    ),
    "Muslim": (
        "bhajan",
        "aarti",
        "hanuman",
        "shiva",
        "shiv",
        "krishna",
        "ram",
        "rama",
        "durga",
        "kali",
        "hindu",
        "sanatan",
        "gita",
        "geeta",
        "bible",
        "jesus",
        "christian",
        "church",
        "waheguru",
        "gurbani",
        "sikh",
        "buddha",
        "buddhist",
        "jain",
        "mahavir",
        "parsi",
    ),
    "Christian": (
        "bhajan",
        "aarti",
        "hanuman",
        "shiva",
        "shiv",
        "krishna",
        "ram",
        "rama",
        "durga",
        "hindu",
        "sanatan",
        "allah",
        "quran",
        "koran",
        "namaz",
        "azan",
        "muslim",
        "shia",
        "sunni",
        "waheguru",
        "gurbani",
        "sikh",
        "buddha",
        "buddhist",
        "jain",
        "parsi",
    ),
    "Sikh": (
        "bhajan",
        "aarti",
        "hanuman",
        "shiva",
        "krishna",
        "durga",
        "hindu",
        "allah",
        "quran",
        "koran",
        "namaz",
        "muslim",
        "shia",
        "sunni",
        "bible",
        "jesus",
        "christian",
        "church",
        "buddha",
        "buddhist",
        "jain",
        "parsi",
    ),
    "Buddhist": (
        "bhajan",
        "aarti",
        "hanuman",
        "shiva",
        "krishna",
        "durga",
        "hindu",
        "allah",
        "quran",
        "koran",
        "namaz",
        "muslim",
        "shia",
        "sunni",
        "bible",
        "jesus",
        "christian",
        "church",
        "waheguru",
        "gurbani",
        "sikh",
        "jain",
        "parsi",
    ),
    "Jain": (
        "bhajan",
        "aarti",
        "hanuman",
        "shiva",
        "krishna",
        "durga",
        "hindu",
        "allah",
        "quran",
        "koran",
        "namaz",
        "muslim",
        "shia",
        "sunni",
        "bible",
        "jesus",
        "christian",
        "church",
        "waheguru",
        "gurbani",
        "sikh",
        "buddha",
        "buddhist",
        "parsi",
    ),
    "Parsi": (
        "bhajan",
        "aarti",
        "hanuman",
        "shiva",
        "krishna",
        "durga",
        "hindu",
        "allah",
        "quran",
        "koran",
        "namaz",
        "muslim",
        "shia",
        "sunni",
        "bible",
        "jesus",
        "christian",
        "church",
        "waheguru",
        "gurbani",
        "sikh",
        "buddha",
        "buddhist",
        "jain",
    ),
    "Other": (),
}

# Generally offensive / hate / derogatory words to block across filtered feeds
_GENERAL_OFFENSIVE_WORDS: tuple[str, ...] = (
    "gali",
    "gaali",
    "abuse",
    "hate",
    "insult",
    "slur",
    "anti-",
)


def is_content_allowed(feed_type: str | None, text: str | None) -> tuple[bool, str]:
    """
    Returns (is_allowed, reason).
    Checks title/query against selected feed category and offensive terms.
    """
    if not text or not feed_type or feed_type not in FEED_OPTIONS:
        return True, ""

    lowered = re.sub(r"\s+", " ", text.lower()).strip()

    for bad_word in _GENERAL_OFFENSIVE_WORDS:
        if bad_word in lowered:
            return False, f"Blocked by <b>{feed_type}</b> feed content filter."

    for blocked in _BLOCKED_KEYWORDS_BY_FEED.get(feed_type, ()):
        pattern = r"\b" + re.escape(blocked) + r"\b"
        if re.search(pattern, lowered):
            return (
                False,
                f"This content does not match the selected <b>{feed_type}</b> feed.",
            )

    return True, ""


async def _set_feed_safe(chat_id: int, feed_type: str) -> str:
    setter = getattr(db, "set_group_feed", None)
    if callable(setter):
        res = await setter(chat_id, feed_type)
        if res in FEED_OPTIONS:
            return res
    if hasattr(db, "group_feed"):
        db.group_feed[chat_id] = feed_type
    chatsdb = getattr(db, "chatsdb", None)
    if chatsdb is not None:
        try:
            await chatsdb.update_one(
                {"_id": chat_id}, {"$set": {"feed": feed_type}}, upsert=True
            )
        except Exception:
            pass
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
    rows: list[list[types.InlineKeyboardButton]] = []
    for i in range(0, len(FEED_OPTIONS), 2):
        pair = FEED_OPTIONS[i : i + 2]
        rows.append(
            [
                types.InlineKeyboardButton(
                    opt, callback_data=f"feedset:{chat_id}:{opt}"
                )
                for opt in pair
            ]
        )
    return types.InlineKeyboardMarkup(rows)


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
        or "Feed is not selected for this group. Please choose a feed in DM using the button below."
    )
    await chat_message.reply_text(
        body,
        reply_markup=prompt_btn,
    )


async def require_group_feed(client: app.__class__, message: types.Message) -> bool:
    if not message.chat or message.chat.type == enums.ChatType.PRIVATE:
        return True

    selected = await get_explicit_group_feed(message.chat.id)
    if selected in FEED_OPTIONS:
        return True

    await send_dm_feed_prompt(
        client,
        message,
        reason_text="Please select a feed in DM first. The bot will not work or play in this group until a feed is selected.",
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
            return await message.reply_text(
                "Only group admins can select or change the feed."
            )
    except Exception:
        return await message.reply_text("Unable to verify group admin status.")

    await send_dm_feed_prompt(client, message)


@app.on_callback_query(
    filters.regex(
        r"^feedset:(-?\d+):(Hindu|Muslim|Christian|Sikh|Buddhist|Jain|Parsi|Other)$"
    )
)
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
        return await query.answer(
            "Unable to verify group admin status.", show_alert=True
        )

    await _set_feed_safe(target_chat_id, feed_choice)
    await query.message.edit_text(f"Feed set to <b>{feed_choice}</b>.")
    try:
        await client.send_message(
            target_chat_id,
            f"Feed set to <b>{feed_choice}</b>. The bot is now active for this group.",
        )
    except Exception:
        pass
