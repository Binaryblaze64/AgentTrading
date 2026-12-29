"""Streamlit client. All data and mutations pass through the authenticated API."""

import os
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
import streamlit as st


def api(method, path, payload=None):
    base = os.getenv("AGENTTRADE_API_URL", "http://127.0.0.1:8000")
    url = urlsplit(base)
    if (
        url.scheme != "http"
        or url.hostname not in ("127.0.0.1", "localhost", "::1")
        or url.username
        or url.password
        or url.path not in ("", "/")
        or url.query
        or url.fragment
    ):
        raise ValueError("Dashboard requires the local API")
    with httpx.Client(
        base_url=base, timeout=40, trust_env=False, follow_redirects=False
    ) as client:
        response = client.request(
            method,
            path,
            json=payload,
            headers={
                "Authorization": "Bearer " + st.session_state.get("credential", ""),
                "Idempotency-Key": st.session_state.setdefault(
                    "request_key", str(uuid4())
                ),
            },
        )
    if response.is_error:
        raise ValueError(
            f"API request failed ({response.status_code}); request ID {response.headers.get('X-Request-ID', 'unavailable')}"
        )
    return response.json()


def action(label, path, *, disabled=False):
    if st.button(label, disabled=disabled, key=path):
        api("POST", path, {"confirm": True})
        st.success(label + " recorded. Refresh to see the latest state.")


def research():
    st.subheader("Research workspace")
    st.caption(
        "The supervisor chooses its agents dynamically. Research never submits an order."
    )
    with st.form("research"):
        query = st.text_area("Research question", "DEMO profile", max_chars=6000)
        symbol = st.text_input("Symbol (optional)", max_chars=15)
        session = st.text_input("Conversation ID (optional)", max_chars=100)
        episode = st.text_input("Historical episode ID (optional)", max_chars=128)
        submitted = st.form_submit_button(
            "Start research", disabled=st.session_state.identity["role"] == "viewer"
        )
    if submitted:
        body = {"query": query}
        if symbol:
            body["symbol"] = symbol
        if session:
            body["session"] = session
        if episode:
            body["memory_episode"] = episode
        row = api("POST", "/research", body)
        st.session_state.selected_run = row["id"]
        st.session_state.request_key = str(uuid4())
    runs = api("GET", "/agents/runs?limit=100")["items"]
    if runs:
        options = [r["id"] for r in reversed(runs)]
        chosen = st.selectbox(
            "Saved research run",
            options,
            index=options.index(st.session_state.selected_run)
            if st.session_state.get("selected_run") in options
            else 0,
        )
        show_run(chosen)


@st.fragment(run_every=3)
def show_run(run):
    row = api("GET", "/agents/runs/" + run)
    st.write("Status:", row["status"])
    st.caption("Conversation: " + row["session"])
    activity = api("GET", f"/agents/runs/{run}/activity")["items"]
    if activity:
        st.dataframe(activity, hide_index=True, width="stretch")
    if row.get("error"):
        st.warning(row["error"])
    result = row.get("result")
    if result:
        st.subheader("Research result")
        st.json(result.get("summary"))
        with st.expander("Evidence and citations"):
            st.json(result.get("evidence", []))
        with st.expander("Analyses, critic reviews and proposed decision"):
            st.json(
                {
                    k: result.get(k)
                    for k in ("analyses", "reviews", "proposal", "errors")
                }
            )
        if result.get("proposal") and st.button(
            "Stage reviewed proposal",
            key="stage-" + run,
            disabled=st.session_state.identity["role"] == "viewer",
        ):
            api("POST", "/trade/propose", {"run_id": run})
            st.success("Staged for deterministic risk and human review.")
    if row["status"] not in ("queued", "running") and st.button(
        "Resume saved conversation",
        key="resume-" + run,
        disabled=st.session_state.identity["role"] == "viewer",
    ):
        api("POST", f"/agents/runs/{run}/resume", {"confirm": True})
        st.session_state.request_key = str(uuid4())
        st.info("Resume requested. Refresh the saved-run list.")


def overview():
    st.subheader("Simulated portfolio")
    account = api("GET", "/portfolio")
    cols = st.columns(3)
    for col, (label, key) in zip(
        cols,
        (
            ("Equity", "equity"),
            ("Available cash", "cash"),
            ("Buying power", "buying_power"),
        ),
    ):
        col.metric(label, "$" + str(account.get(key, "Unavailable")))
    st.caption(
        "Current account observation. Unknown profit/loss is not treated as zero."
    )
    st.dataframe(api("GET", "/positions?limit=100")["items"], width="stretch")
    action(
        "Capture portfolio snapshot",
        "/portfolio/capture",
        disabled=st.session_state.identity["role"] == "viewer",
    )
    values = [r["record"] for r in api("GET", "/memory/portfolio?limit=100")["items"]]
    if values:
        st.line_chart(
            [
                {"Captured": r["captured_at"], "Equity": float(r["equity"])}
                for r in values
            ],
            x="Captured",
            y="Equity",
        )
        st.caption(
            "Recorded account equity, including all activity and cash flows. This is not a strategy-return chart."
        )
    else:
        st.info("Capture snapshots to build portfolio history.")


