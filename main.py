# Meher One Org
# Original project credits are documented in README.md.

import os
import sys
import asyncio
import datetime
import time
import traceback
import threading
import re
import logging
from contextlib import suppress
from pyrogram.types import Chat, User
from recovery import Job, LeaseLost, recover

import motor.motor_asyncio
from pyrogram import Client, filters, enums
from pyrogram.handlers import MessageHandler, CallbackQueryHandler, ChatMemberUpdatedHandler
from forwarding import Forwarding, eligible
from credits import branded_copy
from transfer_speed import CLIENT_OPTIONS, background_progress
from transfer_control import transfers
from parallel_media import ParallelUpload
from menu import Menu, HOME, FORWARD, ACCOUNT, STOP, keys, publish_commands
from pyrogram.errors import (
    FloodWait, UserIsBlocked, InputUserDeactivated, UserAlreadyParticipant,
    InviteHashExpired, UsernameNotOccupied, InputUserDeactivated,
    UserNotParticipant, UserIsBlocked, PeerIdInvalid,
    ApiIdInvalid, PhoneNumberInvalid, PhoneCodeInvalid, PhoneCodeExpired,
    SessionPasswordNeeded, PasswordHashInvalid
)
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, Message
from asyncio.exceptions import TimeoutError
from http.server import BaseHTTPRequestHandler, HTTPServer

