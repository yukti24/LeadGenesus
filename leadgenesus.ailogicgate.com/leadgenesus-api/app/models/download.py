from sqlalchemy import BigInteger, DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base
import enum


class FileFormat(str, enum.Enum):
    csv = "csv"
    xlsx = "xlsx"


class Download(Base):
    __tablename__ = "downloads"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    file_format: Mapped[FileFormat] = mapped_column(Enum(FileFormat), nullable=False)
    file_path: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    downloaded_at: Mapped[DateTime] = mapped_column(DateTime, server_default=func.now(), nullable=False, index=True)

    # Relationships
    job: Mapped["Job"] = relationship("Job", back_populates="downloads")
    user: Mapped["User"] = relationship("User", back_populates="downloads")
