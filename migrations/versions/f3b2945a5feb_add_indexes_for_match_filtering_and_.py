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

from migrations.uniqueness import full_indexes, has_full_unique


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


_MIN_LENGTHS = {
    'name': 100, 'league_type': 50, 'logo': 500, 'country': 100,
    'country_code': 20, 'flag': 500, 'code': 10, 'status': 100,
    'venue': 200, 'city': 100, 'referee': 200,
}


def validate_schema(connection: sa.Connection) -> None:
    """Fail loudly instead of certifying a drifted adopted schema as head.

    The existence guards in this chain check names only; without this
    check a partially-wrong pre-existing schema would be stamped at head.
    """
    inspector = sa.inspect(connection)
    postgres = connection.dialect.name == "postgresql"
    problems = []
    tables = set(inspector.get_table_names())
    for table, columns in _EXPECTED_COLUMNS.items():
        if table not in tables:
            problems.append(f'missing table {table}')
            continue
        present = {c['name']: c for c in inspector.get_columns(table)}
        for missing in sorted(columns - present.keys()):
            problems.append(f'missing column {table}.{missing}')
        if inspector.get_pk_constraint(table)['constrained_columns'] != ['id']:
            problems.append(f'expected primary key on {table}.id')
        elif connection.dialect.name == 'sqlite':
            # A rowid alias has exactly type INTEGER and no separate PK index.
            # A PK index also catches inline PRIMARY KEY DESC and WITHOUT ROWID.
            alias = connection.scalar(sa.text("""
                SELECT upper(type) = 'INTEGER' AND NOT EXISTS (
                    SELECT 1 FROM pragma_index_list(:tbl, 'main') WHERE origin = 'pk'
                )
                FROM pragma_table_info(:tbl, 'main') WHERE name = 'id'
            """), {'tbl': table})
            if not alias:
                problems.append(f'expected generated primary key for {table}.id (INTEGER PRIMARY KEY rowid alias)')
        for name, column in present.items():
            if name not in columns:
                continue
            family = sa.String
            if name == 'id' or name.endswith('_id') or name in {'founded', 'home_score', 'away_score'}:
                family = sa.Integer
            elif name in {'kickoff', 'created_at'}:
                family = sa.DateTime
            elif name == 'national':
                family = sa.Boolean
            if not isinstance(column['type'], family):
                problems.append(f'wrong type for {table}.{name}')
            elif postgres and family is sa.DateTime and not column['type'].timezone:
                problems.append(f'expected timestamp with time zone for {table}.{name}')
            elif family is sa.String:
                size = column['type'].length
                if size is not None and size < _MIN_LENGTHS[name]:
                    problems.append(f'undersized string for {table}.{name}')
            if postgres and name == 'id' and column.get('identity') is None:
                expected = connection.scalar(sa.text("""
                    SELECT format('nextval(%L::regclass)', pg_get_serial_sequence(:tbl, 'id')::regclass)
                """), {'tbl': table})
                if column.get('default') != expected:
                    problems.append(f'expected generated primary key for {table}.id')
            nullable = name in {
                'logo', 'country_code', 'flag', 'code', 'founded', 'league_id',
                'home_team_id', 'away_team_id', 'home_score', 'away_score',
                'venue', 'city', 'referee',
            }
            # SQLite may reflect INTEGER PRIMARY KEY as nullable.
            if name == 'id' and inspector.bind.dialect.name == 'sqlite':
                continue
            if column['nullable'] != nullable:
                problems.append(f'wrong nullability for {table}.{name}')
            if name == 'created_at':
                default = (column.get('default') or '').strip().lower()
                while default.startswith('(') and default.endswith(')'):
                    default = default[1:-1].strip()
                allowed = {'current_timestamp'}
                if postgres:
                    allowed.update({'now()', 'transaction_timestamp()'})
                if not default:
                    problems.append('missing server default for matches.created_at')
                elif default not in allowed:
                    problems.append('expected current timestamp default for matches.created_at')
    if 'matches' in tables:
        foreign_keys = inspector.get_foreign_keys('matches')
        for source, target in (('league_id', 'leagues'), ('home_team_id', 'teams'),
                               ('away_team_id', 'teams')):
            if not any(
                fk['constrained_columns'] == [source]
                and fk['referred_table'] == target
                and fk['referred_columns'] == ['id']
                and fk['referred_schema'] in (None, inspector.default_schema_name)
                for fk in foreign_keys
            ):
                problems.append(f'expected matches.{source} to reference {target}.id')

        usable = full_indexes(inspector, 'matches', unique=False)
        indexes = {i['name']: i for i in inspector.get_indexes('matches')}
        for name, columns in _INDEXES:
            index = indexes.get(name)
            if index is None or list(index['column_names']) != columns:
                problems.append(f'index {name} missing or on wrong columns')
            elif index['unique']:
                problems.append(f'index {name} must be non-unique')
            elif usable.get(name) != columns[0]:
                problems.append(f'index {name} must be unconditional, valid and ready')
    for table, column in (('leagues', 'api_league_id'),
                          ('teams', 'api_team_id'),
                          ('matches', 'api_fixture_id')):
        if table not in tables:
            continue
        if not has_full_unique(inspector, table, column):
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
    if not context.is_offline_mode():
        validate_schema(op.get_bind())


def downgrade() -> None:
    """Drop match filtering indexes that exist."""
    existing = _existing_indexes(offline_assume_present=True)
    for name, _columns in reversed(_INDEXES):
        if name in existing:
            op.drop_index(name, table_name='matches')