# =========================
# Meher One Org Configuration
# =========================
def required_env(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


LOGIN_SYSTEM = str(os.environ.get("LOGIN_SYSTEM", "True")).lower() in ("true", "1", "yes", "on")
STRING_SESSION = os.environ.get("STRING_SESSION", "").strip() if not LOGIN_SYSTEM else None
BOT_TOKEN = required_env("BOT_TOKEN")
API_ID = int(required_env("API_ID"))
API_HASH = required_env("API_HASH")
ADMINS = int(required_env("ADMINS"))
CHANNEL_ID = os.environ.get("CHANNEL_ID", "").strip()
DB_URI = required_env("DB_URI")
DB_NAME = os.environ.get("DB_NAME", "").strip() or "meheroneorg"
WAITING_TIME = int(os.environ.get("WAITING_TIME", "10"))
ERROR_MESSAGE = str(os.environ.get("ERROR_MESSAGE", "True")).lower() in ("true", "1", "yes", "on")

if not LOGIN_SYSTEM and not STRING_SESSION:
    raise RuntimeError("STRING_SESSION is required when LOGIN_SYSTEM=False")

# =========================
# Meher One Org Database
# =========================
class Database:
    def __init__(self, uri, database_name):
        self._client = motor.motor_asyncio.AsyncIOMotorClient(uri)
        self.db = self._client[database_name]
        self.col = self.db.users

    def new_user(self, id, name):
        return {"id": id, "name": name, "session": None, "api_id": None, "api_hash": None}

    async def add_user(self, id, name):
        await self.col.insert_one(self.new_user(id, name))

    async def is_user_exist(self, id):
        user = await self.col.find_one({"id": int(id)})
        return bool(user)

    async def total_users_count(self):
        return await self.col.count_documents({})

    async def get_all_users(self):
        return self.col.find({})

    async def delete_user(self, user_id):
        await self.col.delete_many({"id": int(user_id)})

    async def set_session(self, id, session):
        await self.col.update_one({"id": int(id)}, {"$set": {"session": session}})

    async def get_session(self, id):
        user = await self.col.find_one({"id": int(id)})
        return user.get("session") if user else None

    async def set_api_id(self, id, api_id):
        await self.col.update_one({"id": int(id)}, {"$set": {"api_id": api_id}})

    async def get_api_id(self, id):
        user = await self.col.find_one({"id": int(id)})
        return user.get("api_id") if user else None

    async def set_api_hash(self, id, api_hash):
        await self.col.update_one({"id": int(id)}, {"$set": {"api_hash": api_hash}})

    async def get_api_hash(self, id):
        user = await self.col.find_one({"id": int(id)})
        return user.get("api_hash") if user else None

db = Database(DB_URI, DB_NAME)
db.jobs = db.db["transfers_" + str(int(BOT_TOKEN.split(":")[0]))]

# =========================
# Meher One Org Account Session
# =========================
if STRING_SESSION and not LOGIN_SYSTEM:
    shared_user = Client("meheroneorg", api_id=API_ID, api_hash=API_HASH, session_string=STRING_SESSION)
    shared_user.start()
else:
    shared_user = None

# =========================
# Help Text
# =========================
HELP_TXT = """**🌟 Help Menu**

**__FOR PRIVATE CHATS__**

__First send the invite link of the chat (unnecessary if the account of string session is already a member), then send the post link.__

**__FOR BOT CHATS__**

__Send a link with '/b/', bot username and message id.__

```text
https://t.me/b/botusername/4321
```

**__MULTI POSTS__**

__Send public/private post links using "from - to" to send multiple messages.__

```text
https://t.me/xxxx/1001-1010
https://t.me/c/xxxx/101 - 120
```

__Spaces in between do not matter.__"""

import os
import asyncio 
import pyrogram
from pyrogram import Client, filters, enums
from pyrogram.errors import FloodWait, UserIsBlocked, InputUserDeactivated, UserAlreadyParticipant, InviteHashExpired, UsernameNotOccupied
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, Message 

class batch_temp(object):
    IS_BATCH = {}

async def report_progress(current, total, message, stage):
    if not total:
        return
    now = time.monotonic()
    if now < message.next_update and stage == message.stage:
        return
    message.next_update, message.stage = now + 4, stage
    fraction = min(current / total, 1)
    filled = int(fraction * 12)
    bar = "▰" * filled + "▱" * (12 - filled)
    label = "↓ Downloading" if stage == "down" else "↑ Uploading"
    try:
        await message.status_msg.edit_text(
            f"**{label}**   ·   {fraction:.0%}\n`{bar}`\n"
            f"{current / 1048576:.1f} / {total / 1048576:.1f} MB   ·   /cancel"
        )
    except Exception:
        # A deleted progress message must not interrupt a transfer.
        pass


progress = background_progress(report_progress)  # Uploads only


# start command
@Client.on_message(filters.command(["start"]))
async def send_start(client: Client, message: Message):
    if not await db.is_user_exist(message.from_user.id):
        await db.add_user(message.from_user.id, message.from_user.first_name)
    await menu.show(message)


# help command
@Client.on_message(filters.command(["help"]))
async def send_help(client: Client, message: Message):
    page = {"status": "account", "download": "download"}.get(message.command[0].lower(), "help")
    await menu.show(message, page)


async def route(client, message):
    uid = message.from_user.id
    args = message.text.split(maxsplit=2)
    settings = db.db.forwarding
    if message.command[0].lower() == "off":
        await settings.delete_one({"_id": uid})
        return await menu.show(message, "forward", notice="✓ Preferred chat cleared.\n\n")
    if len(args) == 1:
        return await menu.show(message, "forward")
    target = args[1]
    if not re.fullmatch(r"-[1-9]\d*|@[a-zA-Z0-9_]+", target):
        return await menu.show(message, "setup", notice="Please check the @username or numeric ID.\n\n")
    try:
        chat = await eligible(client, int(target) if target.startswith("-") else target, uid)
    except FloodWait as wait:
        return await message.reply_text(f"Please try again after {wait.value} seconds.")
    if not chat:
        return await menu.show(message, "setup", notice="Unable to verify admin and posting rights. Check the chat ID and permissions.\n\n")
    await forwarding.remember(chat)
    if len(args) == 3:
        if not re.fullmatch(r"https://t\.me/(?:c/\d+|b/\w+|\w+)/\d+(?:\s*-\s*\d+)?(?:\?single)?", args[2]):
            return await menu.show(message, "once", notice="Please check the post link and try again.\n\n")
        message.text = args[2]
        return await save(client, message, preferred=chat.id)
    await settings.update_one({"_id": uid}, {"$set": {"target": chat.id}}, upsert=True)
    await menu.show(message, "forward", notice="✓ Preferred chat saved. You will still be asked for every link.\n\n")


async def auto_copy(client, message, sent_id, target):
    if not target or not sent_id:
        return
    try:
        if not await eligible(client, target, message.from_user.id):
            raise PermissionError
        await client.copy_message(target, message.chat.id, sent_id)
        return True
    except Exception:
        await message.reply_text(f"Unable to forward to `{target}`. Forwarding has stopped for this request. Check admin and posting rights.", reply_markup=keys([HOME, FORWARD]))
        return False

async def restart_bot(client, message):
    if message.from_user.id != ADMINS or message.chat.id != ADMINS:
        return
    await message.reply_text("Restarting the bot. Active transfers may take a minute to resume.")
    try:
        os.execv(sys.executable, [sys.executable, *sys.argv])
    except OSError:
        logging.exception("Bot restart failed")
        await message.reply_text("Restart failed. Check the server logs.")


async def unfinished_transfer(message):
    await message.reply_text("Use /continue to resume your saved transfer, or cancel it and send the new link again.",
                             reply_markup=keys([STOP]))


# cancel command
@Client.on_message(filters.command(["cancel"]))
async def send_cancel(client: Client, message: Message):
    result = await menu.stop(message.from_user.id)
    await message.reply_text(result, reply_markup=keys([HOME]))

async def run_download(client, message, target=None, *, resume=False, automatic=False):
    uid = message.from_user.id
    if automatic and uid in transfers.active:
        return

    async def work():
        job = Job(db.jobs, uid)
        if resume:
            if not await job.claim(automatic):
                if not automatic:
                    existing = await db.jobs.find_one({"_id": uid})
                    await message.reply_text("Already running or waiting for restart recovery. Check /status in a minute."
                                             if existing else "No saved transfer to continue.")
                return
            message.text = job.data["link"]
            if automatic:
                message.id = job.data["message_id"]
        elif not await job.create(str(message.text).strip(), message.id, target):
            return await unfinished_transfer(message)

        async def deliver():
            if resume:
                await message.reply_text(f"Resuming transfer · {job.data['saved']} already saved. /cancel")
            await save(client, message, job.data["target"], job=job)

        try:
            await job.run(deliver())
        except LeaseLost:
            return
        except Exception:
            logging.exception("Transfer interrupted")
        finally:
            batch_temp.IS_BATCH[uid] = True
        if job.data is not None:
            await job.update(paused=True, expires=0)
            await message.reply_text("Transfer paused. Use /continue to retry or /cancel to discard it.",
                                     reply_markup=keys([STOP]))

    await transfers.run(message, work)


async def continue_transfer(client, message):
    await run_download(client, message, resume=True)


async def auto_resume(client, uid):
    try:
        message = Message(client=client, id=0, from_user=User(id=uid, first_name=""),
                          chat=Chat(id=uid, type=enums.ChatType.PRIVATE))
        await run_download(client, message, resume=True, automatic=True)
    except Exception:
        logging.exception("Automatic transfer recovery failed")


forwarding = Forwarding(db.db, run_download)
menu = Menu(db, ADMINS, LOGIN_SYSTEM, batch_temp.IS_BATCH, forwarding.pending)


@Client.on_message(filters.text & filters.private & ~filters.command(["start", "help", "cancel", "login", "logout"]))
async def save(client: Client, message: Message, target=None, *, job=None, preferred=None):
    # Joining chat
    if ("https://t.me/+" in message.text or "https://t.me/joinchat/" in message.text) and LOGIN_SYSTEM == False:
        if shared_user is None:
            await client.send_message(message.chat.id, "String Session is not Set", reply_to_message_id=message.id)
            return
        try:
            try:
                await shared_user.join_chat(message.text)
            except Exception as e: 
                await client.send_message(message.chat.id, f"Error : {e}", reply_to_message_id=message.id)
                return
            await client.send_message(message.chat.id, "Chat Joined", reply_to_message_id=message.id)
        except UserAlreadyParticipant:
            await client.send_message(message.chat.id, "Chat already Joined", reply_to_message_id=message.id)
        except InviteHashExpired:
            await client.send_message(message.chat.id, "Invalid Link", reply_to_message_id=message.id)
        return
    
    if "https://t.me/" in message.text:
        if batch_temp.IS_BATCH.get(message.from_user.id) == False:
            return await message.reply_text("A transfer is in progress. Use /cancel to stop it.", reply_markup=keys([HOME, ACCOUNT]))
        if not re.fullmatch(r"https://t\.me/(?:c/\d+|b/\w+|\w+)/\d+(?:\s*-\s*\d+)?(?:\?single)?", message.text.strip()):
            return await menu.show(message, "download", notice="Please check the post link and try again.\n\n")
        datas = message.text.split("/")
        temp = datas[-1].replace("?single","").split("-")
        fromID = int(temp[0].strip())
        try:
            toID = int(temp[1].strip())
        except:
            toID = fromID
        if fromID < 1 or toID < fromID:
            return await menu.show(message, "batch", notice="Enter the smaller post number first, for example 42-50.\n\n")

        if job is None:
            if await db.jobs.find_one({"_id": message.from_user.id}, {"_id": 1}):
                return await unfinished_transfer(message)
            return await forwarding.ask(message, preferred)

        if LOGIN_SYSTEM == True:
            user_data = await db.get_session(message.from_user.id)
            if user_data is None:
                await message.reply("No login saved for this account. Open My account to check your status.", reply_markup=keys([HOME, ACCOUNT]))
                return
            api_id = int(await db.get_api_id(message.from_user.id))
            api_hash = await db.get_api_hash(message.from_user.id)
            try:
                acc = Client("saverestricted", session_string=user_data, api_hash=api_hash, api_id=api_id)
                message.transfer_client = acc
                await acc.connect()
            except Exception:
                return await message.reply("Unable to connect to your account. Please check /status and try again.", reply_markup=keys([HOME, ACCOUNT]))
        else:
            if shared_user is None:
                await client.send_message(message.chat.id, f"**String Session is not Set**", reply_to_message_id=message.id)
                return
            acc = shared_user
				
        batch_temp.IS_BATCH[message.from_user.id] = False
        state = job.data
        saved_count, copied_count = state["saved"], state["copied"]
        forward_enabled = state["forward"]
        for msgid in range(state.get("next", fromID), toID+1):
            if batch_temp.IS_BATCH.get(message.from_user.id): break
            sent = None
            
            # private
            if state["pending_copy"] is not None:
                # The private message was delivered before the restart.
                pass
            elif "https://t.me/c/" in message.text:
                chatid = int("-100" + datas[4])
                try:
                    sent = await handle_private(client, acc, message, chatid, msgid)
                except Exception as e:
                    if ERROR_MESSAGE == True:
                        await client.send_message(message.chat.id, f"Error: {e}", reply_to_message_id=message.id)
                    return
    
            # bot
            elif "https://t.me/b/" in message.text:
                username = datas[4]
                try:
                    sent = await handle_private(client, acc, message, username, msgid)
                except Exception as e:
                    if ERROR_MESSAGE == True:
                        await client.send_message(message.chat.id, f"Error: {e}", reply_to_message_id=message.id)
                    return
            
            # public
            else:
                username = datas[3]

                try:
                    msg = await client.get_messages(username, msgid)
                except UsernameNotOccupied: 
                    await client.send_message(message.chat.id, "Username not found. Please check the link.", reply_to_message_id=message.id)
                    break
                except Exception as exc:
                    await message.reply_text("Unable to open the post. Check the link and confirm that you have access.", reply_markup=keys([HOME]))
                    break
                try:
                    outgoing = branded_copy(msg)
                    if outgoing is msg:
                        sent = await client.copy_message(message.chat.id, msg.chat.id, msg.id, reply_to_message_id=message.id)
                    else:
                        sent = await outgoing.copy(message.chat.id, reply_to_message_id=message.id,
                                                   parse_mode=enums.ParseMode.DISABLED, reply_markup=None)
                except Exception:
                    try:    
                        sent = await handle_private(client, acc, message, username, msgid)
                    except Exception as e:
                        if ERROR_MESSAGE == True:
                            await client.send_message(message.chat.id, f"Error: {e}", reply_to_message_id=message.id)
                        return

            if sent:
                saved_count += 1
                if forward_enabled:
                    await job.update(saved=saved_count, pending_copy=sent.id, next=msgid)
            if state["pending_copy"] is not None:
                forward_enabled = await auto_copy(client, message, state["pending_copy"], target)
                if forward_enabled:
                    copied_count += 1
            await job.update(next=msgid + 1, saved=saved_count, copied=copied_count,
                             forward=forward_enabled, pending_copy=None)
            # Record delivery before making another Telegram request.
            status = getattr(message, "status_msg", None)
            if status:
                with suppress(Exception):
                    await status.delete()
                message.status_msg = None
            # wait time
            if msgid != toID:
                await asyncio.sleep(WAITING_TIME)
        else:
            await job.finish()
        stopped = batch_temp.IS_BATCH.get(message.from_user.id)
        batch_temp.IS_BATCH[message.from_user.id] = True
        total = toID - fromID + 1
        if total > 1 or target:
            complete = saved_count == total and (not target or copied_count == total)
            title = "Batch cancelled" if stopped else ("✓ Request completed" if complete else "Some posts could not be delivered")
            report = f"**{title}**\nPosts saved: {saved_count} of {total}"
            if target:
                report += f"\nPosts forwarded: {copied_count} of {total}\nDestination: `{target}`"
            await message.reply_text(report, reply_markup=keys([HOME]))
    elif message.text.startswith("/"):
        await menu.show(message, "commands", notice="Command not recognised. Please choose from the list below.\n\n")


def download_path(folder, msg, msg_type):
    media = getattr(msg, msg_type.lower(), None)
    name = getattr(media, "file_name", None)
    if not name:
        return folder  # Pyrogram generates a name for unnamed media.
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).strip(" .") or "media"
    stem, ext = os.path.splitext(name)
    if len(ext.encode()) > 32:
        stem, ext = name, ""
    # Leave room for Pyrogram's .temp suffix on byte-limited filesystems.
    stem = stem.encode()[:240 - len(ext.encode())].decode(errors="ignore")
    return os.path.join(folder, stem + ext)


