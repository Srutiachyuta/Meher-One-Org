"""Durable post-level progress, with one lease per bot and sender."""
import asyncio
import logging
import time
from uuid import uuid4

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

LEASE = 45


class LeaseLost(Exception):
    pass


class Job:
    def __init__(self, collection, uid):
        self.collection = collection
        self.key = {"_id": uid, "owner": uuid4().hex}

    async def create(self, link, message_id, target):
        self.data = dict(self.key, link=link, message_id=message_id, target=target,
                         saved=0, copied=0, pending_copy=None, forward=target is not None,
                         paused=False, expires=time.time() + LEASE)
        insert = asyncio.ensure_future(self.collection.insert_one(self.data))
        try:
            await asyncio.shield(insert)
        except asyncio.CancelledError:
            # MongoDB can finish an insert after cancellation. Let stop() delete it last.
            await asyncio.gather(insert, return_exceptions=True)
            raise
        except DuplicateKeyError:
            return False
        return True

    async def claim(self, automatic):
        query = {"_id": self.key["_id"], "expires": {"$lte": time.time()}}
        if automatic:
            query["paused"] = False
        self.data = await self.collection.find_one_and_update(
            query, {"$set": {"owner": self.key["owner"], "paused": False,
                             "expires": time.time() + LEASE}},
            return_document=ReturnDocument.AFTER)
        return self.data is not None

    async def update(self, **values):
        result = await self.collection.update_one(self.key, {"$set": values})
        if not result.matched_count:
            raise LeaseLost
        self.data.update(values)

    async def finish(self):
        await self.collection.delete_one(self.key)
        self.data = None

    async def heartbeat(self):
        while True:
            await asyncio.sleep(10)
            await asyncio.wait_for(self.update(expires=time.time() + LEASE), 15)

    async def run(self, work):
        # A lost lease must stop the old worker, including during a long upload.
        beat = asyncio.create_task(self.heartbeat())
        task = asyncio.create_task(work)
        try:
            done, _ = await asyncio.wait([beat, task], return_when=asyncio.FIRST_COMPLETED)
            if beat in done:
                await beat
            await task
        finally:
            beat.cancel()
            task.cancel()
            await asyncio.gather(beat, task, return_exceptions=True)


async def recover(collection, resume):
    running = {}
    try:
        while True:
            try:
                query = {"paused": False, "expires": {"$lte": time.time()}}
                async for doc in collection.find(query, {"_id": 1}):
                    uid = doc["_id"]
                    if uid not in running:
                        task = asyncio.create_task(resume(uid))
                        running[uid] = task
                        task.add_done_callback(lambda t, key=uid: running.pop(key, None))
            except Exception:
                logging.exception("Unable to scan interrupted transfers")
            await asyncio.sleep(10)
    finally:
        for task in running.values():
            task.cancel()
        await asyncio.gather(*running.values(), return_exceptions=True)
