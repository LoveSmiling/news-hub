"""Move runtime schema changes to Alembic and record hourly observations."""
from pathlib import Path

from alembic import op
import sqlalchemy as sa
import yaml

revision = "009"
down_revision = "008"
branch_labels = None
depends_on = None


def upgrade():
    fields = {
        "type": ("VARCHAR(20)", "rsshub"),
        "route": ("VARCHAR(200)", ""),
        "url": ("VARCHAR(500)", ""),
        "schedule": ("VARCHAR(50)", "*/10 * * * *"),
        "max_items": ("INTEGER", 30),
    }
    conn = op.get_bind()
    existing = {col["name"] for col in sa.inspect(conn).get_columns("sources")}
    defaults = yaml.safe_load((Path(__file__).resolve().parents[3] / "spiders/sources.yaml").read_text())["sources"]
    for name, (kind, default) in fields.items():
        if name in existing:
            continue
        op.execute(f"ALTER TABLE sources ADD COLUMN {name} {kind} DEFAULT '{default}'")
        for source in defaults:
            conn.execute(sa.text(f"UPDATE sources SET {name}=:value WHERE name=:name"),
                         {"value": source.get(name, default), "name": source["name"]})
    op.execute("ALTER TABLE briefings ADD COLUMN IF NOT EXISTS share_token VARCHAR(32)")
    op.execute("ALTER TABLE briefings ADD COLUMN IF NOT EXISTS share_expires TIMESTAMPTZ")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_briefings_share_token ON briefings (share_token)")
    op.execute("""CREATE TABLE hourly_observations (
        item_id INTEGER REFERENCES hot_items(id) ON DELETE CASCADE,
        hour TIMESTAMPTZ NOT NULL, PRIMARY KEY(hour, item_id))""")
    op.execute("""INSERT INTO hourly_observations SELECT id, date_trunc('hour', collected_at)
                  FROM hot_items""")


def downgrade():
    op.drop_table("hourly_observations")
    # Earlier releases manage source settings and sharing columns at runtime.
    # Keep those columns and their values for compatibility.
