"""Cancel a user's transfer without cancelling the Telegram handler worker."""
import asyncio
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory
import os


class Transfers:
    def __init__(self):
        self.active = {}
        self.stopping = set()

    async def run(self, message, work):
        uid = message.from_user.id
        if uid in self.active:
            return await message.reply_text("A transfer is already running. Use /cancel to stop it.")
        task = asyncio.create_task(self._execute(message, work))
        self.active[uid] = task
        try:
            await task
        except asyncio.CancelledError:
            if task not in self.stopping:
                raise
        finally:
            self.stopping.discard(task)
            self.active.pop(uid, None)

    async def _execute(self, message, work):
        root = Path(__file__).resolve().parent / "downloads"
        root.mkdir(exist_ok=True)
        # Keep identical filenames from different requests independent.
        with TemporaryDirectory(dir=root, prefix="job-", ignore_cleanup_errors=True) as folder:
            message.transfer_dir = folder + os.sep
            message.transfer_client = None
            try:
                await work()
            except asyncio.CancelledError:
                status = getattr(message, "status_msg", None)
                if status:
                    with suppress(Exception):
                        await asyncio.wait_for(status.delete(), 3)
                raise
            finally:
                client = message.transfer_client
                if client and client.is_connected:
                    with suppress(Exception):
                        await client.disconnect()
                message.transfer_client = None

    async def stop(self, uid):
        task = self.active.get(uid)
        if not task or task.done():
            return "There is no active transfer."
        if task not in self.stopping:
            self.stopping.add(task)
            task.cancel()
        await asyncio.shield(asyncio.gather(task, return_exceptions=True))
        return "⏹ Transfer cancelled. Remaining posts stopped."


transfers = Transfers()