# handle private
async def handle_private(client: Client, acc, message: Message, chatid: int, msgid: int):
    msg: Message = await acc.get_messages(chatid, msgid)
    if msg.empty: return 
    msg_type = get_message_type(msg)
    if not msg_type: return 
    # The private copy always stays with the sender, even when CHANNEL_ID is set.
    chat = message.chat.id
    if batch_temp.IS_BATCH.get(message.from_user.id): return 
    if "Text" == msg_type:
        if not msg.text:
            return
        try:
            outgoing = branded_copy(msg)
            return await client.send_message(chat, outgoing.text, entities=outgoing.entities, reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML if outgoing is msg else enums.ParseMode.DISABLED)
        except Exception as e:
            if ERROR_MESSAGE == True:
                await client.send_message(message.chat.id, f"Error: {e}", reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML)
            raise RuntimeError("Text delivery failed") from e

    sent = None
    smsg = await client.send_message(message.chat.id, '↓ **Preparing your download**   ·   /cancel', reply_to_message_id=message.id)
    message.status_msg, message.next_update, message.stage = smsg, 0, "down"
    try:
        file = await acc.download_media(msg, file_name=download_path(message.transfer_dir, msg, msg_type),
                                        progress=report_progress, progress_args=[message,"down"])
    except Exception as e:
        if ERROR_MESSAGE == True:
            await client.send_message(message.chat.id, f"Error: {e}", reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML) 
        await smsg.delete()
        raise RuntimeError("Download failed") from e
    if not file or batch_temp.IS_BATCH.get(message.from_user.id):
        if file and os.path.isfile(file):
            os.remove(file)
        await smsg.delete()
        raise RuntimeError("Download interrupted")
    await progress(0, os.path.getsize(file), message, "up")

    outgoing = branded_copy(msg)
    caption = outgoing.caption or None
    caption_options = {} if outgoing is msg else {"caption_entities": outgoing.caption_entities}
    caption_mode = enums.ParseMode.HTML if outgoing is msg else enums.ParseMode.DISABLED
    if "Document" == msg_type:
        try:
            ph_path = await acc.download_media(msg.document.thumbs[0].file_id, file_name=message.transfer_dir)
        except Exception:
            ph_path = None
        
        try:
            sent = await client.send_document(chat, file, thumb=ph_path, caption=caption, reply_to_message_id=message.id, parse_mode=caption_mode, progress=progress, progress_args=[message,"up"], **caption_options)
        except Exception as e:
            if ERROR_MESSAGE == True:
                await client.send_message(message.chat.id, f"Error: {e}", reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML)
        if ph_path != None: os.remove(ph_path)
        

    elif "Video" == msg_type:
        try:
            ph_path = await acc.download_media(msg.video.thumbs[0].file_id, file_name=message.transfer_dir)
        except Exception:
            ph_path = None
        
        try:
            sent = await client.send_video(chat, file, duration=msg.video.duration, width=msg.video.width, height=msg.video.height, thumb=ph_path, caption=caption, reply_to_message_id=message.id, parse_mode=caption_mode, progress=progress, progress_args=[message,"up"], **caption_options)
        except Exception as e:
            if ERROR_MESSAGE == True:
                await client.send_message(message.chat.id, f"Error: {e}", reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML)
        if ph_path != None: os.remove(ph_path)

    elif "Animation" == msg_type:
        try:
            sent = await client.send_animation(chat, file, reply_to_message_id=message.id, parse_mode=caption_mode, **({"caption": caption, **caption_options} if outgoing is not msg else {}))
        except Exception as e:
            if ERROR_MESSAGE == True:
                await client.send_message(message.chat.id, f"Error: {e}", reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML)
        
    elif "Sticker" == msg_type:
        try:
            sent = await client.send_sticker(chat, file, reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML)
        except Exception as e:
            if ERROR_MESSAGE == True:
                await client.send_message(message.chat.id, f"Error: {e}", reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML)     

    elif "Voice" == msg_type:
        try:
            sent = await client.send_voice(chat, file, caption=caption, caption_entities=outgoing.caption_entities, reply_to_message_id=message.id, parse_mode=caption_mode, progress=progress, progress_args=[message,"up"])
        except Exception as e:
            if ERROR_MESSAGE == True:
                await client.send_message(message.chat.id, f"Error: {e}", reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML)

    elif "Audio" == msg_type:
        try:
            ph_path = await acc.download_media(msg.audio.thumbs[0].file_id, file_name=message.transfer_dir)
        except Exception:
            ph_path = None

        try:
            sent = await client.send_audio(chat, file, thumb=ph_path, caption=caption, reply_to_message_id=message.id, parse_mode=caption_mode, progress=progress, progress_args=[message,"up"], **caption_options)
        except Exception as e:
            if ERROR_MESSAGE == True:
                await client.send_message(message.chat.id, f"Error: {e}", reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML)
        
        if ph_path != None: os.remove(ph_path)

    elif "Photo" == msg_type:
        try:
            sent = await client.send_photo(chat, file, caption=caption, reply_to_message_id=message.id, parse_mode=caption_mode, **caption_options)
        except Exception as e:
            if ERROR_MESSAGE == True:
                await client.send_message(message.chat.id, f"Error: {e}", reply_to_message_id=message.id, parse_mode=enums.ParseMode.HTML)
    
    if os.path.isfile(file):
        os.remove(file)
    if not sent:
        with suppress(Exception):
            await smsg.delete()
        raise RuntimeError("Upload failed")
    return sent


