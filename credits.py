"""Format a matching credit on the outgoing copy only."""
import re
from copy import copy

from pyrogram import enums


CREDIT = re.compile(r"(?<=Extracted By :) (?:DHURANDHAR X YALINA|Meher One Org)(?= ❤)")
NAME = " Meher One Org (@Meher_284)"


def branded_copy(message):
    field, metadata = ("text", "entities") if message.text else ("caption", "caption_entities")
    text = getattr(message, field, None)
    if not text or not CREDIT.search(text):
        return message
    result = copy(message)
    # Pyrogram drops the client reference when copying a Message.
    result._client = message._client
    entities = [copy(item) for item in (getattr(message, metadata, None) or [])]
    for match in reversed(list(CREDIT.finditer(text))):
        # Telegram measures formatting offsets in UTF-16 code units.
        start = len(text[:match.start()].encode("utf-16-le")) // 2
        end = start + len(match.group())
        delta = len(NAME) - len(match.group())

        def shift(pos):
            if pos <= start:
                return pos
            if pos >= end:
                return pos + delta
            return start + (pos - start) * len(NAME) // len(match.group())

        for item in entities:
            left, right = item.offset, item.offset + item.length
            if left < end and right > start and item.type in (
                enums.MessageEntityType.TEXT_LINK, enums.MessageEntityType.TEXT_MENTION
            ):
                item.length = 0
            else:
                item.offset = shift(left)
                item.length = shift(right) - item.offset
    setattr(result, field, CREDIT.sub(NAME, text))
    setattr(result, metadata, [item for item in entities if item.length])
    return result
