"""Format a matching credit on the outgoing copy only."""
import re
from copy import copy

from pyrogram import enums


NAME = " Meher One Org (@Meher_284)"
CREDIT = re.compile(
    r"(?<=Extracted By :)(?P<name> (?:DHURANDHAR X YALINA|Meher One Org(?: \(@Meher_284\))?))"
    r" ❤\ufe0f?(?P<old>[ \t]*\([ \t]*(?i:@sarkaribankerbabu)[ \t]*\))?"
)


def branded_copy(message):
    field, metadata = ("text", "entities") if message.text else ("caption", "caption_entities")
    text = getattr(message, field, None)
    edits = []
    for match in CREDIT.finditer(text or ""):
        if match["name"] != NAME:
            edits.append((*match.span("name"), NAME))
        if match["old"]:
            edits.append((*match.span("old"), ""))
    if not edits:
        return message
    result = copy(message)
    # Pyrogram drops the client reference when copying a Message.
    result._client = message._client
    entities = [copy(item) for item in (getattr(message, metadata, None) or [])]
    for first, last, replacement in reversed(edits):
        # Telegram measures formatting offsets in UTF-16 code units.
        start = len(text[:first].encode("utf-16-le")) // 2
        end = start + last - first
        delta = len(replacement) - (end - start)
        text = text[:first] + replacement + text[last:]

        def shift(pos):
            if pos <= start:
                return pos
            if pos >= end:
                return pos + delta
            return start + (pos - start) * len(replacement) // (end - start)

        for item in entities:
            left, right = item.offset, item.offset + item.length
            if left < end and right > start and item.type in (
                enums.MessageEntityType.TEXT_LINK, enums.MessageEntityType.TEXT_MENTION
            ):
                item.length = 0
            else:
                item.offset = shift(left)
                item.length = shift(right) - item.offset
    setattr(result, field, text)
    setattr(result, metadata, [item for item in entities if item.length])
    return result
