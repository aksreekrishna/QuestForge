"""Background quest generation. State lives in the database so it can be polled and survives restarts
(unfinished jobs are marked failed at startup). Workers run in-process; use a real queue to scale out."""

import asyncio
import logging

from .. import observability as obs
from .. import repository as repo
from ..config import get_settings
from ..models import QuestReq
from .errors import LLMError
from .llm import generate_quest

log = logging.getLogger("questforge.jobs")
MAX_PENDING = 20
MAX_PER_USER = 3
_tasks: set[asyncio.Task[None]] = set()  # keep references so tasks are not garbage collected
_sem: asyncio.Semaphore | None = None


def _semaphore() -> asyncio.Semaphore:
    global _sem
    if _sem is None:
        _sem = asyncio.Semaphore(get_settings().max_jobs)
    return _sem


def start_quest_job(user_id: int, req: QuestReq) -> str:
    job_id = repo.create_job(user_id, "quest", req.model_dump())
    obs.JOBS_ACTIVE.inc()
    task = asyncio.create_task(_run(user_id, job_id, req))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return job_id


async def _run(user_id: int, job_id: str, req: QuestReq) -> None:
    try:
        await _run_inner(user_id, job_id, req)
    finally:
        obs.JOBS_ACTIVE.dec()


async def _run_inner(user_id: int, job_id: str, req: QuestReq) -> None:
    async with _semaphore():
        repo.update_job(job_id, "running")
        try:
            out = await generate_quest(req)
            extra = {"mode": out["mode"], "cached": out["cached"]}
            qid = repo.save_quest(user_id, req.theme, req.level, req.tone, out["quest"], extra=extra)
            repo.update_job(job_id, "succeeded", result={"id": qid, **extra, "quest": out["quest"]})
            obs.JOBS.labels("succeeded").inc()
        except LLMError as e:
            repo.update_job(job_id, "failed", error={"code": e.code, "message": e.message})
            obs.JOBS.labels("failed").inc()
        except Exception:
            log.exception("Job %s crashed", job_id)
            obs.JOBS.labels("failed").inc()
            repo.update_job(
                job_id, "failed", error={"code": "internal_error", "message": "The job failed unexpectedly."}
            )
