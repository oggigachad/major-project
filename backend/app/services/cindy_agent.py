"""Cindy: a rule-based pipeline assistant.

One cycle screens applicants who have not been screened, then moves
candidates forward when their scores clear the cutoffs the recruiter set.
Every action is written to the audit log and pushed to the dashboard.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.api.v1.ws import broadcast_ws_event
from app.services import auth_service
from app.services.pipeline import notify_recruiters, publish_candidate, utcnow
from app.services.screen_service import screen_single_candidate

log = logging.getLogger("evalix.cindy")


class CindyAgent:
    def __init__(self) -> None:
        self.is_running = False
        self.last_run_at: Optional[str] = None
        self.latest_actions: List[Dict[str, Any]] = []

    async def execute_autopilot_cycle(
        self,
        db,
        redis=None,
        qdrant=None,
        actor_id: str = "cindy",
        company_id: str = "",
        company_domain: str = "",
        auto_advance: bool = True,
        min_screen_match: int = 75,
        min_assessment_score: int = 70,
    ) -> Dict[str, Any]:
        comp_id = str(company_id or "").strip()
        if not comp_id:
            return {"status": "error", "error": "Company workspace required for Cindy autopilot.", "logs": []}

        if self.is_running:
            return {"status": "busy", "message": "A cycle is already running."}

        self.is_running = True
        execution_id = f"cindy-{int(datetime.now(timezone.utc).timestamp())}"
        started_at = datetime.now(timezone.utc).isoformat()
        logs: List[str] = []
        actions: List[Dict[str, Any]] = []

        async def step(message: str) -> None:
            entry = f"[{datetime.now(timezone.utc).strftime('%H:%M:%S')}] {message}"
            logs.append(entry)
            await broadcast_ws_event(
                "cindy:trace",
                {"execution_id": execution_id, "company_id": comp_id, "log": entry},
            )

        try:
            job_or: List[Dict[str, Any]] = [{"company_id": comp_id}]
            if company_domain:
                job_or.append({"company_domain": company_domain})
            jobs = {j["slug"]: j async for j in db.jobs.find({"$or": job_or})}

            cand_or: List[Dict[str, Any]] = [{"company_id": comp_id}]
            if company_domain:
                cand_or.append({"company_domain": company_domain})
            if jobs:
                cand_or.append({"job_id": {"$in": list(jobs.keys())}})
            company_cand_filter: Dict[str, Any] = {"$or": cand_or}

            candidates = [
                c
                async for c in db.candidates.find(
                    {"$and": [company_cand_filter, {"stage": {"$ne": "REJECTED"}}]}
                )
            ]
            await step(f"{len(candidates)} active applicant(s) found.")

            unscreened = [c for c in candidates if (c.get("resume_score") or 0) <= 0 and c.get("job_id") in jobs]
            await step(f"{len(unscreened)} applicant(s) still need a resume screening.")
            for cand in unscreened:
                try:
                    await screen_single_candidate(db, qdrant, jobs[cand["job_id"]], cand)
                    fresh = await db.candidates.find_one({"slug": cand["slug"]})
                    await step(f"Screened {cand.get('name')}: {fresh.get('match', 0)}% match.")
                    actions.append({"type": "screened", "candidate_id": cand["slug"], "candidate_name": cand.get("name"), "match": fresh.get("match", 0)})
                    await publish_candidate(db, redis, cand["slug"], stage_event=False)
                except Exception as exc:
                    await step(f"Could not screen {cand.get('name')}: {type(exc).__name__}.")

            if auto_advance:
                await step(f"Checking cutoffs: match {min_screen_match}%, assessment {min_assessment_score}%.")
                for cand in [
                    c
                    async for c in db.candidates.find(
                        {"$and": [company_cand_filter, {"stage": {"$in": ["SCREENING", "ASSESSMENT"]}}]}
                    )
                ]:
                    stage = str(cand.get("stage")).upper()
                    name = cand.get("name")
                    target = None
                    reason = ""
                    if stage == "SCREENING" and (cand.get("resume_score") or 0) > 0 and (cand.get("match") or 0) >= min_screen_match:
                        target = "ASSESSMENT"
                        reason = f"Match {cand.get('match')}% is at or above {min_screen_match}%."
                    elif stage == "ASSESSMENT" and (cand.get("assessment_score") or 0) >= min_assessment_score > 0:
                        target = "INTERVIEW"
                        reason = f"Assessment {cand.get('assessment_score')}% is at or above {min_assessment_score}%."
                    if not target:
                        continue
                    await db.candidates.update_one(
                        {"slug": cand["slug"], "stage": stage},
                        {"$set": {"stage": target, "previous_stage": None, "updated_at": utcnow()}},
                    )
                    await auth_service.log_activity(db, actor_id, "stage_change", f"{name}: {stage} -> {target} (automation)")
                    actions.append({"type": "stage_advanced", "from": stage, "to": target, "candidate_id": cand["slug"], "candidate_name": name, "reason": reason})
                    await step(f"Moved {name} from {stage.title()} to {target.title()}. {reason}")
                    await publish_candidate(db, redis, cand["slug"])
                    await notify_recruiters(db, comp_id, "Candidate advanced", f"{name} moved to {target.title()}. {reason}", tone="olive")

            counts: Dict[str, int] = {}
            for c in [
                c
                async for c in db.candidates.find(
                    {"$and": [company_cand_filter, {"stage": {"$ne": "REJECTED"}}]},
                    {"stage": 1},
                )
            ]:
                key = str(c.get("stage") or "screening").lower()
                counts[key] = counts.get(key, 0) + 1
            summary = (
                f"{len(actions)} action(s) taken. Active pipeline: "
                + ", ".join(f"{n} {k}" for k, n in sorted(counts.items()))
                + "."
                if counts
                else f"{len(actions)} action(s) taken. The pipeline is empty."
            )
            await step(f"Cycle finished. {summary}")

            record = {
                "execution_id": execution_id,
                "company_id": comp_id,
                "started_at": started_at,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "actions_count": len(actions),
                "actions": actions,
                "logs": logs,
                "summary": summary,
            }
            await db.cindy_runs.insert_one(dict(record))
            self.latest_actions = actions
            self.last_run_at = record["completed_at"]
            await broadcast_ws_event("cindy:completed", record)
            return {"status": "success", **{k: record[k] for k in ("execution_id", "actions_count", "actions", "logs", "summary")}}

        except Exception as exc:
            log.exception("Cindy cycle failed: %s", exc)
            await step(f"The cycle stopped: {type(exc).__name__}.")
            return {"status": "error", "error": "The cycle could not be completed.", "logs": logs}
        finally:
            self.is_running = False


cindy_agent = CindyAgent()
