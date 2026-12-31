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


def _guard_sqlite_rebuild(bind: sa.Connection) -> None:
    # sqlite3 legacy transaction mode does not start a transaction for DDL.
    if not bind.connection.driver_connection.in_transaction:
        bind.exec_driver_sql('BEGIN')
    for schema in ('main', 'temp'):
        objects = bind.exec_driver_sql(f"""
            SELECT name FROM {schema}.sqlite_schema
            WHERE name = '_alembic_tmp_matches' COLLATE NOCASE
               OR (type = 'trigger' AND tbl_name = 'matches' COLLATE NOCASE)
        """).scalars().all()
        if objects:
            raise RuntimeError(f'Refusing SQLite matches rebuild. Review existing objects {objects}')
    # Reflection omits expression indexes and can lose ordering, collations
    # or predicates. Check the actual key terms, excluding auxiliary rowids.
    reflected = {i['name'] for i in sa.inspect(bind).get_indexes('matches')}
    indexes = bind.exec_driver_sql("""
        SELECT i.name, i.origin, max(
            i.partial OR k.cid < 0 OR k.desc OR k.coll != 'BINARY' COLLATE NOCASE
        ) AS unsafe
        FROM pragma_index_list('matches', 'main') AS i
        JOIN pragma_index_xinfo(i.name, 'main') AS k
        WHERE k.key = 1
        GROUP BY i.name, i.origin
        ORDER BY i.name
    """)
    unsupported = [
        name for name, origin, unsafe in indexes
        if unsafe or (origin == 'c' and name not in reflected)
    ]
    if unsupported:
        raise RuntimeError(f'Refusing SQLite matches rebuild. Cannot preserve indexes {unsupported}')
    dependent = bind.exec_driver_sql("""
        SELECT s.name FROM main.sqlite_schema AS s
        JOIN pragma_foreign_key_list(s.name, 'main') AS fk
        WHERE s.type = 'table' AND fk."table" = 'matches' COLLATE NOCASE
        LIMIT 1
    """).scalar()
    if dependent is not None:
        raise RuntimeError(f'Refusing SQLite matches rebuild. Foreign key from {dependent} references matches')


def upgrade() -> None:
    """Add matches.created_at unless it already exists."""
    if not context.is_offline_mode():
        # The original empty revision could already be stamped. Replay its
        # guarded DDL without changing version history or duplicating offline SQL.
        initial = context.get_context().script.get_revision(down_revision)
        initial.module.upgrade()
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
        _guard_sqlite_rebuild(op.get_bind())
        with op.batch_alter_table('matches') as batch_op:
            batch_op.add_column(column)
    else:
        op.add_column('matches', column)


def downgrade() -> None:
    """Drop matches.created_at if present (explicit destructive path)."""
    if _has_created_at(offline_assume_present=True):
        op.drop_column('matches', 'created_at')