# get the type of message
def get_message_type(msg: pyrogram.types.messages_and_media.message.Message):
    try:
        msg.document.file_id
        return "Document"
    except:
        pass

    try:
        msg.video.file_id
        return "Video"
    except:
        pass

    try:
        msg.animation.file_id
        return "Animation"
    except:
        pass

    try:
        msg.sticker.file_id
        return "Sticker"
    except:
        pass

    try:
        msg.voice.file_id
        return "Voice"
    except:
        pass

    try:
        msg.audio.file_id
        return "Audio"
    except:
        pass

    try:
        msg.photo.file_id
        return "Photo"
    except:
        pass

    try:
        msg.text
        return "Text"
    except:
        pass

import traceback
from pyrogram.types import Message
from pyrogram import Client, filters
from asyncio.exceptions import TimeoutError
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from pyrogram.errors import (
    ApiIdInvalid,
    PhoneNumberInvalid,
    PhoneCodeInvalid,
    PhoneCodeExpired,
    SessionPasswordNeeded,
    PasswordHashInvalid
)

SESSION_STRING_SIZE = 351

# Input filters used by the interactive login flow.
# Do not let slash commands such as /start or /help get consumed by bot.ask().
PLAIN_TEXT = filters.text & ~filters.regex(r"^/")
LOGIN_INPUT = PLAIN_TEXT | filters.command(["cancel"])
API_ID_INPUT = PLAIN_TEXT | filters.command(["skip", "cancel"])

