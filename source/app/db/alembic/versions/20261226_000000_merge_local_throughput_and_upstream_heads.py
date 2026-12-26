"""Merge the deployed local throughput-index revision with upstream Alembic."""

revision = "20261226_000000_merge_local_throughput_and_upstream_heads"
down_revision = (
    "20261221_000000_merge_pool_share_and_main_heads",
    "20261008_000000_add_throughput_covering_index",
)
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
