# admin_gui.py
import json
import tkinter as tk

from import_docx_questions import import_docx_to_db  # 从 Word 导入题库用

from tkinter import ttk, messagebox, simpledialog, filedialog
from typing import Optional

import db


class PersonEditDialog(simpledialog.Dialog):
    def __init__(self, parent, title, person=None):
        self.person = person
        super().__init__(parent, title)

    def body(self, master):
        tk.Label(master, text="姓名：").grid(row=0, column=0, sticky="e")
        tk.Label(master, text="部门：").grid(row=1, column=0, sticky="e")
        tk.Label(master, text="备注：").grid(row=2, column=0, sticky="e")
        tk.Label(master, text="启用：").grid(row=3, column=0, sticky="e")

        self.name_var = tk.StringVar()
        self.dept_var = tk.StringVar()
        self.remark_var = tk.StringVar()
        self.active_var = tk.IntVar(value=1)

        tk.Entry(master, textvariable=self.name_var).grid(row=0, column=1, sticky="we")
        tk.Entry(master, textvariable=self.dept_var).grid(row=1, column=1, sticky="we")
        tk.Entry(master, textvariable=self.remark_var).grid(row=2, column=1, sticky="we")
        tk.Checkbutton(master, variable=self.active_var).grid(row=3, column=1, sticky="w")

        if self.person:
            self.name_var.set(self.person["name"])
            self.dept_var.set(self.person["dept"] or "")
            self.remark_var.set(self.person["remark"] or "")
            self.active_var.set(self.person["active"])

        return master

    def apply(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("警告", "姓名不能为空")
            self.result = None
            return
        self.result = {
            "name": name,
            "dept": self.dept_var.get().strip(),
            "remark": self.remark_var.get().strip(),
            "active": self.active_var.get(),
        }


class QuestionEditDialog(simpledialog.Dialog):
    def __init__(self, parent, title, question=None):
        self.question = question
        super().__init__(parent, title)

    def body(self, master):
        tk.Label(master, text="题库标记：").grid(row=0, column=0, sticky="e")
        tk.Label(master, text="题型：").grid(row=1, column=0, sticky="e")
        tk.Label(master, text="题干：").grid(row=2, column=0, sticky="ne")
        tk.Label(master, text="选项（单选/多选，一行一个）：").grid(row=3, column=0, sticky="ne")
        tk.Label(master, text="答案：").grid(row=4, column=0, sticky="ne")
        tk.Label(master, text="解析 / 参考答案：").grid(row=5, column=0, sticky="ne")
        tk.Label(master, text="启用：").grid(row=6, column=0, sticky="e")

        self.bank_var = tk.StringVar(value="A")
        self.qtype_var = tk.StringVar(value="single")
        self.stem_text = tk.Text(master, height=4, width=50)
        self.options_text = tk.Text(master, height=4, width=50)
        self.answer_text = tk.Text(master, height=2, width=50)
        self.expl_text = tk.Text(master, height=4, width=50)
        self.active_var = tk.IntVar(value=1)

        tk.Entry(master, textvariable=self.bank_var).grid(row=0, column=1, sticky="we")

        qtype_combo = ttk.Combobox(
            master,
            textvariable=self.qtype_var,
            values=[
                "single",  # 单选
                "multi",   # 多选
                "blank",   # 填空
                "tf",      # 判断
                "qa",      # 问答
            ],
            state="readonly",
            width=10,
        )
        qtype_combo.grid(row=1, column=1, sticky="w")

        self.stem_text.grid(row=2, column=1, sticky="we")
        self.options_text.grid(row=3, column=1, sticky="we")
        self.answer_text.grid(row=4, column=1, sticky="we")
        self.expl_text.grid(row=5, column=1, sticky="we")
        tk.Checkbutton(master, variable=self.active_var).grid(row=6, column=1, sticky="w")

        if self.question:
            self.bank_var.set(self.question["bank"] or "")
            self.qtype_var.set(self.question["qtype"])
            if self.question["stem"]:
                self.stem_text.insert("1.0", self.question["stem"])
            if self.question["options"]:
                try:
                    opts = json.loads(self.question["options"])
                    self.options_text.insert("1.0", "\n".join(opts))
                except Exception:
                    self.options_text.insert("1.0", self.question["options"])
            if self.question["answer"]:
                self.answer_text.insert("1.0", self.question["answer"])
            if self.question["explanation"]:
                self.expl_text.insert("1.0", self.question["explanation"])
            self.active_var.set(self.question["active"])

        return master

    def apply(self):
        bank = self.bank_var.get().strip()
        qtype = self.qtype_var.get()
        stem = self.stem_text.get("1.0", "end").strip()
        options_raw = self.options_text.get("1.0", "end").strip()
        answer = self.answer_text.get("1.0", "end").strip()
        explanation = self.expl_text.get("1.0", "end").strip()
        active = self.active_var.get()

        if not stem:
            messagebox.showwarning("警告", "题干不能为空")
            self.result = None
            return

        options_json = None
        if qtype in ("single", "multi") and options_raw:
            opts = [line.strip() for line in options_raw.splitlines() if line.strip()]
            options_json = json.dumps(opts, ensure_ascii=False)

        self.result = {
            "bank": bank,
            "qtype": qtype,
            "stem": stem,
            "options": options_json,
            "answer": answer,
            "explanation": explanation,
            "active": active,
        }


class AdminWindow(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("题库和名单管理")
        self.geometry("800x500")
        self.resizable(True, True)

        nb = ttk.Notebook(self)
        self.people_frame = ttk.Frame(nb)
        self.questions_frame = ttk.Frame(nb)
        nb.add(self.people_frame, text="人员管理")
        nb.add(self.questions_frame, text="题库管理")
        nb.pack(fill="both", expand=True)

        self._build_people_tab()
        self._build_questions_tab()

    # ========== 人员管理 Tab ==========

    def _build_people_tab(self):
        frame = self.people_frame
        cols = ("id", "name", "dept", "remark", "active")
        self.people_tree = ttk.Treeview(frame, columns=cols, show="headings")
        for c, text in zip(cols, ["ID", "姓名", "部门", "备注", "启用"]):
            self.people_tree.heading(c, text=text)
            self.people_tree.column(c, anchor="w", width=80)
        self.people_tree.pack(fill="both", expand=True, side="top")

        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill="x", side="bottom")
        ttk.Button(btn_frame, text="新增人员", command=self.add_person).pack(side="left", padx=5, pady=5)
        ttk.Button(btn_frame, text="编辑选中", command=self.edit_person).pack(side="left", padx=5, pady=5)
        ttk.Button(btn_frame, text="启用/停用", command=self.toggle_person_active).pack(side="left", padx=5, pady=5)
        ttk.Button(btn_frame, text="导出 CSV", command=self.export_people).pack(side="left", padx=5, pady=5)
        ttk.Button(btn_frame, text="从 CSV 导入", command=self.import_people).pack(side="left", padx=5, pady=5)

        self.refresh_people()

    def refresh_people(self):
        for item in self.people_tree.get_children():
            self.people_tree.delete(item)
        rows = db.list_people(active_only=False)
        for r in rows:
            self.people_tree.insert(
                "",
                "end",
                values=(r["id"], r["name"], r["dept"], r["remark"], "是" if r["active"] else "否"),
            )

    def _get_selected_person_id(self) -> Optional[int]:
        sel = self.people_tree.selection()
        if not sel:
            return None
        values = self.people_tree.item(sel[0], "values")
        return int(values[0])

    def add_person(self):
        dlg = PersonEditDialog(self, "新增人员")
        if dlg.result:
            db.add_person(
                name=dlg.result["name"],
                dept=dlg.result["dept"],
                remark=dlg.result["remark"],
                active=dlg.result["active"],
            )
            self.refresh_people()

    def edit_person(self):
        pid = self._get_selected_person_id()
        if pid is None:
            messagebox.showwarning("提示", "请先选择一条记录")
            return
        rows = [r for r in db.list_people(active_only=False) if r["id"] == pid]
        if not rows:
            return
        person = rows[0]
        dlg = PersonEditDialog(self, "编辑人员", person=person)
        if dlg.result:
            db.update_person(
                pid=pid,
                name=dlg.result["name"],
                dept=dlg.result["dept"],
                remark=dlg.result["remark"],
                active=dlg.result["active"],
            )
            self.refresh_people()

    def toggle_person_active(self):
        pid = self._get_selected_person_id()
        if pid is None:
            messagebox.showwarning("提示", "请先选择一条记录")
            return
        rows = [r for r in db.list_people(active_only=False) if r["id"] == pid]
        if not rows:
            return
        person = rows[0]
        new_active = 0 if person["active"] else 1
        db.set_person_active(pid, new_active)
        self.refresh_people()

    def export_people(self):
        path = tk.filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV Files", "*.csv")],
        )
        if not path:
            return
        try:
            db.export_people_to_csv(path)
            messagebox.showinfo("成功", "导出完成")
        except Exception as e:
            messagebox.showerror("错误", f"导出失败：{e}")

    def import_people(self):
        path = tk.filedialog.askopenfilename(
            filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")],
        )
        if not path:
            return
        try:
            db.import_people_from_csv(path)
            messagebox.showinfo("成功", "导入完成")
            self.refresh_people()
        except Exception as e:
            messagebox.showerror("错误", f"导入失败：{e}")

    # ========== 题库管理 Tab ==========

    def _build_questions_tab(self):
        frame = self.questions_frame
        cols = ("id", "bank", "qtype", "stem", "active")
        self.q_tree = ttk.Treeview(frame, columns=cols, show="headings")
        headings = ["ID", "题库", "题型", "题干（前20字）", "启用"]
        for c, text in zip(cols, headings):
            self.q_tree.heading(c, text=text)
            width = 60 if c in ("id", "active", "qtype") else 150
            self.q_tree.column(c, anchor="w", width=width)
        self.q_tree.pack(fill="both", expand=True, side="top")

        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill="x", side="bottom")
        ttk.Button(btn_frame, text="新增题目", command=self.add_question).pack(side="left", padx=5, pady=5)
        ttk.Button(btn_frame, text="编辑选中", command=self.edit_question).pack(side="left", padx=5, pady=5)
        ttk.Button(btn_frame, text="启用/停用", command=self.toggle_question_active).pack(side="left", padx=5, pady=5)
        ttk.Button(btn_frame, text="从 Word 导入", command=self.import_from_word).pack(side="left", padx=5, pady=5)

        self.refresh_questions()

    def refresh_questions(self):
        for item in self.q_tree.get_children():
            self.q_tree.delete(item)
        rows = db.list_questions(active_only=False)
        for r in rows:
            stem_short = (r["stem"] or "")[:20].replace("\n", " ")
            self.q_tree.insert(
                "",
                "end",
                values=(r["id"], r["bank"], r["qtype"], stem_short, "是" if r["active"] else "否"),
            )

    def _get_selected_question_id(self) -> Optional[int]:
        sel = self.q_tree.selection()
        if not sel:
            return None
        values = self.q_tree.item(sel[0], "values")
        return int(values[0])

    def add_question(self):
        dlg = QuestionEditDialog(self, "新增题目")
        if dlg.result:
            db.add_question(
                bank=dlg.result["bank"],
                qtype=dlg.result["qtype"],
                stem=dlg.result["stem"],
                options=dlg.result["options"],
                answer=dlg.result["answer"],
                explanation=dlg.result["explanation"],
                active=dlg.result["active"],
            )
            self.refresh_questions()

    def edit_question(self):
        qid = self._get_selected_question_id()
        if qid is None:
            messagebox.showwarning("提示", "请先选择一条记录")
            return
        rows = [r for r in db.list_questions(active_only=False) if r["id"] == qid]
        if not rows:
            return
        q = rows[0]
        dlg = QuestionEditDialog(self, "编辑题目", question=q)
        if dlg.result:
            db.update_question(
                qid=qid,
                bank=dlg.result["bank"],
                qtype=dlg.result["qtype"],
                stem=dlg.result["stem"],
                options=dlg.result["options"],
                answer=dlg.result["answer"],
                explanation=dlg.result["explanation"],
                active=dlg.result["active"],
            )
            self.refresh_questions()

    def toggle_question_active(self):
        qid = self._get_selected_question_id()
        if qid is None:
            messagebox.showwarning("提示", "请先选择一条记录")
            return
        rows = [r for r in db.list_questions(active_only=False) if r["id"] == qid]
        if not rows:
            return
        q = rows[0]
        new_active = 0 if q["active"] else 1
        db.set_question_active(qid, new_active)
        self.refresh_questions()

    def import_from_word(self):
        """从 Word 题库文档导入题目"""
        path = filedialog.askopenfilename(
            title="选择题库 Word 文档",
            filetypes=[("Word 文档", "*.docx"), ("所有文件", "*.*")],
        )
        if not path:
            return
        try:
            import_docx_to_db(path)
            # 导入完成后刷新题目列表
            self.refresh_questions()
            messagebox.showinfo("导入完成", f"已成功从\n{path}\n导入题目。")
        except Exception as e:
            messagebox.showerror("导入失败", f"导入过程中出现错误：\n{e}")