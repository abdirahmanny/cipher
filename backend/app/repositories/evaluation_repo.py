import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.evaluation import EvaluationResult, EvaluationRun
from app.models.ocr import OCRResult


class EvaluationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_run(self, run_id: uuid.UUID) -> EvaluationRun | None:
        return self.db.get(EvaluationRun, run_id)

    def list_runs(
        self,
        *,
        suite: str | None = None,
        workspace_id: uuid.UUID | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[EvaluationRun], int]:
        base = select(EvaluationRun)
        if suite:
            base = base.where(EvaluationRun.suite == suite)
        if workspace_id is not None:
            base = base.where(
                or_(EvaluationRun.workspace_id == workspace_id, EvaluationRun.workspace_id.is_(None))
            )
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        stmt = base.order_by(EvaluationRun.created_at.desc()).limit(limit).offset(offset)
        return list(self.db.scalars(stmt).all()), int(total)

    def list_results_for_run(self, run_id: uuid.UUID) -> list[EvaluationResult]:
        stmt = (
            select(EvaluationResult)
            .where(EvaluationResult.run_id == run_id)
            .order_by(EvaluationResult.created_at.asc())
        )
        return list(self.db.scalars(stmt).all())

    def list_ocr_results_for_run(self, run_id: uuid.UUID) -> list[OCRResult]:
        stmt = (
            select(OCRResult)
            .where(OCRResult.evaluation_run_id == run_id)
            .order_by(OCRResult.engine_name.asc(), OCRResult.page_number.asc())
        )
        return list(self.db.scalars(stmt).all())
