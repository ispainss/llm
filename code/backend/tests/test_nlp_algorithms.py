import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
import httpx

from app.main import app
from app.database import Base, get_db
from app.models import RepairReport, WorkOrder
from app.algorithms.extraction import extract_report
from app.algorithms.retrieval import rank_reports
from app.algorithms.generation import build_template_draft


class ExtractReportTests(unittest.TestCase):
    def test_extracts_location_device_and_issue(self):
        result = extract_report("图书馆二楼东侧饮水机按了没反应，不能出水")
        self.assertEqual(result["building"], "图书馆")
        self.assertEqual(result["floor"], "2F")
        self.assertEqual(result["device"], "饮水机")
        self.assertEqual(result["issue"], "无法出水")

    def test_reports_missing_location_details(self):
        result = extract_report("宿舍楼空调打不开")
        self.assertIn("floor", result["missing_fields"])

    def test_normalizes_numeric_floor_and_direction(self):
        result = extract_report("图书馆2F东边饮水机不出水")
        self.assertEqual(result["location"], "图书馆2F东侧")
        self.assertEqual(extract_report("教学楼3楼照明灯不亮")["floor"], "3F")

    def test_suggests_low_normal_high_and_urgent_priorities(self):
        self.assertEqual(extract_report("偶尔轻微异响，不影响使用")["priority"], "low")
        self.assertEqual(extract_report("图书馆饮水机不能出水")["priority"], "normal")
        self.assertEqual(extract_report("食堂水龙头漏水，地面有积水")["priority"], "high")
        self.assertEqual(extract_report("插座漏电并冒烟，有触电危险")["priority"], "urgent")


class RetrievalTests(unittest.TestCase):
    def test_same_incident_ranks_above_different_location(self):
        reports = [
            {"id": 1, "building": "图书馆", "floor": "2F", "device": "饮水机", "issue": "无法出水", "raw_text": "图书馆二楼饮水机无法出水"},
            {"id": 2, "building": "教学楼", "floor": "3F", "device": "空调", "issue": "无法启动", "raw_text": "教学楼三楼空调打不开"},
        ]
        ranked = rank_reports("图书馆二楼东侧饮水机按了没反应", reports)
        self.assertEqual(ranked[0]["id"], 1)
        self.assertIn("同一楼层", ranked[0]["match_reasons"])

    def test_unrelated_query_has_no_candidates(self):
        self.assertEqual(rank_reports("星期天开放吗", [
            {"id": 1, "raw_text": "教学楼空调无法启动", "building": "教学楼", "device": "空调"}
        ]), [])


class DraftTests(unittest.TestCase):
    def test_template_draft_marks_missing_details(self):
        result = build_template_draft("宿舍楼空调打不开", extract_report("宿舍楼空调打不开"), [])
        self.assertEqual(result["provider"], "template")
        self.assertIn("待补充", result["summary"])

    def test_formal_draft_keeps_report_facts_and_selected_priority(self):
        fields = extract_report("图书馆二楼饮水机漏电，具体楼层待核实")
        result = build_template_draft("图书馆二楼饮水机漏电，具体楼层待核实", fields, [], priority="normal")
        self.assertIn("校园设施维修工单", result["summary"])
        self.assertIn("图书馆二楼饮水机漏电", result["summary"])
        self.assertIn("优先级：普通", result["summary"])
        self.assertIn("五、处理记录", result["summary"])
        self.assertIn("六、处理结果", result["summary"])
        self.assertIn("保存后由工单列表显示最新状态", result["summary"])
        self.assertIn("待补充", result["summary"])

    def test_formal_draft_numbers_reference_sections_without_gaps(self):
        fields = extract_report("图书馆饮水机不能出水")
        related = [{"raw_text": "历史报修内容"}]
        result = build_template_draft("图书馆饮水机不能出水", fields, related, priority="normal")
        self.assertIn("四、关联参考", result["summary"])
        self.assertIn("五、处置提示", result["summary"])
        self.assertIn("六、处理记录", result["summary"])
        self.assertIn("七、处理结果", result["summary"])

    @patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"})
    @patch("app.algorithms.generation.httpx.post")
    def test_failed_model_call_falls_back_to_formal_template(self, post):
        request = httpx.Request("POST", "https://llm.example/v1/chat/completions")
        response = httpx.Response(429, request=request)
        post.side_effect = httpx.HTTPStatusError("rate limited", request=request, response=response)
        from app.algorithms.generation import generate_draft

        result = generate_draft("图书馆饮水机不能出水", extract_report("图书馆饮水机不能出水"), [], "urgent")
        self.assertEqual(result["provider"], "template_fallback")
        self.assertIn("优先级：紧急", result["summary"])

    @patch.dict("os.environ", {"OPENAI_API_KEY": "test-key", "OPENAI_BASE_URL": "invalid-url"})
    def test_invalid_model_url_falls_back_to_formal_template(self):
        from app.algorithms.generation import generate_draft

        result = generate_draft("图书馆饮水机不能出水", extract_report("图书馆饮水机不能出水"), [])
        self.assertEqual(result["provider"], "template_fallback")
        self.assertIn("校园设施维修工单", result["summary"])


