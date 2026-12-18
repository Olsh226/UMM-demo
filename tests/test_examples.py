import os
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
DEMO_SCRIPTS = (
    "demo_01_end_to_end.py",
    "demo_02_multi_step_dynamics.py",
    "demo_03_strategy.py",
    "demo_04_cross_market.py",
)


class ExampleScriptTests(unittest.TestCase):
    def test_all_four_umm_demos_run(self):
        env = os.environ.copy()
        src_path = str(ROOT / "src")
        env["PYTHONPATH"] = os.pathsep.join(
            [src_path, env.get("PYTHONPATH", "")]
        ).rstrip(os.pathsep)

        for script in DEMO_SCRIPTS:
            with self.subTest(script=script):
                result = subprocess.run(
                    [sys.executable, str(ROOT / "examples" / script)],
                    cwd=ROOT,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=15,
                    check=False,
                )
                self.assertEqual(
                    result.returncode,
                    0,
                    msg=f"{script} failed:\n{result.stdout}\n{result.stderr}",
                )
                self.assertIn("step=", result.stdout)


if __name__ == "__main__":
    unittest.main()
