import asyncio

import uvloop

uvloop.install()


async def _run() -> None:
    # Import inside async context so Worker.__init__ can call get_event_loop()
    # against the already-running uvloop loop created by asyncio.run().
    from arq.worker import create_worker

    from app.worker.main import WorkerSettings

    worker = create_worker(WorkerSettings)
    await worker.main()


asyncio.run(_run())
