"""function settings, secret names and the manifest captured per version

Create Date: 2026-12-19

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "functions", sa.Column("settings", sa.JSON(), nullable=False, server_default="{}")
    )
    op.add_column(
        "functions", sa.Column("secret_names", sa.JSON(), nullable=False, server_default="[]")
    )
    op.add_column("versions", sa.Column("manifest", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("versions", "manifest")
    op.drop_column("functions", "secret_names")
    op.drop_column("functions", "settings")
