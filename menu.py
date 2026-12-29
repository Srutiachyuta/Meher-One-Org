"""Private Telegram menus. Each button carries its own navigation path."""
from html import escape
from transfer_control import transfers
import asyncio
from pyrogram import enums
from pyrogram.types import (
    BotCommand, BotCommandScopeAllPrivateChats, BotCommandScopeChat,
    InlineKeyboardButton, InlineKeyboardMarkup,
)

COMMANDS = {
    "start": "Open the main menu",
    "download": "See how to save one post or several posts",
    "status": "Check your account and current download",
    "continue": "Resume an interrupted transfer",
    "cancel": "Cancel the current transfer and remaining posts",
    "login": "Account login",
    "logout": "Remove your saved login from this bot",
    "help": "View commands, examples and support",
    "to": "Check forwarding options or add a preferred chat",
    "off": "Clear your preferred chat",
}
ADMIN = {
    "restart": "Restart the bot",
    "broadcast": "Send a message to all registered users",
}
HOME = ("⌂ Home", "home")
ACCOUNT = ("◎ My account", "account")
DOWNLOAD = ("🔗 Link examples", "download")
FORWARD = ("↗ Channel & group setup", "forward")
HELP = ("◇ Help", "help")
STOP = ("⏹ Cancel transfer", "stop")
TITLES = {
    "home": "Home", "account": "My account", "download": "Downloads",
    "batch": "Multiple posts", "other": "Private & bot chats", "forward": "Forwarding",
    "setup": "Add a chat", "once": "Choose a chat", "broadcast": "Broadcast",
    "confirm": "Log out", "help": "Help", "commands": "Commands", "support": "Support",
    "issues": "Troubleshooting", "about": "About", "privacy": "Privacy policy",
    "language": "Language", "save": "Save from a link",
}
ADMIN_PAGES = {"broadcast"}
PARENTS = {"batch": "download", "other": "download", "setup": "forward",
           "once": "forward", "confirm": "account", "commands": "help",
           "support": "help", "issues": "help"}
GUIDES = {
    "batch": (
        "Interrupted transfers resume after restart. Use /continue to retry a paused transfer or /cancel to discard it.\n\n"
        "Add the last post number after a hyphen.\n\n"
        "<b>Posts 42–50</b>\n<code>https://t.me/source/42-50</code>"
    ),
    "other": (
        "<b>Private channel or group</b>\n"
        "<code>https://t.me/c/1234567890/42</code>\n\n"
        "<b>Bot chat</b>\n<code>https://t.me/b/botusername/42</code>"
    ),
    "setup": (
        "You and the bot need admin and posting rights. Set a preferred chat using either format:\n\n"
        "<b>Public username</b>\n<code>/to @mychannel</code>\n\n"
        "<b>Private channel or group ID</b>\n<code>/to -1001234567890</code>\n\n"
        "Clear preference: /off"
    ),
    "once": (
        "Suggest a destination for this request, then select it in the list.\n\n"
        "<b>One post</b>\n<code>/to @mychannel https://t.me/source/42</code>\n\n"
        "<b>Posts 42–50</b>\n<code>/to -1001234567890 https://t.me/source/42-50</code>"
    ),
    "broadcast": (
        "<b>Who will receive it?</b>\nAll registered users of this bot.\n\n"
        "1. Send your announcement in this chat.\n"
        "2. Check the message carefully.\n"
        "3. Select <b>Reply</b> on that message and send /broadcast.\n\n"
        "⚠️ Sending the command starts the broadcast immediately. "
        "To share a post with one channel or group, select Forwarding below."
    ),
    "confirm": (
        "<b>Log out of this bot?</b>\n\nThis removes your saved login details from the bot. "
        "To end the Telegram session as well, go to <b>Telegram → Settings → Devices</b>.\n\n"
        "Select Back to keep your current login."
    ),
    "issues": (
        "<b>Post not received?</b>\nCheck that you copied the post link and your account can open it. "
        "For multiple posts, enter the smaller number first.\n\n"
        "<b>Download already in progress?</b>\nUse /cancel to stop the transfer.\n\n"
        "<b>Menu not responding?</b>\nSend /start to open a fresh menu."
    ),
}

