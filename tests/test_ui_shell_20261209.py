"""2026-12 改版：全站功能列只有一份，所有頁面都掛上，且符合 CSP（無 inline style）。"""
import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"


class UiShellTests(unittest.TestCase):
    def test_every_page_uses_the_shell(self):
        for name in ("index.html", "account.html", "system.html", "group.html", "course.html", "manage.html"):
            html = (STATIC / name).read_text(encoding="utf-8")
            self.assertIn("/app/shell.js", html, name)
            self.assertIn("/app/ui.css", html, name)

    def test_shell_is_csp_safe_and_has_no_important(self):
        js = (STATIC / "app" / "shell.js").read_text(encoding="utf-8")
        css = (STATIC / "app" / "ui.css").read_text(encoding="utf-8")
        self.assertNotIn("style=", js)
        self.assertNotIn("!important", css)

    def test_wording_uses_exam_not_paper(self):
        js = (STATIC / "app" / "shell.js").read_text(encoding="utf-8")
        self.assertNotIn("考卷", js)

    def test_function_search_respects_role(self):
        script = r"""
        const store = {};
        global.window = global; global.document = {readyState: 'loading', addEventListener(){}};
        global.sessionStorage = {getItem:()=>null,setItem(){}};
        require('./static/app/shell.js');
        const teacherHits = window.UiShell.findFunctions('匯出').map(x => x.label);
        const pwHits = window.UiShell.findFunctions('改密碼').map(x => x.label);
        console.log(JSON.stringify({teacherHits, pwHits}));
        """
        out = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        data = json.loads(out)
        self.assertEqual(data["teacherHits"], [])  # signed-out / learner: teacher tools are not offered
        self.assertTrue(data["pwHits"][0].startswith("帳號設定"))


if __name__ == "__main__":
    unittest.main()
