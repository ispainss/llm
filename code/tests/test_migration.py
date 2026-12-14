from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


class WorkOrderPriorityMigrationTests(unittest.TestCase):
    def test_migration_adds_priority_once_and_preserves_existing_rows(self):
        sql = (ROOT / "database" / "migrate_work_order_priority.sql").read_text(encoding="utf-8")
        normalized = re.sub(r"\s+", " ", sql.lower())
        self.assertIn("information_schema.columns", normalized)
        self.assertIn("table_name = 'work_orders'", normalized)
        self.assertIn("add column priority varchar(16) not null default ''normal''", normalized)
        self.assertIn("join repair_reports as rr on rr.id = wo.report_id", normalized)
        for forbidden in ("drop table", "truncate table", "delete from work_orders", "delete from repair_reports"):
            self.assertNotIn(forbidden, normalized)

    def test_fresh_setup_includes_work_order_priority_and_seed_values(self):
        sql = (ROOT / "database" / "setup.sql").read_text(encoding="utf-8").lower()
        self.assertRegex(sql, r"summary text not null,\s*priority varchar\(16\) not null default 'normal'")
        self.assertIn("title, summary, priority, status, generation_provider", sql)
        self.assertIn("'normal', 'draft', 'template'", sql)


if __name__ == "__main__":
    unittest.main()
