# db.py
import sqlite3
from typing import List, Dict, Any, Optional
from pathlib import Path
import config  # 新增

# def get_conn():
#     db_path: Path = config.get_db_path()
#     conn = sqlite3.connect(str(db_path))
#     conn.row_factory = sqlite3.Row
#     return conn


# DB_FILE = "quiz.db"


def get_connection() -> sqlite3.Connection:
    # conn = sqlite3.connect(DB_FILE)
    # conn.row_factory = sqlite3.Row
    db_path: Path = config.get_db_path()
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """初始化数据库（如不存在则创建表）"""
    conn = get_connection()
    cur = conn.cursor()

    # 人员表
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS people (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            name    TEXT NOT NULL,
            dept    TEXT,
            remark  TEXT,
            active  INTEGER NOT NULL DEFAULT 1
        );
        """
    )

    # 题目表
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS questions (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            bank        TEXT,               -- 题库标记，如 A/B 或文件名
            qtype       TEXT NOT NULL,      -- single, multi, tf, blank, qa
            stem        TEXT NOT NULL,      -- 题干
            options     TEXT,               -- JSON list, 用于 single/multi
            answer      TEXT,               -- 标准答案（不同题型约定不同格式）
            explanation TEXT,               -- 解析 / 参考答案
            active      INTEGER NOT NULL DEFAULT 1
        );
        """
    )

    # 抽取历史表（记录每次真正算数的抽取）
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS history (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            time        TEXT NOT NULL,       -- 抽取时间
            person_id   INTEGER NOT NULL,    -- 被提问人
            question_id INTEGER NOT NULL     -- 抽到的题目
        );
        """
    )

    conn.commit()
    conn.close()


# ========== 人员相关操作 ==========

def list_people(active_only: bool = True) -> List[sqlite3.Row]:
    conn = get_connection()
    cur = conn.cursor()
    if active_only:
        cur.execute("SELECT * FROM people WHERE active = 1 ORDER BY id;")
    else:
        cur.execute("SELECT * FROM people ORDER BY id;")
    rows = cur.fetchall()
    conn.close()
    return rows


def add_person(name: str, dept: str = "", remark: str = "", active: int = 1) -> int:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO people (name, dept, remark, active) VALUES (?, ?, ?, ?);",
        (name, dept, remark, active)
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return new_id


def update_person(person_id: int, name: str, dept: str, remark: str, active: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE people SET name=?, dept=?, remark=?, active=? WHERE id=?;",
        (name, dept, remark, active, person_id)
    )
    conn.commit()
    conn.close()


def set_person_active(person_id: int, active: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE people SET active=? WHERE id=?;",
        (active, person_id)
    )
    conn.commit()
    conn.close()


# ========== 题目相关操作 ==========

def list_questions(
    active_only: bool = True,
    qtype: Optional[str] = None,
    bank: Optional[str] = None
) -> List[sqlite3.Row]:
    conn = get_connection()
    cur = conn.cursor()

    sql = "SELECT * FROM questions WHERE 1=1"
    params: List[Any] = []

    if active_only:
        sql += " AND active = 1"
    if qtype:
        sql += " AND qtype = ?"
        params.append(qtype)
    if bank:
        sql += " AND bank = ?"
        params.append(bank)

    sql += " ORDER BY id;"

    cur.execute(sql, params)
    rows = cur.fetchall()
    conn.close()
    return rows


def add_question(
    bank: str,
    qtype: str,
    stem: str,
    options: Optional[str],
    answer: Optional[str],
    explanation: Optional[str],
    active: int = 1
) -> int:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO questions (bank, qtype, stem, options, answer, explanation, active)
        VALUES (?, ?, ?, ?, ?, ?, ?);
        """,
        (bank, qtype, stem, options, answer, explanation, active)
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return new_id


def update_question(
    qid: int,
    bank: str,
    qtype: str,
    stem: str,
    options: Optional[str],
    answer: Optional[str],
    explanation: Optional[str],
    active: int
):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE questions
        SET bank=?, qtype=?, stem=?, options=?, answer=?, explanation=?, active=?
        WHERE id=?;
        """,
        (bank, qtype, stem, options, answer, explanation, active, qid)
    )
    conn.commit()
    conn.close()


def set_question_active(qid: int, active: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE questions SET active=? WHERE id=?;",
        (active, qid)
    )
    conn.commit()
    conn.close()


# ========== 抽取历史相关操作（自动日志 + 统计） ==========

def log_draw(time_str: str, person_id: int, question_id: int) -> int:
    """记录一次抽取事件到 history 表，并返回该记录的 ID"""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO history (time, person_id, question_id) VALUES (?, ?, ?);",
        (time_str, person_id, question_id)
    )
    conn.commit()
    hid = cur.lastrowid
    conn.close()
    return hid


def delete_history(history_id: int):
    """删除一条 history 记录，用于‘跳过本次统计’的情况"""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM history WHERE id = ?;", (history_id,))
    conn.commit()
    conn.close()


def get_person_draw_counts() -> Dict[int, int]:
    """返回 {person_id: 抽取次数}，用于公平权重计算"""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT person_id, COUNT(*) as c FROM history GROUP BY person_id;")
    rows = cur.fetchall()
    conn.close()
    return {r["person_id"]: r["c"] for r in rows}


def get_question_draw_counts() -> Dict[int, int]:
    """返回 {question_id: 抽取次数}，用于公平权重计算"""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT question_id, COUNT(*) as c FROM history GROUP BY question_id;")
    rows = cur.fetchall()
    conn.close()
    return {r["question_id"]: r["c"] for r in rows}


# ========== 导入/导出辅助（可选扩展） ==========

def import_people_from_csv(csv_path: str):
    import csv
    conn = get_connection()
    cur = conn.cursor()
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = row.get("name") or row.get("姓名")
            dept = row.get("dept") or row.get("部门") or ""
            remark = row.get("remark") or row.get("备注") or ""
            if name:
                cur.execute(
                    "INSERT INTO people (name, dept, remark, active) VALUES (?, ?, ?, 1);",
                    (name.strip(), dept.strip(), remark.strip())
                )
    conn.commit()
    conn.close()


def export_session_log_to_csv(log: List[Dict[str, Any]], csv_path: str):
    import csv
    if not log:
        return
    fieldnames = list(log[0].keys())
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in log:
            writer.writerow(row)