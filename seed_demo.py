"""演示数据初始化：默认仅空库；--reset 备份SQLite后清空应用表。"""
import argparse
from sqlalchemy import delete, select
from app.database import Base, engine, init_db, SessionLocal, User, Staff, Order
from app.security import password_hash

ACCOUNTS = [
    ("staff", "StaffDemo123!", True, []),
    ("buyer01", "BuyerDemo123!", False, [("ORDER1001", "蓝牙耳机：已发货，预计三天内送达"), ("ORDER1002", "机械键盘：已签收")]),
    ("buyer02", "BuyerDemo123!", False, [("ORDER2001", "运动鞋：待发货"), ("ORDER2002", "双肩包：已签收")]),
    ("buyer03", "BuyerDemo123!", False, [("ORDER3001", "保温杯：运输中"), ("ORDER3002", "台灯：已签收")]),
]

def seed(reset=False):
    init_db()
    if reset:
        if engine.dialect.name != "sqlite":
            raise SystemExit("自动重置仅支持SQLite；MySQL请先通过数据库工具备份并人工重置。")
        from backup_db import backup
        backup()  # 备份成功后才允许删除
    with SessionLocal() as db:
        if not reset and db.scalar(select(User.id).limit(1)) is not None:
            raise SystemExit("数据库已有账号，未做修改；需要清空时显式使用 --reset。")
        if reset:
            for table in reversed(Base.metadata.sorted_tables):
                db.execute(delete(table))
        for username, password, is_staff, orders in ACCOUNTS:
            user=User(username=username,password=password_hash(password))
            db.add(user);db.flush()
            if is_staff: db.add(Staff(user_id=user.id))
            for order_id,status in orders:
                db.add(Order(id=order_id,user_id=user.id,status="演示订单："+status))
        db.commit()
    print("初始化完成：1个客服、3个买家、6笔专属订单。旧登录令牌已失效。")

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--reset",action="store_true",help="备份并清空应用账号、会话、订单、售后和工单")
    seed(parser.parse_args().reset)
