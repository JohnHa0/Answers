# main_gui.py
import config
import os
import sys
import subprocess
import json
import random
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime
from pathlib import Path

import db
from admin_gui import AdminWindow

# ====== 可集中调整的样式配置 ======
# 字体
TITLE_FONT = ("微软雅黑", 38, "bold")       # 顶部标题
SUBTITLE_FONT = ("微软雅黑", 22)           # 副标题
PERSON_FONT = ("微软雅黑", 48, "bold")      # “第 N 位提问对象”
QUESTION_FONT = ("微软雅黑", 80)           # 题目文本
ANSWER_FONT = ("微软雅黑", 60)             # 答案文本
PRIMARY_BTN_FONT = ("微软雅黑", 22, "bold")
SECONDARY_BTN_FONT = ("微软雅黑", 22)
STATUS_FONT = ("微软雅黑", 22)

# 颜色
PRIMARY_COLOR = "#2563EB"   # 主按钮色
ACCENT_COLOR = "#111827"    # 深色标题
TEXT_MUTED = "#6B7280"      # 副标题/次要文字
PANEL_BG = "#E5E7EB"        # 卡片背景
SOFT_BG = "#E5E7EB"         # 外层浅灰
PERSON_BAR_BG = "#F9FAFB"   # 提问对象条背景
TEXT_BG = "#FFFFFF"         # 文本区域背景

# 窗口尺寸
WIN_WIDTH = 1080
WIN_HEIGHT = 800

# 资源路径
ASSETS_DIR = Path(__file__).parent / "assets"
ICON_PATH = ASSETS_DIR / "app_icon.ico"
LOGO_PATH = ASSETS_DIR / "logo.png"
BG_PATH = ASSETS_DIR / "background.png"


