"""One private, expiring forwarding decision per user."""
import asyncio
import secrets
from dataclasses import dataclass, field
from html import escape

from pyrogram import enums
from pyrogram.errors import FloodWait, RPCError
from pyrogram.types import InlineKeyboardButton as Button, InlineKeyboardMarkup

CHAT_TYPES = (enums.ChatType.CHANNEL, enums.ChatType.SUPERGROUP, enums.ChatType.GROUP)
ADMIN = enums.ChatMemberStatus.ADMINISTRATOR
OWNER = enums.ChatMemberStatus.OWNER
PAGE_SIZE = 6


async def next_screen(message, text, keyboard=None):
    await message.reply_text(text, quote=False, reply_markup=keyboard, parse_mode=enums.ParseMode.HTML)
    try:
        await message.edit_reply_markup(reply_markup=None)
    except RPCError:
        # Old or deleted keyboards cannot always be removed.
        pass


def can_post(member, channel):
    if member.status == OWNER:
        return True
    if member.status != ADMIN:
        return False
    # Telegram group admins have posting rights. Channels have a separate flag.
    if channel:
        return bool(member.privileges and member.privileges.can_post_messages)
    permissions = getattr(member, "permissions", None)
    return getattr(permissions, "can_send_messages", None) is not False


async def eligible(client, chat_id, uid):
    try:
        chat = await client.get_chat(chat_id)
        if chat.type not in CHAT_TYPES:
            return None
        channel = chat.type == enums.ChatType.CHANNEL
        if not can_post(await client.get_chat_member(chat.id, client.me.id), channel):
            return None
        if not can_post(await client.get_chat_member(chat.id, uid), channel):
            return None
        return chat
    except FloodWait:
        raise
    except Exception:
        # Unknown access must never authorise a post or expose a chat title.
        return None


@dataclass
class Request:
    message: object
    preferred: int | None
    token: str = field(default_factory=lambda: secrets.token_hex(6))
    choices: dict = field(default_factory=dict)
    checking: bool = False

    def button(self, label, action):
        return Button(label, callback_data=f"post:{self.token}:{action}")

    def question(self):
        return ("🩵  <b>Also post to a channel or group?</b>\n\n"
                "A copy stays here. Choose within 10 minutes.",
                InlineKeyboardMarkup([
                    [self.button("🌿  No, save only here", "private")],
                    [self.button("↗  Yes, choose a channel or group", "list")],
                    [self.button("×  Cancel", "cancel")]]))


