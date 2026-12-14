
import json
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app


REPORT = "学生反馈融云楼302电脑有几台主机按钮失灵 开不了机 然后后排灯泡不亮 投影机接触有问题"
ANALYSIS = {
    "building": "融云楼", "floor": None, "area": None, "room": "302",
    "incidents": [
        {"device": "电脑主机", "issue": "开机按钮失灵、无法开机", "evidence": "电脑有几台主机按钮失灵 开不了机"},
        {"device": "后排灯泡", "issue": "不亮", "evidence": "后排灯泡不亮"},
        {"device": "投影机", "issue": "接触有问题", "evidence": "投影机接触有问题"},
    ],
}


def model_response(data):
    content = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]},
                          request=httpx.Request("POST", "https://mock.example/v1/chat/completions"))


class QwenApiTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict("os.environ", {"OPENAI_API_KEY": "dummy-qwen-test",
                                       "OPENAI_BASE_URL": "https://mock.example/v1",
                                       "OPENAI_MODEL": "test-qwen"})
        env.start()
        self.addCleanup(env.stop)
        self.engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.addCleanup(self.engine.dispose)

        def local_db():
            with Session(self.engine) as db:
                yield db

        app.dependency_overrides[get_db] = local_db
        self.addCleanup(app.dependency_overrides.pop, get_db)
        self.client = TestClient(app)

    @patch("httpx.post")
    def test_live_path_maps_three_items_and_non_dictionary_building(self, post):
        post.return_value = model_response(ANALYSIS)
        response = self.client.post("/api/nlp/extract", json={"text": REPORT})
        self.assertEqual(response.status_code, 200)
        fields = response.json()["fields"]
        self.assertEqual((fields.get("building"), fields.get("room")), ("融云楼", "302"))
        self.assertIsNone(fields["floor"])
        self.assertEqual(fields.get("extraction_provider"), "qwen")
        self.assertEqual(len(fields["incidents"]), 3)
        args, kwargs = post.call_args
        self.assertTrue(args[0].endswith("/chat/completions"))
        self.assertEqual(kwargs["json"]["model"], "test-qwen")

    @patch("httpx.post")
    def test_invalid_response_falls_back_without_losing_local_items(self, post):
        post.return_value = model_response("{invalid json")
        response = self.client.post("/api/nlp/extract", json={"text": REPORT})
        fields = response.json()["fields"]
        self.assertEqual(fields.get("extraction_provider"), "rules_fallback")
        self.assertEqual(fields.get("room"), "302")
        self.assertEqual(len(fields.get("incidents", [])), 3)

    @patch("httpx.post")
    def test_unsubstantiated_evidence_cannot_replace_local_details(self, post):
        post.return_value = model_response({
            "building": "科创楼", "room": "999",
            "incidents": [{"device": "电梯", "issue": "困人", "evidence": "无人报告过的话"}],
        })
        fields = self.client.post("/api/nlp/extract", json={"text": REPORT}).json()["fields"]
        self.assertEqual(fields.get("extraction_provider"), "rules_fallback")
        self.assertNotIn("电梯", [item["device"] for item in fields["incidents"]])
        self.assertEqual(fields.get("building"), "融云楼")

    @patch("httpx.post")
    def test_incomplete_model_response_keeps_uncovered_local_incidents(self, post):
        post.return_value = model_response({**ANALYSIS, "incidents": ANALYSIS["incidents"][:1]})
        fields = self.client.post("/api/nlp/extract", json={"text": REPORT}).json()["fields"]
        self.assertEqual(fields.get("extraction_provider"), "qwen")
        self.assertEqual(len(fields["incidents"]), 3)
        self.assertIn("不亮", fields["incidents"][1]["evidence"])

    @patch("httpx.post")
    def test_confirmed_changes_are_used_for_draft_and_persistence(self, post):
        post.return_value = model_response({"title": "实训中心维修工单", "summary": "检查三个设施问题。"})
        confirmed = {**ANALYSIS, "building": "实训中心", "room": "A302",
                     "incidents": [*ANALYSIS["incidents"][:2], {"device": "吊装投影仪", "issue": "画面间歇中断", "evidence": ""}]}
        data = {"text": REPORT, "analysis": confirmed, "priority": "high"}
        response = self.client.post("/api/nlp/draft", json=data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(post.call_count, 1)
        preview = response.json()
        self.assertEqual(preview["fields"].get("room"), "A302")
        self.assertIn("吊装投影仪", preview["draft"]["summary"])
        self.assertIn("画面间歇中断", preview["draft"]["summary"])
        self.assertEqual(preview["draft"]["provider"], "test-qwen")
        saved = self.client.post("/api/cases", json={**data, "title": preview["draft"]["title"],
                                 "summary": "我自己整理的工单备注", "generation_provider": "test-qwen"})
        self.assertEqual(saved.status_code, 201)
        self.assertIn("吊装投影仪", saved.json()["summary"])
        self.assertIn("实训中心", saved.json()["summary"])
        self.assertIn("A302", saved.json()["summary"])
        self.assertIn("WO-", saved.json()["summary"])
        self.assertIn("我自己整理的工单备注", saved.json()["summary"])
        self.assertIn("报修原文：后排灯泡不亮", saved.json()["summary"])
        self.assertEqual(post.call_count, 1)
        reports = self.client.get("/api/reports").json()
        self.assertEqual(reports[0]["building"], "实训中心")
        self.assertEqual(reports[0]["priority"], "high")

    @patch.dict("os.environ", {"OPENAI_API_KEY": ""})
    @patch("httpx.post")
    def test_blank_key_never_calls_external_endpoint(self, post):
        fields = self.client.post("/api/nlp/extract", json={"text": REPORT}).json()["fields"]
        self.assertEqual(fields.get("extraction_provider"), "rules")
        post.assert_not_called()

    @patch("httpx.post")
    def test_local_mode_skips_both_model_calls_even_with_configured_key(self, post):
        request = {"text": REPORT, "use_model": False}
        extracted = self.client.post("/api/nlp/extract", json=request)
        self.assertEqual(extracted.status_code, 200)
        self.assertEqual(extracted.json()["fields"]["extraction_provider"], "rules")
        self.assertEqual(len(extracted.json()["fields"]["incidents"]), 3)
        drafted = self.client.post("/api/nlp/draft", json=request)
        self.assertEqual(drafted.status_code, 200)
        self.assertEqual(drafted.json()["draft"]["provider"], "template")
        self.assertIn("故障清单（3 项）", drafted.json()["draft"]["summary"])
        post.assert_not_called()

    @patch("httpx.post")
    def test_evidence_for_a_different_device_cannot_replace_local_incident(self, post):
        post.return_value = model_response({
            "incidents": [{"device": "电梯", "issue": "困人", "evidence": "空调不制冷"}],
        })
        data = self.client.post("/api/nlp/extract", json={"text": "融云楼302空调不制冷"})
        self.assertEqual(data.status_code, 200)
        fields = data.json()["fields"]
        self.assertEqual(fields["extraction_provider"], "rules_fallback")
        self.assertEqual([(row["device"], row["issue"]) for row in fields["incidents"]],
                         [("空调", "制冷异常")])

    @patch.dict("os.environ", {"OPENAI_BASE_URL": "http://model.example/v1"})
    @patch("httpx.post")
    def test_non_loopback_http_endpoint_never_receives_report(self, post):
        fields = self.client.post("/api/nlp/extract", json={"text": REPORT}).json()["fields"]
        self.assertEqual(fields["extraction_provider"], "rules_fallback")
        self.assertEqual(fields["extraction_warning"], "invalid_url")
        post.assert_not_called()

    @patch("httpx.post")
    def test_search_can_find_later_incident_without_model(self, post):
        self.client.post("/api/reports", json={"text": "融云楼302投影机接触不良"})
        records = self.client.post("/api/nlp/search", json={"text": REPORT, "analysis": ANALYSIS}).json()["items"]
        self.assertEqual(records[0].get("matched_incident"), 3)
        post.assert_not_called()

    @patch("httpx.post")
    def test_explicitly_cleared_checklist_does_not_restore_automatically(self, post):
        post.return_value = model_response({"title": "核实工单", "summary": "请核实报修。"})
        response = self.client.post("/api/nlp/draft", json={
            "text": REPORT, "analysis": {"building": None, "room": "302", "incidents": []}
        })
        fields = response.json()["fields"]
        self.assertEqual(fields.get("incidents"), [])
        self.assertIsNone(fields["building"])
    @patch("httpx.post")
    def test_conflicting_sites_are_not_reported_as_one_global_site(self, post):
        post.return_value = model_response({
            "building": "明德楼", "room": "305",
            "incidents": [
                {"device": "灯泡", "issue": "不亮", "evidence": "明德楼305灯泡不亮"},
                {"device": "投影机", "issue": "没有图像", "evidence": "育成楼104投影机没有图像"},
            ],
        })
        fields = self.client.post("/api/nlp/extract", json={"text": "明德楼305灯泡不亮，育成楼104投影机没有图像"}).json()["fields"]
        self.assertEqual(fields.get("extraction_provider"), "qwen")
        self.assertIsNone(fields["building"])
        self.assertIsNone(fields["room"])
        self.assertIn("building", fields["location_conflicts"])
        self.assertEqual(len(fields["incidents"]), 2)

    @patch("httpx.post")
    def test_json_mode_incompatible_gateway_retried_once(self, post):
        unavailable = httpx.Response(
            400, json={"error": {"message": "Unsupported parameter: response_format"}},
            request=httpx.Request("POST", "https://mock.example/v1/chat/completions"),
        )
        post.side_effect = [unavailable, model_response(ANALYSIS)]
        fields = self.client.post("/api/nlp/extract", json={"text": REPORT}).json()["fields"]
        self.assertEqual(fields.get("extraction_provider"), "qwen")
        self.assertEqual(post.call_count, 2)
        self.assertIn("response_format", post.call_args_list[0].kwargs["json"])
        self.assertNotIn("response_format", post.call_args_list[1].kwargs["json"])

    @patch("httpx.post")
    def test_draft_not_sent_raw_or_historical_text_with_confirmed_edits(self, post):
        post.return_value = model_response({"title": "设施维修工单", "summary": "已核对，需要检查。"})
        history = self.client.post("/api/reports", json={"text": "历史报修密文，不能发送给模型"}).json()["id"]
        confirmed = {**ANALYSIS, "incidents": [
            {"device": "投影仪", "issue": "画面异常", "evidence": "投影机接触有问题"}
        ]}
        response = self.client.post("/api/nlp/draft", json={"text": REPORT, "analysis": confirmed, "related_report_id": history})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(post.call_count, 1)
        upstream = json.loads(post.call_args.kwargs["json"]["messages"][1]["content"])
        self.assertEqual(upstream["confirmed_incidents"], [{"device": "投影仪", "issue": "画面异常"}])
        self.assertNotIn("历史报修密文", json.dumps(upstream, ensure_ascii=False))
        self.assertNotIn("学生反馈", json.dumps(upstream, ensure_ascii=False))
        self.assertIn(REPORT, response.json()["draft"]["summary"])
