from uuid import uuid4
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from .database import SessionLocal, Staff, AfterSale, Order, Ticket, Message, Audit, TicketOwner
from .security import current_user
router = APIRouter()
def staff(user=Depends(current_user)):
    with SessionLocal() as db:
        if not db.get(Staff,user.id): raise HTTPException(403,"需要客服权限")
    return user
class Apply(BaseModel):
    order_id: str = Field(max_length=64)
    reason: str = Field(min_length=1,max_length=1000)
    confirmed: Literal[True]
class Review(BaseModel):
    decision: Literal["approved","rejected"]
    reply: str = Field(min_length=1,max_length=2000)
class Reply(BaseModel):
    close: bool = False
    reply: str = Field(min_length=1,max_length=2000)
@router.get("/me")
def me(user=Depends(current_user)):
    with SessionLocal() as db: return {"staff":bool(db.get(Staff,user.id))}
@router.post("/after-sales")
def apply(req:Apply,user=Depends(current_user)):
    with SessionLocal() as db:
        order=db.get(Order,req.order_id)
        if not order or order.user_id!=user.id: raise HTTPException(404,"订单不可访问")
        existing=db.scalar(select(AfterSale).where(AfterSale.order_id==req.order_id))
        if existing: return {"id":existing.id,"status":existing.status}
        item=AfterSale(id=uuid4().hex,order_id=req.order_id,user_id=user.id,reason=req.reason)
        db.add(item)
        try: db.commit()
        except IntegrityError:
            db.rollback()
            item=db.scalar(select(AfterSale).where(AfterSale.order_id==req.order_id))
            if not item: raise HTTPException(409,"请重试")
        return {"id":item.id,"status":item.status}
@router.get("/after-sales")
def mine(user=Depends(current_user)):
    with SessionLocal() as db:
        return [{"id":a.id,"order_id":a.order_id,"reason":a.reason,"status":a.status,"reply":a.reply} for a in db.scalars(select(AfterSale).where(AfterSale.user_id==user.id))]
@router.get("/staff/work")
def work(user=Depends(staff)):
    with SessionLocal() as db:
        return {"tickets":[{"id":t.id,"summary":t.summary,"transcript":t.transcript,"messages":[{"role":m.role,"content":m.content} for m in db.scalars(select(Message).where(Message.session_id==t.session_id).order_by(Message.id))]} for t in db.scalars(select(Ticket).where(Ticket.status.in_(["pending","processing","waiting_user"])).limit(100))],"after_sales":[{"id":a.id,"reason":a.reason,"order_id":a.order_id} for a in db.scalars(select(AfterSale).where(AfterSale.status=="pending").limit(100))]}
@router.post("/staff/after-sales/{aid}/review")
def review(aid:str,req:Review,user=Depends(staff)):
    with SessionLocal() as db:
        result=db.execute(update(AfterSale).where(AfterSale.id==aid,AfterSale.status=="pending").values(status=req.decision,reply=req.reply))
        if result.rowcount!=1: raise HTTPException(409,"已处理或不存在")
        db.add(Audit(user_id=user.id,action="review_"+req.decision,target=aid));db.commit()
    return {"ok":True}
@router.post("/staff/tickets/{tid}/claim")
def claim(tid:str,user=Depends(staff)):
    with SessionLocal() as db:
        result=db.execute(update(Ticket).where(Ticket.id==tid,Ticket.status=="pending").values(status="processing"))
        if result.rowcount!=1: raise HTTPException(409,"工单已被接单或不存在")
        owner=db.get(TicketOwner,tid)
        if owner: owner.staff_id=user.id
        else: db.add(TicketOwner(ticket_id=tid,staff_id=user.id))
        db.commit()
    return {"ok":True}
@router.post("/staff/tickets/{tid}/reply")
def reply(tid:str,req:Reply,user=Depends(staff)):
    with SessionLocal() as db:
        owner=db.get(TicketOwner,tid)
        if not owner or owner.staff_id!=user.id: raise HTTPException(403,"请先接单，仅负责人可回复")
        result=db.execute(update(Ticket).where(Ticket.id==tid,Ticket.status.in_(["processing","waiting_user"])).values(status="closed" if req.close else "waiting_user"))
        if result.rowcount!=1: raise HTTPException(409,"工单状态不允许回复")
        ticket=db.get(Ticket,tid)
        db.add(Message(session_id=ticket.session_id,role="assistant",content="人工客服："+req.reply))
        db.add(Audit(user_id=user.id,action="reply_ticket",target=tid));db.commit()
    return {"ok":True}
@router.post("/tickets/{tid}/message")
def user_reply(tid:str,req:Reply,user=Depends(current_user)):
    with SessionLocal() as db:
        result=db.execute(update(Ticket).where(Ticket.id==tid,Ticket.user_id==user.id,Ticket.status=="waiting_user").values(status="processing"))
        if result.rowcount!=1: raise HTTPException(409,"工单当前不接受补充")
        ticket=db.get(Ticket,tid)
        db.add(Message(session_id=ticket.session_id,role="user",content=req.reply));db.commit()
    return {"ok":True}
@router.post("/tickets/{tid}/reopen")
def reopen(tid:str,user=Depends(current_user)):
    with SessionLocal() as db:
        result=db.execute(update(Ticket).where(Ticket.id==tid,Ticket.user_id==user.id,Ticket.status=="closed").values(status="pending"))
        if result.rowcount!=1: raise HTTPException(409,"工单不可重开")
        db.commit()
    return {"ok":True}
