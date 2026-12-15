"""verify-states.py:纯函数 + 真浏览器状态态门禁测试。

无浏览器时浏览器用例自动跳过(UNMEASURED 路径用例不跳过);有浏览器时
hover-fail fixture 必须被拒绝、all-pass fixture 必须通过。
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from _load import load  # noqa: E402

vs = load("verify.py")

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "verify_states")
BROWSER = vs.find_browser()
NO_BROWSER_REASON = "本机没有 Chrome/Chromium,浏览器用例跳过(UNMEASURED 路径仍受测)"


def run_main(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = vs._main_states(argv)
    return code, buf.getvalue()


class TestPureFunctions(unittest.TestCase):
    def test_contrast_black_on_white_is_21(self):
        self.assertAlmostEqual(
            vs.contrast_ratio([0, 0, 0, 1], [255, 255, 255, 1]), 21.0, places=1)

    def test_contrast_alpha_composited(self):
        # rgba(0,0,0,0.5) on white ≈ #808080 → 3.99
        self.assertAlmostEqual(
            vs.contrast_ratio([0, 0, 0, 0.5], [255, 255, 255, 1]), 3.99, places=1)

    def test_needed_ratio_text(self):
        self.assertEqual(vs.needed_ratio(16.0, False, False), 4.5)
        self.assertEqual(vs.needed_ratio(14.0, True, False), 4.5)

    def test_needed_ratio_large_text(self):
        self.assertEqual(vs.needed_ratio(24.0, False, False), 3.0)
        self.assertEqual(vs.needed_ratio(18.66, True, False), 3.0)
        self.assertEqual(vs.needed_ratio(18.66, False, False), 4.5)

    def test_needed_ratio_graphical(self):
        # 图形控件(无直接文字节点)按 WCAG 1.4.11 走 3:1
        self.assertEqual(vs.needed_ratio(14.0, False, True), 3.0)

    def test_parse_viewport(self):
        self.assertEqual(vs.parse_viewport("390x844"), (390, 844))
        with self.assertRaises(Exception):
            vs.parse_viewport("wat")


class TestUnmeasuredPaths(unittest.TestCase):
    """「没能检查」必须 exit 2,不得静默通过(EXIT-CODES canonical)。"""

    def test_missing_target_exits_2(self):
        code, out = run_main([os.path.join(FIXTURES, "no-such-file.html")])
        self.assertEqual(code, 2)
        self.assertIn("UNMEASURED", out)
        self.assertIn("not a pass", out)

    def test_missing_browser_exits_2(self):
        # 显式给一个不存在的浏览器 → UNMEASURED,而不是 0
        code, out = run_main([
            os.path.join(FIXTURES, "all_states_pass.html"),
            "--browser", "/nonexistent/chrome-binary",
        ])
        self.assertEqual(code, 2)
        self.assertIn("没找到浏览器", out)
        self.assertIn("UNMEASURED", out)


@unittest.skipUnless(BROWSER, NO_BROWSER_REASON)
class TestBrowserGates(unittest.TestCase):
    def test_hover_fail_fixture_rejected(self):
        # 核心坏 fixture:default 通过、hover 掉到 1.43:1 → 必须 exit 1
        code, out = run_main([
            os.path.join(FIXTURES, "static_pass_hover_fail.html")])
        self.assertEqual(code, 1, out)
        self.assertIn("hover", out)
        self.assertIn("1.43", out)

    def test_all_states_pass_fixture_ok(self):
        code, out = run_main([os.path.join(FIXTURES, "all_states_pass.html")])
        self.assertEqual(code, 0, out)
        self.assertIn("3 个可比对元素态", out)

    def test_graphical_icon_uses_3to1(self):
        # #8B8B8B on #FFFFFF = 3.41:1:图形控件(3:1)通过;若是正文(4.5)会失败
        code, out = run_main([
            os.path.join(FIXTURES, "graphical_icon_3to1_pass.html")])
        self.assertEqual(code, 0, out)

    def test_no_interactive_targets_is_unmeasured(self):
        # 页面没有任何交互元素 = 无目标 → UNMEASURED exit 2
        code, out = run_main([
            os.path.join(FIXTURES, "no_interactive_targets.html")])
        self.assertEqual(code, 2, out)
        self.assertIn("无可测量目标", out)

    def test_json_format_shape(self):
        code, out = run_main([
            os.path.join(FIXTURES, "static_pass_hover_fail.html"), "--format", "json"])
        self.assertEqual(code, 1, out)
        payload = __import__("json").loads(out)
        self.assertEqual(payload["status"], "fail")
        self.assertGreaterEqual(payload["checked"], 3)
        self.assertTrue(any(f["state"] == "hover" for r in payload["results"] for f in r["fails"]))

    def run_keyboard_fixture(self, markup, options=()):
        with tempfile.TemporaryDirectory(prefix="maliang-keyboard-") as root:
            path = os.path.join(root, "fixture.html")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write('<!doctype html><html lang="en"><meta charset="utf-8">'
                         '<style>body{color:#000;background:#fff}button{color:#000;background:#fff}</style>'
                         '<body>' + markup + '</body></html>')
            code, out = run_main([path, "--format", "json", *options])
            report = json.loads(out)
            self.assertTrue(report.get("results"), out)
            return code, report, report["results"][0]

    def test_native_button_is_reached_without_custom_handler(self):
        code, report, file = self.run_keyboard_fixture('<button type="button">Continue</button>')
        self.assertEqual(code, 0, report)
        self.assertEqual(file["keyboard"]["expected"], 1)
        self.assertEqual(file["keyboard"]["reached"], 1)
        self.assertEqual(file["checked"], 3)

    def test_cannot_substitute_programmatic_focus_for_tab(self):
        code, report, file = self.run_keyboard_fixture(
            '<button>First</button><button tabindex="-1">Not in Tab order</button>'
            '<div role="button">Fake button</div><button>Last</button>')
        self.assertEqual(code, 1, report)
        self.assertEqual(report["status"], "fail")
        self.assertEqual(file["keyboard"]["reached"], 2)
        self.assertEqual(file["keyboard"]["expected"], 4)
        self.assertEqual({f["label"]: f["programmatic_focus"]
                          for f in file["keyboard"]["findings"]},
                         {"Not in Tab order": True, "Fake button": False})
        self.assertEqual({f["code"] for f in file["keyboard"]["findings"]}, {"tab-unreachable"})

    def test_true_keyboard_reads_focus_visible_color(self):
        code, report, file = self.run_keyboard_fixture(
            '<style>button:focus-visible{color:#ddd}</style><button>Save focus</button>')
        self.assertEqual(code, 1, report)
        self.assertEqual([f["state"] for f in file["fails"]], ["focus"])
        self.assertEqual(file["keyboard"]["reached"], 1)

    def test_cycles_past_autofocus_to_measure_first_control(self):
        code, report, file = self.run_keyboard_fixture('<button>First</button><button autofocus>Last</button>')
        self.assertEqual(code, 0, report)
        self.assertEqual(file["keyboard"]["reached"], 2)
        self.assertGreater(file["keyboard"]["steps"], 2)

    def test_guarded_page_cannot_pass_on_default_and_hover(self):
        code, report, file = self.run_keyboard_fixture(
            '<button>First</button><button>Second</button><script>'
            'addEventListener("keydown",e=>{if(e.key==="Tab")e.preventDefault()});</script>')
        self.assertEqual(code, 2, report)
        self.assertEqual(report["status"], "unmeasured")
        self.assertEqual(file["keyboard"]["reached"], 0)
        self.assertGreater(file["checked"], 0)
        self.assertEqual(file["keyboard"]["findings"], [])

    def test_cancelled_tab_blurring_to_body_is_not_a_completed_cycle(self):
        code, report, file = self.run_keyboard_fixture(
            '<button>First</button><button>Second</button><script>'
            'addEventListener("keydown", e => { if (e.key === "Tab" && e.target.tagName === "BUTTON") {'
            'e.preventDefault(); e.target.blur(); } });</script>')
        self.assertEqual(code, 2, report)
        self.assertEqual(file["keyboard"]["reached"], 1)
        self.assertEqual(file["keyboard"]["findings"], [])

    def test_keyboard_trap_on_first_button_is_not_a_completed_cycle(self):
        code, report, file = self.run_keyboard_fixture(
            '<button>First</button><button>Second</button><script>'
            'addEventListener("keydown", e => { if (e.key === "Tab" && e.target.tagName === "BUTTON") '
            'e.preventDefault(); });</script>')
        self.assertEqual(code, 2, report)
        self.assertEqual(file["keyboard"]["reached"], 1)
        self.assertEqual(file["keyboard"]["findings"], [])

    def test_radio_group_roving_peers_disabled_and_hidden_are_not_extra_tab_stops(self):
        code, report, file = self.run_keyboard_fixture(
            '<fieldset disabled><button>Disabled by ancestor</button></fieldset>'
            '<div inert><button>Inert</button></div><div hidden><button>Hidden</button></div>'
            '<div role="tablist"><button role="tab" tabindex="0">First tab</button>'
            '<button role="tab" tabindex="-1">Inactive roving tab</button></div>'
            '<input type="radio" name="group"><input type="radio" name="group" checked>')
        self.assertEqual(code, 0, report)
        self.assertEqual(file["keyboard"]["expected"], 2)
        self.assertEqual(file["keyboard"]["reached"], 2)

    def test_nested_context_is_not_guessed_through_focused_host(self):
        code, report, file = self.run_keyboard_fixture(
            '<button>First</button><iframe srcdoc="<button>Nested</button>"></iframe><button>Last</button>')
        self.assertEqual(code, 2, report)
        self.assertEqual(file["keyboard"]["reached"], 1)
        self.assertIn("内嵌文档", file["keyboard"]["reason"])

    def test_checks_controls_after_old_collection_limit(self):
        code, report, file = self.run_keyboard_fixture(
            ''.join('<button type="button">Control %d</button>' % i for i in range(301))
            + '<button tabindex="-1">Last unreachable</button>')
        self.assertEqual(code, 1, report)
        self.assertEqual(file["keyboard"]["expected"], 302)
        self.assertEqual(file["keyboard"]["reached"], 301)
        self.assertEqual([f["label"] for f in file["keyboard"]["findings"]], ["Last unreachable"])

    def test_keyboard_unmeasured_keeps_independent_contrast_findings(self):
        code, report, file = self.run_keyboard_fixture(
            '<style>button:hover{color:#ddd}</style><button>Hover fail</button><script>'
            'addEventListener("keydown",e=>{if(e.key==="Tab")e.preventDefault()});</script>')
        self.assertEqual(code, 2, report)
        self.assertEqual([f["state"] for f in file["fails"]], ["hover"])



if __name__ == "__main__":
    unittest.main()
