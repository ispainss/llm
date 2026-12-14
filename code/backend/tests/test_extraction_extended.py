import unittest

from app.algorithms.extraction import extract_report


class ExtendedExtractionTests(unittest.TestCase):
    def test_real_building_room_and_each_fault_are_kept_together(self):
        text = "学生反馈融云楼302电脑有几台主机按钮失灵 开不了机 然后后排灯泡不亮 投影机接触有问题"
        fields = extract_report(text)
        self.assertEqual(fields["building"], "融云楼")
        self.assertEqual(fields["room"], "302")
        self.assertIsNone(fields["floor"])
        self.assertEqual(fields["location"], "融云楼302")
        self.assertEqual(
            [(item["device"], item["issue"]) for item in fields["incidents"]],
            [("电脑主机", "无法启动"), ("照明灯", "照明异常"), ("投影仪", "接触异常")],
        )
        for item in fields["incidents"]:
            self.assertIn(item["evidence"], text)
        self.assertIn("主机按钮失灵", fields["incidents"][0]["evidence"])
        self.assertIn("后排灯泡不亮", fields["incidents"][1]["evidence"])
        self.assertEqual((fields["device"], fields["issue"]), ("电脑主机", "无法启动"))

    def test_keeps_distinct_incidents_when_devices_touch_without_punctuation(self):
        fields = extract_report("融云楼302教室投影机没信号空调不制冷")
        self.assertEqual(fields["room"], "302")
        self.assertEqual(
            [(item["device"], item["issue"]) for item in fields["incidents"]],
            [("投影仪", "无法连接"), ("空调", "制冷异常")],
        )

    def test_finding_stated_room_does_not_guess_floor_from_number(self):
        fields = extract_report("在明德楼 1201 室，打印机卡纸")
        self.assertEqual(fields["location"], "明德楼1201")
        self.assertIsNone(fields["floor"])

    def test_legacy_location_and_fault_are_stable(self):
        text = "图书馆2F东边饮水机按了没反应，不能出水"
        fields = extract_report(text)
        self.assertEqual(fields["location"], "图书馆2F东侧")
        self.assertEqual(len(fields["incidents"]), 1)
        self.assertEqual(fields["issue"], "无法出水")
        self.assertIn(fields["incidents"][0]["evidence"], text)

    def test_unrecognized_fault_keeps_verbatim_evidence(self):
        text = "融云楼302空调不制冷；讲台升降板只到一半"
        fields = extract_report(text)
        self.assertEqual(fields["incidents"][-1]["evidence"], "讲台升降板只到一半")
        self.assertIsNone(fields["incidents"][-1]["device"])
        self.assertIsNone(fields["incidents"][-1]["issue"])

    def test_conflicting_explicit_buildings_are_not_exposed_as_common(self):
        fields = extract_report("融云楼302电脑打不开，明德楼305空调漏水")
        self.assertIsNone(fields["building"])
        self.assertIsNone(fields["room"])
        self.assertEqual(len(fields["incidents"]), 2)
        self.assertIn("融云楼302", fields["incidents"][0]["evidence"])
        self.assertIn("明德楼305", fields["incidents"][1]["evidence"])

    def test_common_location_and_same_device_multiple_defects(self):
        fields = extract_report("教学楼3楼空调不制冷、漏水")
        self.assertEqual(fields["floor"], "3F")
        self.assertEqual(
            [(item["device"], item["issue"]) for item in fields["incidents"]],
            [("空调", "制冷异常"), ("空调", "漏水")],
        )

    def test_does_not_cast_other_numbers_as_rooms(self):
        fields = extract_report("明德楼空调有300伏的测量记录，空调打不开")
        self.assertEqual(fields["building"], "明德楼")
        self.assertIsNone(fields["room"])


    def test_location_only_fragment_is_not_an_unknown_fault(self):
        fields = extract_report("融云楼302，电脑打不开；投影仪没信号")
        self.assertEqual(len(fields["incidents"]), 2)
        self.assertEqual((fields["device"], fields["issue"]), ("电脑", "无法启动"))
        self.assertIn("融云楼302", fields["incidents"][0]["evidence"])

    def test_device_component_is_not_a_separate_lamp(self):
        fields = extract_report("融云楼302电脑主机电源指示灯不亮，投影仪无信号")
        self.assertEqual(
            [(item["device"], item["issue"]) for item in fields["incidents"]],
            [("电脑主机", "指示灯异常"), ("投影仪", "无法连接")],
        )

    def test_preserves_explicit_double_digit_floor(self):
        fields = extract_report("图书馆十二楼302教室的饮水机不出水")
        self.assertEqual(fields["building"], "图书馆")
        self.assertEqual(fields["floor"], "12F")
        self.assertEqual(fields["room"], "302")

    def test_negation_of_hazard_does_not_imply_an_emergency(self):
        fields = extract_report("融云楼302电脑打不开，未发现漏电，也没有冒烟")
        self.assertEqual(fields["priority"], "normal")
        self.assertEqual(len(fields["incidents"]), 1)

    def test_confirmed_hazard_still_suggests_urgent_after_a_negated_one(self):
        fields = extract_report("融云楼302插座没有冒烟但出现火花")
        self.assertEqual(fields["priority"], "urgent")

    def test_large_input_respects_structured_payload_caps(self):
        fields = extract_report("；".join(["空调不制冷"] * 15))
        self.assertEqual(len(fields["incidents"]), 12)
        long = extract_report("不能识别" * 100)
        self.assertEqual(len(long["incidents"][0]["evidence"]), 240)