class Forwarding:
    def __init__(self, db, run):
        self.chats = db.destinations
        self.settings = db.forwarding
        self.run = run
        self.known = set()
        self.unverified = set()
        self.pending = {}
        self.running = set()

    async def remember(self, chat):
        if chat.type not in CHAT_TYPES or chat.id in self.known:
            return
        await self.chats.update_one({"_id": chat.id}, {"$set": {"active": True}}, upsert=True)
        self.known.add(chat.id)

    async def observe(self, client, message):
        cid = message.chat.id
        if cid in self.known or cid in self.unverified:
            return
        self.unverified.add(cid)
        asyncio.get_running_loop().call_later(60, self.unverified.discard, cid)
        try:
            member = await client.get_chat_member(message.chat.id, client.me.id)
        except Exception:
            return
        if member.status != ADMIN:
            return
        await self.remember(message.chat)

    async def membership(self, client, update):
        member = update.new_chat_member or update.old_chat_member
        if not member or not member.user or member.user.id != client.me.id:
            return
        if update.new_chat_member and member.status == ADMIN:
            await self.remember(update.chat)
        else:
            self.known.discard(update.chat.id)
            await self.chats.delete_one({"_id": update.chat.id})

    def discard(self, uid, request):
        if self.pending.get(uid) is request:
            del self.pending[uid]

    async def ask(self, message, preferred=None):
        uid = message.from_user.id
        if uid in self.running:
            return await message.reply_text("Please wait for your current request to finish.")
        req = Request(message, preferred)
        self.pending[uid] = req
        # Keep links in memory only. A new link replaces any unanswered request.
        asyncio.get_running_loop().call_later(600, self.expire, uid, req.token)
        text, keyboard = req.question()
        await message.reply_text(text, parse_mode=enums.ParseMode.HTML, reply_markup=keyboard)

    def expire(self, uid, token):
        req = self.pending.get(uid)
        if req and req.token == token:
            self.discard(uid, req)

    async def discover(self, client, uid, req):
        saved = await self.settings.find_one({"_id": uid})
        first = req.preferred or (saved or {}).get("target")
        ids = {item["_id"] async for item in self.chats.find({}, {"_id": 1})}
        if first:
            ids.add(first)
        results = {}
        for cid in sorted(ids, key=lambda value: (value != first, value)):
            if self.pending.get(uid) is not req:
                return
            chat = await eligible(client, cid, uid)
            if chat:
                kind = "Channel" if chat.type == enums.ChatType.CHANNEL else "Group"
                title = " ".join((chat.title or str(cid)).split())
                results[cid] = f"{'★ ' if cid == first else ''}{kind} · {title[:32]} · {cid}"
        req.choices = results

    def picker(self, req, page):
        choices = list(req.choices.items())
        pages = max(1, (len(choices) + PAGE_SIZE - 1) // PAGE_SIZE)
        page = max(0, min(page, pages - 1))
        rows = [[req.button(label, f"send:{cid}")]
                for cid, label in choices[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]]
        nav = []
        if page:
            nav.append(req.button("‹ Previous", f"page:{page - 1}"))
        if page + 1 < pages:
            nav.append(req.button("Next ›", f"page:{page + 1}"))
        if nav:
            rows.append(nav)
        rows.extend([[req.button("🌿  Save only here", "private")],
                     [req.button("‹ Back", "back"), req.button("↻ Refresh", "list"), req.button("× Cancel", "cancel")]])
        text = "🩵  <b>Choose a channel or group</b>\n\n"
        if choices:
            text += "Tap a chat to post."
            if pages > 1:
                text += f"  <i>{page + 1}/{pages}</i>"
        else:
            text += ("<b>No eligible chats yet</b>\nYou and the bot need admin and posting rights. "
                     "For channels, enable <b>Post Messages</b>.")
        text += "\n\n<b>Missing a chat?</b>\nSend a message there, then tap Refresh."
        return text, InlineKeyboardMarkup(rows)

    async def click(self, client, query):
        uid, msg = query.from_user.id, query.message
        _, token, action = query.data.split(":", 2)
        req = self.pending.get(uid)
        if not msg or msg.chat.id != uid or not req or req.token != token:
            if msg and msg.chat.id == uid:
                await query.answer()
                return await next_screen(msg, "Request expired. Send the link again.")
            return await query.answer("Request expired.", show_alert=True)
        if req.checking or uid in self.running:
            return await query.answer("Please wait. Your request is being processed.")
        req.checking = True
        try:
            await query.answer("Checking permissions…" if action == "list" else None)
            if action == "cancel":
                self.discard(uid, req)
                return await next_screen(msg, "Request cancelled.")
            if action == "back":
                text, keyboard = req.question()
            elif action == "list" or action.startswith("page:"):
                await self.discover(client, uid, req)
                page = action.split(":")[-1]
                text, keyboard = self.picker(req, int(page) if page.isdigit() else 0)
            elif action == "private" or action.startswith("send:"):
                target, label = None, "Saving in this private chat only."
                if action != "private":
                    raw_id = action[5:]
                    if not raw_id.startswith("-") or not raw_id[1:].isdigit():
                        return
                    target = int(raw_id)
                    if target not in req.choices:
                        return
                    chat = await eligible(client, target, uid)
                    if not chat:
                        req.choices.pop(target, None)
                        text, keyboard = self.picker(req, 0)
                        return await next_screen(msg, "Permission changed. Please select again.\n\n" + text, keyboard)
                    label = f"Selected: <b>{escape(chat.title or str(target))}</b> · <code>{target}</code>"
                if self.pending.get(uid) is not req:
                    return
                self.running.add(uid)
                try:
                    await next_screen(msg, label)
                    if self.pending.get(uid) is not req:
                        return
                    self.discard(uid, req)
                    await self.run(client, req.message, target)
                finally:
                    self.running.discard(uid)
                return
            else:
                return
            if self.pending.get(uid) is req:
                await next_screen(msg, text, keyboard)
        except FloodWait as wait:
            await msg.reply_text(f"Telegram is busy. Please try again after {wait.value} seconds.")
        finally:
            req.checking = False
