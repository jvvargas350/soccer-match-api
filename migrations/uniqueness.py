"""Check full index coverage using database catalogs, including UNIQUE constraints."""

import sqlalchemy as sa


def full_indexes(inspector: sa.Inspector, table: str, *, unique: bool) -> dict[str, str]:
    """Return usable single-key indexes by name, excluding expression keys."""
    dialect = inspector.bind.dialect.name
    if dialect == 'sqlite':
        # Reflection can silently lose a predicate written as ')WHERE ...'.
        sql = """
            SELECT i.name, k.name
            FROM pragma_index_list(:table) AS i
            JOIN pragma_index_info(i.name) AS k
            WHERE i."unique" = :unique AND i.partial = 0
            GROUP BY i.name HAVING count(*) = 1 AND k.name IS NOT NULL
        """
    elif dialect == 'postgresql':
        sql = """
            SELECT idx.relname, a.attname
            FROM pg_catalog.pg_index AS i
            JOIN pg_catalog.pg_class AS idx ON idx.oid = i.indexrelid
            JOIN pg_catalog.pg_attribute AS a
              ON a.attrelid = i.indrelid AND a.attnum = i.indkey[0]
            WHERE i.indrelid = pg_catalog.to_regclass(:table)
              AND i.indisunique = :unique AND i.indisvalid AND i.indisready
              AND i.indpred IS NULL AND i.indnkeyatts = 1
        """
    else:
        return {}
    return dict(inspector.bind.execute(
        sa.text(sql), {'table': table, 'unique': unique}
    ).tuples().all())


def has_full_unique(inspector: sa.Inspector, table: str, column: str) -> bool:
    return column in full_indexes(inspector, table, unique=True).values()
