"""Offline integration tests: pip install mongomock-motor typing_extensions"""
import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from mongomock_motor import AsyncMongoMockClient

with patch.dict(os.environ, BOT_TOKEN="1:test", API_ID="1", API_HASH="test",
                ADMINS="1", LOGIN_SYSTEM="True", DB_URI="mongodb://localhost"):
    import main


class RecoveryTests(unittest.IsolatedAsyncioTestCase):
    def test_safe_download_path(self):
        video = SimpleNamespace(file_name="Simplification_&_Approximation_4_Understanding_Indices/Powers_with.mkv")
        msg = SimpleNamespace(video=video)
        folder = os.path.abspath("downloads") + os.sep
        for _ in range(2):
            path = main.download_path(folder, msg, "Video")
            self.assertEqual(os.path.dirname(path), os.path.normpath(folder))
            self.assertTrue(path.endswith("Indices_Powers_with.mkv"))
        video.file_name = "../..\\folder/" + "ह" * 120 + ".mkv"
        path = main.download_path(folder, msg, "Video")
        self.assertEqual(os.path.dirname(path), os.path.normpath(folder))
        self.assertLessEqual(len(os.path.basename(path).encode()), 240)
        self.assertTrue(path.endswith(".mkv"))

    async def test_restart_admin_only(self):
        with patch.object(main.os, "execv") as restart:
            await main.restart_bot(self.bot, self.msg)
            restart.assert_not_called()
            self.msg.from_user.id = self.msg.chat.id = main.ADMINS
            await main.restart_bot(self.bot, self.msg)
            restart.assert_called_once_with(main.sys.executable, [main.sys.executable, *main.sys.argv])

    async def test_cancel_paused_and_send_new_link(self):
        self.send.side_effect = RuntimeError("offline")
        await main.run_download(self.bot, self.msg)
        self.msg.text = "https://t.me/c/123/9"
        await main.save(self.bot, self.msg)
        button = self.msg.reply_text.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
        self.assertEqual(button.callback_data, "ui:stop")
        query = SimpleNamespace(from_user=self.msg.from_user, message=self.msg,
                                data=button.callback_data, answer=AsyncMock())
        with patch.object(main.menu, "show", AsyncMock()):
            await main.menu.click(self.bot, query)
        self.send.side_effect = None
        await main.save(self.bot, self.msg)
        req = main.forwarding.pending[42]
        query.data = f"post:{req.token}:private"
        self.msg.edit_reply_markup = AsyncMock()
        await main.forwarding.click(self.bot, query)
        self.assertEqual(self.send.await_args.args[-1], 9)
        self.assertIsNone(await self.jobs.find_one({}))

    async def test_cancel_during_insert(self):
        started = asyncio.Event()
        insert = self.jobs.insert_one

        async def delayed(doc):
            started.set()
            await asyncio.sleep(0.05)
            return await insert(doc)

        with patch.object(self.jobs, "insert_one", delayed):
            task = asyncio.create_task(main.run_download(self.bot, self.msg))
            await asyncio.wait_for(started.wait(), 2)
            await main.send_cancel(self.bot, self.msg)
            await task
        self.assertIsNone(await self.jobs.find_one({}))
        await main.run_download(self.bot, self.msg)
        self.assertEqual(self.send.await_count, 3)

    def setUp(self):
        self.jobs = AsyncMongoMockClient().test.jobs
        self.bot = AsyncMock()
        self.msg = SimpleNamespace(from_user=SimpleNamespace(id=42), chat=SimpleNamespace(id=42),
                                   id=17, text="https://t.me/c/123/5-7", reply_text=AsyncMock())
        self.send = AsyncMock(return_value=SimpleNamespace(id=100))
        for mock in (patch.object(main.db, "jobs", self.jobs),
                     patch.multiple(main, LOGIN_SYSTEM=False, shared_user=object(),
                                    WAITING_TIME=0, handle_private=self.send)):
            mock.start()
            self.addCleanup(mock.stop)

    async def test_restart_during_upload(self):
        started = asyncio.Event()

        async def interrupted(*args):
            if args[-1] == 6:
                started.set()
                await asyncio.Future()
            return SimpleNamespace(id=100)

        self.send.side_effect = interrupted
        task = asyncio.create_task(main.run_download(self.bot, self.msg))
        await asyncio.wait_for(started.wait(), 2)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        self.assertEqual((await self.jobs.find_one({}))["next"], 6)
        self.send.side_effect = None
        await self.jobs.update_one({}, {"$set": {"expires": 0}})
        await main.auto_resume(self.bot, 42)
        self.assertEqual([call.args[-1] for call in self.send.await_args_list], [5, 6, 6, 7])
        self.assertIsNone(await self.jobs.find_one({}))

    async def test_pause_manual_resume(self):
        self.send.side_effect = RuntimeError("offline")
        await main.run_download(self.bot, self.msg)
        self.assertTrue((await self.jobs.find_one({}))["paused"])
        await main.auto_resume(self.bot, 42)
        self.assertEqual(self.send.await_count, 1)
        self.send.side_effect = None
        self.msg.text = "/continue"
        await main.continue_transfer(self.bot, self.msg)
        self.assertEqual(self.send.await_count, 4)
        self.assertIsNone(await self.jobs.find_one({}))

    async def test_exclusive_claim_and_cancel(self):
        job = main.Job(self.jobs, 42)
        await job.create(self.msg.text, 17, None)
        self.assertFalse(await main.Job(self.jobs, 42).claim(False))
        await job.update(expires=0)
        results = await asyncio.gather(*(main.Job(self.jobs, 42).claim(auto) for auto in (True, False)))
        self.assertEqual(sum(results), 1)
        await main.send_cancel(self.bot, self.msg)
        self.assertFalse(await main.Job(self.jobs, 42).claim(False))

    async def test_only_forward_pending_copy(self):
        job = main.Job(self.jobs, 42)
        await job.create(self.msg.text, 17, -100123)
        await job.update(expires=0, next=7, saved=3, copied=2, pending_copy=1234)
        with patch.object(main, "eligible", AsyncMock(return_value=True)):
            await main.auto_resume(self.bot, 42)
        self.send.assert_not_awaited()
        self.bot.copy_message.assert_awaited_once_with(-100123, 42, 1234)
        self.assertIsNone(await self.jobs.find_one({}))

    async def test_cancel_during_transfer(self):
        started = asyncio.Event()

        async def blocked(*args):
            started.set()
            await asyncio.Future()

        self.send.side_effect = blocked
        task = asyncio.create_task(main.run_download(self.bot, self.msg))
        await asyncio.wait_for(started.wait(), 2)
        await main.send_cancel(self.bot, self.msg)
        await task
        self.assertIsNone(await self.jobs.find_one({}))
        self.assertNotIn(42, main.transfers.active)
        await main.auto_resume(self.bot, 42)
        self.assertEqual(self.send.await_count, 1)
