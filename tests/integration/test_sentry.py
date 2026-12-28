"""
The API starts with SENTRY_DSN set, reports errors, and sends no personal data.

main.py sets Sentry up when it is imported, so this runs the API in a process of
its own. Everything goes to a server in this test, never to sentry.io.
"""
import gzip
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

API = Path(__file__).parents[2] / "services" / "api"

# Every value that starts with "private" stands for something about a buyer.
SCRIPT = """
import sentry_sdk
from fastapi import Depends
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlmodel import Session, SQLModel, select, text

import main
from ai.orchestrator import BuyerOrchestrator
from database import engine, get_session
from models.user import User

class Order(BaseModel):
    address: str
    password: str

@main.app.post("/fail")
def fail(order: Order, session: Session = Depends(get_session)):
    session.exec(select(User).where(User.email == "private-query")).first()
    BuyerOrchestrator().parse_intent("private-message")
    raise RuntimeError("something broke")

@main.app.get("/fail-query")
def fail_query(session: Session = Depends(get_session)):
    session.execute(text("SELECT * FROM missing WHERE email = :email"), {"email": "private-parameter"})

SQLModel.metadata.create_all(engine)
client = TestClient(main.app, raise_server_exceptions=False)
assert client.get("/fail-query").status_code == 500
answer = client.post(
    "/fail", json={"address": "private-address", "password": "private-password"},
    headers={"Authorization": "Bearer private-token", "Cookie": "a=private-cookie", "X-Forwarded-For": "private-ip"},
)
assert answer.status_code == 500, answer.text
sentry_sdk.flush(5)
"""


@pytest.fixture(scope="module")
def sent(tmp_path_factory):
    """Run the script and return every Sentry item it sent, as (parsed JSON, raw text)."""
    items = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if self.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            if self.path.startswith("/api/1/envelope"):
                items.extend((json.loads(line), line.decode()) for line in body.splitlines() if line)
            message = {"role": "assistant", "content": '{"keywords": ["private-answer"]}'}
            reply = json.dumps({
                "id": "1", "object": "chat.completion", "created": 1, "model": "m",
                "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    here = f"127.0.0.1:{server.server_port}"
    run = subprocess.run([sys.executable, "-c", SCRIPT], cwd=API, capture_output=True, text=True, timeout=60, env={
        "PATH": os.environ["PATH"], "PYTHONPATH": str(API), "APP_MODE": "demo", "ENVIRONMENT": "test",
        "SENTRY_DSN": f"http://public@{here}/1", "OPENAI_API_KEY": "sk-test", "OPENAI_BASE_URL": f"http://{here}/v1",
        "DATABASE_URL": f"sqlite:///{tmp_path_factory.mktemp('sentry')}/test.db", "REDIS_URL": "", "SMTP_HOST": "",
        "SECRET_KEY": "only-for-this-test-never-used-elsewhere",
        "RAZORPAY_KEY_ID": "", "RAZORPAY_KEY_SECRET": "", "RAZORPAY_WEBHOOK_SECRET": "",
    })
    server.shutdown()
    assert run.returncode == 0, run.stderr[-3000:]
    return items


def test_each_error_is_reported_once_with_where_it_happened(sent):
    query, error = [item for item, _ in sent if "exception" in item]
    assert "no such table: missing" in query["exception"]["values"][-1]["value"]
    assert error["exception"]["values"][-1]["value"] == "something broke"
    assert (error["transaction"], error["environment"], error["request"]["method"]) == ("/fail", "test", "POST")


def test_nothing_about_the_buyer_is_sent(sent):
    text = "\n".join(raw for _, raw in sent)
    found = [name for name in ("address", "password", "token", "cookie", "ip", "query", "message", "answer", "parameter")
             if f"private-{name}" in text]
    assert found == []
