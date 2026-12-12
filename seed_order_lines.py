from datetime import datetime, timezone
from sqlalchemy import select
from app.database import init_db, SessionLocal, Order, OrderLine
if __name__ == "__main__":
    init_db()
    with SessionLocal() as db:
        for order in db.scalars(select(Order)):
            for n,name in [(1,"演示配件A"),(2,"演示配件B")]:
                lid=f"{order.id}-L{n}"
                if not db.get(OrderLine,lid):
                    db.add(OrderLine(id=lid,order_id=order.id,name=name,quantity=2,reserved=0,price_cents=9900,received_at=datetime.now(timezone.utc).replace(tzinfo=None),returnable=True))
        db.commit()
    print("已补充演示明细；签收时间为初始化时刻，不代表真实订单。")
