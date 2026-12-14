import unittest

from start_project import listener_action


class ListenerActionTests(unittest.TestCase):
    def test_existing_project_listener_is_restarted(self):
        self.assertEqual(listener_action(port_open=True, belongs_to_project=True), "restart")

    def test_foreign_listener_is_not_killed(self):
        self.assertEqual(listener_action(port_open=True, belongs_to_project=False), "abort")

    def test_free_port_starts_service(self):
        self.assertEqual(listener_action(port_open=False, belongs_to_project=False), "start")


if __name__ == "__main__":
    unittest.main()
