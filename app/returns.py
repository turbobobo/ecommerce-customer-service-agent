import hashlib
import json
from uuid import uuid4
from datetime import datetime, timezone, timedelta
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from .database import SessionLocal, Order, OrderLine, ReturnRequest, Audit
from .security import current_user
from .operations import staff, Review
router=APIRouter()
class ReturnInput(BaseModel):
    line_id: str = Field(min_length=1,max_length=64)
    quantity: int = Field(ge=1,le=100)
    reason: str = Field(min_length=1,max_length=1000)
    confirmed: Literal[True]
    request_key: str = Field(min_length=8,max_length=64)
@router.get("/order-lines")
def lines(user=Depends(current_user)):
    with SessionLocal() as db:
        return [{"id":x.id,"order_id":x.order_id,"name":x.name,"quantity":x.quantity,"available":x.quantity-x.reserved,"price_cents":x.price_cents,"received_at":x.received_at,"returnable":x.returnable} for x in db.scalars(select(OrderLine).join(Order).where(Order.user_id==user.id))]
def replay(item,digest):
    if item.payload_hash!=digest: raise HTTPException(409,"幂等键已用于不同申请内容")
    return {"id":item.id,"status":item.status}
@router.post("/returns")
def apply(req:ReturnInput,user=Depends(current_user)):
    payload=req.model_dump(exclude={"request_key"})
    digest=hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    with SessionLocal() as db:
        existing=db.scalar(select(ReturnRequest).where(ReturnRequest.user_id==user.id,ReturnRequest.request_key==req.request_key))
        if existing: return replay(existing,digest)
        line=db.scalar(select(OrderLine).join(Order).where(OrderLine.id==req.line_id,Order.user_id==user.id))
        if not line: raise HTTPException(404,"订单明细不可访问")
        now=datetime.now(timezone.utc).replace(tzinfo=None)
        if not line.returnable or not line.received_at or not timedelta(0)<=now-line.received_at<=timedelta(days=7):
            raise HTTPException(409,"不满足演示七日无理由条件，请提交人工工单核实其他售后权利")
        result=db.execute(update(OrderLine).where(OrderLine.id==line.id,OrderLine.reserved+req.quantity<=OrderLine.quantity).values(reserved=OrderLine.reserved+req.quantity))
        if result.rowcount!=1:
            db.rollback()
            existing=db.scalar(select(ReturnRequest).where(ReturnRequest.user_id==user.id,ReturnRequest.request_key==req.request_key))
            if existing: return replay(existing,digest)
            raise HTTPException(409,"可申请数量不足")
        item=ReturnRequest(id=uuid4().hex,user_id=user.id,line_id=line.id,request_key=req.request_key,payload_hash=digest,quantity=req.quantity,reason=req.reason)
        db.add(item)
        try: db.commit()
        except IntegrityError:
            db.rollback()
            existing=db.scalar(select(ReturnRequest).where(ReturnRequest.user_id==user.id,ReturnRequest.request_key==req.request_key))
            if not existing: raise HTTPException(409,"申请冲突，请使用原幂等键重试")
            return replay(existing,digest)
        return {"id":item.id,"status":item.status}
@router.get("/returns")
def mine(user=Depends(current_user)):
    with SessionLocal() as db:
        return [{"id":x.id,"line_id":x.line_id,"quantity":x.quantity,"reason":x.reason,"status":x.status,"reply":x.reply} for x in db.scalars(select(ReturnRequest).where(ReturnRequest.user_id==user.id))]
@router.get("/staff/returns")
def pending(user=Depends(staff)):
    with SessionLocal() as db:
        return [{"id":x.id,"line_id":x.line_id,"quantity":x.quantity,"reason":x.reason} for x in db.scalars(select(ReturnRequest).where(ReturnRequest.status=="pending").limit(100))]
@router.post("/staff/returns/{rid}/review")
def review(rid:str,req:Review,user=Depends(staff)):
    with SessionLocal() as db:
        result=db.execute(update(ReturnRequest).where(ReturnRequest.id==rid,ReturnRequest.status=="pending").values(status=req.decision,reply=req.reply))
        if result.rowcount!=1: raise HTTPException(409,"已审核或不存在")
        item=db.get(ReturnRequest,rid)
        if req.decision=="rejected":
            db.execute(update(OrderLine).where(OrderLine.id==item.line_id).values(reserved=OrderLine.reserved-item.quantity))
        db.add(Audit(user_id=user.id,action="return_"+req.decision,target=rid));db.commit()
    return {"ok":True}
