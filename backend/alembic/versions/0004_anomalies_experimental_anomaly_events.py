"""experimental anomaly events."""

import sqlalchemy as sa

from alembic import op

revision = "0004_anomalies"
down_revision = "0003_incidents"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "anomaly_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("resource_id", sa.Integer(), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("score", sa.Double(), nullable=False),
        sa.Column("threshold", sa.Double(), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["resource_id"],
            ["monitored_resources.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_anomaly_events_resource_id"),
        "anomaly_events",
        ["resource_id"],
        unique=False,
    )


def downgrade():
    op.drop_index(op.f("ix_anomaly_events_resource_id"), table_name="anomaly_events")
    op.drop_table("anomaly_events")
