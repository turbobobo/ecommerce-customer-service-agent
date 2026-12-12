from alembic import op
import sqlalchemy as sa
revision="0002"
down_revision="0001"
def upgrade():
    tables=set(sa.inspect(op.get_bind()).get_table_names())
    if "app_order_lines" not in tables:
        op.create_table("app_order_lines",sa.Column("id",sa.String(64),primary_key=True),sa.Column("order_id",sa.String(64),sa.ForeignKey("app_orders.id"),nullable=False),sa.Column("name",sa.String(120),nullable=False),sa.Column("quantity",sa.Integer(),nullable=False),sa.Column("reserved",sa.Integer(),nullable=False),sa.Column("price_cents",sa.Integer(),nullable=False),sa.Column("received_at",sa.DateTime(),nullable=True),sa.Column("returnable",sa.Boolean(),nullable=False))
    if "app_return_requests" not in tables:
        op.create_table("app_return_requests",sa.Column("id",sa.String(64),primary_key=True),sa.Column("user_id",sa.Integer(),sa.ForeignKey("app_users.id"),nullable=False),sa.Column("line_id",sa.String(64),sa.ForeignKey("app_order_lines.id"),nullable=False),sa.Column("request_key",sa.String(64),nullable=False),sa.Column("payload_hash",sa.String(64),nullable=False),sa.Column("quantity",sa.Integer(),nullable=False),sa.Column("reason",sa.Text(),nullable=False),sa.Column("status",sa.String(20),nullable=False),sa.Column("reply",sa.Text(),nullable=False),sa.UniqueConstraint("user_id","request_key"))
    if "app_ticket_owners" not in tables:
        op.create_table("app_ticket_owners",sa.Column("ticket_id",sa.String(64),sa.ForeignKey("app_tickets.id"),primary_key=True),sa.Column("staff_id",sa.Integer(),sa.ForeignKey("app_users.id"),nullable=False))
def downgrade():
    raise RuntimeError("请从备份恢复，禁止自动删除售后记录")
