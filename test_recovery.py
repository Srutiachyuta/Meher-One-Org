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