async def logout(client, message):
    await menu.stop(message.from_user.id)
    menu.forget_contact(message.from_user.id)
    forwarding.pending.pop(message.from_user.id, None)
    user_data = await db.get_session(message.from_user.id)
    if user_data is None:
        await message.reply("You are already logged out.", reply_markup=keys([HOME]))
        return
    await db.set_session(message.from_user.id, session=None)
    await db.set_api_id(message.from_user.id, api_id=None)
    await db.set_api_hash(message.from_user.id, api_hash=None)
    await message.reply("✓ You have logged out of this bot.", reply_markup=keys([HOME]))

async def login_command(bot: Client, message: Message):
    user_data = await db.get_session(message.from_user.id)
    if user_data is not None:
        await message.reply("A login is already saved. Open My account to check your status.", reply_markup=keys([HOME, ACCOUNT]))
        return 
    user_id = int(message.from_user.id)
    #await message.reply("**How To Create Api Id And Api Hash.**")
    api_id_msg = await bot.ask(user_id, "<b>Send Your API ID.\n\nClick On /skip To Skip This Process\n\nNOTE :- If You Skip This Then Your Account Ban Chance Is High.</b>", filters=API_ID_INPUT)
    if api_id_msg.text == "/cancel":
        return await api_id_msg.reply("<b>Process cancelled.</b>")
    if api_id_msg.text == "/skip":
        api_id = API_ID
        api_hash = API_HASH
    else:
        try:
            api_id = int(api_id_msg.text)
        except ValueError:
            await api_id_msg.reply("**Api id must be an integer, start your process again by /login**", quote=True, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔄 /login", url="https://t.me/" + (await bot.get_me()).username)]]))
            return
        api_hash_msg = await bot.ask(user_id, "**Now Send Me Your API HASH**", filters=LOGIN_INPUT)
        if api_hash_msg.text == "/cancel":
            return await api_hash_msg.reply("<b>Process cancelled.</b>")
        api_hash = api_hash_msg.text
        
    phone_number_msg = await bot.ask(chat_id=user_id, text="<b>Please send your phone number which includes country code</b>\n<b>Example:</b> <code>+13124562345, +9171828181889</code>", filters=LOGIN_INPUT)
    if phone_number_msg.text=='/cancel':
        return await phone_number_msg.reply('<b>process cancelled !</b>')
    phone_number = phone_number_msg.text
    client = Client("meheroneorg_login", api_id=api_id, api_hash=api_hash, in_memory=True)
    await client.connect()
    await phone_number_msg.reply("Sending OTP...")
    try:
        code = await client.send_code(phone_number)
        phone_code_msg = await bot.ask(user_id, "Please check for an OTP in official telegram account. If you got it, send OTP here after reading the below format. \n\nIf OTP is `12345`, **please send it as** `1 2 3 4 5`.\n\n**Enter /cancel to cancel The Procces**", filters=LOGIN_INPUT, timeout=600)
    except PhoneNumberInvalid:
        await phone_number_msg.reply('`PHONE_NUMBER` **is invalid.**')
        return
    if phone_code_msg.text=='/cancel':
        return await phone_code_msg.reply('<b>process cancelled !</b>')
    try:
        phone_code = phone_code_msg.text.replace(" ", "")
        await client.sign_in(phone_number, code.phone_code_hash, phone_code)
    except PhoneCodeInvalid:
        await phone_code_msg.reply('**OTP is invalid.**')
        return
    except PhoneCodeExpired:
        await phone_code_msg.reply('**OTP is expired.**')
        return
    except SessionPasswordNeeded:
        two_step_msg = await bot.ask(user_id, '**Your account has enabled two-step verification. Please provide the password.\n\nEnter /cancel to cancel The Procces**', filters=LOGIN_INPUT, timeout=300)
        if two_step_msg.text=='/cancel':
            return await two_step_msg.reply('<b>process cancelled !</b>')
        try:
            password = two_step_msg.text
            await client.check_password(password=password)
        except PasswordHashInvalid:
            await two_step_msg.reply('**Invalid Password Provided**')
            return
    string_session = await client.export_session_string()
    await client.disconnect()
    if len(string_session) < SESSION_STRING_SIZE:
        return await message.reply('<b>invalid session sring</b>')
    try:
        user_data = await db.get_session(message.from_user.id)
        if user_data is None:
            uclient = Client("meheroneorg_verify", session_string=string_session, api_id=api_id, api_hash=api_hash, in_memory=True)
            await uclient.connect()
            await db.set_session(message.from_user.id, session=string_session)
            await db.set_api_id(message.from_user.id, api_id=api_id)
            await db.set_api_hash(message.from_user.id, api_hash=api_hash)
            try:
                await uclient.disconnect()
            except:
                pass
    except Exception as e:
        return await message.reply_text(f"<b>ERROR IN LOGIN:</b> `{e}`")
    await bot.send_message(message.from_user.id, "<b>Account Login Successfully.\n\nIf You Get Any Error Related To AUTH KEY Then /logout first and /login again</b>")

from pyrogram.errors import InputUserDeactivated, UserNotParticipant, FloodWait, UserIsBlocked, PeerIdInvalid
from pyrogram import Client, filters
import asyncio
import datetime
import time

async def broadcast_messages(user_id, message):
    try:
        await message.copy(chat_id=user_id)
        return True, "Success"
    except FloodWait as e:
        await asyncio.sleep(e.value)
        return await broadcast_messages(user_id, message)
    except InputUserDeactivated:
        await db.delete_user(int(user_id))
        return False, "Deleted"
    except UserIsBlocked:
        await db.delete_user(int(user_id))
        return False, "Blocked"
    except PeerIdInvalid:
        await db.delete_user(int(user_id))
        return False, "Error"
    except Exception as e:
        return False, "Error"


@Client.on_message(filters.command("broadcast") & filters.user(ADMINS))
async def broadcast(bot, message):
    users = await db.get_all_users()
    b_msg = message.reply_to_message
    if not b_msg:
        if message.chat.id != ADMINS:
            return await message.reply_text("Reply to your announcement with /broadcast to send it to all registered users.")
        return await menu.show(message, "broadcast")
    sts = await message.reply_text(
        text='📢 **Sending your announcement…**'
    )
    start_time = time.time()
    total_users = await db.total_users_count()
    done = 0
    blocked = 0
    deleted = 0
    failed =0

    success = 0
    async for user in users:
        if 'id' in user:
            pti, sh = await broadcast_messages(int(user['id']), b_msg)
            if pti:
                success += 1
            elif pti == False:
                if sh == "Blocked":
                    blocked += 1
                elif sh == "Deleted":
                    deleted += 1
                elif sh == "Error":
                    failed += 1
            done += 1
        else:
            # Handle the case where 'id' key is missing in the user dictionary
            done += 1
            failed += 1
        if not done % 20:
            await sts.edit(f"📢 Sending: {done} of {total_users}\nDelivered: {success}\nBlocked: {blocked}\nDeleted accounts: {deleted}\nFailed: {failed}")
    
    time_taken = datetime.timedelta(seconds=int(time.time()-start_time))
    await sts.edit(f"✓ **Broadcast completed**\nTime taken: {time_taken}\n\nProcessed: {done} of {total_users}\nDelivered: {success}\nBlocked: {blocked}\nDeleted accounts: {deleted}\nFailed: {failed}", reply_markup=keys([HOME]) if message.chat.id == ADMINS else None)

HELP_TXT = """**🌟 Help Menu** 

**__FOR PRIVATE CHATS__**

__first send invite link of the chat (unnecessary if the account of string session already member of the chat)
then send post/s link__


**__FOR BOT CHATS__**

__send link with '/b/', bot's username and message id, you might want to install some unofficial client (like - Plus Messenger) to get the id like below__

```
https://t.me/b/botusername/4321
```

**__MULTI POSTS__**

__send public/private posts link as explained above with formate "from - to" to send multiple messages like below__


```
https://t.me/xxxx/1001-1010

https://t.me/c/xxxx/101 - 120
```

__note that space in between doesn't matter__"""

# =========================
# Meher One Org Bot
# =========================
class Bot(ParallelUpload, Client):
    def __init__(self):
        super().__init__(
            "meheroneorg",
            api_id=API_ID,
            api_hash=API_HASH,
            bot_token=BOT_TOKEN,
            plugins=None,
            workers=150,
            sleep_threshold=5,
            **CLIENT_OPTIONS,
        )

    async def start(self, *args, **kwargs):
        await super().start(*args, **kwargs)
        await publish_commands(self, ADMINS, LOGIN_SYSTEM)
        self.recovery = asyncio.create_task(recover(db.jobs, lambda uid: auto_resume(self, uid)))
        print("Meher One Org Bot Started")

    async def stop(self, *args):
        self.recovery.cancel()
        await asyncio.gather(self.recovery, return_exceptions=True)
        await super().stop()
        print("Meher One Org Bot Stopped")


HEALTH_PORT = int(os.environ.get("PORT", 8000))


class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"OK")

    def log_message(self, *args):
        pass  # silence noisy access logs


