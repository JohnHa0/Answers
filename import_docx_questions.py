# import_docx_questions.py
import re
import json
import sys
from pathlib import Path

from docx import Document
import db   # 复用你现有的数据库模块


SECTION_TYPE_MAP = {
    "单选题": "single",
    "多选题": "multi",
    "填空题": "blank",
    "判断题": "tf",
}


def parse_blank_paragraph(p):
    """
    解析一行“填空题”段落：
    - 用 run.underline == True 的内容作为答案
    - 在题干中用 '____' 替换这些内容
    - 去掉前面的题号 "1." / "1．"
    返回: stem, answers(list[str])
    """
    stem_runs = []
    answers = []

    for run in p.runs:
        t = run.text
        if not t:
            continue
        if run.underline:              # 下划线部分视为答案
            answers.append(t.strip())
            stem_runs.append("____")   # 显示成空格
        else:
            stem_runs.append(t)

    full_stem = "".join(stem_runs).strip()

    # 去掉题目前缀数字
    m = re.match(r"(\d+)[\.\．](.+)", full_stem)
    if m:
        stem = m.group(2).strip()
    else:
        stem = full_stem

    return stem, answers


def parse_docx(path: str):
    """解析题库 Word，返回题目字典列表"""
    doc = Document(path)
    paras = doc.paragraphs

    questions = []
    current_bank = None   # XXXX题库（XXX）
    current_type = None   # single/multi/blank/tf

    i = 0
    n = len(paras)

    while i < n:
        p = paras[i]
        text = p.text.strip()

        if not text:
            i += 1
            continue

        # 1) 题库主标题，如：XXXX题库（XXX）
        if "题库（" in text and "）" in text:
            current_bank = text.strip()
            i += 1
            continue

        # 2) 大类标题：一、单选题 / 二、多选题 / 三、填空题 / 四、判断题
        for key, qtype in SECTION_TYPE_MAP.items():
            if key in text:
                current_type = qtype
                i += 1
                break
        else:
            # 3) 是否为新题目行：例如 "1.XXXX" 或 "1．XXXX"
            m_q = re.match(r"(\d+)[\.\．](.+)", text)
            if m_q and current_type:

                # ---------- 单选 / 多选 ----------
                if current_type in ("single", "multi"):
                    stem_full = m_q.group(2).strip()
                    answer = ""
                    options_json = None

                    # 括号中的字母作为答案
                    # 示例：(D) 或 (AB)（使用中文括号）
                    m_ans = re.search(r"（([A-D]+)）", stem_full)
                    if m_ans:
                        letters = m_ans.group(1).strip().upper()
                        # AB -> A,B
                        answer = ",".join(list(letters))
                        stem = stem_full.replace(m_ans.group(0), "").strip()
                    else:
                        stem = stem_full

                    # 向下收集选项行
                    opts = []
                    j = i + 1
                    while j < n:
                        t2 = paras[j].text.strip()
                        if not t2:
                            j += 1
                            continue

                        # 碰到下一题 / 新题库 / 新大类，就停止
                        if re.match(r"\d+[\.\．]", t2):
                            break
                        if "题库（" in t2 and "）" in t2:
                            break
                        if any(k in t2 for k in SECTION_TYPE_MAP.keys()):
                            break

                        # 每一行可能带多个选项 "A.xxx   B.xxx"
                        for m_opt in re.finditer(r"([A-D])[\.\．]\s*([^A-D]+)", t2):
                            label = m_opt.group(1)
                            content = m_opt.group(2).strip()
                            opts.append(f"{label}. {content}")

                        j += 1

                    options_json = json.dumps(opts, ensure_ascii=False)

                    questions.append(
                        dict(
                            bank=current_bank,
                            qtype=current_type,
                            stem=stem,
                            options=options_json,
                            answer=answer,
                            explanation="",
                        )
                    )
                    i = j
                    continue

                # ---------- 填空题（关键：下划线 run 是答案） ----------
                if current_type == "blank":
                    stem, ans_list = parse_blank_paragraph(p)
                    # 存成 JSON 列表，GUI 里可以直接 json.loads()
                    answer_json = json.dumps(ans_list, ensure_ascii=False)

                    questions.append(
                        dict(
                            bank=current_bank,
                            qtype="blank",
                            stem=stem,
                            options=None,
                            answer=answer_json,
                            explanation="",
                        )
                    )
                    i += 1
                    continue

                # ---------- 判断题 ----------
                if current_type == "tf":
                    stem_full = m_q.group(2).strip()
                    answer = ""
                    # 末尾（√）或（×）
                    m_tf = re.search(r"（[√×]）", stem_full)
                    if m_tf:
                        mark = m_tf.group(0)
                        answer = "T" if "√" in mark else "F"
                        stem = stem_full.replace(mark, "").strip()
                    else:
                        stem = stem_full

                    questions.append(
                        dict(
                            bank=current_bank,
                            qtype="tf",
                            stem=stem,
                            options=None,
                            answer=answer,
                            explanation="",
                        )
                    )
                    i += 1
                    continue

            # 不是题目行，跳过
            i += 1

    return questions


def import_docx_to_db(path: str):
    """解析并写入 SQLite"""
    db.init_db()
    qs = parse_docx(path)
    for q in qs:
        db.add_question(
            bank=q["bank"],
            qtype=q["qtype"],
            stem=q["stem"],
            options=q["options"],
            answer=q["answer"],
            explanation=q["explanation"],
        )
    print(f"导入完成，共导入 {len(qs)} 道题。")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python import_docx_questions.py 题库模板.docx")
        sys.exit(1)
    import_docx_to_db(sys.argv[1])