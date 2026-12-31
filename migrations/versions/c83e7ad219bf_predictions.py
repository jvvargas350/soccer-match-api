"""Store immutable forecasts and their independent grades."""
import sqlalchemy as sa
from alembic import context, op

revision = "c83e7ad219bf"
down_revision = "f3b2945a5feb"
branch_labels = None
depends_on = None

TABLES = ("predictions", "prediction_settlements")


_EXPECTED = {
    "predictions": {"id", "source", "canonical_match_id", "kickoff",
                    "model_name", "model_version", "data_snapshot_batch_id",
                    "contract_version", "prediction_cutoff", "available_at",
                    "prob_home", "prob_draw", "prob_away", "origin",
                    "content_hash", "created_at"},
    "prediction_settlements": {"id", "prediction_id", "outcome",
                               "home_score", "away_score", "log_loss",
                               "brier_score", "graded_at", "content_hash",
                               "created_at"},
}


def _validate_adopted(existing: set) -> None:
    """Refuse to stamp head over a drifted adopted schema."""
    if context.is_offline_mode() or not existing & set(_EXPECTED):
        return
    inspector = sa.inspect(op.get_bind())
    problems = []
    string_cols = {"source", "canonical_match_id", "model_name", "model_version",
                   "data_snapshot_batch_id", "contract_version", "origin",
                   "content_hash", "outcome"}
    time_cols = {"kickoff", "prediction_cutoff", "available_at", "created_at",
                 "graded_at"}
    float_cols = {"prob_home", "prob_draw", "prob_away", "log_loss",
                  "brier_score"}
    check_fragments = {
        "predictions": ("prob_home > 0", "prob_draw > 0", "prob_away > 0",
                        "prob_home + prob_draw + prob_away between",
                        "available_at <= prediction_cutoff",
                        "prediction_cutoff < kickoff",
                        "origin in ('live', 'backtest')",
                        "length(content_hash) = 64"),
        "prediction_settlements": ("outcome in ('h', 'd', 'a')",
                                   "home_score >= 0", "away_score >= 0",
                                   "log_loss >= 0", "brier_score >= 0",
                                   "length(content_hash) = 64"),
    }
    for table, columns in _EXPECTED.items():
        if table not in existing:
            continue
        cols = {c["name"]: c for c in inspector.get_columns(table)}
        if set(cols) != columns:
            problems.append(f"{table} columns {sorted(cols)} != expected")
            continue
        for name, col in cols.items():
            family = (sa.String if name in string_cols else
                      sa.DateTime if name in time_cols else
                      sa.Float if name in float_cols else sa.Integer)
            if not isinstance(col["type"], family):
                problems.append(f"wrong type for {table}.{name}")
            if name != "id" and col["nullable"]:
                problems.append(f"{table}.{name} must be NOT NULL")
        if inspector.get_pk_constraint(table)["constrained_columns"] != ["id"]:
            problems.append(f"expected primary key on {table}.id")
        uniques = {tuple(u["column_names"])
                   for u in inspector.get_unique_constraints(table)}
        uniques |= {tuple(i["column_names"])
                    for i in inspector.get_indexes(table) if i["unique"]
                    and not i.get("dialect_options", {}).get(
                        "sqlite_where") and not i.get(
                        "dialect_options", {}).get("postgresql_where")}
        required = {("content_hash",)}
        if table == "predictions":
            required.add(("source", "canonical_match_id", "model_name",
                          "model_version", "data_snapshot_batch_id",
                          "prediction_cutoff"))
        else:
            required.add(("prediction_id",))
            fks = inspector.get_foreign_keys(table)
            if not any(fk["constrained_columns"] == ["prediction_id"]
                       and fk["referred_table"] == "predictions"
                       for fk in fks):
                problems.append("settlements.prediction_id must reference predictions")
        if not required <= uniques:
            problems.append(f"{table} missing unique constraints {required - uniques}")
        check_sql = " ".join(
            (c.get("sqltext") or "") for c in inspector.get_check_constraints(table)
        ).lower()
        for fragment in check_fragments[table]:
            if fragment not in check_sql:
                problems.append(f"{table} missing check on {fragment}")
    if problems:
        raise RuntimeError("Adopted prediction schema drift: " + "; ".join(problems))