def approvals():
    st.subheader("Human review · simulated trades only")
    st.caption(
        "Approval records a decision. Execution is a separate action and rechecks risk, freshness and the kill switch."
    )
    items = api("GET", "/trade/proposals?limit=100")["items"]
    if not items:
        st.info(
            "No staged proposals. Start research and stage a critic-accepted proposal, or use the operator API for a human-authored proposal."
        )
        return
    chosen = st.selectbox("Proposal", [i["id"] for i in items])
    row = api("GET", "/trade/" + chosen)
    st.write("Status:", row["status"])
    st.json(row["proposal"])
    with st.expander("Risk assessments, approval and execution audit", expanded=True):
        st.json(
            {
                "research_review": row.get("research_review"),
                "approval": row["approval"],
                "audit": row["audit"],
                "order": row["order"],
            }
        )
    confirmed = st.checkbox(
        "I reviewed this exact proposal and its risk assessment.",
        key="review-" + chosen,
    )
    allowed = st.session_state.identity["role"] == "operator" and confirmed
    for label, command, states in (
        ("Approve proposal", "approve", ("pending",)),
        ("Reject proposal", "reject", ("pending",)),
        ("Execute approved simulation", "execute", ("approved",)),
        (
            "Reconcile uncertain order",
            "reconcile",
            ("unknown", "submitting", "accepted", "partially_filled"),
        ),
        ("Cancel open simulated order", "cancel", ("accepted", "partially_filled")),
    ):
        action(
            label,
            f"/trade/{chosen}/{command}",
            disabled=not allowed or row["status"] not in states,
        )


def history():
    st.subheader("Orders and historical memory")
    st.json(api("GET", "/orders?limit=100")["items"])
    kind = st.selectbox(
        "Memory record type", ("episode", "outcome", "reflection", "portfolio")
    )
    after = st.number_input("History cursor", min_value=0, step=1)
    records = api("GET", f"/memory/{kind}?limit=20&after={after}")
    st.json(records)
    st.caption(
        "Reflections are advisory. To create one, ask the research workspace to reflect on an episode; trade episodes require an observed outcome first."
    )
    episode = st.text_input("Episode to link to its latest ledger outcome")
    if st.button(
        "Observe outcome",
        disabled=not episode or st.session_state.identity["role"] == "viewer",
    ):
        api("POST", f"/memory/episode/{episode}/observe", {"confirm": True})
        st.success("Outcome observed without submitting or reconciling an order.")


def credential_changed():
    st.session_state.pop("identity", None)
    st.session_state.pop("selected_run", None)


def main():
    st.set_page_config(page_title="AgentTrade AI", page_icon="◈", layout="wide")
    st.markdown(
        "<style>.block-container{max-width:1180px} h1{letter-spacing:-1px}</style>",
        unsafe_allow_html=True,
    )
    st.title("AgentTrade AI")
    st.caption("RESEARCH WORKSPACE  /  HUMAN REVIEW  /  SIMULATED TRADING")
    with st.sidebar:
        st.subheader("Workspace access")
        st.text_input(
            "API access token",
            type="password",
            key="credential",
            on_change=credential_changed,
        )
        if st.button("Connect"):
            st.session_state.identity = api("GET", "/me")
        if st.button("Disconnect"):
            st.session_state.clear()
            st.rerun()
        if "identity" in st.session_state:
            identity = st.session_state.identity
            st.write(identity["actor"], "·", identity["role"])
            st.caption(identity["account"] + " / " + identity["backend"])
    if "identity" not in st.session_state:
        st.info("Connect with your operator-issued API token to open the workspace.")
        return
    page = st.radio(
        "Workspace", ("Overview", "Research", "Approvals", "History"), horizontal=True
    )
    {
        "Overview": overview,
        "Research": research,
        "Approvals": approvals,
        "History": history,
    }[page]()
    st.divider()
    st.caption(
        "Paper and mock accounts only · Human approval required · Model confidence is uncalibrated"
    )


if __name__ == "__main__":
    try:
        main()
    except (ValueError, httpx.HTTPError):
        st.error(
            "The request could not be completed. Check your connection, role and current record status. No automatic retry was made."
        )
