"""notification delivery and maintenance policy."""

import sqlalchemy as sa

from alembic import op

revision = "0005_alert_delivery"
down_revision = "0004_anomalies"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "alert_policies",
        sa.Column("maintenance_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "alert_policies",
        sa.Column(
            "remote_minimum",
            sa.String(length=16),
            server_default="WARNING",
            nullable=False,
        ),
    )
    op.add_column(
        "notification_history",
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "notification_history",
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        op.f("ix_notification_history_next_attempt_at"),
        "notification_history",
        ["next_attempt_at"],
        unique=False,
    )


def downgrade():
    op.drop_index(
        op.f("ix_notification_history_next_attempt_at"),
        table_name="notification_history",
    )
    op.drop_column("notification_history", "next_attempt_at")
    op.drop_column("notification_history", "attempts")
    op.drop_column("alert_policies", "remote_minimum")
    op.drop_column("alert_policies", "maintenance_until")