def upgrade() -> None:
    # Guarded adoption: a create_all database may already have these tables.
    existing = set()
    existing_indexes = set()
    existing_triggers = set()
    if not context.is_offline_mode():
        inspector = sa.inspect(op.get_bind())
        existing = set(inspector.get_table_names())
        if "predictions" in existing:
            existing_indexes = {i["name"] for i in inspector.get_indexes("predictions")}
        if op.get_context().dialect.name == "sqlite":
            for name, tbl, sql in op.get_bind().execute(sa.text(
                    "SELECT name, tbl_name, sql FROM sqlite_master "
                    "WHERE type='trigger'")):
                if name.startswith("immutable_"):
                    event = name.rsplit("_", 1)[-1]
                    if (tbl not in TABLES or "RAISE(ABORT" not in (sql or "")
                            or f"BEFORE {event} ON {tbl}" not in (sql or "")
                            or " WHEN " in (sql or "").upper()):
                        raise RuntimeError(f"Drifted immutability trigger {name}")
                    existing_triggers.add(name)
        elif op.get_context().dialect.name == "postgresql":
            for name, tbl, enabled, definition in op.get_bind().execute(sa.text(
                    "SELECT tgname, pg_class.relname, tgenabled, "
                    "pg_get_triggerdef(pg_trigger.oid) FROM pg_trigger "
                    "JOIN pg_class ON pg_class.oid = tgrelid "
                    "JOIN pg_namespace ON pg_namespace.oid = pg_class.relnamespace "
                    "WHERE NOT tgisinternal "
                    "AND pg_namespace.nspname = current_schema()")):
                if name.startswith("immutable_"):
                    event = ("BEFORE TRUNCATE" if name.endswith("_truncate")
                             else "BEFORE UPDATE OR DELETE")
                    if (tbl not in TABLES or enabled != "O"
                            or event not in definition
                            or "reject_prediction_change" not in definition
                            or " WHEN " in definition.upper()):
                        raise RuntimeError(f"Drifted immutability trigger {name}")
                    existing_triggers.add(name)
    _validate_adopted(existing)
    if "predictions" not in existing:
        op.create_table(
        "predictions",
        sa.Column("id", sa.Integer, primary_key=True, nullable=False),
        sa.Column("source", sa.String(100), nullable=False),
        sa.Column("canonical_match_id", sa.String(64), nullable=False),
        sa.Column("kickoff", sa.DateTime(timezone=True), nullable=False),
        sa.Column("model_name", sa.String(100), nullable=False),
        sa.Column("model_version", sa.String(50), nullable=False),
        sa.Column("data_snapshot_batch_id", sa.String(64), nullable=False),
        sa.Column("contract_version", sa.String(20), nullable=False),
        sa.Column("prediction_cutoff", sa.DateTime(timezone=True), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("prob_home", sa.Float, nullable=False),
        sa.Column("prob_draw", sa.Float, nullable=False),
        sa.Column("prob_away", sa.Float, nullable=False),
        sa.Column("origin", sa.String(10), nullable=False),
        sa.Column("content_hash", sa.String(64), unique=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("prob_home > 0 AND prob_home < 1"),
        sa.CheckConstraint("prob_draw > 0 AND prob_draw < 1"),
        sa.CheckConstraint("prob_away > 0 AND prob_away < 1"),
        sa.CheckConstraint("prob_home + prob_draw + prob_away BETWEEN 0.999998 AND 1.000002"),
        sa.CheckConstraint("available_at <= prediction_cutoff"),
        sa.CheckConstraint("origin IN ('live', 'backtest')"),
        sa.CheckConstraint("prediction_cutoff < kickoff"),
        sa.CheckConstraint("length(canonical_match_id) = 64 AND lower(canonical_match_id) = canonical_match_id"),
        sa.CheckConstraint("length(data_snapshot_batch_id) = 64 AND lower(data_snapshot_batch_id) = data_snapshot_batch_id"),
        sa.CheckConstraint("length(content_hash) = 64 AND lower(content_hash) = content_hash"),
        sa.UniqueConstraint(
            "source", "canonical_match_id", "model_name", "model_version",
            "data_snapshot_batch_id", "prediction_cutoff", name="uq_prediction_key",
        ),
    )
    for _name, _cols in (("ix_predictions_match", ["canonical_match_id"]),
                         ("ix_predictions_model", ["model_name", "model_version"]),
                         ("ix_predictions_cutoff", ["prediction_cutoff"])):
        if _name not in existing_indexes:
            op.create_index(_name, "predictions", _cols)
    if "prediction_settlements" not in existing:
        op.create_table(
        "prediction_settlements",
        sa.Column("id", sa.Integer, primary_key=True, nullable=False),
        sa.Column("prediction_id", sa.Integer, sa.ForeignKey("predictions.id"), unique=True, nullable=False),
        sa.Column("outcome", sa.String(1), nullable=False),
        sa.Column("home_score", sa.Integer, nullable=False),
        sa.Column("away_score", sa.Integer, nullable=False),
        sa.Column("log_loss", sa.Float, nullable=False),
        sa.Column("brier_score", sa.Float, nullable=False),
        sa.Column("graded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content_hash", sa.String(64), unique=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("outcome IN ('H', 'D', 'A')"),
        sa.CheckConstraint("home_score >= 0"),
        sa.CheckConstraint("away_score >= 0"),
        sa.CheckConstraint("log_loss >= 0"),
        sa.CheckConstraint("brier_score >= 0"),
        sa.CheckConstraint("length(content_hash) = 64 AND lower(content_hash) = content_hash"),
    )
    dialect = op.get_context().dialect.name
    if dialect == "postgresql":
        op.execute("""
            CREATE OR REPLACE FUNCTION reject_prediction_change() RETURNS trigger
            LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'Prediction records are immutable';
            END;
            $$
        """)
        for table in TABLES:
            if f"immutable_{table}_truncate" not in existing_triggers:
                op.execute(f"""
                    CREATE TRIGGER immutable_{table}_truncate
                    BEFORE TRUNCATE ON {table}
                    FOR EACH STATEMENT EXECUTE FUNCTION reject_prediction_change()
                """)
            if f"immutable_{table}" not in existing_triggers:
                op.execute(f"""
                    CREATE TRIGGER immutable_{table}
                    BEFORE UPDATE OR DELETE ON {table}
                    FOR EACH ROW EXECUTE FUNCTION reject_prediction_change()
                """)
    elif dialect == "sqlite":
        for table in TABLES:
            for action in ("UPDATE", "DELETE"):
                if f"immutable_{table}_{action}" not in existing_triggers:
                    op.execute(f"""
                        CREATE TRIGGER immutable_{table}_{action}
                        BEFORE {action} ON {table}
                        BEGIN
                            SELECT RAISE(ABORT,
                                'Prediction records are immutable');
                        END
                    """)
    else:
        raise RuntimeError("Unsupported dialect for prediction immutability")


def downgrade() -> None:
    if op.get_context().dialect.name == "postgresql":
        for table in TABLES:
            op.execute(f"DROP TRIGGER immutable_{table} ON {table}")
            op.execute(f"DROP TRIGGER immutable_{table}_truncate ON {table}")
        op.execute("DROP FUNCTION reject_prediction_change()")
    else:
        for table in TABLES:
            for action in ("UPDATE", "DELETE"):
                op.execute(f"DROP TRIGGER immutable_{table}_{action}")
    for table in reversed(TABLES):
        op.drop_table(table)
