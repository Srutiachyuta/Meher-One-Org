"""Bounded parallel uploads for large local media on Pyrofork 2.3.45."""
import asyncio
import logging
from pathlib import Path

from pyrogram import raw
from pyrogram.session import Session

from transfer_speed import ENABLED

MIB = 1024 * 1024
MIN_SIZE = 32 * MIB
UPLOAD_LANES = 6
PART = MIB // 2
log = logging.getLogger(__name__)


async def _workers(count, worker):
    tasks = [asyncio.create_task(worker(i)) for i in range(count)]
    try:
        await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            if not task.done() and not task.cancelled():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


class ParallelUpload:
    async def save_file(self, path, file_id=None, file_part=0, progress=None, progress_args=()):
        standard = super().save_file
        if (not ENABLED or file_id is not None or file_part or not isinstance(path, (str, Path))
                or not asyncio.iscoroutinefunction(progress)):
            return await standard(path, file_id, file_part, progress, progress_args)
        size = Path(path).stat().st_size
        if not MIN_SIZE <= size <= (4000 if self.me.is_premium else 2000) * MIB:
            return await standard(path, file_id, file_part, progress, progress_args)

        try:
            async with self.save_file_semaphore:
                return await self._upload_large(Path(path), size, progress, progress_args)
        except (ConnectionError, asyncio.TimeoutError) as exc:
            log.warning("Using standard upload after %s", type(exc).__name__)
            return await standard(path, file_id, file_part, progress, progress_args)

    async def _upload_large(self, path, size, progress, args):
        session = Session(self, await self.storage.dc_id(), await self.storage.auth_key(),
                          await self.storage.test_mode(), is_media=True)
        ident = self.rnd_id()
        count = (size + PART - 1) // PART
        parts = iter(range(count))
        completed = 0

        async def send(_):
            nonlocal completed
            for index in parts:
                data = source.read(PART)
                if len(data) != min(PART, size - index * PART):
                    raise EOFError("Upload source changed")
                ok = await session.invoke(raw.functions.upload.SaveBigFilePart(
                    file_id=ident, file_part=index, file_total_parts=count, bytes=data))
                if not ok:
                    raise ConnectionError("Telegram did not accept an upload part")
                completed += len(data)
                await progress(completed, size, *args)

        try:
            await session.start()
            with path.open("rb") as source:
                await _workers(UPLOAD_LANES, send)
        finally:
            await session.stop()
        return raw.types.InputFileBig(id=ident, parts=count, name=path.name)
