from sqlalchemy import BigInteger, DateTime, ForeignKey, JSON, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class JobProfile(Base):
    __tablename__ = "job_profiles"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("jobs.id", ondelete="CASCADE"), unique=True, nullable=False)
    market_overview: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_players: Mapped[list | None] = mapped_column(JSON, nullable=True)
    industry_trends: Mapped[list | None] = mapped_column(JSON, nullable=True)
    decision_maker_insights: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    engagement_recommendations: Mapped[list | None] = mapped_column(JSON, nullable=True)
    content_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    job: Mapped["Job"] = relationship("Job")
