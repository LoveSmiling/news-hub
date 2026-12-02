"""Track the article text used to generate a summary."""

import sqlalchemy as sa
from alembic import op

revision = "010"
down_revision = "009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("hot_items", sa.Column("summary_content_hash", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("hot_items", "summary_content_hash")
