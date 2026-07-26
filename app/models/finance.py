from datetime import date

from sqlalchemy import Date, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class RevenueForecast(Base):
    """Hypothèse de prévision encodée par l'utilisateur pour alimenter la
    courbe estimée du tableau de bord financier (ex: préventes, entrées J-J,
    tickets boisson...)."""

    __tablename__ = "revenue_forecasts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    quantity: Mapped[float] = mapped_column(Float, default=1)
    unit_price: Mapped[float] = mapped_column(Float, default=0)
    expected_date: Mapped[date] = mapped_column(Date, nullable=False)

    project = relationship("Project", back_populates="revenue_forecasts")

    @property
    def amount(self) -> float:
        return self.quantity * self.unit_price