BRAND = "Meher One Org"
LANGUAGES = {"en": "English", "hi": "हिन्दी", "mix": "Hinglish"}
# Only the public menu uses this copy. Operational screens keep their existing text.
COPY = {
    "home": ("Home", "होम", "Home"),
    "welcome": ("Welcome, {name}!", "स्वागत है, {name}!", "Namaste, {name}!"),
    "download": ("Downloads", "डाउनलोड", "Downloads"),
    "account": ("My account", "मेरा खाता", "Mera account"),
    "forward": ("Forwarding", "फ़ॉरवर्डिंग", "Forwarding"),
    "help": ("Help", "मदद", "Madad"),
    "refresh": ("Refresh", "रीफ़्रेश", "Refresh"),
    "about": ("About", "परिचय", "Hamare baare mein"),
    "support": ("Support", "सहायता", "Support"),
    "privacy": ("Privacy policy", "गोपनीयता नीति", "Privacy policy"),
    "language": ("Language", "भाषा", "Language"),
    "back": ("Back", "पीछे", "Peechhe"),
    "commands": ("Commands", "कमांड", "Commands"),
    "issues": ("Troubleshooting", "समस्या का हल", "Problem ka hal"),
    "shared": ("Shared account", "साझा खाता", "Shared account"),
    "saved": ("Login saved", "लॉगिन सेव है", "Login saved hai"),
    "out": ("Logged out", "लॉग आउट है", "Logged out"),
    "busy": ("Download in progress", "डाउनलोड जारी है", "Download chal raha hai"),
    "idle": ("No active download", "कोई डाउनलोड जारी नहीं है", "Koi download active nahi hai"),
    "ask": ("Ask every time", "हर बार पूछें", "Har baar poochhein"),
    "save": ("Save your content from a link", "लिंक से अपनी पोस्ट सेव करें", "Link se apna content save karein"),
    "save_text": ("Send your Telegram post link here.", "अपनी Telegram पोस्ट का लिंक यहाँ भेजें।", "Apni Telegram post ka link yahan bhejein."),
    "single": ("Single post", "एक पोस्ट", "Ek post"),
    "range": ("Posts 42–50", "पोस्ट 42 से 50", "Post 42 se 50"),
    "private_link": ("Private channel or group", "निजी चैनल या ग्रुप", "Private channel ya group"),
    "bot_link": ("Bot chat", "बॉट चैट", "Bot chat"),
    "examples": ("Link examples", "लिंक के उदाहरण", "Link examples"),
    "setup_chat": ("Chat setup", "चैट सेटअप", "Chat setup"),
    "ready": ("Paste a Telegram link here to save a post or share it with a channel or group.",
              "पोस्ट सेव करने या अपने चैनल या ग्रुप में भेजने के लिए यहाँ Telegram लिंक भेजें।",
              "Post save karne ya channel ya group mein bhejne ke liye yahan Telegram link paste karein."),
    "start": ("Use /login to connect your account. Open Help for a guide.",
              "खाता जोड़ने के लिए /login भेजें। निर्देश के लिए मदद खोलें।",
              "Account connect karne ke liye /login bhejein. Guide ke liye Madad kholein."),
    "stopping": ("Use /cancel to stop the current file and remaining posts.",
                 "मौजूदा फ़ाइल और बाकी पोस्ट रोकने के लिए /cancel भेजें।",
                 "Current file aur baaki posts rokne ke liye /cancel bhejein."),
    "help_text": ("Choose a topic below. Send /start to return home.\n\nKeep your OTP and password private.",
                  "नीचे कोई विषय चुनें। होम पर लौटने के लिए /start भेजें।\n\nOTP और पासवर्ड किसी को न दें।",
                  "Neeche topic chunein. Home ke liye /start bhejein.\n\nOTP aur password kisi ko na dein."),
    "about_text": ("Save Telegram posts here or send a copy to a channel or group you manage. Only use content you have permission to save and share.",
                   "Telegram पोस्ट यहाँ सेव करें या अपने चैनल या ग्रुप में कॉपी भेजें। केवल वही सामग्री सेव और शेयर करें जिसकी अनुमति आपके पास है।",
                   "Telegram posts yahan save karein ya apne channel ya group mein copy bhejein. Sirf wahi content save aur share karein jiski aapko permission hai."),
    "privacy_text": (
        "The bot stores your Telegram ID, name and preferred chat. It keeps the post link, destination and progress until completion or /cancel. If you sign in, it also stores your session and API details.\n\nLogging out of the bot clears saved login details. To end the Telegram session, open Settings → Devices. Earlier chat messages remain visible.",
        "बॉट आपकी Telegram ID, नाम और पसंदीदा चैट सेव करता है। ट्रांसफ़र पूरा होने या /cancel तक पोस्ट लिंक, गंतव्य और प्रगति सेव रहती है। लॉगिन करने पर सेशन और API विवरण भी सेव होते हैं।\n\nबॉट से लॉग आउट करने पर सेव किए गए लॉगिन विवरण हट जाते हैं। Telegram सेशन बंद करने के लिए Settings → Devices खोलें। पुराने संदेश चैट में रहते हैं।",
        "Bot aapki Telegram ID, naam aur preferred chat save karta hai. Transfer poora hone ya /cancel tak post link, destination aur progress save rehte hain. Login par session aur API details bhi save hoti hain.\n\nBot se logout karne par saved login details hat jaati hain. Telegram session band karne ke liye Settings → Devices kholein. Purane messages chat mein rehte hain."),
    "support_text": (
        "For help, tap the button below and describe the issue. Never share your OTP, password or session details.",
        "सहायता के लिए नीचे दिए गए बटन पर टैप करके अपनी समस्या बताएँ। OTP, पासवर्ड या सेशन की जानकारी कभी शेयर न करें।",
        "Help ke liye neeche wale button par tap karke apni problem batayein. OTP, password ya session details kabhi share na karein."),
    "language_text": (
        "Choose a language for Home, Help and information pages. This choice resets when the bot restarts.",
        "होम, मदद और जानकारी के पन्नों की भाषा चुनें। बॉट रीस्टार्ट होने पर यह चयन रीसेट होगा।",
        "Home, Madad aur info pages ki language chunein. Bot restart hone par choice reset hogi."),
}


