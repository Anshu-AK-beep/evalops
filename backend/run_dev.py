"""
Dev server launcher — needed specifically for Windows.

`uvicorn app.main:app --reload` fails against psycopg3's async mode on Windows:
uvicorn calls asyncio.run() internally BEFORE it imports app.main, so by the
time any of our code runs, the default (incompatible) ProactorEventLoop is
already locked in. Setting the event loop policy here, before we hand off to
uvicorn.run(), fixes the ordering.

Trade-off: --reload's file-watcher relaunches the server in a spawned
subprocess (a fresh Python interpreter) that does NOT inherit this policy, so
auto-reload is disabled here on Windows specifically — restart this script
manually after code changes. Non-Windows platforms are unaffected and keep
--reload as normal.

Usage: python run_dev.py
"""
import asyncio
import sys

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        reload=(sys.platform != "win32"),
    )