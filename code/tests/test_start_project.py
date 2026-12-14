import os
import unittest
from unittest.mock import patch

import start_project
from start_project import listener_action


class ListenerActionTests(unittest.TestCase):
    def test_existing_project_listener_is_restarted(self):
        self.assertEqual(listener_action(port_open=True, belongs_to_project=True), "restart")

    def test_foreign_listener_is_not_killed(self):
        self.assertEqual(listener_action(port_open=True, belongs_to_project=False), "abort")

    def test_free_port_starts_service(self):
        self.assertEqual(listener_action(port_open=False, belongs_to_project=False), "start")


class BackendEnvironmentTests(unittest.TestCase):
    def test_project_configuration_is_removed_only_from_the_backend_child(self):
        parent_environment = {
            "DATABASE_URL": "inherited-db-url",
            "MYSQL_HOST": "inherited-db-host",
            "MYSQL_PORT": "1",
            "MYSQL_DATABASE": "inherited-db-name",
            "MYSQL_USER": "inherited-db-user",
            "MYSQL_PASSWORD": "inherited-db-password",
            "OPENAI_API_KEY": "inherited-model-key",
            "OPENAI_BASE_URL": "inherited-model-url",
            "OPENAI_MODEL": "inherited-model-name",
            "OPENAI_OTHER_TOOL": "unrelated",
            "MYSQL_OTHER_TOOL": "unrelated",
            "PATH": "system-path",
        }
        with patch.dict(os.environ, parent_environment, clear=True):
            child = start_project.backend_environment()
            self.assertEqual(child, {
                "OPENAI_OTHER_TOOL": "unrelated",
                "MYSQL_OTHER_TOOL": "unrelated",
                "PATH": "system-path",
            })
            self.assertEqual(dict(os.environ), parent_environment)

    @unittest.skipUnless(os.name == "nt", "launcher targets Windows")
    def test_launcher_passes_clean_env_to_uvicorn_only(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "inherited-key"}, clear=True), \
             patch.object(start_project.shutil, "which", side_effect=lambda executable: executable), \
             patch.object(start_project, "restart_project_listeners", return_value=True), \
             patch.object(start_project, "prepare_environment"), \
             patch.object(start_project, "run"), \
             patch.object(start_project.subprocess, "Popen") as popen, \
             patch.object(start_project, "port_is_open", return_value=True), \
             patch.object(start_project.webbrowser, "open"), \
             patch.object(start_project, "stop_processes"), \
             patch("builtins.print"), patch("builtins.input"):
            popen.return_value.poll.return_value = None
            self.assertEqual(start_project.main(), 0)
            backend, frontend = popen.call_args_list
            self.assertIn(str(start_project.ENV_FILE), backend.args[0])
            self.assertIn("env", backend.kwargs)
            self.assertNotIn("OPENAI_API_KEY", backend.kwargs["env"])
            self.assertNotIn("env", frontend.kwargs)
            self.assertEqual(os.environ["OPENAI_API_KEY"], "inherited-key")
            vite_entry = start_project.FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"
            self.assertEqual(frontend.args[0], [
                "node", str(vite_entry.resolve()), "--host", "127.0.0.1", "--port", "5173", "--strictPort",
            ])


if __name__ == "__main__":
    unittest.main()
