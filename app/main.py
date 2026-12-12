import hashlib
import json
import logging
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4
from fastapi import FastAPI, HTTPException, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, delete, update
from sqlalchemy.exc import IntegrityError
from .config import settings
from .database import init_db, SessionLocal, User, Order, Conversation, Message, Ticket, Audit
from .security import current_user, password_hash, verify_password, issue_token, LoginToken
from .agent import answer

@asynccontextmanager
async def lifespan(app):
    init_db()
    yield
app = FastAPI(title="电商客服业务试点", lifespan=lifespan)

# 单进程限流；多实例部署需替换为 Redis 或网关限流。
lock = threading.Lock()
events = defaultdict(deque)
def throttle(key, maximum):
    with lock:
        now = time.monotonic()
        for old_key in list(events):
            if not events[old_key] or events[old_key][-1] < now - 60:
                del events[old_key]
        queue = events[key]
        while queue and queue[0] < now - 60:
            queue.popleft()
        if len(queue) >= maximum:
            raise HTTPException(429, "操作过于频繁，请稍后再试")
        queue.append(now)

class Credentials(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9_]{3,40}$")
    password: str = Field(min_length=8, max_length=128)
class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
class TicketRequest(BaseModel):
    summary: str = Field(min_length=1, max_length=1000)

def owned(db, sid, user):
    conv = db.get(Conversation, sid)
    if not conv or conv.user_id != user.id:
        raise HTTPException(404, "会话不存在")
    return conv

@app.get("/health")
def health():
    return {"status": "ok", "configured": bool(settings.deepseek_api_key)}

@app.post("/auth/register", status_code=201)
def register(req: Credentials, request: Request):
    throttle("auth:" + request.client.host, 10)
    with SessionLocal() as db:
        user = User(username=req.username, password=password_hash(req.password))
        db.add(user)
        try:
            db.flush()
            # 账号专属演示订单，绝不查询或共享其他用户订单。
            db.add(Order(id=f"DEMO{user.id:06d}", user_id=user.id, status="演示订单：已发货，预计三天内送达"))
            token = issue_token(db, user.id)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "用户名已存在")
    return {"token": token, "username": user.username}

@app.post("/auth/login")
def login(req: Credentials, request: Request):
    throttle("auth:" + request.client.host, 10)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == req.username))
        if not user or not verify_password(req.password, user.password):
            raise HTTPException(401, "用户名或密码错误")
        token = issue_token(db, user.id)
        db.commit()
        return {"token": token, "username": user.username}

@app.post("/auth/logout")
def logout(request: Request, user=Depends(current_user)):
    raw = request.headers["authorization"].split()[1]
    with SessionLocal() as db:
        token = db.get(LoginToken, hashlib.sha256(raw.encode()).hexdigest())
        if token:
            db.delete(token)
            db.commit()
    return {"ok": True}

@app.get("/orders")
def orders(user=Depends(current_user)):
    with SessionLocal() as db:
        return [{"id": o.id, "status": o.status} for o in db.scalars(select(Order).where(Order.user_id == user.id))]

@app.post("/sessions", status_code=201)
def create_session(user=Depends(current_user)):
    throttle(f"session:{user.id}", 20)
    with SessionLocal() as db:
        conv = Conversation(id=uuid4().hex, user_id=user.id)
        db.add(conv)
        db.commit()
        return {"session_id": conv.id}

@app.get("/sessions")
def sessions(user=Depends(current_user)):
    with SessionLocal() as db:
        return [{"session_id": c.id, "title": c.title, "status": c.status}
                for c in db.scalars(select(Conversation).where(Conversation.user_id == user.id,
                                        select(Message.id).where(Message.session_id == Conversation.id).exists())
                                    .order_by(Conversation.updated_at.desc()).limit(100))]

@app.get("/sessions/{sid}/messages")
def messages(sid: str, before: int | None = None, user=Depends(current_user)):
    with SessionLocal() as db:
        owned(db, sid, user)
        query = select(Message).where(Message.session_id == sid)
        if before is not None:
            query = query.where(Message.id < before)
        rows = list(db.scalars(query.order_by(Message.id.desc()).limit(100)))[::-1]
        return [{"id": m.id, "role": m.role, "content": m.content, "sources": json.loads(m.sources)} for m in rows]