class QuizApp(tk.Tk):
    def __init__(self):
        super().__init__()

        # ---------- 基本窗口属性 ----------
        self.title("会前随机提问小助手")
        self.geometry(f"{WIN_WIDTH}x{WIN_HEIGHT}")
        self.minsize(1400, 1080)  # 稍加高，避免大字模式挤掉底部

        # 设置应用图标（如果有）
        if ICON_PATH.exists():
            try:
                self.iconbitmap(str(ICON_PATH))
            except Exception:
                pass

        # ---------- 状态变量 ----------
        self.people = []          # active people rows
        self.questions = []       # active question rows
        self.used_people_ids = set()
        self.used_question_ids = set()
        self.session_log = []

        self.current_person = None
        self.current_question = None
        self.current_history_id = None  # 当前这次抽取对应的 history 记录 ID
        self.answer_visible = False

        # 抽取次数计数（第几位提问对象）
        self.draw_count = 0

        # 抽取动画相关配置
        self.enable_animation = True
        self.animation_interval_ms = 80
        self.animation_duration_ms = 1200
        self.animating = False
        self.animation_target_person = None
        self.animation_target_question = None
        self.animation_steps_total = 0
        self.animation_step_index = 0

        # ---------- 资源图片 ----------
        self.bg_image = None
        self.logo_image = None
        self._load_images()

        # ---------- 主题和样式 ----------
        self.style = ttk.Style()
        try:
            self.style.theme_use("clam")
        except Exception:
            pass

        # 按钮样式
        self.style.configure(
            "Primary.TButton",
            font=PRIMARY_BTN_FONT,
            padding=(14, 6),
        )
        self.style.map(
            "Primary.TButton",
            foreground=[("active", "white"), ("!disabled", "white")],
            background=[("active", PRIMARY_COLOR), ("!disabled", PRIMARY_COLOR)]
        )

        self.style.configure(
            "Secondary.TButton",
            font=SECONDARY_BTN_FONT,
            padding=(10, 4),
        )

        self.style.configure(
            "Status.TLabel",
            font=STATUS_FONT,
            foreground="#4B5563",
        )

        self.style.configure(
            "Custom.TLabelframe",
            background=PANEL_BG,
            borderwidth=0,
        )
        self.style.configure(
            "Custom.TLabelframe.Label",
            font=("微软雅黑", 11, "bold"),
            foreground=ACCENT_COLOR,
        )

        # ---------- 背景层 ----------
        self._build_background_layer()

        # ---------- 前景 UI ----------
        self._build_ui()

        # ---------- 数据加载 ----------
        self._load_data()

    # ========== 资源加载 & 背景 ==========

    def _load_images(self):
        """加载背景图和 Logo，不做运行时缩放"""
        if BG_PATH.exists():
            try:
                self.bg_image = tk.PhotoImage(file=str(BG_PATH))
            except Exception:
                self.bg_image = None
        else:
            self.bg_image = None

        if LOGO_PATH.exists():
            try:
                self.logo_image = tk.PhotoImage(file=str(LOGO_PATH))
            except Exception:
                self.logo_image = None
        else:
            self.logo_image = None

    def _build_background_layer(self):
        """建立底层背景（静态图片或纯色）"""
        self.bg_frame = tk.Frame(self, bg=SOFT_BG)
        self.bg_frame.pack(fill="both", expand=True)

        if self.bg_image is not None:
            self.bg_label = tk.Label(self.bg_frame, image=self.bg_image, bg=SOFT_BG)
            self.bg_label.place(relx=0.5, rely=0.5, anchor="center")
        else:
            self.bg_label = tk.Label(self.bg_frame, bg=SOFT_BG)
            self.bg_label.place(relwidth=1, relheight=1)

    # ========== 构建主界面 ==========

    def _build_ui(self):
        # 主卡片：外层 pack 填满；内部用 grid 三行，保证底部按钮永远可见
        self.main_card = tk.Frame(self.bg_frame, bg=PANEL_BG, bd=0, highlightthickness=0)
        # 原来 60 太大，容易挤掉底部；这里收紧
        self.main_card.pack(fill="both", expand=True, padx=30, pady=30)

        self._build_menu()

        # 三行：头（固定）/中（伸缩）/底（固定）
        self.main_card.grid_rowconfigure(0, weight=0)
        self.main_card.grid_rowconfigure(1, weight=1)
        self.main_card.grid_rowconfigure(2, weight=0)
        self.main_card.grid_columnconfigure(0, weight=1)

        self.header_area = tk.Frame(self.main_card, bg=PANEL_BG)
        self.middle_area = tk.Frame(self.main_card, bg=PANEL_BG)
        self.bottom_area = tk.Frame(self.main_card, bg=PANEL_BG)

        self.header_area.grid(row=0, column=0, sticky="ew")
        self.middle_area.grid(row=1, column=0, sticky="nsew")
        self.bottom_area.grid(row=2, column=0, sticky="ew")

        self._build_header(parent=self.header_area)
        self._build_middle(parent=self.middle_area)
        self._build_bottom(parent=self.bottom_area)

    def _build_menu(self):
        menubar = tk.Menu(self)
        manage_menu = tk.Menu(menubar, tearoff=0)
        manage_menu.add_command(label="管理题库和名单", command=self.open_admin)
        menubar.add_cascade(label="设置", menu=manage_menu)

        advanced_menu = tk.Menu(menubar, tearoff=0)
        advanced_menu.add_command(label="数据与存储设置...", command=self.open_storage_settings)
        menubar.add_cascade(label="高级", menu=advanced_menu)

        self.config(menu=menubar)

    def open_storage_settings(self):
        win = tk.Toplevel(self)
        win.title("数据与存储设置")
        win.geometry("520x200")
        win.resizable(False, False)

        base_dir = config.get_app_base_dir()
        db_path = config.get_db_path()

        tk.Label(win, text="应用数据目录：").pack(anchor="w", padx=12, pady=(12, 4))
        base_entry = tk.Entry(win, width=64)
        base_entry.pack(anchor="w", padx=12)
        base_entry.insert(0, str(base_dir))
        base_entry.config(state="readonly")

        tk.Label(win, text="数据库文件：").pack(anchor="w", padx=12, pady=(12, 4))
        db_entry = tk.Entry(win, width=64)
        db_entry.pack(anchor="w", padx=12)
        db_entry.insert(0, str(db_path))
        db_entry.config(state="readonly")

        def open_dir():
            path = str(base_dir)
            if os.name == "nt":
                os.startfile(path)
            elif sys.platform == "darwin":
                subprocess.call(["open", path])
            else:
                subprocess.call(["xdg-open", path])

        tk.Button(win, text="打开数据目录", command=open_dir).pack(anchor="e", padx=12, pady=(16, 8))

    def _build_header(self, parent):
        header = tk.Frame(parent, bg=PANEL_BG)
        header.pack(fill="x", padx=16, pady=(8, 4))

        if self.logo_image is not None:
            tk.Label(header, image=self.logo_image, bg=PANEL_BG).pack(side="left", padx=(0, 10))

        title_frame = tk.Frame(header, bg=PANEL_BG)
        title_frame.pack(side="left", fill="x", expand=True)

        tk.Label(
            title_frame,
            text="会前随机提问小助手",
            font=TITLE_FONT,
            fg=ACCENT_COLOR,
            bg=PANEL_BG,
            anchor="w"
        ).pack(fill="x")

        tk.Label(
            title_frame,
            text="自动点名 · 智能抽题 · 公平统计 · 支持跳过与答案显示",
            font=SUBTITLE_FONT,
            fg=TEXT_MUTED,
            bg=PANEL_BG,
            anchor="w"
        ).pack(fill="x", pady=(2, 0))

        person_frame = tk.Frame(parent, bg=PERSON_BAR_BG)
        person_frame.pack(fill="x", padx=16, pady=(6, 8))

        self.person_label = tk.Label(
            person_frame,
            text="点击“下一题”开始抽取",
            font=PERSON_FONT,
            fg=ACCENT_COLOR,
            bg=PERSON_BAR_BG,
            anchor="center"
        )
        self.person_label.pack(fill="x", pady=6)

    def _build_middle(self, parent):
        mid_outer = tk.Frame(parent, bg=PANEL_BG)
        mid_outer.pack(fill="both", expand=True, padx=16, pady=(0, 6))

        mid = tk.Frame(mid_outer, bg=PANEL_BG)
        mid.pack(fill="both", expand=True)

        # 7:3 权重
        mid.grid_columnconfigure(0, weight=7, uniform="col")
        mid.grid_columnconfigure(1, weight=3, uniform="col")
        mid.grid_rowconfigure(0, weight=1)

        question_frame = ttk.Labelframe(mid, text="题目", style="Custom.TLabelframe")
        question_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        answer_frame = ttk.Labelframe(mid, text="答案 / 解析（点击按钮显示或隐藏）", style="Custom.TLabelframe")
        answer_frame.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        # 题目 Text + 滚动条
        q_wrap = tk.Frame(question_frame, bg=TEXT_BG)
        q_wrap.pack(fill="both", expand=True, padx=10, pady=10)

        q_scroll = ttk.Scrollbar(q_wrap)
        q_scroll.pack(side="right", fill="y")

        self.question_text = tk.Text(
            q_wrap, wrap="word", font=QUESTION_FONT, bg=TEXT_BG,
            relief="flat", padx=20, pady=20, yscrollcommand=q_scroll.set
        )
        self.question_text.pack(side="left", fill="both", expand=True)
        q_scroll.config(command=self.question_text.yview)
        self.question_text.config(state="disabled")

        # 答案 Text + 滚动条
        a_wrap = tk.Frame(answer_frame, bg=TEXT_BG)
        a_wrap.pack(fill="both", expand=True, padx=10, pady=10)

        a_scroll = ttk.Scrollbar(a_wrap)
        a_scroll.pack(side="right", fill="y")

        self.answer_text = tk.Text(
            a_wrap, wrap="word", font=ANSWER_FONT, bg=TEXT_BG, fg="#111827",
            relief="flat", padx=18, pady=14, yscrollcommand=a_scroll.set
        )
        self.answer_text.pack(side="left", fill="both", expand=True)
        a_scroll.config(command=self.answer_text.yview)
        self.answer_text.config(state="disabled")

        # 行距：投屏更清晰
        self.question_text.configure(spacing1=8, spacing2=4, spacing3=8)
        self.answer_text.configure(spacing1=8, spacing2=4, spacing3=8)

        # tag 让题目更醒目
        self.question_text.tag_configure("qtype", font=("微软雅黑", 30, "bold"), foreground="#1D4ED8")
        self.question_text.tag_configure("qstem", font=("微软雅黑", 38, "bold"), foreground="#111827")
        self.question_text.tag_configure("opt", font=("微软雅黑", 30), foreground="#111827")
        self.answer_text.tag_configure("atitle", font=("微软雅黑", 32, "bold"), foreground="#16A34A")

    def _build_bottom(self, parent):
        bottom_outer = tk.Frame(parent, bg=PANEL_BG)
        bottom_outer.pack(fill="x", padx=16, pady=(6, 6))

        bottom_frame = tk.Frame(bottom_outer, bg=PANEL_BG)
        bottom_frame.pack(fill="x")

        left_ctrl = tk.Frame(bottom_frame, bg=PANEL_BG)
        left_ctrl.pack(side="left", anchor="w")

        self.animation_var = tk.IntVar(value=1)
        ttk.Checkbutton(
            left_ctrl, text="抽取动画", variable=self.animation_var,
            command=self._on_animation_toggle
        ).pack(side="left", padx=(0, 10))

        self.next_btn = ttk.Button(left_ctrl, text="下一题", style="Primary.TButton", command=self.next_question)
        self.next_btn.pack(side="left", padx=6)

        self.skip_btn = ttk.Button(left_ctrl, text="跳过（不计入统计）", style="Secondary.TButton", command=self.skip_current)
        self.skip_btn.pack(side="left", padx=6)

        self.toggle_answer_btn = ttk.Button(left_ctrl, text="显示答案", style="Secondary.TButton", command=self.toggle_answer)
        self.toggle_answer_btn.pack(side="left", padx=6)

        self.reset_btn = ttk.Button(left_ctrl, text="重置本场", style="Secondary.TButton", command=self.reset_session)
        self.reset_btn.pack(side="left", padx=6)

        right_ctrl = tk.Frame(bottom_frame, bg=PANEL_BG)
        right_ctrl.pack(side="right", anchor="e")

        self.export_btn = ttk.Button(right_ctrl, text="导出本场记录", style="Secondary.TButton", command=self.export_log)
        self.export_btn.pack(side="right", padx=6)

        status_frame = tk.Frame(bottom_outer, bg=PANEL_BG)
        status_frame.pack(fill="x", pady=(10, 0))

        self.status_label = ttk.Label(status_frame, text="", style="Status.TLabel", anchor="w")
        self.status_label.pack(side="left")

    # ========== 数据加载与状态 ==========

    def _load_data(self):
        self.people = db.list_people(active_only=True)
        self.questions = db.list_questions(active_only=True)
        self._update_status()

    def _update_status(self):
        people_total = len(self.people)
        q_total = len(self.questions)
        people_left = people_total - len(self.used_people_ids)
        q_left = q_total - len(self.used_question_ids)
        self.status_label.config(
            text=f"参与人数：{people_total}（本场剩余 {people_left}）；启用题目：{q_total}（本场剩余 {q_left}）"
        )

    def _on_animation_toggle(self):
        self.enable_animation = bool(self.animation_var.get())

    def open_admin(self):
        win = AdminWindow(self)
        self.wait_window(win)
        self._load_data()

    # ========== 抽取逻辑 ==========

    def _weighted_choice(self, candidates, counts_dict):
        if not candidates:
            return None
        weights = []
        for row in candidates:
            obj_id = row["id"]
            c = counts_dict.get(obj_id, 0)
            weights.append(1.0 / (1.0 + c))
        return random.choices(candidates, weights=weights, k=1)[0]

    def next_question(self):
        if self.animating:
            return

        if not self.people:
            messagebox.showwarning("提示", "当前没有启用的人员，请先在管理界面添加或启用人员。")
            return
        if not self.questions:
            messagebox.showwarning("提示", "当前没有启用的题目，请先在管理界面添加或启用题目。")
            return

        person_counts = db.get_person_draw_counts()
        question_counts = db.get_question_draw_counts()

        person_candidates = [p for p in self.people if p["id"] not in self.used_people_ids]
        if not person_candidates:
            if messagebox.askyesno("提示", "所有人员本场均已被提问，是否重置人员使用记录？"):
                self.used_people_ids.clear()
                person_candidates = self.people
            else:
                return

        question_candidates = [q for q in self.questions if q["id"] not in self.used_question_ids]
        if not question_candidates:
            if messagebox.askyesno("提示", "所有题目本场均已使用，是否重置题目使用记录？"):
                self.used_question_ids.clear()
                question_candidates = self.questions
            else:
                return

        chosen_person = self._weighted_choice(person_candidates, person_counts)
        chosen_question = self._weighted_choice(question_candidates, question_counts)

        if self.enable_animation:
            self.animating = True
            self.next_btn.config(state="disabled")
            self.toggle_answer_btn.config(state="disabled")
            self.skip_btn.config(state="disabled")

            self.animation_target_person = chosen_person
            self.animation_target_question = chosen_question
            self.animation_steps_total = max(1, int(self.animation_duration_ms / self.animation_interval_ms))
            self.animation_step_index = 0
            self._run_animation_step()
        else:
            self._finalize_selection(chosen_person, chosen_question)

    def _run_animation_step(self):
        if self.animation_step_index < self.animation_steps_total - 1:
            pseudo_person = random.choice(self.people)
            name = pseudo_person["name"]
            dept = pseudo_person["dept"] or ""
            self.person_label.config(text=f"抽取中… {name}{'（'+dept+'）' if dept else ''}")
            self.animation_step_index += 1
            self.after(self.animation_interval_ms, self._run_animation_step)
        else:
            self.animating = False
            self.next_btn.config(state="normal")
            self.toggle_answer_btn.config(state="normal")
            self.skip_btn.config(state="normal")
            self._finalize_selection(self.animation_target_person, self.animation_target_question)

    def _finalize_selection(self, person_row, question_row):
        self.current_person = dict(person_row)
        self.current_question = dict(question_row)
        self.current_history_id = None

        self.used_people_ids.add(person_row["id"])
        self.used_question_ids.add(question_row["id"])
        self.draw_count += 1

        self._render_current()
        self._update_status()
        self._append_log()

    # ========== 渲染显示 ==========

    def _render_current(self):
        if self.current_person:
            name = self.current_person["name"]
            dept = self.current_person["dept"] or ""
            self.person_label.config(
                text=f"第 {self.draw_count} 位提问对象：{name}{'（'+dept+'）' if dept else ''}"
            )
        else:
            self.person_label.config(text="点击“下一题”开始抽取")

        self.question_text.config(state="normal")
        self.question_text.delete("1.0", "end")

        if self.current_question:
            q = self.current_question
            qtype = q["qtype"]
            stem = (q["stem"] or "").strip()

            type_map = {
                "single": "【单选题】",
                "multi": "【多选题】",
                "tf": "【判断题】",
                "blank": "【填空题】",
                "qa": "【问答题】",
            }
            prefix = type_map.get(qtype, "")
            if prefix:
                self.question_text.insert("end", prefix + "\n", ("qtype",))
            if stem:
                self.question_text.insert("end", stem + "\n\n", ("qstem",))

            if qtype in ("single", "multi") and q.get("options"):
                try:
                    opts = json.loads(q["options"])
                except Exception:
                    opts = [q["options"]]
                for opt in opts:
                    self.question_text.insert("end", opt.strip() + "\n", ("opt",))

        self.question_text.config(state="disabled")

        self.answer_visible = False
        self.toggle_answer_btn.config(text="显示答案")
        self.answer_text.config(state="normal")
        self.answer_text.delete("1.0", "end")
        self.answer_text.config(state="disabled")

    def toggle_answer(self):
        if not self.current_question or self.animating:
            return
        self.answer_visible = not self.answer_visible
        if self.answer_visible:
            self.toggle_answer_btn.config(text="隐藏答案")
            self._render_answer()
        else:
            self.toggle_answer_btn.config(text="显示答案")
            self.answer_text.config(state="normal")
            self.answer_text.delete("1.0", "end")
            self.answer_text.config(state="disabled")

    def _render_answer(self):
        q = self.current_question
        qtype = q["qtype"]
        ans = q["answer"] or ""
        expl = q["explanation"] or ""

        self.answer_text.config(state="normal")
        self.answer_text.delete("1.0", "end")

        def title(t):
            self.answer_text.insert("end", t + "\n", ("atitle",))

        if qtype == "single":
            title("正确答案：")
            self.answer_text.insert("end", ans + "\n")
        elif qtype == "multi":
            title("正确答案（多选）：")
            self.answer_text.insert("end", ans + "\n")
        elif qtype == "tf":
            title("正确答案：")
            self.answer_text.insert("end", ("正确" if ans.upper() == "T" else "错误" if ans.upper() == "F" else ans) + "\n")
        elif qtype == "blank":
            title("参考要点：")
            try:
                kw = json.loads(ans)
                if isinstance(kw, list):
                    self.answer_text.insert("end", "，".join(kw) + "\n")
                else:
                    self.answer_text.insert("end", str(kw) + "\n")
            except Exception:
                self.answer_text.insert("end", ans + "\n")
        elif qtype == "qa":
            title("参考答案：")
            self.answer_text.insert("end", (expl if expl else "参考答案尚未录入。") + "\n")

        if expl and qtype not in ("qa", "blank"):
            self.answer_text.insert("end", "\n解析：\n" + expl)

        self.answer_text.config(state="disabled")

    # ========== 跳过 / 重置 / 导出 ==========

    def skip_current(self):
        if self.animating or not (self.current_person and self.current_question):
            return

        if self.current_history_id is not None:
            db.delete_history(self.current_history_id)
            self.current_history_id = None

        if self.session_log:
            last = self.session_log[-1]
            if (last.get("index") == self.draw_count and
                    last.get("person_id") == self.current_person["id"] and
                    last.get("question_id") == self.current_question["id"]):
                self.session_log.pop()

        self.used_question_ids.discard(self.current_question["id"])

        if self.draw_count > 0:
            self.draw_count -= 1

        self.current_person = None
        self.current_question = None
        self.answer_visible = False
        self.toggle_answer_btn.config(text="显示答案")

        self.question_text.config(state="normal")
        self.question_text.delete("1.0", "end")
        self.question_text.config(state="disabled")

        self.answer_text.config(state="normal")
        self.answer_text.delete("1.0", "end")
        self.answer_text.config(state="disabled")

        self.person_label.config(text="已跳过本次抽取，点击“下一题”重新抽取")
        self._update_status()

    def reset_session(self):
        if not messagebox.askyesno("确认", "确定要重置本场记录吗？（不会删除题库和名单，也不会清除历史统计）"):
            return
        self.used_people_ids.clear()
        self.used_question_ids.clear()
        self.session_log.clear()
        self.current_person = None
        self.current_question = None
        self.current_history_id = None
        self.draw_count = 0
        self.animating = False
        self._render_current()
        self._update_status()

    def _append_log(self):
        if not (self.current_person and self.current_question):
            return
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        hid = db.log_draw(ts, self.current_person["id"], self.current_question["id"])
        self.current_history_id = hid

        self.session_log.append({
            "time": ts,
            "index": self.draw_count,
            "person_id": self.current_person["id"],
            "person_name": self.current_person["name"],
            "dept": self.current_person["dept"] or "",
            "question_id": self.current_question["id"],
            "qtype": self.current_question["qtype"],
            "bank": self.current_question["bank"] or "",
            "stem": (self.current_question["stem"] or "").replace("\n", " "),
            "history_id": hid,
        })

    def export_log(self):
        if not self.session_log:
            messagebox.showinfo("提示", "本场尚无记录可导出。")
            return
        default_name = f"session_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        path = filedialog.asksaveasfilename(
            title="导出本场记录",
            defaultextension=".csv",
            initialfile=default_name,
            filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")]
        )
        if not path:
            return
        try:
            db.export_session_log_to_csv(self.session_log, path)
            messagebox.showinfo("成功", f"记录已导出到：\n{path}")
        except Exception as e:
            messagebox.showerror("错误", f"导出失败：{e}")


if __name__ == "__main__":
    _ = config.load_config()
    db.init_db()
    app = QuizApp()
    app.mainloop()
