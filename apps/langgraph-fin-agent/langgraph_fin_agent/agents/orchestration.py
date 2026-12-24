"""Selected-task fan-out/join and bounded generator/critic state transitions."""

import asyncio
import time
from datetime import timedelta

from langchain_core.messages import AIMessage

from . import technical, news, strategy, critic
from .contracts import StrategyDraft
from ..schemas import ResearchError
from ..providers.financial import ProviderError
from ..trading.models import Proposal, utcnow


def timeout(state, settings):
    return max(0, min(settings.node_timeout, state["deadline"] - time.monotonic()))


async def specialist_node(state, model, provider, settings, task=None):
    tasks = (task,) if task else state["selected_tasks"]

    async def one(name):
        try:
            if state["scope"] is None:
                raise ValueError("Explicit symbol scope required")
            async with asyncio.timeout(timeout(state, settings)):
                result = await {"technical": technical.analyze, "news": news.analyze}[
                    name
                ](state, model, provider, settings)
            return name, result, None
        except TimeoutError:
            code = "timeout"
        except ProviderError as error:
            code = (
                error.code
                if error.code in ResearchError.model_fields["code"].annotation.__args__
                else "provider_failure"
            )
        except (ValueError, TypeError, KeyError):
            code = "invalid_data"
        except Exception:
            code = "model_failure"
        return name, None, ResearchError(stage=name, code=code)

    # Branches do not mutate graph state. A single join owns all writes, so there
    # are no concurrent evidence/message overwrites or all-worker join deadlocks.
    results = await asyncio.gather(*(one(name) for name in tasks))
    evidence, analyses, errors = (
        dict(state["evidence"]),
        dict(state["analyses"]),
        list(state["errors"]),
    )
    for name, result, error in results:
        if error:
            errors.append(error)
        else:
            evidence.update(result["evidence"])
            analyses[name] = result["analysis"]
    name = {
        "technical": "Technical_Analysis_Agent",
        "news": "News_Sentiment_Agent",
    }.get(task, "Analysis_Batch")
    return {
        "evidence": evidence,
        "analyses": analyses,
        "errors": errors,
        "messages": [
            AIMessage(
                content="Specialist results (untrusted interpretations): "
                + str({k: analyses.get(k) for k in tasks}),
                name=name,
            )
        ],
        "events": state["events"]
        + [f"{n}:{'failed' if error else 'returned'}" for n, _, error in results]
        + ["analysis:joined"],
    }


async def strategy_node(state, model, settings):
    try:
        if state["scope"] is None:
            raise ValueError("Explicit symbol scope required")
        async with asyncio.timeout(timeout(state, settings)):
            draft = await strategy.generate(state, model)
        return {
            "draft": draft.model_dump(mode="json"),
            "proposal_status": "draft",
            "proposal": None,
            "events": state["events"] + [f"strategy:generated:{state['revisions']}"],
        }
    except TimeoutError:
        code = "timeout"
    except Exception:
        code = "invalid_data"
    return {
        "draft": None,
        "proposal_status": "rejected",
        "proposal": None,
        "errors": state["errors"] + [ResearchError(stage="strategy", code=code)],
        "events": state["events"] + ["strategy:failed"],
    }


async def critic_node(state, model, settings):
    if state["draft"] is None:
        return {"proposal_status": "rejected", "proposal": None}
    draft = StrategyDraft.model_validate(state["draft"])
    issues = critic.evidence_issues(state, draft, settings)
    try:
        async with asyncio.timeout(timeout(state, settings)):
            review = await critic.review(state, model)
        verdict = review.verdict
        model_issues = list(review.issues)
        citations = review.citations
    except TimeoutError:
        verdict, model_issues, citations = "reject", ["critic_timeout"], ()
    except Exception:
        verdict, model_issues, citations = "reject", ["critic_invalid_output"], ()
    issues += model_issues
    if issues and verdict == "accept":
        verdict = "revise"  # Model acceptance cannot waive deterministic checks.
    review_record = {
        "revision": state["revisions"],
        "verdict": verdict,
        "issues": issues,
        "citations": citations,
        "draft": state["draft"],
    }
    update = {
        "reviews": state["reviews"] + [review_record],
        "events": state["events"] + [f"critic:{verdict}:{state['revisions']}"],
        "proposal": None,
    }
    if verdict == "accept":
        now = utcnow()
        # The run cutoff is the evidence availability boundary, not a model field.
        update.update(
            proposal=Proposal(
                **draft.model_dump(),
                created_at=now,
                expires_at=min(
                    now + timedelta(minutes=10), state["as_of"] + timedelta(minutes=10)
                ),
                data_timestamp=min(
                    state["evidence"][key].published_at
                    or state["evidence"][key].retrieved_at
                    for key in draft.evidence
                ),
            ),
            proposal_status="accepted",
        )
    elif (
        verdict == "revise"
        and state["revisions"] < settings.max_revisions
        and timeout(state, settings) > 0
    ):
        update.update(revisions=state["revisions"] + 1, proposal_status="draft")
    else:
        update.update(
            proposal_status="rejected",
            errors=state["errors"]
            + [ResearchError(stage="critic", code="unavailable")],
        )
    return update
