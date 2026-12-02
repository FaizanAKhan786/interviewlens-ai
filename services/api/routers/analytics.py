from typing import Dict, List, Optional
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from services.api.core.database import get_db
from services.api.core.deps import get_current_user
from services.api.models.entities import (
    User,
    Interview,
    InterviewQuestion,
    AnswerEvaluation,
    CommunicationMetrics,
    KnowledgeGap,
    LearningPlan,
    LearningTask,
    PracticeAttempt,
)
from services.api.schemas.interview import (
    AnalyticsOverviewOut,
    InterviewTrendPoint,
    RubricDimensionAverages,
    GapSummaryOut,
    PracticeStatsOut,
    NextStudyTaskOut,
    RoadmapSummaryOut,
)

router = APIRouter(prefix="/analytics", tags=["Analytics"])

RUBRIC_KEYS = (
    "relevance",
    "factual_accuracy",
    "technical_completeness",
    "clarity",
    "logical_structure",
    "depth",
)


def _round_or_none(values: List[float], digits: int = 1) -> Optional[float]:
    if not values:
        return None
    return round(sum(values) / len(values), digits)


@router.get("/overview", response_model=AnalyticsOverviewOut)
def get_analytics_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Aggregate cross-session interview scores, rubric averages, gap mastery, roadmap progress, and practice uplift."""
    interviews = (
        db.query(Interview)
        .filter(Interview.user_id == current_user.id)
        .order_by(Interview.created_at.asc())
        .all()
    )

    completed_interviews = [i for i in interviews if i.status == "completed"]
    interview_ids = [i.id for i in interviews]

    # Batch load evaluations and communication metrics scoped to this user's interviews
    evals_by_interview: Dict[str, List[AnswerEvaluation]] = {iid: [] for iid in interview_ids}
    comm_by_interview: Dict[str, CommunicationMetrics] = {}

    if interview_ids:
        eval_rows = (
            db.query(InterviewQuestion.interview_id, AnswerEvaluation)
            .join(AnswerEvaluation, AnswerEvaluation.question_id == InterviewQuestion.id)
            .filter(InterviewQuestion.interview_id.in_(interview_ids))
            .all()
        )
        for inv_id, evaluation in eval_rows:
            evals_by_interview[inv_id].append(evaluation)

        comm_rows = (
            db.query(CommunicationMetrics)
            .filter(CommunicationMetrics.interview_id.in_(interview_ids))
            .all()
        )
        for comm in comm_rows:
            comm_by_interview[comm.interview_id] = comm

    score_trend: List[InterviewTrendPoint] = []
    all_eval_scores: List[int] = []
    rubric_buckets: Dict[str, List[float]] = {k: [] for k in RUBRIC_KEYS}
    wpm_values: List[float] = []
    total_filler_words = 0

    for inv in interviews:
        inv_evals = evals_by_interview.get(inv.id, [])
        comm = comm_by_interview.get(inv.id)

        inv_score: Optional[int] = None
        if inv_evals:
            scores = [e.overall_score for e in inv_evals if e.overall_score is not None]
            if scores:
                inv_score = int(round(sum(scores) / len(scores)))
                all_eval_scores.extend(scores)
            for e in inv_evals:
                rs = e.rubric_scores or {}
                for k in RUBRIC_KEYS:
                    val = rs.get(k)
                    if isinstance(val, (int, float)):
                        rubric_buckets[k].append(float(val))

        wpm: Optional[float] = None
        fillers: Optional[int] = None
        if comm:
            wpm = round(float(comm.speaking_rate_wpm), 1)
            fillers = int(comm.filler_words_count or 0)
            wpm_values.append(float(comm.speaking_rate_wpm))
            total_filler_words += fillers

        if inv.status == "completed" or inv_score is not None:
            score_trend.append(
                InterviewTrendPoint(
                    interview_id=inv.id,
                    title=inv.title,
                    target_role=inv.target_role,
                    date=inv.interview_date or (inv.created_at.strftime("%Y-%m-%d") if inv.created_at else None),
                    score=inv_score,
                    speaking_rate_wpm=wpm,
                    filler_words_count=fillers,
                )
            )

    avg_interview_score = _round_or_none([float(s) for s in all_eval_scores], 1)
    avg_wpm = _round_or_none(wpm_values, 1)

    rubric_averages = RubricDimensionAverages(
        relevance=_round_or_none(rubric_buckets["relevance"]),
        factual_accuracy=_round_or_none(rubric_buckets["factual_accuracy"]),
        technical_completeness=_round_or_none(rubric_buckets["technical_completeness"]),
        clarity=_round_or_none(rubric_buckets["clarity"]),
        logical_structure=_round_or_none(rubric_buckets["logical_structure"]),
        depth=_round_or_none(rubric_buckets["depth"]),
    )

    # Knowledge gap mastery breakdown
    gaps = db.query(KnowledgeGap).filter(KnowledgeGap.user_id == current_user.id).all()
    gap_total = len(gaps)
    gap_identified = sum(1 for g in gaps if g.status == "IDENTIFIED")
    gap_in_progress = sum(1 for g in gaps if g.status == "IN_PROGRESS")
    gap_mastered = sum(1 for g in gaps if g.status == "MASTERED")
    gap_high = sum(1 for g in gaps if (g.priority or "").upper() == "HIGH" and g.status != "MASTERED")
    mastery_rate = round((gap_mastered / gap_total) * 100.0, 1) if gap_total > 0 else 0.0

    gap_summary = GapSummaryOut(
        total=gap_total,
        identified=gap_identified,
        in_progress=gap_in_progress,
        mastered=gap_mastered,
        high_priority=gap_high,
        mastery_rate_percent=mastery_rate,
    )

    # Roadmap completion and next pending task
    plans = (
        db.query(LearningPlan)
        .filter(LearningPlan.user_id == current_user.id)
        .order_by(LearningPlan.created_at.desc())
        .all()
    )
    all_tasks: List[LearningTask] = []
    for p in plans:
        all_tasks.extend(p.tasks or [])
    total_tasks = len(all_tasks)
    completed_tasks = sum(1 for t in all_tasks if t.is_completed)
    completion_pct = round((completed_tasks / total_tasks) * 100.0, 1) if total_tasks > 0 else 0.0

    next_task_out: Optional[NextStudyTaskOut] = None
    if plans and plans[0].tasks:
        pending = sorted(
            [t for t in plans[0].tasks if not t.is_completed],
            key=lambda t: t.day_number,
        )
        if pending:
            t = pending[0]
            next_task_out = NextStudyTaskOut(
                id=t.id,
                plan_id=t.plan_id,
                day_number=t.day_number,
                title=t.title,
                description=t.description,
                topic_name=t.topic_name,
                estimated_minutes=t.estimated_minutes,
                category=t.category,
            )

    roadmap_summary = RoadmapSummaryOut(
        total_tasks=total_tasks,
        completed_tasks=completed_tasks,
        completion_percent=completion_pct,
        next_pending_task=next_task_out,
    )

    # Practice Studio attempt stats & delta
    attempts = (
        db.query(PracticeAttempt)
        .filter(PracticeAttempt.user_id == current_user.id)
        .order_by(PracticeAttempt.created_at.asc(), PracticeAttempt.attempt_number.asc())
        .all()
    )
    attempt_scores = [a.score for a in attempts if a.score is not None]
    questions_practiced = len({a.question_id for a in attempts})
    practice_avg = _round_or_none([float(s) for s in attempt_scores], 1)
    best_practice = max(attempt_scores) if attempt_scores else None
    latest_practice = attempt_scores[-1] if attempt_scores else None
    score_delta = (attempt_scores[-1] - attempt_scores[0]) if len(attempt_scores) >= 2 else None

    practice_stats = PracticeStatsOut(
        total_attempts=len(attempts),
        questions_practiced=questions_practiced,
        average_score=practice_avg,
        best_score=best_practice,
        latest_score=latest_practice,
        score_delta=score_delta,
    )

    # Readiness Score: only computed when verified interview evaluation or practice scores exist
    readiness_score: Optional[int] = None
    base_score = avg_interview_score if avg_interview_score is not None else practice_avg
    if base_score is not None:
        weighted = (base_score * 0.60) + (mastery_rate * 0.20) + (completion_pct * 0.20)
        readiness_score = max(0, min(100, int(round(weighted))))

    return AnalyticsOverviewOut(
        total_interviews=len(interviews),
        completed_interviews=len(completed_interviews),
        average_interview_score=avg_interview_score,
        readiness_score=readiness_score,
        average_wpm=avg_wpm,
        total_filler_words=total_filler_words,
        rubric_averages=rubric_averages,
        score_trend=score_trend,
        gap_summary=gap_summary,
        practice_stats=practice_stats,
        roadmap_summary=roadmap_summary,
    )
