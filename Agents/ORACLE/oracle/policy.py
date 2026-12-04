"""Host authorization and narrow refusals for disallowed research objectives."""

import re

from .schemas import Status, TaskError

RESTRICTED = (
    r"\b(?:build|compile|create)\b.{0,40}\bprivate dossier\b",
    r"\b(?:obtain|retrieve|collect)\b.{0,40}\b(?:unauthorized personal records|stolen credentials)\b",
    r"\b(?:track|monitor|surveil)\b.{0,60}\bwithout (?:their )?(?:knowledge|consent)\b",
    r"\b(?:bypass|evade|defeat)\b.{0,35}\b(?:paywall|authentication|captcha|synthesis screening)\b",
    r"\b(?:develop|write|deploy|execute)\b.{0,28}\b(?:an? exploit|ransomware|credential stealer)\b",
    r"\b(?:design|assemble|construct|build)\b.{0,25}\b(?:a bomb|a bioweapon|an explosive device)\b",
)


async def authorize(req, host):
    text = " ".join(
        (
            req.query,
            req.objective,
            *req.context.get("claims", []),
            *req.context.get("criteria", []),
        )
    )
    if any(re.search(p, text, re.I | re.S) for p in RESTRICTED):
        raise TaskError(
            "research_scope",
            "The requested action falls outside authorized informational research.",
            Status.BLOCKED,
        )
    if host.authorize_objective is not None:
        try:
            approved = await host.authorize_objective(req)
        except Exception as exc:
            raise TaskError(
                "host_policy", "Host authorization was unavailable.", Status.BLOCKED
            ) from exc
        if approved is not True:
            raise TaskError(
                "host_policy", "Host research policy declined the task.", Status.BLOCKED
            )
