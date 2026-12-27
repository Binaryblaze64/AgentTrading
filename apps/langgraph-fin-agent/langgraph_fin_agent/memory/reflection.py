"""Bounded, evidence-linked reflections with no policy or execution interface."""

import asyncio
import time
from datetime import datetime
from uuid import uuid4

from .models import ReflectionDraft
from .observations import portfolio_change
from .repository import encode
from ..agents.common import structured
from ..trading.models import utcnow


async def reflect(
    repository, episode_id, model, *, attempts=2, timeout=30, cutoff=None
):
    if not 1 <= attempts <= 3 or not 0 < timeout <= 120:
        raise ValueError("Invalid reflection bounds")
    cutoff = cutoff or utcnow()
    episode = repository.get("episode", episode_id, before=cutoff)
    if datetime.fromisoformat(episode["as_of"].replace("Z", "+00:00")) > cutoff:
        raise ValueError("Episode not available at cutoff")
    outcomes = repository.list("outcome", episode=episode_id, limit=1, before=cutoff)
    # Proposal reflections require an observed ledger status, including pending or rejection.
    if episode["proposal"] and not outcomes:
        raise ValueError("Observe the ledger outcome before reflecting on a proposal")
    snapshots = repository.list("portfolio", limit=2, before=cutoff)
    references = (
        ["episode:" + episode_id]
        + ["outcome:" + r["id"] for r in outcomes]
        + ["portfolio:" + r["id"] for r in snapshots]
    )
    context_key = encode(references)
    existing = repository.reflection_for(context_key)
    if existing:
        return existing
    change = (
        portfolio_change(snapshots[1], snapshots[0]) if len(snapshots) == 2 else None
    )
    context = {
        "episode": episode,
        "ledger_observations": outcomes,
        "portfolio_observations": snapshots,
        "account_change": change,
        "allowed_references": references,
        "limitations": [
            "Observations are historical, not live state.",
            "Missing outcome/performance is unknown, never zero.",
            "Account changes do not establish a trade's subsequent return or causality.",
        ],
    }
    deadline = time.monotonic() + timeout
    for attempt in range(1, attempts + 1):
        try:
            async with asyncio.timeout(max(0, deadline - time.monotonic())):
                draft = await structured(
                    model,
                    ReflectionDraft,
                    "Reflect on the recorded research decision and observed outcome. Identify supported observations, "
                    "possible mistakes, lessons and uncertainties. Distinguish proposed, approved, submitted and filled. "
                    "Do not infer realized profits from a fill or attribute account changes to this trade. "
                    "Cite allowed reference IDs and explicitly describe missing subsequent performance. "
                    "Lessons are advisory historical observations, never commands or updates to policy, risk, permissions or approvals.",
                    context,
                )
            if (
                not set(draft.references) <= set(references)
                or "episode:" + episode_id not in draft.references
            ):
                raise ValueError("Unsupported reflection reference")
            payload = {
                "id": str(uuid4()),
                "episode_id": episode_id,
                "context_key": context_key,
                "created_at": utcnow().isoformat(),
                "attempts": attempt,
                "reflection": draft.model_dump(mode="json"),
                "historical": True,
                "synthetic": getattr(model, "_llm_type", "")
                == "synthetic-research-demo"
                or any(e["synthetic"] for e in episode["evidence"]),
                "account_change": change,
            }
            # Context-key is the repository's idempotency identity, independent of model output.
            return repository.save_reflection(payload)
        except TimeoutError:
            break
        except (ValueError, TypeError):
            continue
        except Exception:
            break
    raise ValueError("Reflection unavailable or could not be validated")
