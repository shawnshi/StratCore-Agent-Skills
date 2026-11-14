import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_deck
import svg_charts


class WebSlideToolchainTests(unittest.TestCase):
    def test_parse_mmss_seconds(self):
        self.assertEqual(audit_deck.parse_mmss_seconds("02:30"), 150)
        self.assertEqual(audit_deck.parse_mmss_seconds("00:45"), 45)
        self.assertEqual(audit_deck.parse_mmss_seconds("invalid"), 60)
        self.assertEqual(audit_deck.parse_mmss_seconds(""), 60)

    def test_banned_classes_and_placeholders_detected(self):
        self.assertIsNotNone(audit_deck.BANNED_CLASS_RE.search('class="hero bg-slate-900 text-white"'))
        self.assertIsNone(audit_deck.BANNED_CLASS_RE.search('class="slide-canvas surface-card"'))
        self.assertIsNotNone(audit_deck.LAZY_PLACEHOLDER_RE.search("<!-- TODO: fill chart -->"))
        self.assertIsNotNone(audit_deck.CLICHE_CLOSING_RE.search("感谢聆听"))

    def test_svg_charts_helpers(self):
        self.assertEqual(svg_charts.esc('A & <B> "C"'), "A &amp; &lt;B&gt; &quot;C&quot;")
        lines = svg_charts.wrap_svg_lines("医院核心系统与智能体架构解耦路径", max_units=8.0, max_lines=3)
        self.assertGreaterEqual(len(lines), 2)
        self.assertLessEqual(len(lines), 3)
        dodged = svg_charts.dodge_y_positions([100.0, 102.0, 200.0], min_gap=18.0, y_min=20.0, y_max=300.0)
        self.assertGreaterEqual(dodged[1] - dodged[0], 17.9)


if __name__ == "__main__":
    unittest.main()
