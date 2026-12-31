from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class PredictionDB(Base):
    __tablename__ = "predictions"
    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    source: Mapped[str] = mapped_column(sa.String(100))
    canonical_match_id: Mapped[str] = mapped_column(sa.String(64))
    kickoff: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    model_name: Mapped[str] = mapped_column(sa.String(100))
    model_version: Mapped[str] = mapped_column(sa.String(50))
    data_snapshot_batch_id: Mapped[str] = mapped_column(sa.String(64))
    contract_version: Mapped[str] = mapped_column(sa.String(20))
    prediction_cutoff: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    available_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    prob_home: Mapped[float] = mapped_column(sa.Float)
    prob_draw: Mapped[float] = mapped_column(sa.Float)
    prob_away: Mapped[float] = mapped_column(sa.Float)
    origin: Mapped[str] = mapped_column(sa.String(10), default="live")
    content_hash: Mapped[str] = mapped_column(sa.String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), server_default=sa.func.now())
    settlement: Mapped["SettlementDB | None"] = relationship(viewonly=True, lazy="joined", uselist=False)

    __table_args__ = (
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
        sa.Index("ix_predictions_match", "canonical_match_id"),
        sa.Index("ix_predictions_model", "model_name", "model_version"),
        sa.Index("ix_predictions_cutoff", "prediction_cutoff"),
    )


class SettlementDB(Base):
    __tablename__ = "prediction_settlements"
    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    prediction_id: Mapped[int] = mapped_column(sa.Integer, sa.ForeignKey("predictions.id"), unique=True)
    outcome: Mapped[str] = mapped_column(sa.String(1))
    home_score: Mapped[int] = mapped_column(sa.Integer)
    away_score: Mapped[int] = mapped_column(sa.Integer)
    log_loss: Mapped[float] = mapped_column(sa.Float)
    brier_score: Mapped[float] = mapped_column(sa.Float)
    graded_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))
    content_hash: Mapped[str] = mapped_column(sa.String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True), server_default=sa.func.now())

    __table_args__ = (
        sa.CheckConstraint("outcome IN ('H', 'D', 'A')"),
        sa.CheckConstraint("home_score >= 0"),
        sa.CheckConstraint("away_score >= 0"),
        sa.CheckConstraint("log_loss >= 0"),
        sa.CheckConstraint("brier_score >= 0"),
        sa.CheckConstraint("length(content_hash) = 64 AND lower(content_hash) = content_hash"),
    )
