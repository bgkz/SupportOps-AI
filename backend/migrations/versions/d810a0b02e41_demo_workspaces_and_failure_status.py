"""Isolate demo visitors and expose processing failures."""
from alembic import op
import sqlalchemy as sa

revision = "d810a0b02e41"
down_revision = "c016c4a5fc15"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("demo_workspace_id", sa.Uuid(), nullable=True))
    op.create_index("ix_users_demo_workspace_id", "users", ["demo_workspace_id"])
    op.add_column("tickets", sa.Column("submitted_order_number", sa.String(10), nullable=True))
    op.execute("UPDATE tickets SET submitted_order_number = order_number")
    op.drop_constraint("orders_order_number_key", "orders", type_="unique")
    op.create_unique_constraint("uq_orders_user_number", "orders", ["user_id", "order_number"])
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE ticketstatus ADD VALUE IF NOT EXISTS 'FAILED'")


def downgrade() -> None:
    # Refuse to silently discard demo orders to restore global uniqueness.
    op.create_unique_constraint("orders_order_number_key", "orders", ["order_number"])
    op.drop_constraint("uq_orders_user_number", "orders", type_="unique")
    op.drop_index("ix_users_demo_workspace_id", table_name="users")
    op.drop_column("users", "demo_workspace_id")
    op.drop_column("tickets", "submitted_order_number")
    # PostgreSQL enum labels are intentionally retained on downgrade.
