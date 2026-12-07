"""一致性备份 SQLite。MySQL 请使用服务商快照或 mysqldump。"""
import sqlite3
from pathlib import Path
from datetime import datetime
from sqlalchemy.engine import make_url
from app.config import settings

def backup():
    url = make_url(settings.database_url)
    if url.get_backend_name() != "sqlite":
        raise SystemExit("当前为 MySQL，请使用数据库备份工具。")
    source = Path(url.database).resolve()
    if not source.is_file():
        raise SystemExit("数据库不存在，请先启动后端。")
    folder = Path(__file__).resolve().parent / "backups"
    folder.mkdir(exist_ok=True)
    target = folder / (source.stem + datetime.now().strftime("-%Y%m%d-%H%M%S-%f.db"))
    with sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as src:
        if src.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit("源数据库损坏，停止备份；请保留原文件。")
        with sqlite3.connect(target) as dst:
            src.backup(dst)
    print("备份已保存：", target)

if __name__ == "__main__":
    backup()
