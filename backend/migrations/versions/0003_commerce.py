"""Cart constraints, preview fingerprints and restart-safe simulated orders."""

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing carts have no extra restrictions. Legacy previews fail closed
    # because they lack a snapshot digest. Never recreate populated tables.
    op.add_column("carts", sa.Column("restrictions", sa.JSON()))
    op.add_column("order_confirmations", sa.Column("snapshot_digest", sa.String(64)))
    op.add_column("orders", sa.Column("stage_seconds", sa.Integer()))
    op.add_column("orders", sa.Column("status_changed_at", sa.DateTime(timezone=True)))
    op.add_column("orders", sa.Column("delivery_estimate", sa.JSON()))


def downgrade() -> None:
    op.drop_column("orders", "delivery_estimate")
    op.drop_column("orders", "status_changed_at")
    op.drop_column("orders", "stage_seconds")
    op.drop_column("order_confirmations", "snapshot_digest")
    op.drop_column("carts", "restrictions")
