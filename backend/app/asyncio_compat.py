"""
Windows + psycopg3 async compatibility helper.

Windows' default asyncio event loop (ProactorEventLoop) cannot run psycopg3 in
async mode -- this is a documented psycopg3/Windows limitation, not specific to
this project. The fix Python itself suggests (see the error message) is to pass
a SelectorEventLoop via `loop_factory` to asyncio.run().

Use run_async(coro) in place of asyncio.run(coro) in any script's entrypoint.
No-op on non-Windows platforms.
"""
import asyncio
import sys


def run_async(coro):
    if sys.platform == "win32":
        import selectors

        return asyncio.run(
            coro, loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())
        )
    return asyncio.run(coro)