"""
Start the API the way the Docker image does: bring the database up to date, then answer requests.

    PORT=8000 WEB_CONCURRENCY=2 python serve.py

With one worker, both happen in this process. That halves the start on a small server.
"""
import os
import subprocess
import sys

import uvicorn


def main() -> None:
    workers = int(os.environ.get("WEB_CONCURRENCY") or 2)
    if workers == 1:
        from migrate import migrate
        migrate()
    else:  # a separate process, so that this one stays small while the workers run
        subprocess.run([sys.executable, "migrate.py"], check=True)
    uvicorn.run("main:app", host="0.0.0.0", port=int(os.environ.get("PORT") or 8000), workers=workers, log_level="info")


if __name__ == "__main__":
    main()
