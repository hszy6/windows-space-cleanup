"""Optional local Tk picker. No writes, script execution or path-based external actions."""

import ctypes


def estimate(report, selected):
    import goals

    rows = [dict(row) for row in report["files"]]
    preview = goals.allocate(
        dict(report, warnings=[]), [], rows, dict(mode=report["mode"], selected=selected)
    )
    return dict(
        included=[f["id"] for f in rows if f["included"]],
        bytes=preview["immediate"],
        warnings=preview["warnings"],
        destination=preview["steps"][0]["destination"] if preview["steps"] else None,
    )


def size(n):
    return f"{n / 10**9:.2f} GB" if n >= 10**9 else f"{n / 2**20:.1f} MiB"


def choose(report):
    try:
        import tkinter as tk
        from tkinter import ttk
    except ImportError as exc:
        raise ValueError("缺少 Tk，请在桌面版中逐项选择。未移动文件。") from exc
    ctypes.windll.user32.SetProcessDPIAware()
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        raise ValueError("无法打开交互窗口，请使用桌面版。未移动文件。") from exc
    try:
        picker = DownloadPicker(root, ttk, report)
        root.mainloop()
        return picker.answer
    finally:
        root.destroy()


class DownloadPicker:
    def __init__(self, root, ttk, report):
        self.root = root
        self.report = report
        self.answer = []
        self.selected = set()
        self.rows = report["files"]
        self.ids = [row["id"] for row in self.rows]
        root.title("空间助手  ·  选择下载文件")
        root.protocol("WM_DELETE_WINDOW", self.cancel)
        root.bind("<Escape>", lambda _: self.cancel())
        scale = root.winfo_fpixels("1i") / 96
        w = min(round(840 * scale), int(root.winfo_screenwidth() * 0.92))
        h = min(round(580 * scale), int(root.winfo_screenheight() * 0.87))
        root.geometry(
            f"{w}x{h}+{(root.winfo_screenwidth() - w) // 2}+{(root.winfo_screenheight() - h) // 2}"
        )
        root.minsize(min(w, 540), min(h, 390))
        body = ttk.Frame(root, padding=round(18 * scale))
        body.pack(expand=True, fill="both")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(2, weight=1)
        ttk.Label(
            body, text="哪些下载文件可以先放到另一个盘？", font=("Microsoft YaHei UI", 14, "bold")
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            body,
            text="这里只选择文件，不会移动。请先核对内容，原路径变化可能让快捷方式失效。",
            wraplength=w * 0.85,
        ).grid(row=1, column=0, sticky="w", pady=8)
        style = ttk.Style(root)
        style.configure("Pick.Treeview", rowheight=int(35 * scale), font=("Microsoft YaHei UI", 10))
        tree = self.tree = ttk.Treeview(
            body,
            columns=("pick", "name", "kind", "size"),
            selectmode="browse",
            style="Pick.Treeview",
            show="headings",
        )
        for key, title, width in (
            ("pick", "选择", 55),
            ("name", "文件名", 270),
            ("kind", "类型", 100),
            ("size", "大小", 110),
        ):
            tree.column(
                key, width=int(width * scale), minwidth=24, stretch=key == "name", anchor="w"
            )
            tree.heading(key, text=title, anchor="w")
        tree.grid(row=2, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(body, orient="vertical", command=tree.yview)
        scroll.grid(row=2, column=1, sticky="ns")
        tree.configure(yscrollcommand=scroll.set)
        for i, row in enumerate(self.rows):
            kind = {"installers": "安装包", "archives": "压缩包", "video": "视频"}[row["kind"]]
            tree.insert(
                "",
                "end",
                iid=str(i),
                values=("☐", row["path"].rsplit("\\", 1)[-1], kind, size(row["bytes"])),
            )
        tree.bind("<ButtonRelease-1>", self.click)
        tree.bind("<space>", self.space)
        tree.bind("<<TreeviewSelect>>", lambda _: self.show_path())
        self.path = ttk.Label(
            body, text="点选文件名核对完整路径，点左侧方框或按空格逐项勾选。", wraplength=w * 0.85
        )
        self.path.grid(row=3, column=0, sticky="w", pady=8)
        self.summary = ttk.Label(body, font=("Microsoft YaHei UI", 10, "bold"), wraplength=w * 0.86)
        self.summary.grid(row=4, column=0, sticky="w", pady=8)
        actions = ttk.Frame(body)
        actions.grid(row=5, column=0, sticky="e")
        ttk.Button(actions, text="全部保留", command=self.cancel).pack(side="left", padx=8)
        self.submit = ttk.Button(actions, text="带回对话预览", command=self.finish)
        self.submit.pack(side="left")
        self.refresh()
        tree.focus_set()

    def show_path(self):
        key = self.tree.focus()
        if key:
            self.path.configure(text=self.rows[int(key)]["path"])

    def click(self, event):
        row = self.tree.identify_row(event.y)
        if row and self.tree.identify_column(event.x) == "#1":
            self.toggle(int(row))

    def space(self, _):
        if self.tree.focus():
            self.toggle(int(self.tree.focus()))
        return "break"

    def toggle(self, i):
        ident = self.ids[i]
        self.selected.symmetric_difference_update([ident])
        self.tree.set(str(i), "pick", "☑" if ident in self.selected else "☐")
        self.refresh()

    def refresh(self):
        result = estimate(self.report, list(self.selected))
        self.included = result["included"]
        possible = bool(self.included) and len(self.included) == len(self.selected)
        if not self.selected:
            text = "没有勾选任何文件。"
        elif "short_space" in result["warnings"]:
            text = "目标盘的可用预算不足，请减少选择。"
        elif not possible:
            text = "部分文件超过目标所需或无法计入。请减少选择，直到每项都能计入。"
        else:
            text = f"已选 {len(self.included)} 个文件，拟暂存到 {result['destination']} 盘，预计腾出 {size(result['bytes'])}。"
        self.summary.configure(text=text)
        self.submit.configure(state="normal" if possible else "disabled")

    def finish(self):
        if self.included and set(self.included) == self.selected:
            self.answer = list(self.included)
            self.root.quit()

    def cancel(self):
        self.answer = []
        self.root.quit()
