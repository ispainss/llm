r"""Live HTTP integration checks against a loopback mock and disposable SQLite.

Run from ddl: .\backend\.venv\Scripts\python.exe .\tools\verify_qwen_workflow.py
This does not read .env, contact an external service, or use the project's database.
"""

from contextlib import ExitStack, contextmanager
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient


sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

REPORT = "学生反馈融云楼302电脑有几台主机按钮失灵 开不了机 然后后排灯泡不亮 投影机接触有问题"
MODEL = "qwen-mock-e2e"
TOKEN = "local-mock-only-token"
EXTRACTION = {
    "building": "融云楼",
    "floor": None,
    "area": None,
    "room": "302",
    "incidents": [
        {"device": "电脑主机", "issue": "按钮失灵，无法开机", "evidence": "电脑有几台主机按钮失灵 开不了机"},
        {"device": "灯泡", "issue": "不亮", "evidence": "后排灯泡不亮"},
        {"device": "投影机", "issue": "接触有问题", "evidence": "投影机接触有问题"},
    ],
}
NARRATIVE = "已按确认后的教室及三条故障整理，请依次核实。"
DOCUMENT = {"title": "融云楼302A三项设备维修", "summary": NARRATIVE}


class MockQwen(ThreadingHTTPServer):
    def __init__(self):
        super().__init__(("127.0.0.1", 0), QwenHandler)
        self.calls = []
        self.mode = "normal"
        self.extraction = EXTRACTION


class QwenHandler(BaseHTTPRequestHandler):
    def log_message(self, _format, *_args):
        pass

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        auth_ok = self.headers.get("Authorization") == f"Bearer {TOKEN}"
        self.server.calls.append((self.path, auth_ok, payload))
        if self.path != "/compatible-mode/v1/chat/completions" or not auth_ok:
            self.reply(401, {"error": {"message": "Unexpected local mock route or token"}})
            return
        if self.server.mode == "unavailable":
            self.reply(503, {"error": {"message": "Synthetic provider outage"}})
            return
        system = "\n".join(m["content"] for m in payload["messages"] if m["role"] == "system")
        data = DOCUMENT if "工单文案" in system else self.server.extraction
        content = "this is not JSON" if self.server.mode == "malformed" else json.dumps(data, ensure_ascii=False)
        self.reply(200, {"choices": [{"message": {"role": "assistant", "content": content}}]})

    def reply(self, status, value):
        wire = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(wire)))
        self.end_headers()
        self.wfile.write(wire)


@contextmanager
def loopback_only(server):
    """Fail closed if the application attempts to use an unexpected endpoint."""
    send, async_send = httpx.Client.send, httpx.AsyncClient.send

    def check(request):
        url = request.url
        if url.host == "testserver":  # FastAPI TestClient transport, not a real DNS lookup.
            return
        if (url.host, url.port) != ("127.0.0.1", server.server_port):
            raise RuntimeError("Non-fixture endpoint blocked by the integration test")

    def sync_guard(client, request, *args, **kwargs):
        check(request)
        return send(client, request, *args, **kwargs)

    async def async_guard(client, request, *args, **kwargs):
        check(request)
        return await async_send(client, request, *args, **kwargs)

    with patch.object(httpx.Client, "send", sync_guard), patch.object(httpx.AsyncClient, "send", async_guard):
        yield


class QwenWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = cls.server = MockQwen()
        cls.addClassCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(server.shutdown)
        temp = TemporaryDirectory(prefix="repair-qwen-check-")
        cls.addClassCleanup(temp.cleanup)
        root = Path(temp.name)
        env = {
            name: value for name, value in os.environ.items()
            if not name.upper().startswith(("OPENAI_", "QWEN_", "MYSQL_", "DATABASE_"))
            and not name.upper().endswith("_PROXY")
        }
        env.update({
            "DATABASE_URL": f"sqlite:///{(root / 'verification.db').as_posix()}",
            "OPENAI_BASE_URL": f"http://127.0.0.1:{server.server_port}/compatible-mode/v1",
            "OPENAI_API_KEY": TOKEN,
            "OPENAI_MODEL": MODEL,
            "NO_PROXY": "127.0.0.1,localhost",
        })
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, env, clear=True))
        stack.enter_context(loopback_only(server))
        # Import only after the disposable configuration is in scope.
        from app.database import Base, engine
        from app.main import app

        if engine.dialect.name != "sqlite" or Path(engine.url.database).resolve().parent != root.resolve():
            raise RuntimeError("Refusing to run against a database outside disposable SQLite")
        stack.callback(engine.dispose)
        Base.metadata.create_all(engine)
        cls.client = stack.enter_context(TestClient(app))

    def setUp(self):
        self.server.mode = "normal"
        self.server.extraction = EXTRACTION
        self.server.calls.clear()

    def post(self, path, payload, status=200):
        response = self.client.post(path, json=payload)
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def extract(self):
        return self.post("/api/nlp/extract", {"text": REPORT})["fields"]

    def test_qwen_extract_review_draft_save_and_read_back(self):
        fields = self.extract()
        self.assertEqual(fields.get("extraction_provider"), "qwen")
        self.assertEqual(fields["building"], "融云楼")
        self.assertEqual(str(fields["room"]), "302")
        self.assertFalse(fields["floor"], "Do not infer floor 3F from room 302")
        self.assertEqual(len(fields["incidents"]), 3)
        actual_devices = [row["device"] for row in fields["incidents"]]
        self.assertEqual(actual_devices, ["电脑主机", "灯泡", "投影机"])
        self.assertEqual(len(self.server.calls), 1)

        analysis = {k: deepcopy(fields[k]) for k in ("building", "floor", "area", "room", "incidents")}
        analysis["room"] = "302A"
        analysis["incidents"][2]["issue"] = "HDMI接口偶发断连"
        base = {"text": REPORT, "priority": "high", "analysis": analysis}
        generated = self.post("/api/nlp/draft", base)
        self.assertEqual(generated["fields"]["incidents"][2]["issue"], "HDMI接口偶发断连")
        self.assertEqual(generated["fields"]["room"], "302A")
        self.assertEqual(generated["fields"]["priority"], "high")
        self.assertEqual(len(self.server.calls), 2, "Approved analysis must not cause a second extraction")
        draft = generated["draft"]
        self.assertEqual(draft["provider"], MODEL)
        for text in ("融云楼", "302A", "电脑主机", "灯泡", "投影机", "HDMI接口偶发断连", NARRATIVE):
            self.assertIn(text, draft["summary"])

        order = self.post("/api/cases", {
            **base, "title": draft["title"], "summary": draft["summary"], "generation_provider": draft["provider"],
        }, status=201)
        self.assertRegex(order["summary"], r"WO-\d{6}")
        self.assertNotIn("工单编号：保存后生成", order["summary"])
        result = self.client.get("/api/work-orders", params={"status": "draft", "priority": "high"})
        self.assertEqual(result.status_code, 200)
        saved = next(row for row in result.json() if row["id"] == order["id"])
        self.assertEqual(saved["summary"], order["summary"])
        self.assertEqual(saved["generation_provider"], MODEL)
        self.assertIn("HDMI接口偶发断连", saved["summary"])
        reports = self.client.get("/api/reports")
        self.assertEqual(reports.status_code, 200)
        report = next(row for row in reports.json() if row["id"] == order["report_id"])
        self.assertEqual(report["building"], "融云楼")
        self.assertEqual(report["raw_text"], REPORT)
        self.assertEqual(report["priority"], "high")
        self.assertEqual(len(self.server.calls), 2, "Saving and reading must not call Qwen")
        for path, auth_ok, request in self.server.calls:
            self.assertEqual(path, "/compatible-mode/v1/chat/completions")
            self.assertTrue(auth_ok)
            self.assertEqual(request["model"], MODEL)
        user_text = "\n".join(msg["content"] for msg in self.server.calls[1][2]["messages"] if msg["role"] == "user")
        self.assertIn("302A", user_text)
        self.assertIn("HDMI接口偶发断连", user_text)

    def test_http_failure_falls_back_for_both_stages(self):
        self.server.mode = "unavailable"
        fields = self.extract()
        self.assertEqual(fields.get("extraction_provider"), "rules_fallback")
        self.assertEqual(fields["building"], "融云楼")
        self.assertEqual(str(fields["room"]), "302")
        self.assertEqual(len(fields["incidents"]), 3)
        self.assertGreaterEqual(len(self.server.calls), 1)
        analysis = {k: fields[k] for k in ("building", "floor", "area", "room", "incidents")}
        generated = self.post("/api/nlp/draft", {"text": REPORT, "analysis": analysis})
        self.assertEqual(generated["draft"]["provider"], "template_fallback")
        self.assertIn("投影", generated["draft"]["summary"])
        self.assertGreaterEqual(len(self.server.calls), 2)

    def test_invalid_model_result_and_missing_key(self):
        self.server.mode = "malformed"
        self.assertEqual(self.extract().get("extraction_provider"), "rules_fallback")
        self.assertGreaterEqual(len(self.server.calls), 1)
        self.server.calls.clear()
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            fields = self.extract()
            self.assertEqual(fields["extraction_provider"], "rules")
            self.assertEqual(len(fields["incidents"]), 3)
            self.assertEqual(self.server.calls, [])

    def test_local_override_bypasses_configured_qwen(self):
        request = {"text": REPORT, "use_model": False}
        fields = self.post("/api/nlp/extract", request)["fields"]
        self.assertEqual(fields.get("extraction_provider"), "rules")
        self.assertEqual(len(fields["incidents"]), 3)
        analysis = {k: fields[k] for k in ("building", "floor", "area", "room", "incidents")}
        draft = self.post("/api/nlp/draft", {**request, "analysis": analysis})["draft"]
        self.assertEqual(draft["provider"], "template")
        self.assertIn("融云楼", draft["summary"])
        self.assertEqual(self.server.calls, [])

    def test_fabricated_location_and_evidence_are_not_accepted(self):
        fabricated = {"device": "漏电电柜", "issue": "发生火花", "evidence": "漏电电柜发生火花"}
        self.server.extraction = {
            **EXTRACTION, "building": "白鹭楼", "room": "405", "incidents": [*EXTRACTION["incidents"], fabricated],
        }
        fields = self.extract()
        self.assertNotEqual(fields.get("building"), "白鹭楼")
        self.assertNotEqual(str(fields.get("room")), "405")
        self.assertGreaterEqual(len(fields["incidents"]), 3)
        self.assertTrue(all(item["evidence"] != fabricated["evidence"] for item in fields["incidents"]))
        self.assertNotEqual(fields["priority"], "urgent")


if __name__ == "__main__":
    unittest.main(verbosity=2)