def commands(login):
    return {k: v for k, v in COMMANDS.items() if login or k not in ("login", "logout")}


async def publish_commands(client, admin, login):
    common = commands(login)
    for scope, items in ((BotCommandScopeAllPrivateChats(), common),
                         (BotCommandScopeChat(admin), common | ADMIN)):
        try:
            await client.set_bot_commands([BotCommand(k, v) for k, v in items.items()], scope=scope)
            print(f"Commands published: {len(items)}")
        except Exception as exc:
            print(f"Command menu unavailable: {type(exc).__name__}")


def keys(*rows):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(label, url=action) if action.startswith("https:")
         else InlineKeyboardButton(label, callback_data="ui:" + action)
         for label, action in row] for row in rows
    ])


def navigation(rows, path, translate):
    # Keep Back local to this message, even if the user opens several menus.
    def link(action):
        if action.startswith("https:") or action == "home":
            return action
        if action in ("stop", "off", "remove", "refresh", "forget") or action in LANGUAGES:
            return action + ":" + "/".join(path)
        return "/".join(path + [action])

    result = [[(label, link(action)) for label, action in row] for row in rows]
    if len(path) > 1:
        last = [("⌂ " + translate("home"), "home")]
        if len(path) > 2:
            last.insert(0, ("‹ " + translate("back"), "/".join(path[:-1])))
        result.append(last)
    return keys(*result)