class DatabaseErrorTests(unittest.TestCase):
    def setUp(self):
        class BrokenSession:
            def execute(self, *_):
                raise OperationalError(None, None, OSError("Database unavailable"))
            scalars = execute
            get = execute

        app.dependency_overrides[get_db] = lambda: BrokenSession()
        self.addCleanup(app.dependency_overrides.pop, get_db)

    def test_health_explains_missing_database_connection(self):
        response = TestClient(app).get("/api/health")
        self.assertEqual(response.status_code, 503)
        self.assertIn("MYSQL_PASSWORD", response.json()["detail"])
        self.assertIn("migrate_work_order_priority.sql", response.json()["detail"])

    def test_draft_returns_database_error_instead_of_internal_error(self):
        response = TestClient(app).post("/api/nlp/draft", json={"text": "图书馆饮水机不出水", "related_report_id": 1})
        self.assertEqual(response.status_code, 503)
        self.assertIn("MYSQL_PASSWORD", response.json()["detail"])


class ApiFlowTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
        self.connection = self.engine.connect()
        Base.metadata.create_all(self.connection)
        self.db = Session(self.connection)
        self.db.add(RepairReport(id=1, raw_text="图书馆饮水机不出水"))
        self.db.commit()
        app.dependency_overrides[get_db] = lambda: self.db
        self.client = TestClient(app)
        self.addCleanup(self.engine.dispose)
        self.addCleanup(self.connection.close)
        self.addCleanup(self.db.close)
        self.addCleanup(app.dependency_overrides.pop, get_db)

    def test_whitespace_input_is_rejected(self):
        res = self.client.post("/api/nlp/extract", json={"text": "    "})
        self.assertEqual(res.status_code, 422)

    def test_cors_allows_local_vite_port_fallback(self):
        response = self.client.options(
            "/api/health",
            headers={
                "Origin": "http://127.0.0.1:5174",
                "Access-Control-Request-Method": "GET",
            },
        )
        self.assertEqual(response.headers.get("access-control-allow-origin"), "http://127.0.0.1:5174")

    def test_save_rejects_missing_related_id_without_new_report(self):
        res = self.client.post("/api/cases", json={"text": "图书馆饮水机无水", "related_report_id": 99, "title": "测试工单", "summary": "测试摘要"})
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.json()["detail"], "关联报修记录不存在")
        self.assertEqual(self.db.scalars(select(RepairReport.id)).all(), [1])

    def test_save_links_new_report_and_selected_candidate(self):
        res = self.client.post("/api/cases", json={"text": "图书馆饮水机无水", "related_report_id": 1, "title": "测试工单", "summary": "测试摘要"})
        self.assertEqual(res.status_code, 201)
        order = self.db.get(WorkOrder, res.json()["id"])
        self.assertEqual(order.related_report_id, 1)
        self.assertEqual(order.report.raw_text, "图书馆饮水机无水")

    def test_selected_priority_is_saved_to_report_and_work_order(self):
        res = self.client.post("/api/cases", json={
            "text": "食堂一楼水龙头漏水",
            "priority": "urgent",
            "title": "食堂水龙头漏水维修工单",
            "summary": "工单编号：保存后生成\n报修描述和现场待核实记录",
        })
        self.assertEqual(res.status_code, 201)
        report = self.db.get(RepairReport, res.json()["report_id"])
        order = self.db.get(WorkOrder, res.json()["id"])
        self.assertEqual(report.priority, "urgent")
        self.assertEqual(order.priority, "urgent")
        self.assertEqual(res.json()["priority"], "urgent")
        self.assertIn(f"工单编号：WO-{order.id:06d}", order.summary)
        self.assertNotIn("工单编号：保存后生成", order.summary)

    def test_extract_rejects_unsupported_user_priority(self):
        response = self.client.post("/api/nlp/draft", json={"text": "图书馆饮水机无水", "priority": "critical"})
        self.assertEqual(response.status_code, 422)

    @patch.dict("os.environ", {"OPENAI_API_KEY": ""})
    def test_draft_uses_user_priority_in_preview(self):
        response = self.client.post("/api/nlp/draft", json={"text": "图书馆饮水机无水", "priority": "low"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["fields"]["priority"], "low")
        self.assertIn("优先级：低", response.json()["draft"]["summary"])

    def test_work_order_status_follows_allowed_transitions(self):
        saved = self.client.post("/api/cases", json={
            "text": "图书馆饮水机不出水", "priority": "high",
            "title": "图书馆饮水机维修工单", "summary": "报修描述\n待补充或现场核实",
        })
        order_id = saved.json()["id"]
        for next_status in ("pending", "in_progress", "completed"):
            response = self.client.post(f"/api/work-orders/{order_id}/status", json={"status": next_status})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["status"], next_status)
        response = self.client.post(f"/api/work-orders/{order_id}/status", json={"status": "pending"})
        self.assertEqual(response.status_code, 409)

    def test_work_order_pending_can_be_cancelled_but_draft_cannot(self):
        order = WorkOrder(report_id=1, title="测试维修工单", summary="测试摘要", priority="normal")
        self.db.add(order)
        self.db.commit()
        wrong = self.client.post(f"/api/work-orders/{order.id}/status", json={"status": "completed"})
        self.assertEqual(wrong.status_code, 409)
        pending = self.client.post(f"/api/work-orders/{order.id}/status", json={"status": "pending"})
        self.assertEqual(pending.status_code, 200)
        cancelled = self.client.post(f"/api/work-orders/{order.id}/status", json={"status": "cancelled"})
        self.assertEqual(cancelled.status_code, 200)

    def test_work_orders_filter_by_priority_and_status(self):
        for priority, status in (("urgent", "draft"), ("low", "pending")):
            self.db.add(WorkOrder(report_id=1, title="测试维修工单", summary="测试摘要", priority=priority, status=status))
        self.db.commit()
        urgent = self.client.get("/api/work-orders?priority=urgent")
        self.assertEqual([row["priority"] for row in urgent.json()], ["urgent"])
        pending = self.client.get("/api/work-orders?status=pending")
        self.assertEqual([row["status"] for row in pending.json()], ["pending"])
        invalid = self.client.get("/api/work-orders?priority=critical")
        self.assertEqual(invalid.status_code, 422)

    def test_summary_counts_high_and_urgent_priorities(self):
        self.db.add_all([
            RepairReport(raw_text="高优先级测试", priority="high"),
            RepairReport(raw_text="紧急测试", priority="urgent"),
        ])
        self.db.commit()
        response = self.client.get("/api/summary")
        self.assertEqual(response.json()["high_priority"], 2)

    def test_summary_only_counts_unfinished_work_orders(self):
        self.db.add_all([
            WorkOrder(report_id=1, title="草稿工单", summary="摘要", status="draft"),
            WorkOrder(report_id=1, title="待受理工单", summary="摘要", status="pending"),
            WorkOrder(report_id=1, title="处理中工单", summary="摘要", status="in_progress"),
            WorkOrder(report_id=1, title="已完成工单", summary="摘要", status="completed"),
            WorkOrder(report_id=1, title="已取消工单", summary="摘要", status="cancelled"),
        ])
        self.db.commit()
        response = self.client.get("/api/summary")
        self.assertEqual(response.json()["open_work_orders"], 3)

    @patch.dict("os.environ", {"OPENAI_API_KEY": ""})
    def test_draft_uses_only_manually_selected_report(self):
        for selected, expected in [(None, []), (1, [1])]:
            with self.subTest(selected=selected):
                res = self.client.post("/api/nlp/draft", json={"text": "图书馆饮水机无水", "related_report_id": selected})
                self.assertEqual(res.status_code, 200)
                self.assertEqual([row["id"] for row in res.json()["related"]], expected)


if __name__ == "__main__":
    unittest.main()
