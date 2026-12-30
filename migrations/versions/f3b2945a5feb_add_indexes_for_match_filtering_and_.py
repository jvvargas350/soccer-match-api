"""Add indexes for match filtering and sorting

Revision ID: f3b2945a5feb
Revises: 7e4e95f8fce2
Create Date: 2026-10-11 14:48:17.782124

Guarded for issue #3: adopting a database that already has some or all of
these indexes (created outside Alembic) must not crash, and repeated
upgrades must not create duplicate objects.
"""
from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f3b2945a5feb'
down_revision: Union[str, Sequence[str], None] = '7e4e95f8fce2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_INDEXES = (
    ('ix_matches_away_team_id', ['away_team_id']),
    ('ix_matches_created_at', ['created_at']),
    ('ix_matches_home_team_id', ['home_team_id']),
    ('ix_matches_kickoff', ['kickoff']),
    ('ix_matches_league_id', ['league_id']),
    ('ix_matches_status', ['status']),
)


def _existing_indexes(*, offline_assume_present: bool = False) -> set[str]:
    if context.is_offline_mode():
        return {name for name, _ in _INDEXES} if offline_assume_present else set()
    inspector = sa.inspect(op.get_bind())
    if 'matches' not in inspector.get_table_names():
        return set()
    return {
        index['name']
        for index in inspector.get_indexes('matches')
        if index['name'] is not None
    }


_EXPECTED_COLUMNS = {
    'leagues': {'id', 'api_league_id', 'name', 'league_type', 'logo',
                'country', 'country_code', 'flag'},
    'teams': {'id', 'api_team_id', 'name', 'code', 'country', 'founded',
              'national', 'logo'},
    'matches': {'id', 'api_fixture_id', 'league_id', 'home_team_id',
                'away_team_id', 'kickoff', 'status', 'home_score',
                'away_score', 'venue', 'city', 'referee', 'created_at'},
}


def _validate_head_schema() -> None:
    """Fail loudly instead of certifying a drifted adopted schema as head.

    The existence guards in this chain check names only; without this
    check a partially-wrong pre-existing schema would be stamped at head.
    """
    if context.is_offline_mode():
        return
    inspector = sa.inspect(op.get_bind())
    problems = []
    tables = set(inspector.get_table_names())
    for table, columns in _EXPECTED_COLUMNS.items():
        if table not in tables:
            problems.append(f'missing table {table}')
            continue
        present = {c['name'] for c in inspector.get_columns(table)}
        for missing in sorted(columns - present):
            problems.append(f'missing column {table}.{missing}')
    if 'matches' in tables:
        indexes = {i['name']: i for i in inspector.get_indexes('matches')}
        for name, columns in _INDEXES:
            index = indexes.get(name)
            if index is None or list(index['column_names']) != columns:
                problems.append(f'index {name} missing or on wrong columns')
    for table, column in (('leagues', 'api_league_id'),
                          ('teams', 'api_team_id'),
                          ('matches', 'api_fixture_id')):
        if table not in tables:
            continue
        unique_ok = any(
            i['unique'] and list(i['column_names']) == [column]
            for i in inspector.get_indexes(table)
        ) or any(
            list(c['column_names']) == [column]
            for c in inspector.get_unique_constraints(table)
        )
        if not unique_ok:
            problems.append(f'no unique enforcement on {table}.{column}')
    if problems:
        raise RuntimeError(
            'Schema does not match the expected head schema; refusing to '
            'stamp this revision. Fix the schema or stamp the revision '
            'that actually matches. Problems: ' + '; '.join(problems)
        )


def upgrade() -> None:
    """Create match filtering indexes that do not already exist."""
    existing = _existing_indexes()
    for name, columns in _INDEXES:
        if name not in existing:
            op.create_index(name, 'matches', columns, unique=False)
    _validate_head_schema()


def downgrade() -> None:
    """Drop match filtering indexes that exist."""
    existing = _existing_indexes(offline_assume_present=True)
    for name, _columns in reversed(_INDEXES):
        if name in existing:
            op.drop_index(name, table_name='matches')
