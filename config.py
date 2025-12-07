# config.py
import json
import os
from pathlib import Path

APP_NAME = "MeetingQuizApp"   # 目录名，不是窗口标题

def get_app_base_dir() -> Path:
    """返回应用数据主目录（Windows 优先用 APPDATA）"""
    appdata = os.getenv("APPDATA")
    if appdata:
        base = Path(appdata) / APP_NAME
    else:
        # 兜底：用用户主目录
        base = Path.home() / f".{APP_NAME}"
    base.mkdir(parents=True, exist_ok=True)
    return base

def get_default_db_path() -> Path:
    return get_app_base_dir() / "quiz.db"

def get_config_path() -> Path:
    return get_app_base_dir() / "config.json"

def load_config() -> dict:
    """加载配置，不存在则返回默认配置"""
    cfg_path = get_config_path()
    if not cfg_path.exists():
        return {
            "db_path": str(get_default_db_path()),
            # 以后可以扩展别的字段，比如：
            # "log_dir": str(get_app_base_dir() / "logs"),
        }
    try:
        with cfg_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        # 解析失败就用默认
        data = {
            "db_path": str(get_default_db_path()),
        }
    return data

def save_config(cfg: dict):
    cfg_path = get_config_path()
    with cfg_path.open("w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)

def get_db_path() -> Path:
    """给 db.py 调用的统一接口"""
    cfg = load_config()
    # 兜底保证字段存在
    db_path = cfg.get("db_path") or str(get_default_db_path())
    return Path(db_path)