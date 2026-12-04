from typing import Any

from fastapi import APIRouter, Response

from .. import repository as repo
from ..deps import LlmUser, User
from ..errors import ApiError
from ..models import JobOut, QuestReq
from ..services import jobs
from .common import errs

router = APIRouter(prefix="/api/v1", tags=["jobs"], responses=errs(422, 429))


@router.post(
    "/jobs/quests",
    status_code=202,
    response_model=JobOut,
    summary="Generate a quest in the background",
    description="Returns immediately. Poll the URL in `Location` until status is `succeeded` or `failed`.",
)
async def submit_quest_job(req: QuestReq, response: Response, user: LlmUser) -> dict[str, Any]:
    if (
        repo.count_active_jobs() >= jobs.MAX_PENDING
        or repo.count_active_jobs(user["id"]) >= jobs.MAX_PER_USER
    ):
        raise ApiError(
            429,
            "too_many_jobs",
            "Too many jobs in progress. Try again shortly.",
            headers={"Retry-After": "5"},
        )
    job_id = jobs.start_quest_job(user["id"], req)
    response.headers["Location"] = f"/api/v1/jobs/{job_id}"
    response.headers["Retry-After"] = "1"
    return repo.get_job(user["id"], job_id) or {}


@router.get("/jobs/{job_id}", response_model=JobOut, summary="Job status and result", responses=errs(404))
async def get_job(job_id: str, response: Response, user: User) -> dict[str, Any]:
    job = repo.get_job(user["id"], job_id)
    if job is None:
        raise ApiError(404, "job_not_found", "Job not found")
    if job["status"] in repo.ACTIVE_JOB_STATES:
        response.headers["Retry-After"] = "1"
    return job
