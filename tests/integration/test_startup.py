"""The Docker image starts two workers at once, and both prepare a new database."""
import os
import subprocess
import sys
from pathlib import Path

API = Path(__file__).parents[2] / "services" / "api"

# Import first, then start together with the other workers.
SCRIPT = """
import sys
from fastapi.testclient import TestClient
import main

print("ready", flush=True)
sys.stdin.readline()
with TestClient(main.app) as client:
    assert client.get("/ready").status_code == 200
"""


def test_workers_can_start_together_on_a_new_sqlite_database(tmp_path):
    env = {
        **os.environ, "DATABASE_URL": f"sqlite:///{tmp_path}/new.db", "APP_MODE": "demo", "ENVIRONMENT": "test",
        "SECRET_KEY": "only-for-this-test", "REDIS_URL": "", "SENTRY_DSN": "",
        "RAZORPAY_KEY_ID": "", "RAZORPAY_KEY_SECRET": "",
    }
    workers = [
        subprocess.Popen([sys.executable, "-c", SCRIPT], cwd=API, env=env, text=True,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        for _ in range(4)
    ]
    try:
        for worker in workers:
            while (line := worker.stdout.readline()) and line != "ready\n":
                pass
        for worker in workers:
            worker.stdin.write("\n")
            worker.stdin.flush()
        for worker in workers:
            _, errors = worker.communicate(timeout=60)
            assert worker.returncode == 0, errors[-2000:]
    finally:
        for worker in workers:
            worker.kill()