def _start_health_server():
    server = HTTPServer(("0.0.0.0", HEALTH_PORT), _HealthHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    print("Health check server listening on port %s", HEALTH_PORT)





if __name__ == "__main__":
    bot = Bot()
    _start_health_server()
    bot.add_handler(CallbackQueryHandler(menu.click, filters.regex(r"^ui:")))
    bot.add_handler(CallbackQueryHandler(forwarding.click, filters.regex(r"^post:[0-9a-f]{12}:")))
    bot.add_handler(ChatMemberUpdatedHandler(forwarding.membership))
    bot.add_handler(MessageHandler(menu.contact, filters.private & filters.contact))
    bot.add_handler(MessageHandler(forwarding.observe, filters.group | filters.channel), group=-1)
    # Register every command explicitly on the actual Bot instance.
    # The project was consolidated into one file, so decorators attached to
    # the base Client are not relied upon here.
    bot.add_handler(MessageHandler(
        send_start,
        filters.private & filters.command(["start", "menu"])
    ))
    bot.add_handler(MessageHandler(
        send_help,
        filters.private & filters.command(["help", "download", "status"])
    ))
    bot.add_handler(MessageHandler(
        send_cancel,
        filters.private & filters.command(["cancel"])
    ))
    bot.add_handler(MessageHandler(
        logout,
        filters.private & filters.command(["logout"])
    ))
    bot.add_handler(MessageHandler(
        login_command,
        filters.private & filters.command(["login"])
    ))
    bot.add_handler(MessageHandler(route, filters.private & filters.command(["to", "off"])))
    bot.add_handler(MessageHandler(continue_transfer, filters.private & filters.command("continue")))
    bot.add_handler(MessageHandler(restart_bot, filters.private & filters.command("restart") & filters.user(ADMINS)))
    bot.add_handler(MessageHandler(
        save,
        filters.private & filters.text & ~filters.command(["start", "help", "cancel", "login", "logout", "broadcast"])
    ))
    bot.add_handler(MessageHandler(
        broadcast,
        filters.command(["broadcast"]) & filters.user(ADMINS)
    ))

    bot.run()