@app.post("/sessions/{sid}/tickets", status_code=201)
def handoff(sid: str, req: TicketRequest, user=Depends(current_user)):
    with SessionLocal() as db:
        conv = owned(db, sid, user)
        # 同一会话仅一个工单，重复点击不会重复创建。
        existing = db.scalar(select(Ticket).where(Ticket.session_id == sid))
        if existing:
            return {"ticket_id": existing.id, "status": existing.status}
        rows = db.scalars(select(Message).where(Message.session_id == sid).order_by(Message.id)).all()
        ticket = Ticket(id=uuid4().hex, session_id=sid, user_id=user.id, summary=req.summary,
                        transcript=json.dumps([{ "role": m.role, "content": m.content} for m in rows], ensure_ascii=False))
        db.add(ticket)
        conv.status = "handoff"
        db.add(Audit(user_id=user.id, action="create_ticket", target=ticket.id))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            ticket = db.scalar(select(Ticket).where(Ticket.session_id == sid))
            if not ticket:
                raise HTTPException(409, "工单创建冲突，请重试")
        return {"ticket_id": ticket.id, "status": ticket.status}

@app.get("/tickets")
def tickets(user=Depends(current_user)):
    with SessionLocal() as db:
        return [{"id": t.id, "summary": t.summary, "status": t.status} for t in
                db.scalars(select(Ticket).where(Ticket.user_id == user.id).order_by(Ticket.created_at.desc()).limit(100))]

@app.post("/chat")
def chat(req: ChatRequest, user=Depends(current_user)):
    throttle(f"chat:{user.id}", 10)
    with SessionLocal() as db:
        conv = owned(db, req.session_id, user)
        if conv.status != "active":
            raise HTTPException(409, "该会话已提交人工工单，机器人暂停回复，请新建会话")
        if not settings.deepseek_api_key:
            raise HTTPException(503, "请填写 DEEPSEEK_API_KEY 并重启后端；仍可提交人工工单")
        history = list(db.scalars(select(Message).where(Message.session_id == req.session_id).order_by(Message.id.desc()).limit(12)))[::-1]
        try:
            text, sources = answer(req.message, history, user.id)
        except Exception as exc:
            # 不输出模型请求原文、密钥和用户资料。
            logging.warning("model_failed user_id=%s type=%s", user.id, type(exc).__name__)
            raise HTTPException(502, "模型或知识检索服务暂不可用，请检查聊天与Embedding配置，或提交人工工单")
        # 模型等待期间如果发生人工接管，丢弃机器人输出。
        result = db.execute(update(Conversation).where(Conversation.id == conv.id, Conversation.status == "active").values(updated_at=datetime.now(timezone.utc).replace(tzinfo=None)))
        if result.rowcount != 1:
            raise HTTPException(409, "会话已转人工，机器人回复已停止")
        db.add_all([Message(session_id=conv.id, role="user", content=req.message),
                    Message(session_id=conv.id, role="assistant", content=text, sources=json.dumps(sources, ensure_ascii=False))])
        if conv.title == "新会话":
            conv.title = req.message[:40]
        conv.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.add(Audit(user_id=user.id, action="chat_completed", target=conv.id))
        db.commit()
        return {"answer": text, "session_id": conv.id, "sources": sources}


@app.delete("/sessions/{sid}")
def delete_session(sid: str, user=Depends(current_user)):
    """校验归属后在一个事务中删除会话及关联记录。"""
    with SessionLocal() as db:
        conv = owned(db, sid, user)
        from .database import TicketOwner
        db.execute(delete(TicketOwner).where(TicketOwner.ticket_id.in_(select(Ticket.id).where(Ticket.session_id == sid))))
        db.execute(delete(Ticket).where(Ticket.session_id == sid))
        db.execute(delete(Message).where(Message.session_id == sid))
        db.delete(conv)
        db.add(Audit(user_id=user.id, action="delete_session", target=sid))
        db.commit()
    return {"ok": True}

from .operations import router
app.include_router(router)

from .returns import router as returns_router
app.include_router(returns_router)
