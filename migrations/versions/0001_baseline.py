"""可接管已有教学数据库的非破坏性基线。"""
from alembic import op
from sqlalchemy import MetaData
revision = "0001"
down_revision = None

def upgrade():
    from migrations.baseline_schema import Base
    Base.metadata.create_all(op.get_bind(), checkfirst=True)

def downgrade():
    raise RuntimeError("基线禁止自动删除业务数据，请从备份恢复")
