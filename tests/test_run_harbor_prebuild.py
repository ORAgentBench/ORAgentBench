from __future__ import annotations

import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock


sys.modules.setdefault("yaml", mock.Mock())
SCRIPT_PATH = Path(__file__).resolve().parents[1] / "source" / "scripts" / "run_harbor_prebuild.py"
SPEC = importlib.util.spec_from_file_location("run_harbor_prebuild", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class DockerPullImageTest(unittest.TestCase):
    @mock.patch.object(MODULE.time, "sleep")
    @mock.patch.object(MODULE.subprocess, "run")
    def test_retries_transient_failures(self, run: mock.Mock, sleep: mock.Mock) -> None:
        run.side_effect = [
            subprocess.CompletedProcess([], 1),
            subprocess.CompletedProcess([], 1),
            subprocess.CompletedProcess([], 0),
        ]

        pulled = MODULE.docker_pull_image("example/image:latest", attempts=3, retry_delay_sec=2)

        self.assertTrue(pulled)
        self.assertEqual(run.call_count, 3)
        self.assertEqual(sleep.call_args_list, [mock.call(2), mock.call(2)])

    @mock.patch.object(MODULE, "docker_pull_image", return_value=False)
    @mock.patch.object(MODULE, "docker_image_exists", return_value=False)
    def test_can_refuse_local_build(self, image_exists: mock.Mock, pull: mock.Mock) -> None:
        pre_build = {
            "pull_image": "example/image:latest",
            "pull_attempts": 3,
            "pull_retry_delay_sec": 0,
            "build_on_pull_failure": False,
        }

        with self.assertRaisesRegex(SystemExit, "refusing to build locally"):
            MODULE.build_prebuilt_image(
                pre_build,
                "codex",
                {"kwargs": {}},
                dry_run=False,
                skip_build=True,
            )

        image_exists.assert_called_once()
        pull.assert_called_once_with("example/image:latest", attempts=3, retry_delay_sec=0.0)


if __name__ == "__main__":
    unittest.main()
