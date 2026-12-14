"""UI-only checks for the optional Tk Skill picker. Uses synthetic names and sizes."""

import sys
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import picker  # noqa: E402


class TestPicker(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.rows = [
            dict(
                id=str(i) * 64,
                path="C:\\示例\\样本& " + str(i) + ".zip",
                kind="archives",
                bytes=10**9,
                required=10**9 + 8192,
            )
            for i in range(2)
        ]
        self.r = dict(
            current=10**10, total=10**12, budgets={"D:": 9 * 10**9}, mode="routine", files=self.rows
        )
        self.window = picker.DownloadPicker(self.root, ttk, self.r)
        self.root.update_idletasks()

    def test_none_selected_or_submitted(self):
        self.assertEqual(self.window.answer, [])
        self.assertEqual(self.window.included, [])
        self.assertTrue(self.window.submit.instate(["disabled"]))
        self.window.finish()
        self.assertFalse(self.window.answer)

    def test_space_toggles_and_returns_only_ids(self):
        w = self.window
        w.tree.focus("0")
        w.show_path()
        self.assertIn("样本& 0", str(w.path.cget("text")))
        w.space(None)
        self.assertTrue(w.submit.instate(["!disabled"]))
        self.assertIn("1.00 GB", str(w.summary.cget("text")))
        w.toggle(1)
        w.space(None)
        w.submit.invoke()
        self.assertEqual(w.answer, ["1" * 64])

    def test_insufficient_does_not_enable(self):
        self.r["budgets"]["D:"] = 10
        self.window.toggle(0)
        self.assertTrue(self.window.submit.instate(["disabled"]))
        self.assertIn("不足", str(self.window.summary.cget("text")))

    def test_cancel_and_close_never_select(self):
        w = self.window
        w.toggle(0)
        w.cancel()
        self.assertEqual(w.answer, [])
        self.root.tk.call(self.root.protocol("WM_DELETE_WINDOW"))
        self.assertEqual(w.answer, [])

    def test_picker_starts_and_exits_without_submission(self):
        def close(window):
            window.withdraw()
            window.quit()

        with patch.object(tk.Tk, "mainloop", close):
            self.assertEqual(picker.choose(self.r), [])


if __name__ == "__main__":
    unittest.main()
