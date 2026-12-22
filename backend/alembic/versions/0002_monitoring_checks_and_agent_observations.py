"""checks and agent observations."""

import sqlalchemy as sa

from alembic import op

revision = "0002_monitoring"
down_revision = "0001_registry"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "agent_registrations",
        sa.Column("resource_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(
            ["resource_id"],
            ["monitored_resources.id"],
        ),
        sa.PrimaryKeyConstraint("resource_id"),
    )
    op.create_table(
        "health_check_results",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("resource_id", sa.Integer(), nullable=False),
        sa.Column("job_key", sa.String(length=64), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("healthy", sa.Boolean(), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Double(), nullable=False),
        sa.Column("certificate_days", sa.Double(), nullable=True),
        sa.Column("reason", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(
            ["resource_id"],
            ["monitored_resources.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_key"),
    )
    op.create_index(
        op.f("ix_health_check_results_checked_at"),
        "health_check_results",
        ["checked_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_health_check_results_resource_id"),
        "health_check_results",
        ["resource_id"],
        unique=False,
    )
    op.create_table(
        "latest_observations",
        sa.Column("resource_id", sa.Integer(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("metrics", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["resource_id"],
            ["monitored_resources.id"],
        ),
        sa.PrimaryKeyConstraint("resource_id"),
    )


def downgrade():
    op.drop_table("latest_observations")
    op.drop_index(
        op.f("ix_health_check_results_resource_id"), table_name="health_check_results"
    )
    op.drop_index(
        op.f("ix_health_check_results_checked_at"), table_name="health_check_results"
    )
    op.drop_table("health_check_results")
    op.drop_table("agent_registrations")
