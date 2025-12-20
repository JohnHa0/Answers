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


# 选择题答案标记（可能不在题干末尾）：（D） / (D) / （AB） / (ab)
# 注意：只匹配括号里“纯 A-D 字母”，并尽量避免误伤正文中的括号内容
CHOICE_ANS_RE = re.compile(r"[（(]\s*([A-Da-d]{1,4})\s*[)）]")

# 判断题答案标记： （√）/（×） 或 (√)/(×)
TF_ANS_RE = re.compile(r"[（(]\s*([√×])\s*[)）]")


def _clean_stem_whitespace(s: str) -> str:
    # 去掉多余空格，但不破坏中文排版
    return re.sub(r"\s+", " ", s).strip()


def extract_choice_answer(stem_full: str):
    """从选择题题干里提取答案标记并剔除。

    现实题库中答案括号不一定在末尾；这里采取“取最后一个匹配”的策略：
    - 若题干里出现多个（A-D）样式括号，通常最后一个才是答案标记；
    - 剔除时仅删除该括号片段，保留其它括号内容。

    返回：(clean_stem, answer_csv)
    """
    matches = list(CHOICE_ANS_RE.finditer(stem_full))
    if not matches:
        return _clean_stem_whitespace(stem_full), ""

    m = matches[-1]
    letters = m.group(1).upper().strip()
    answer_csv = ",".join(list(letters))  # AB -> A,B

    clean = stem_full[:m.start()] + stem_full[m.end():]
    return _clean_stem_whitespace(clean), answer_csv


def extract_tf_answer(stem_full: str):
    """从判断题题干里提取（√/×）并剔除。返回：(clean_stem, 'T'/'F'/'')"""
    matches = list(TF_ANS_RE.finditer(stem_full))
    if not matches:
        return _clean_stem_whitespace(stem_full), ""
    m = matches[-1]
    mark = m.group(1)
    answer = "T" if mark == "√" else "F"
    clean = stem_full[:m.start()] + stem_full[m.end():]
    return _clean_stem_whitespace(clean), answer


def parse_blank_paragraph(p):
    """
    解析一行“填空题”段落：
    - 用 run.underline == True 的内容作为答案
    - 在题干中用更明显的下划线占位替换（投屏更易识别）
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
            ans_txt = t.strip()
            if ans_txt:
                answers.append(ans_txt)
            # 占位符长度与答案长度近似关联，保证投屏时“空格”更显眼
            k = max(8, min(24, len(ans_txt) * 2 if ans_txt else 8))
            placeholder = "_" * k
            stem_runs.append(f" {placeholder} ")
        else:
            stem_runs.append(t)

    full_stem = "".join(stem_runs).strip()

    # 去掉题目前缀数字
    m = re.match(r"(\d+)[\.\．](.+)", full_stem)
    if m:
        stem = m.group(2).strip()
    else:
        stem = full_stem

    return _clean_stem_whitespace(stem), answers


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
                    options_json = None

                    # 选择题：答案标记可能不在末尾，提取后从题干剔除
                    stem, answer = extract_choice_answer(stem_full)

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

                    # 判断题：答案标记也可能不在末尾，提取后剔除
                    stem, answer = extract_tf_answer(stem_full)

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