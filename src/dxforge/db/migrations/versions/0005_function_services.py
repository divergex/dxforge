"""ports, volumes and mesh registration for docker services

Create Date: 2026-12-20

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("functions", sa.Column("ports", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("functions", sa.Column("volumes", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("functions", sa.Column("mesh", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("functions", "mesh")
    op.drop_column("functions", "volumes")
    op.drop_column("functions", "ports")
