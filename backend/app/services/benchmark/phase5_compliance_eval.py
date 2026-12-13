"""Phase 5 Deterministic Compliance Rule Evaluation Service (Precision / Recall / F1)."""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.models.compliance import ComplianceFinding
from app.models.document import Document
from app.models.evaluation import EvaluationResult, EvaluationRun
from app.services.compliance.service import DEFAULT_RULES_SPEC


def _pr_f1(tp: int, fp: int, fn: int) -> dict[str, float]:
    prec = tp / (tp + fp) if (tp + fp) > 0 else 1.0 if fn == 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 1.0 if fp == 0 else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    return {
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
    }


class Phase5ComplianceEvalService:
    """Computes overall & per-rule TP/FP/TN/FN, Precision, Recall, and F1 over labeled ground truth."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def run_evaluation(
        self,
        *,
        workspace_id: uuid.UUID,
        dataset_path: Path | None = None,
        persist_run: bool = True,
    ) -> dict[str, Any]:
        ds_path = dataset_path or (
            Path(self.settings.EVALUATION_DATASETS_DIR) / "phase5_compliance_eval.json"
        )
        if not ds_path.is_file():
            raise NotFoundError(f"Compliance evaluation dataset not found at '{ds_path}'.")

        raw_ds = json.loads(ds_path.read_text(encoding="utf-8"))
        cases = raw_ds.get("items", [])

        docs = list(
            self.db.scalars(select(Document).where(Document.workspace_id == workspace_id)).all()
        )
        doc_by_name = {d.original_filename: d for d in docs}

        findings = list(
            self.db.scalars(
                select(ComplianceFinding).where(ComplianceFinding.workspace_id == workspace_id)
            ).all()
        )
        findings_by_doc: dict[uuid.UUID, list[ComplianceFinding]] = defaultdict(list)
        for f in findings:
            findings_by_doc[f.document_id].append(f)

        rule_severity_spec = {r["rule_key"]: r["severity"] for r in DEFAULT_RULES_SPEC}
        # Focus binary confusion matrix across core rule catalog
        all_rule_keys = sorted(rule_severity_spec.keys())

        per_rule_counts: dict[str, dict[str, int]] = {
            rk: {"tp": 0, "fp": 0, "tn": 0, "fn": 0} for rk in all_rule_keys
        }
        doc_level = {"tp": 0, "fp": 0, "tn": 0, "fn": 0}
        severity_matches = 0
        severity_total = 0
        fp_examples: list[dict[str, Any]] = []
        fn_examples: list[dict[str, Any]] = []
        evaluated_cases = 0

        for case in cases:
            doc = doc_by_name.get(case["filename"])
            if doc is None:
                continue
            evaluated_cases += 1
            expected_rules = set(case.get("expected_rules", []))
            doc_findings = findings_by_doc.get(doc.id, [])
            predicted_rules = {f.rule_key for f in doc_findings}

            # Document-level confusion (has any issue vs clean)
            exp_issue = bool(expected_rules)
            pred_issue = bool(predicted_rules)
            if exp_issue and pred_issue:
                doc_level["tp"] += 1
            elif not exp_issue and pred_issue:
                doc_level["fp"] += 1
            elif not exp_issue and not pred_issue:
                doc_level["tn"] += 1
            else:
                doc_level["fn"] += 1

            for rk in all_rule_keys:
                in_exp = rk in expected_rules
                in_pred = rk in predicted_rules
                if in_exp and in_pred:
                    per_rule_counts[rk]["tp"] += 1
                elif not in_exp and in_pred:
                    per_rule_counts[rk]["fp"] += 1
                    if len(fp_examples) < 10:
                        matched = next((f for f in doc_findings if f.rule_key == rk), None)
                        fp_examples.append({
                            "case_id": case["case_id"],
                            "filename": case["filename"],
                            "rule_key": rk,
                            "reason": matched.explanation if matched else "Triggered unexpectedly",
                        })
                elif not in_exp and not in_pred:
                    per_rule_counts[rk]["tn"] += 1
                else:
                    per_rule_counts[rk]["fn"] += 1
                    if len(fn_examples) < 10:
                        fn_examples.append({
                            "case_id": case["case_id"],
                            "filename": case["filename"],
                            "expected_rule": rk,
                            "predicted_rules": sorted(predicted_rules),
                        })

            for f in doc_findings:
                if f.rule_key in expected_rules and f.rule_key in rule_severity_spec:
                    severity_total += 1
                    if f.severity == rule_severity_spec[f.rule_key]:
                        severity_matches += 1

        total_tp = sum(c["tp"] for c in per_rule_counts.values())
        total_fp = sum(c["fp"] for c in per_rule_counts.values())
        total_tn = sum(c["tn"] for c in per_rule_counts.values())
        total_fn = sum(c["fn"] for c in per_rule_counts.values())

        overall_metrics = {
            "tp": total_tp,
            "fp": total_fp,
            "tn": total_tn,
            "fn": total_fn,
            **_pr_f1(total_tp, total_fp, total_fn),
            "document_level_confusion": {**doc_level, **_pr_f1(doc_level["tp"], doc_level["fp"], doc_level["fn"])},
            "severity_accuracy": round(severity_matches / severity_total, 4) if severity_total else 1.0,
        }
        per_rule_metrics = {
            rk: {**counts, **_pr_f1(counts["tp"], counts["fp"], counts["fn"])}
            for rk, counts in per_rule_counts.items()
            if (counts["tp"] + counts["fp"] + counts["fn"]) > 0
        }

        summary = {
            "dataset_version": raw_ds.get("dataset_version", "phase5-compliance-v1"),
            "evaluated_at": datetime.now(UTC).isoformat(),
            "evaluated_cases": evaluated_cases,
            "overall": overall_metrics,
            "per_rule": per_rule_metrics,
            "false_positive_examples": fp_examples,
            "false_negative_examples": fn_examples,
            "disclaimer": (
                "Evaluates deterministic policy rules against synthetic ground truth only; "
                "Cipher is a decision-support tool and cannot certify regulatory compliance."
            ),
        }

        if persist_run:
            run = EvaluationRun(
                workspace_id=workspace_id,
                suite="phase5_compliance",
                dataset_version=summary["dataset_version"],
                config_snapshot={"evaluated_cases": evaluated_cases},
                summary_metrics=summary,
                status="COMPLETED",
            )
            self.db.add(run)
            self.db.flush()
            for metric_key in ("precision", "recall", "f1", "severity_accuracy"):
                self.db.add(
                    EvaluationResult(
                        run_id=run.id,
                        item_key="overall",
                        variant="deterministic_rules",
                        metric_name=metric_key,
                        metric_value=float(overall_metrics[metric_key]),
                        details={},
                    )
                )
            self.db.commit()
            summary["run_id"] = str(run.id)

        return summary
