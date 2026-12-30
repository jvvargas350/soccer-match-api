"""initial schema

Revision ID: 1793f2b271e7
Revises:
Create Date: 2026-10-04 16:39:58.985916

Repaired for issue #3: this revision originally had an empty upgrade(), so a
fresh database could never reach head (later revisions alter ``matches``,
which nothing created). It now creates the schema as it existed at this
point in history -- before ``matches.created_at``
(7e4e95f8fce2) and before the match filtering indexes (f3b2945a5feb).

Table creation is guarded by existence checks so adopting a database whose
tables were created outside Alembic (for example via SQLAlchemy
``create_all``) does not crash or lose data. The documented adoption
procedure is still to verify the schema and ``alembic stamp`` the matching
revision; the guards are a safety net, not a schema reconciliation tool.
"""
from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa

from migrations.uniqueness import has_full_unique


# revision identifiers, used by Alembic.
revision: str = '1793f2b271e7'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _existing_tables(*, offline_assume_present: bool = False) -> set[str]:
    if context.is_offline_mode():
        # Offline upgrade SQL assumes a fresh database; offline downgrade
        # SQL must assume the objects exist or it would emit no DDL.
        return {'leagues', 'teams', 'matches'} if offline_assume_present else set()
    return set(sa.inspect(op.get_bind()).get_table_names())


def _ensure_api_index(table: str, column: str) -> None:
    name = f'ix_{table}_{column}'
    if context.is_offline_mode():
        op.create_index(name, table, [column], unique=True)
        return
    inspector = sa.inspect(op.get_bind())
    if has_full_unique(inspector, table, column):
        return
    if name not in {i['name'] for i in inspector.get_indexes(table)}:
        op.create_index(name, table, [column], unique=True)


def upgrade() -> None:
    """Create leagues, teams and matches (pre-created_at schema)."""
    existing = _existing_tables()

    if 'leagues' not in existing:
        op.create_table(
            'leagues',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('api_league_id', sa.Integer(), nullable=False),
            sa.Column('name', sa.String(length=100), nullable=False),
            sa.Column('league_type', sa.String(length=50), nullable=False),
            sa.Column('logo', sa.String(length=500), nullable=True),
            sa.Column('country', sa.String(length=100), nullable=False),
            sa.Column('country_code', sa.String(length=20), nullable=True),
            sa.Column('flag', sa.String(length=500), nullable=True),
            sa.PrimaryKeyConstraint('id'),
        )

    _ensure_api_index('leagues', 'api_league_id')

    if 'teams' not in existing:
        op.create_table(
            'teams',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('api_team_id', sa.Integer(), nullable=False),
            sa.Column('name', sa.String(length=100), nullable=False),
            sa.Column('code', sa.String(length=10), nullable=True),
            sa.Column('country', sa.String(length=100), nullable=False),
            sa.Column('founded', sa.Integer(), nullable=True),
            sa.Column('national', sa.Boolean(), nullable=False),
            sa.Column('logo', sa.String(length=500), nullable=True),
            sa.PrimaryKeyConstraint('id'),
        )

    _ensure_api_index('teams', 'api_team_id')

    if 'matches' not in existing:
        op.create_table(
            'matches',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('api_fixture_id', sa.Integer(), nullable=False),
            sa.Column('league_id', sa.Integer(), nullable=True),
            sa.Column('home_team_id', sa.Integer(), nullable=True),
            sa.Column('away_team_id', sa.Integer(), nullable=True),
            sa.Column('kickoff', sa.DateTime(timezone=True), nullable=False),
            sa.Column('status', sa.String(length=100), nullable=False),
            sa.Column('home_score', sa.Integer(), nullable=True),
            sa.Column('away_score', sa.Integer(), nullable=True),
            sa.Column('venue', sa.String(length=200), nullable=True),
            sa.Column('city', sa.String(length=100), nullable=True),
            sa.Column('referee', sa.String(length=200), nullable=True),
            sa.ForeignKeyConstraint(['away_team_id'], ['teams.id']),
            sa.ForeignKeyConstraint(['home_team_id'], ['teams.id']),
            sa.ForeignKeyConstraint(['league_id'], ['leagues.id']),
            sa.PrimaryKeyConstraint('id'),
        )
    _ensure_api_index('matches', 'api_fixture_id')


def downgrade() -> None:
    """Drop the initial tables in FK-safe order.

    This is the explicit destructive path: it removes the tables and their
    data. Back up first. Existence checks keep a partial schema from
    crashing the downgrade.
    """
    existing = _existing_tables(offline_assume_present=True)
    for table in ('matches', 'teams', 'leagues'):
        if table in existing:
            op.drop_table(table)

