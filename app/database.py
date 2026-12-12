from datetime import datetime, timezone
from sqlalchemy import create_engine, String, Text, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from .config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(engine, expire_on_commit=False)
class Base(DeclarativeBase):
    pass
class User(Base):
    __tablename__ = "app_users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(40), unique=True)
    password: Mapped[str] = mapped_column(String(200))
class LoginToken(Base):
    __tablename__ = "app_tokens"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_users.id"))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
class Conversation(Base):
    __tablename__ = "app_conversations"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_users.id"), index=True)
    title: Mapped[str] = mapped_column(String(80), default="新会话")
    status: Mapped[str] = mapped_column(String(20), default="active")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
class Message(Base):
    __tablename__ = "app_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("app_conversations.id"), index=True)
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    sources: Mapped[str] = mapped_column(Text, default="[]")
class Order(Base):
    __tablename__ = "app_orders"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_users.id"), index=True)
    status: Mapped[str] = mapped_column(String(200))
class Ticket(Base):
    __tablename__ = "app_tickets"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("app_conversations.id"), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_users.id"), index=True)
    summary: Mapped[str] = mapped_column(Text)
    transcript: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
class Audit(Base):
    __tablename__ = "app_audit"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(index=True)
    action: Mapped[str] = mapped_column(String(60))
    target: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

class Staff(Base):
    __tablename__ = "app_staff"
    user_id: Mapped[int] = mapped_column(ForeignKey("app_users.id"), primary_key=True)
class AfterSale(Base):
    __tablename__ = "app_after_sales"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("app_orders.id"), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_users.id"))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    reply: Mapped[str] = mapped_column(Text, default="")

class OrderLine(Base):
    __tablename__ = "app_order_lines"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("app_orders.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    quantity: Mapped[int] = mapped_column()
    reserved: Mapped[int] = mapped_column(default=0)
    price_cents: Mapped[int] = mapped_column()
    received_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    returnable: Mapped[bool] = mapped_column(default=True)
class ReturnRequest(Base):
    __tablename__ = "app_return_requests"
    __table_args__ = (UniqueConstraint("user_id", "request_key"),)
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_users.id"))
    line_id: Mapped[str] = mapped_column(ForeignKey("app_order_lines.id"))
    request_key: Mapped[str] = mapped_column(String(64))
    payload_hash: Mapped[str] = mapped_column(String(64))
    quantity: Mapped[int] = mapped_column()
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    reply: Mapped[str] = mapped_column(Text, default="")
class TicketOwner(Base):
    __tablename__ = "app_ticket_owners"
    ticket_id: Mapped[str] = mapped_column(ForeignKey("app_tickets.id"), primary_key=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("app_users.id"))


def init_db():
    Base.metadata.create_all(engine)
