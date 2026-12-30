"""add created_at to matches

Revision ID: 7e4e95f8fce2
Revises: 1793f2b271e7
Create Date: 2026-10-04 20:15:01.577047

Guarded for issue #3: adopting a database whose schema already includes
``created_at`` (created outside Alembic) must not crash or lose data, and
the server default is dialect-appropriate (``now()`` on PostgreSQL,
``CURRENT_TIMESTAMP`` on SQLite, matching ``func.now()`` in the model).
"""
from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7e4e95f8fce2'
down_revision: Union[str, Sequence[str], None] = '1793f2b271e7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_created_at(*, offline_assume_present: bool = False) -> bool:
    if context.is_offline_mode():
        return offline_assume_present
    inspector = sa.inspect(op.get_bind())
    if 'matches' not in inspector.get_table_names():
        return False
    return any(
        column['name'] == 'created_at'
        for column in inspector.get_columns('matches')
    )


def upgrade() -> None:
    """Add matches.created_at unless it already exists."""
    if _has_created_at():
        return
    is_sqlite = op.get_bind().dialect.name == 'sqlite'
    # func.now() in the model compiles to now() on PostgreSQL and
    # CURRENT_TIMESTAMP on SQLite; mirror that here.
    column = sa.Column(
        'created_at',
        sa.DateTime(timezone=True),
        server_default=sa.text(
            'CURRENT_TIMESTAMP' if is_sqlite else 'now()'
        ),
        nullable=False,
    )
    if is_sqlite and not context.is_offline_mode():
        # SQLite cannot ADD COLUMN with a non-constant default; batch mode
        # recreates the table and backfills existing rows.
        with op.batch_alter_table('matches') as batch_op:
            batch_op.add_column(column)
    else:
        op.add_column('matches', column)


def downgrade() -> None:
    """Drop matches.created_at if present (explicit destructive path)."""
    if _has_created_at(offline_assume_present=True):
        op.drop_column('matches', 'created_at')
