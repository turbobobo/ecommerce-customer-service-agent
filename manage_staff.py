import sys
from sqlalchemy import select
from app.database import SessionLocal, User, Staff, init_db
if __name__ == "__main__":
    init_db()
    with SessionLocal() as db:
        user=db.scalar(select(User).where(User.username==sys.argv[1]))
        if not user: raise SystemExit("请先注册账号")
        if not db.get(Staff,user.id):
            db.add(Staff(user_id=user.id));db.commit()
        print("客服权限已配置")
