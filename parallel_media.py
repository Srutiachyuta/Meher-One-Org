"""Bounded parallel transfers for large local media on Pyrofork 2.3.45."""
import asyncio
import logging
from contextlib import aclosing
from pathlib import Path

from pyrogram import Client, raw
from pyrogram.session import Session

from transfer_speed import ENABLED

MIB = 1024 * 1024
MIN_SIZE = 32 * MIB
DOWNLOAD_LANES = 3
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


class MediaClient(Client):
    def __init__(self, *args, **kwargs):
        if ENABLED:
            kwargs.setdefault("max_concurrent_transmissions", DOWNLOAD_LANES)
        super().__init__(*args, **kwargs)

    async def handle_download(self, packet):
        file_id, folder, name, memory, size, report, args = packet
        if (not ENABLED or memory or not size or size < MIN_SIZE or not report
                or not name or Path(name).name != name or not asyncio.iscoroutinefunction(report)):
            return await super().handle_download(packet)

        destination = Path(folder).resolve() / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        partial = destination.with_name(name + ".temp")
        chunks = (size + MIB - 1) // MIB
        completed = 0

        async def fetch(index):
            nonlocal completed
            start = chunks * index // DOWNLOAD_LANES
            stop = chunks * (index + 1) // DOWNLOAD_LANES
            position = start * MIB
            end = min(size, stop * MIB)
            # Pyrofork get_file uses MiB offsets and limits. The seek/write pair
            # runs without yielding, so the three ranges share one file safely.
            async with aclosing(self.get_file(file_id, size, stop - start, start)) as stream:
                async for data in stream:
                    if not data or len(data) != min(MIB, end - position):
                        raise EOFError("Unexpected Telegram chunk size")
                    output.seek(position)
                    output.write(data)
                    position += len(data)
                    completed += len(data)
                    await report(completed, size, *args)
            if position != end:
                raise EOFError("Incomplete Telegram range")

        try:
            with partial.open("wb") as output:
                await _workers(DOWNLOAD_LANES, fetch)
            partial.replace(destination)
            return str(destination)
        except (EOFError, ConnectionError, asyncio.TimeoutError) as exc:
            log.warning("Using standard download after %s", type(exc).__name__)
        finally:
            partial.unlink(missing_ok=True)
        return await super().handle_download(packet)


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
