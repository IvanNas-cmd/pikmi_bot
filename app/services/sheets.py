"""Google Sheets integration service with asynchronous queue and rate-limiting."""
import asyncio
import datetime
import logging
from typing import Optional
import aiohttp
from app.config import config

logger = logging.getLogger(__name__)

_queue: asyncio.Queue = asyncio.Queue()
_worker_task: Optional[asyncio.Task] = None


async def _worker_loop() -> None:
    """Background worker that continuously processes the Google Sheets sync queue."""
    timeout = aiohttp.ClientTimeout(total=10)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        while True:
            payload = await _queue.get()
            webhook_url = config.google_sheet_webhook_url
            if not webhook_url:
                _queue.task_done()
                continue

            # Try sending up to 3 times with exponential backoff
            for attempt in range(1, 4):
                try:
                    async with session.post(webhook_url, json=payload) as response:
                        if response.status == 200:
                            logger.info(
                                f"[Google Sheets] Пользователь {payload['username']} ({payload['user_id']}) успешно добавлен!"
                            )
                            break
                        else:
                            text = await response.text()
                            logger.warning(
                                f"[Google Sheets] Попытка {attempt}: ответ {response.status}: {text}"
                            )
                except Exception as e:
                    logger.warning(f"[Google Sheets] Попытка {attempt} завершилась с ошибкой: {e}")

                if attempt < 3:
                    await asyncio.sleep(1 * attempt)

            # Polite rate-limit delay to avoid hitting Google Apps Script burst limits
            await asyncio.sleep(0.3)
            _queue.task_done()


def start_sheets_worker() -> None:
    """Ensures the background queue worker is running."""
    global _worker_task
    if _worker_task is None or _worker_task.done():
        _worker_task = asyncio.create_task(_worker_loop())


async def send_to_google_sheet(
    user_id: int,
    full_name: str,
    username: str,
    color: str,
) -> None:
    """
    Enqueues a user for asynchronous rate-limited synchronization to Google Sheets.
    Instant return, guaranteed non-blocking, automatic retries on network failures.
    """
    webhook_url = config.google_sheet_webhook_url
    if not webhook_url:
        return

    start_sheets_worker()

    payload = {
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "user_id": user_id,
        "full_name": full_name,
        "username": username,
        "color": color,
    }

    await _queue.put(payload)