class Menu:
    def __init__(self, db, admin, login, tasks, pending=None):
        self.db, self.admin, self.login, self.tasks = db, admin, login, tasks
        self.pending = pending if pending is not None else {}
        self.contacts = {}
        self.languages = {}

    async def destination(self, uid):
        saved = await self.db.db.forwarding.find_one({"_id": uid})
        return f"<code>{int(saved['target'])}</code>" if saved else "None"

    def forget_contact(self, uid):
        entry = self.contacts.pop(uid, None)
        if entry:
            entry[1].cancel()

    async def contact(self, client, message):
        uid = message.from_user.id
        if (message.chat.id != uid or message.contact.user_id != uid
                or not message.contact.phone_number or message.forward_date):
            return await message.reply_text("Please share only your own Telegram contact in this private chat.")
        self.forget_contact(uid)
        timer = asyncio.get_running_loop().call_later(900, self.forget_contact, uid)
        self.contacts[uid] = (message.contact.phone_number, timer)
        await self.show(message, "account", notice="Your number is available in My account for 15 minutes. Earlier messages remain in the chat.\n\n")

    def profile(self, user, uid):
        if not user or user.id != uid:
            return f"<b>Telegram ID:</b> <code>{uid}</code>\n"
        name = " ".join(n for n in (user.first_name, user.last_name) if n)
        username = f"@{user.username}" if user.username else "Not set"
        phone = user.phone_number or self.contacts.get(uid, (None,))[0]
        mobile = "+" + str(phone).lstrip("+") if phone else "Not shared"
        return (f"<b>Name:</b> {escape(name or 'Not available')}\n"
                f"<b>Username:</b> {escape(username)}\n"
                f"<b>Telegram ID:</b> <code>{uid}</code>\n"
                f"<b>Mobile:</b> {escape(mobile)}\n"
                f"<b>Language:</b> {escape(user.language_code or 'Not available')}\n"
                f"<b>Telegram Premium:</b> {'Yes' if user.is_premium else 'No'}\n"
                f"<b>Bot role:</b> {'Admin' if uid == self.admin else 'User'}\n\n")

    async def show(self, message, page="home", notice="", path=None, user=None):
        uid = message.chat.id
        admin = uid == self.admin
        busy = uid in transfers.active and not transfers.active[uid].done()
        if page in ADMIN_PAGES and not admin:
            page, path = "home", None
        if not path:
            path = ["home"]
            if page in PARENTS:
                path.append(PARENTS[page])
            if page != "home":
                path.append(page)
        rows = []
        lang = self.languages.get(uid, "en")
        column = tuple(LANGUAGES).index(lang)

        def tr(key):
            return COPY[key][column]

        def button(icon, key):
            return (f"{icon} {tr(key)}", key)

        refresh = button("↻", "refresh")
        save_link = button("🔗", "save")
        text = GUIDES.get(page, "")
        if page in ("home", "account"):
            connected = not self.login or bool(await self.db.get_session(uid))
            account = "Shared account" if not self.login else ("Login saved" if connected else "Logged out")
            task = "In progress" if busy else "No active download"
            job = await self.db.jobs.find_one({"_id": uid})
            if job:
                if not busy:
                    task = "Paused · /continue" if job["paused"] else "Running or recovering"
                task += f" · {job['saved']} saved · /cancel"
            text = f"<b>Account:</b> {account}\n<b>Download:</b> {task}"
            text += "\n<b>Forwarding:</b> Ask every time"
            if page == "account":
                user = user or message.from_user
                text = self.profile(user, uid) + text
                text += f"\n<b>Preferred chat:</b> {await self.destination(uid)}"
                if uid in self.contacts:
                    rows.append([("Forget shared mobile number", "forget")])
                elif not getattr(user, "phone_number", None):
                    text += ("\n\nOptional: share your own Telegram contact here to show your number "
                             "for 15 minutes. It will be visible in the chat history.")
            if busy:
                text += "\n\n" + tr("stopping")
                rows.append([STOP])
            elif connected:
                text += "\n\nPaste a Telegram post link here or select Save your content from a link."
            else:
                text += "\n\nThere is no saved login for your account. See Help for available commands."
            if page == "home":
                visitor = user or message.from_user
                name = visitor.first_name if visitor and visitor.id == uid else None
                greeting = tr("welcome").format(name=escape(name or str(uid)))
                state = "shared" if not self.login else ("saved" if connected else "out")
                hint = "stopping" if busy else ("ready" if connected else "start")
                indicator = "🌿" if connected else "☁️"
                text = (f"<b>{greeting}</b>\n{tr(hint)}\n\n"
                        f"{indicator}  {tr(state)}  ·  {tr('busy' if busy else 'idle')}")
                rows.extend([
                    [save_link],
                    [button("◎", "account"), button("◇", "help")],
                    [button("🌐", "language"), button("💬", "support")],
                    [button("ⓘ", "about"), refresh],
                ])
                if admin:
                    rows.append([("◌  Broadcast", "broadcast")])
            else:
                rows.extend([[save_link], [refresh]])
                if self.login and connected:
                    rows.append([("Log out", "confirm")])
        elif page in ("save", "download"):
            examples = [("single", "source/42"), ("range", "source/42-50")]
            if page == "download":
                examples.extend([("private_link", "c/1234567890/42"), ("bot_link", "b/botusername/42")])
            text = tr("save_text") + "\n\n" + "\n\n".join(
                f"<b>{tr(label)}</b>\n<code>https://t.me/{link}</code>" for label, link in examples)
            if page == "save":
                rows.append([("◇ " + tr("examples"), "download"), ("↗ " + tr("setup_chat"), "forward")])
            else:
                rows.append([("↗ " + tr("setup_chat"), "forward")])
                if busy:
                    rows.append([STOP])
        elif page == "forward":
            target = await self.destination(uid)
            text = (f"<b>Preferred chat:</b> {target}\n\n"
                    "Send a link → tap <b>Yes</b> → select a chat.")
            rows.append([("＋ Add a chat", "setup"), ("↗ How to post", "once")])
            if target != "None":
                rows.append([("Clear preferred chat", "off")])
            rows.append([refresh])
        elif page == "broadcast":
            rows.append([FORWARD])
        elif page == "confirm" and self.login:
            rows.append([("Yes, log out", "remove")])
        elif page == "commands":
            text = "\n".join(f"/{k}  ·  {v}" for k, v in commands(self.login).items())
            if admin:
                text += "\n\n<b>Admin only</b>\n" + "\n".join(f"/{k}  ·  {v}" for k, v in ADMIN.items())
        elif page == "issues":
            text += "\n\n<b>Copy missing?</b>\nCheck the destination ID in /to and the bot’s posting permissions."
            rows.append([FORWARD])
        elif page == "support":
            text = tr("support_text")
            rows.append([("💬 @Meher_284 ↗", "https://t.me/Meher_284")])
        elif page == "language":
            text = tr("language_text")
            rows.extend([("🌿  " + label + "  ✓" if code == lang else label, code)]
                        for code, label in LANGUAGES.items())
        elif page in ("about", "privacy"):
            text = tr(page + "_text")
            if page == "about":
                rows.append([button("🔒", "privacy"), button("💬", "support")])
        elif page == "help":
            text = tr("help_text")
            rows.extend([[save_link],
                         [button("◎", "account"), button("⌘", "commands")],
                         [button("🔎", "issues"), button("💬", "support")],
                         [button("🔒", "privacy")]])
        def title(key):
            if key == "download":
                return tr("examples")
            if key == "forward":
                return tr("setup_chat")
            return tr(key) if key in COPY else TITLES[key]

        if page == "home":
            heading = f"🩵  <b>{BRAND}</b>"
        else:
            icon = ("🌿" if page in {"account", "language", "privacy", "confirm"}
                    else "🪻" if page in {"help", "about", "support", "commands", "issues"}
                    else "🩵")
            heading = f"{icon}  <b>{escape(title(page))}</b>"
        body = f"{heading}\n\n{notice}{text}"
        options = dict(reply_markup=navigation(rows, path, tr), parse_mode=enums.ParseMode.HTML,
                       disable_web_page_preview=True)
        await message.reply_text(body, quote=False, **options)

    async def click(self, client, query):
        uid, msg = query.from_user.id, query.message
        data = query.data[3:]
        # Older messages used a single page name or an action without a path.
        legacy = {"off": "off:home/forward", "stop": "stop:home", "remove": "remove:home/account/confirm"}
        action, sep, route = legacy.get(data, data).rpartition(":")
        path = route.split("/")
        if len(path) == 1 and route != "home":
            path = ["home"] + ([PARENTS[route]] if route in PARENTS else []) + [route]
        page = path[-1]
        if (not msg or msg.chat.id != uid or
                (uid != self.admin and ADMIN_PAGES.intersection(path + [action]))):
            return await query.answer("This option is not available here.", show_alert=True)
        allowed = {"refresh": {"home", "account", "forward"}, "off": {"forward"},
                   "remove": {"confirm"}, "forget": {"account"}, "stop": {"home", "account", "download"}}
        allowed.update({code: {"language"} for code in LANGUAGES})
        if (path[0] != "home" or not set(path).issubset(TITLES) or len(path) != len(set(path))
                or (sep and page not in allowed.get(action, set()))
                or ("confirm" in path and not self.login)):
            return await query.answer("Please send /start to open a fresh menu.", show_alert=True)
        await query.answer("Checking the latest status…" if action == "refresh" else None)
        notice = ""
        if action in LANGUAGES:
            self.languages[uid] = action
            path = ["home"]
        elif action == "off":
            await self.db.db.forwarding.delete_one({"_id": uid})
            notice = "✓ Preferred chat cleared.\n\n"
        elif action == "forget":
            self.forget_contact(uid)
            notice = "Shared number removed from memory. Earlier chat messages remain visible.\n\n"
        elif action == "remove":
            await self.stop(uid)
            self.forget_contact(uid)
            await self.db.col.update_one({"id": uid}, {"$set": {"session": None, "api_id": None, "api_hash": None}})
            path = path[:-1]
            notice = "✓ You have logged out of this bot.\n\n"
        elif action == "stop":
            notice = await self.stop(uid) + "\n\n"
        await self.show(msg, path[-1], notice=notice, path=path, user=query.from_user)

    async def stop(self, uid):
        pending = self.pending.pop(uid, None)
        result = await transfers.stop(uid)
        deleted = await self.db.jobs.delete_one({"_id": uid})
        if pending and not deleted.deleted_count and result == "There is no active transfer.":
            return "Request cancelled."
        return "⏹ Transfer cancelled. Saved progress cleared." if deleted.deleted_count else result
