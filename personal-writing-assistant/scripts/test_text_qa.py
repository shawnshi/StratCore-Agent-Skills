import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "text_qa.py"


class TextQaTests(unittest.TestCase):
    def run_qa(self, content: str, extra_args: list[str] | None = None) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "draft.md"
            doc.write_text(content, encoding="utf-8")
            cmd = [sys.executable, "-B", "-X", "utf8", str(SCRIPT), str(doc), "--json", *(extra_args or [])]
            return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=False)

    def test_clean_prose_passes_without_blocking_errors(self):
        res = self.run_qa("# 电子病历接口规范改造\n\n医院信息中心于2026年第三季度完成主索引服务切换，门诊处方流转延迟下降18%。\n")
        self.assertEqual(res.returncode, 0, msg=res.stderr)
        payload = json.loads(res.stdout)
        errors = [f for f in payload.get("findings", []) if f.get("severity") == "error"]
        self.assertEqual(errors, [])

    def test_unfilled_placeholder_blocks_delivery_unless_code_fenced(self):
        blocked = self.run_qa("医院将于 {{release_date}} 上线新接口。[待补充]\n")
        self.assertNotEqual(blocked.returncode, 0)
        fenced = self.run_qa("示例代码如下：\n\n```json\n{\"date\": \"{{release_date}}\"}\n```\n")
        self.assertEqual(fenced.returncode, 0, msg=fenced.stdout)


if __name__ == "__main__":
    unittest.main()
