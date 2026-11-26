#!/usr/bin/env python3
"""Compare ADK 2.15.1 handoff patterns on the same 2-turn Kestrel scenario.

Runs the exact same 2-turn cold-chain refund conversation (KC-88412):
  Turn 1: "My parcel KC-88412 is 38 hours late - can I get a refund?"
  Turn 2: "Yes, please submit it and also tell me Denver hub hours."

Patterns executed through the real google-adk==2.15.1 Runner & session router:
  - transfer      : sub_agents=[claims_specialist] (default mode='chat')
  - agent-tool    : tools=[AgentTool(agent=claims_specialist)]
  - collaborative : sub_agents=[LlmAgent(mode='task' | 'single_turn')]
  - all           : runs all patterns and prints a 76-col comparison matrix

Use --inspect-wiring for an offline wiring audit (flows, auto-injected tools,
single-parent ValidationError & .clone() fix). Pass --live to call real
Gemini models (gemini-3.8-flash + gemini-3.5-flash-lite); default runs the
same ADK 2.15.1 Runner deterministically via BaseLlm at $0.00 cost.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import time
import warnings
from pathlib import Path
from typing import Any, AsyncGenerator

# Suppress ADK internal deprecation/cache noise so terminal stays <= 22 lines
warnings.filterwarnings("ignore", category=DeprecationWarning, module="google\\.adk")
logging.getLogger("google_adk").setLevel(logging.ERROR)
logging.getLogger("google_genai").setLevel(logging.ERROR)

from google.adk.agents import LlmAgent  # noqa: E402
from google.adk.models.base_llm import BaseLlm  # noqa: E402
from google.adk.models.llm_request import LlmRequest  # noqa: E402
from google.adk.models.llm_response import LlmResponse  # noqa: E402
from google.adk.runners import Runner  # noqa: E402
from google.adk.sessions import InMemorySessionService  # noqa: E402
from google.adk.tools.base_tool import BaseTool  # noqa: E402
from google.genai import types  # noqa: E402
from pydantic import Field  # noqa: E402

from kestrel_handoffs.common import (  # noqa: E402
    COORDINATOR_MODEL,
    PARCEL_ID,
    SPECIALIST_MODEL,
    TURN_1_PROMPT,
    TURN_2_PROMPT,
)
from kestrel_handoffs.pattern_agent_tool import build_agent_tool_agent  # noqa: E402
from kestrel_handoffs.pattern_collaborative import (  # noqa: E402
    build_collaborative_agent,
)
from kestrel_handoffs.pattern_transfer import (  # noqa: E402
    build_transfer_agent,
    demonstrate_single_parent_clone,
)

MAX_WIDTH = 76
RULE = "-" * MAX_WIDTH
HEAVY = "=" * MAX_WIDTH


class ScriptedHandoffLlm(BaseLlm):
    """Deterministic BaseLlm driving the real google-adk 2.15.1 Runner."""

    model: str = "scripted-adk-2.15"
    responses: list[Any] = Field(default_factory=list)
    call_log: list[dict[str, Any]] = Field(default_factory=list)

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        idx = len(self.call_log)
        tool_names: list[str] = []
        if llm_request.config and llm_request.config.tools:
            for tool_entry in llm_request.config.tools:
                if tool_entry.function_declarations:
                    tool_names.extend(
                        fd.name
                        for fd in tool_entry.function_declarations
                        if fd.name
                    )
        self.call_log.append(
            {
                "call_index": idx,
                "tools": tool_names,
                "content_turns": len(llm_request.contents or []),
            }
        )
        if idx >= len(self.responses):
            content = types.Content(
                role="model",
                parts=[types.Part.from_text(text="Completed request.")],
            )
        else:
            content = self.responses[idx]
        yield LlmResponse(content=content, turn_complete=True)


def _fc(name: str, args: dict[str, Any]) -> types.Part:
    return types.Part.from_function_call(name=name, args=args)


def _txt(text: str) -> types.Part:
    return types.Part.from_text(text=text)


def _model_msg(*parts: types.Part) -> types.Content:
    return types.Content(role="model", parts=list(parts))


def _scripted_models_for(
    pattern: str,
    *,
    disallow_return: bool = False,
    skip_summarization: bool = False,
    collab_mode: str = "task",
) -> tuple[ScriptedHandoffLlm, ScriptedHandoffLlm]:
    """Return realistic scripted BaseLlm pair matching live Gemini behavior."""
    if pattern == "transfer" and not disallow_return:
        disp = ScriptedHandoffLlm(
            model="scripted-gemini-3.8-flash",
            responses=[
                _model_msg(
                    _fc("transfer_to_agent", {"agent_name": "claims_specialist"})
                ),
                _model_msg(_fc("lookup_hub_hours", {"city": "Denver"})),
                _model_msg(
                    _txt("CLM-88412 ($45) filed; Denver hub 06:00-22:00 MT.")
                ),
            ],
        )
        claims = ScriptedHandoffLlm(
            model="scripted-gemini-3.5-flash-lite",
            responses=[
                _model_msg(
                    _fc(
                        "adjudicate_delay_claim",
                        {"parcel_id": PARCEL_ID, "action": "quote"},
                    )
                ),
                _model_msg(_txt("KC-88412 eligible ($45). Confirm?")),
                _model_msg(
                    _fc(
                        "adjudicate_delay_claim",
                        {"parcel_id": PARCEL_ID, "action": "submit"},
                    )
                ),
                _model_msg(
                    _fc("transfer_to_agent", {"agent_name": "dispatch"})
                ),
            ],
        )
        return disp, claims

    if pattern == "transfer" and disallow_return:
        disp = ScriptedHandoffLlm(
            model="scripted-gemini-3.8-flash",
            responses=[
                _model_msg(
                    _fc("transfer_to_agent", {"agent_name": "claims_specialist"})
                ),
                _model_msg(_fc("lookup_hub_hours", {"city": "Denver"})),
                _model_msg(
                    _txt("Dispatch re-entered T2; Denver hub 06:00-22:00 MT.")
                ),
            ],
        )
        claims = ScriptedHandoffLlm(
            model="scripted-gemini-3.5-flash-lite",
            responses=[
                _model_msg(
                    _fc(
                        "adjudicate_delay_claim",
                        {"parcel_id": PARCEL_ID, "action": "quote"},
                    )
                ),
                _model_msg(_txt("KC-88412 eligible ($45). Confirm?")),
            ],
        )
        return disp, claims

    if pattern == "agent-tool" and not skip_summarization:
        disp = ScriptedHandoffLlm(
            model="scripted-gemini-3.8-flash",
            responses=[
                _model_msg(
                    _fc(
                        "claims_specialist",
                        {"request": "Quote delay refund for KC-88412 (38h late)"},
                    )
                ),
                _model_msg(_txt("KC-88412 eligible ($45). Submit claim?")),
                _model_msg(
                    _fc(
                        "claims_specialist",
                        {"request": "Submit delay refund for KC-88412"},
                    ),
                    _fc("lookup_hub_hours", {"city": "Denver"}),
                ),
                _model_msg(
                    _txt("CLM-88412 ($45) filed; Denver hub 06:00-22:00 MT.")
                ),
            ],
        )
        claims = ScriptedHandoffLlm(
            model="scripted-gemini-3.5-flash-lite",
            responses=[
                _model_msg(
                    _fc(
                        "adjudicate_delay_claim",
                        {"parcel_id": PARCEL_ID, "action": "quote"},
                    )
                ),
                _model_msg(_txt("KC-88412 eligible for $45 (CLM-88412).")),
                _model_msg(
                    _fc(
                        "adjudicate_delay_claim",
                        {"parcel_id": PARCEL_ID, "action": "submit"},
                    )
                ),
                _model_msg(_txt("Submitted CLM-88412 for $45 refund.")),
            ],
        )
        return disp, claims

    if pattern == "agent-tool" and skip_summarization:
        disp = ScriptedHandoffLlm(
            model="scripted-gemini-3.8-flash",
            responses=[
                _model_msg(
                    _fc(
                        "claims_specialist",
                        {"request": "Quote delay refund for KC-88412 (38h late)"},
                    )
                ),
                _model_msg(
                    _fc(
                        "claims_specialist",
                        {"request": "Submit delay refund for KC-88412"},
                    ),
                    _fc("lookup_hub_hours", {"city": "Denver"}),
                ),
            ],
        )
        claims = ScriptedHandoffLlm(
            model="scripted-gemini-3.5-flash-lite",
            responses=[
                _model_msg(
                    _fc(
                        "adjudicate_delay_claim",
                        {"parcel_id": PARCEL_ID, "action": "quote"},
                    )
                ),
                _model_msg(_txt("KC-88412 eligible ($45, CLM-88412). Confirm?")),
                _model_msg(
                    _fc(
                        "adjudicate_delay_claim",
                        {"parcel_id": PARCEL_ID, "action": "submit"},
                    )
                ),
                _model_msg(_txt("Submitted CLM-88412 for $45.")),
            ],
        )
        return disp, claims

    if pattern == "collaborative" and collab_mode == "task":
        disp = ScriptedHandoffLlm(
            model="scripted-gemini-3.8-flash",
            responses=[
                _model_msg(
                    _fc(
                        "claims_specialist",
                        {"request": "Handle KC-88412 cold-chain delay refund"},
                    )
                ),
                _model_msg(_fc("lookup_hub_hours", {"city": "Denver"})),
                _model_msg(
                    _txt("CLM-88412 ($45) filed; Denver hub 06:00-22:00 MT.")
                ),
            ],
        )
        claims = ScriptedHandoffLlm(
            model="scripted-gemini-3.5-flash-lite",
            responses=[
                _model_msg(
                    _fc(
                        "adjudicate_delay_claim",
                        {"parcel_id": PARCEL_ID, "action": "quote"},
                    )
                ),
                _model_msg(_txt("KC-88412 eligible ($45). Confirm?")),
                _model_msg(
                    _fc(
                        "adjudicate_delay_claim",
                        {"parcel_id": PARCEL_ID, "action": "submit"},
                    )
                ),
                _model_msg(
                    _fc(
                        "finish_task",
                        {"result": "Submitted CLM-88412 for $45 refund."},
                    )
                ),
            ],
        )
        return disp, claims

    # collaborative + single_turn
    disp = ScriptedHandoffLlm(
        model="scripted-gemini-3.8-flash",
        responses=[
            _model_msg(
                _fc(
                    "claims_specialist",
                    {"request": "Quote delay refund for KC-88412"},
                )
            ),
            _model_msg(_txt("KC-88412 eligible ($45). Submit claim?")),
            _model_msg(
                _fc(
                    "claims_specialist",
                    {"request": "Submit delay refund for KC-88412"},
                ),
                _fc("lookup_hub_hours", {"city": "Denver"}),
            ),
            _model_msg(
                _txt("CLM-88412 ($45) filed; Denver hub 06:00-22:00 MT.")
            ),
        ],
    )
    claims = ScriptedHandoffLlm(
        model="scripted-gemini-3.5-flash-lite",
        responses=[
            _model_msg(
                _fc(
                    "adjudicate_delay_claim",
                    {"parcel_id": PARCEL_ID, "action": "quote"},
                )
            ),
            _model_msg(_txt("KC-88412 eligible for $45 (CLM-88412).")),
            _model_msg(
                _fc(
                    "adjudicate_delay_claim",
                    {"parcel_id": PARCEL_ID, "action": "submit"},
                )
            ),
            _model_msg(_txt("Submitted CLM-88412 for $45 refund.")),
        ],
    )
    return disp, claims


def _attach_llm_counters(
    root: LlmAgent,
    specialist: LlmAgent,
) -> dict[str, Any]:
    """Attach lightweight before_model_callbacks to count LLM calls & history."""
    stats: dict[str, Any] = {
        "llm_calls": {"dispatch": 0, "claims_specialist": 0},
        "specialist_history_counts": [],
        "turn_llm_calls": {1: 0, 2: 0},
        "current_turn": 1,
    }

    def _on_dispatch(_ctx: Any, _req: LlmRequest) -> None:
        stats["llm_calls"]["dispatch"] += 1
        stats["turn_llm_calls"][stats["current_turn"]] += 1
        return None

    def _on_specialist(_ctx: Any, req: LlmRequest) -> None:
        stats["llm_calls"]["claims_specialist"] += 1
        stats["turn_llm_calls"][stats["current_turn"]] += 1
        stats["specialist_history_counts"].append(len(req.contents or []))
        return None

    root.before_model_callback = _on_dispatch
    specialist.before_model_callback = _on_specialist
    return stats


def _find_specialist(root: LlmAgent) -> LlmAgent:
    if root.sub_agents:
        return root.sub_agents[0]  # type: ignore[return-value]
    for tool in root.tools:
        agent = getattr(tool, "agent", None)
        if isinstance(agent, LlmAgent):
            return agent
    raise RuntimeError("Could not locate claims_specialist inside root agent")


def _build_pattern(
    pattern: str,
    *,
    live: bool,
    disallow_return: bool,
    skip_summarization: bool,
    collab_mode: str,
) -> tuple[LlmAgent, str]:
    if live:
        c_model: Any = COORDINATOR_MODEL
        s_model: Any = SPECIALIST_MODEL
    else:
        c_model, s_model = _scripted_models_for(
            pattern,
            disallow_return=disallow_return,
            skip_summarization=skip_summarization,
            collab_mode=collab_mode,
        )

    if pattern == "transfer":
        label = (
            "Transfer (disallow_return=True)"
            if disallow_return
            else "Transfer (sub_agents / chat)"
        )
        return (
            build_transfer_agent(
                coordinator_model=c_model,
                specialist_model=s_model,
                disallow_return=disallow_return,
            ),
            label,
        )
    if pattern == "agent-tool":
        label = (
            "AgentTool (skip_sum=True)"
            if skip_summarization
            else "AgentTool (skip_sum=False)"
        )
        return (
            build_agent_tool_agent(
                coordinator_model=c_model,
                specialist_model=s_model,
                skip_summarization=skip_summarization,
            ),
            label,
        )
    if pattern == "collaborative":
        label = f"Collab (mode='{collab_mode}')"
        return (
            build_collaborative_agent(
                coordinator_model=c_model,
                specialist_model=s_model,
                collab_mode=collab_mode,  # type: ignore[arg-type]
            ),
            label,
        )
    raise ValueError(f"Unknown pattern: {pattern}")


def _compress_chain(authors: list[str]) -> str:
    dedup: list[str] = []
    for a in authors:
        if not dedup or dedup[-1] != a:
            dedup.append(a)
    return " -> ".join(dedup) if dedup else "(none)"


async def run_pattern_trace(
    pattern: str,
    *,
    live: bool = False,
    disallow_return: bool = False,
    skip_summarization: bool = False,
    collab_mode: str = "task",
) -> dict[str, Any]:
    """Execute the 2-turn Kestrel scenario through ADK 2.15.1 Runner."""
    root, label = _build_pattern(
        pattern,
        live=live,
        disallow_return=disallow_return,
        skip_summarization=skip_summarization,
        collab_mode=collab_mode,
    )
    specialist = _find_specialist(root)
    stats = _attach_llm_counters(root, specialist)

    session_service = InMemorySessionService()
    await session_service.create_session(
        app_name="kestrel_handoffs", user_id="customer_1", session_id="s_kc88412"
    )
    runner = Runner(
        agent=root,
        app_name="kestrel_handoffs",
        session_service=session_service,
    )

    turn_events: dict[int, list[dict[str, Any]]] = {1: [], 2: []}
    t0 = time.monotonic()

    for turn_num, prompt in [(1, TURN_1_PROMPT), (2, TURN_2_PROMPT)]:
        stats["current_turn"] = turn_num
        msg = types.Content(
            role="user", parts=[types.Part.from_text(text=prompt)]
        )
        async for ev in runner.run_async(
            user_id="customer_1",
            session_id="s_kc88412",
            new_message=msg,
        ):
            fcs: list[str] = []
            frs: list[str] = []
            text = ""
            if ev.content and ev.content.parts:
                for p in ev.content.parts:
                    if p.function_call and p.function_call.name:
                        fcs.append(p.function_call.name)
                    elif p.function_response and p.function_response.name:
                        frs.append(p.function_response.name)
                    elif p.text:
                        text += p.text
            turn_events[turn_num].append(
                {
                    "author": ev.author,
                    "branch": ev.branch,
                    "fcs": fcs,
                    "frs": frs,
                    "transfer_to": ev.actions.transfer_to_agent
                    if ev.actions
                    else None,
                    "skip_sum": bool(
                        ev.actions and ev.actions.skip_summarization
                    ),
                    "final": ev.is_final_response(),
                    "text": text.strip(),
                }
            )

    elapsed_s = round(time.monotonic() - t0, 2)

    t1_authors = [
        e["author"] for e in turn_events[1] if e["author"] != "user"
    ]
    t2_authors = [
        e["author"] for e in turn_events[2] if e["author"] != "user"
    ]
    t1_final_author = next(
        (e["author"] for e in reversed(turn_events[1]) if e["final"]),
        t1_authors[-1] if t1_authors else "unknown",
    )
    t2_first_handler = t2_authors[0] if t2_authors else "unknown"
    t2_final_author = next(
        (e["author"] for e in reversed(turn_events[2]) if e["final"]),
        t2_authors[-1] if t2_authors else "unknown",
    )

    spec_branches = sorted(
        {
            e["branch"]
            for turn in (1, 2)
            for e in turn_events[turn]
            if e["author"] == "claims_specialist" and e["branch"]
        }
    )
    used_transfer = any(
        e["transfer_to"]
        for turn in (1, 2)
        for e in turn_events[turn]
    )
    used_finish_task = any(
        "finish_task" in e["fcs"]
        for turn in (1, 2)
        for e in turn_events[turn]
    )

    if pattern == "transfer":
        history_scope = "Shared root session (branch=None)"
        return_mode = (
            "Runner fallback (no transfer tool)"
            if disallow_return
            else "Manual transfer_to_agent('dispatch')"
        )
        control_after_t1 = (
            "dispatch (leaf disallow_return=True)"
            if disallow_return
            else "claims_specialist (owns Turn 2)"
        )
    elif pattern == "agent-tool":
        history_scope = "Fresh nested session (request only)"
        return_mode = (
            "Auto tool return (skip synthesis)"
            if skip_summarization
            else "Auto tool return -> dispatch reply"
        )
        control_after_t1 = "dispatch (always owns Turn 2)"
    elif collab_mode == "task":
        history_scope = "Isolated sub-branch (claims@<id>)"
        return_mode = "Auto return via finish_task()"
        control_after_t1 = "claims_specialist (until finish_task)"
    else:
        history_scope = "Isolated per-call sub-branch (inline)"
        return_mode = "Auto return (parallel-capable)"
        control_after_t1 = "dispatch (always owns Turn 2)"

    return {
        "pattern": pattern,
        "label": label,
        "collab_mode": collab_mode if pattern == "collaborative" else None,
        "disallow_return": disallow_return,
        "skip_summarization": skip_summarization,
        "backend": "live-gemini" if live else "adk-runner-scripted",
        "elapsed_s": elapsed_s,
        "t1_chain": _compress_chain(t1_authors),
        "t2_chain": _compress_chain(t2_authors),
        "t1_final_author": t1_final_author,
        "t2_first_handler": t2_first_handler,
        "t2_final_author": t2_final_author,
        "history_scope": history_scope,
        "return_mode": return_mode,
        "control_after_t1": control_after_t1,
        "llm_calls_total": sum(stats["llm_calls"].values()),
        "llm_calls_dispatch": stats["llm_calls"]["dispatch"],
        "llm_calls_specialist": stats["llm_calls"]["claims_specialist"],
        "turn_llm_calls": stats["turn_llm_calls"],
        "specialist_history_counts": stats["specialist_history_counts"],
        "specialist_branches": spec_branches,
        "used_transfer": used_transfer,
        "used_finish_task": used_finish_task,
        "events": turn_events,
    }


def _short(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    return text[: width - 3] + "..."


def format_single_trace(result: dict[str, Any]) -> str:
    """Format one pattern's 2-turn trace cleanly within <=76 cols & <=22 lines."""
    lines: list[str] = [
        HEAVY,
        _short(
            f"KESTREL HANDOFF TRACE: {result['label']} [{result['backend']}]",
            MAX_WIDTH,
        ),
        RULE,
        _short(f"T1 User: {TURN_1_PROMPT}", MAX_WIDTH),
    ]
    for ev in result["events"][1]:
        if ev["author"] == "user":
            continue
        detail = _format_event_detail(ev)
        if detail:
            lines.append(_short(f"  T1 [{ev['author']}] {detail}", MAX_WIDTH))

    lines.append(_short(f"T2 User: {TURN_2_PROMPT}", MAX_WIDTH))
    for ev in result["events"][2]:
        if ev["author"] == "user" and not ev["frs"]:
            continue
        detail = _format_event_detail(ev)
        if detail:
            lines.append(_short(f"  T2 [{ev['author']}] {detail}", MAX_WIDTH))

    lines.extend(
        [
            RULE,
            _short(f"T1 Chain  : {result['t1_chain']}", MAX_WIDTH),
            _short(
                f"T2 First  : {result['t2_first_handler']} | "
                f"Final: {result['t2_final_author']}",
                MAX_WIDTH,
            ),
            _short(f"History   : {result['history_scope']}", MAX_WIDTH),
            _short(f"Return    : {result['return_mode']}", MAX_WIDTH),
            _short(
                f"Control   : {result['control_after_t1']} | "
                f"LLM calls: {result['llm_calls_total']} "
                f"(D:{result['llm_calls_dispatch']}/"
                f"C:{result['llm_calls_specialist']})",
                MAX_WIDTH,
            ),
            HEAVY,
        ]
    )
    return "\n".join(lines)


def _format_event_detail(ev: dict[str, Any]) -> str:
    tag = " [branch]" if ev["branch"] else ""
    if ev["transfer_to"]:
        return f"-> transfer_to_agent('{ev['transfer_to']}')"
    if ev["fcs"]:
        return f"calls {', '.join(ev['fcs'])}{tag}"
    if ev["frs"] and ev["author"] == "user":
        return f"auto-return FR({', '.join(ev['frs'])}) -> dispatch"
    if ev["final"] and ev["text"]:
        skip = " [skip_sum]" if ev["skip_sum"] else ""
        return f"FINAL{skip}{tag}: {ev['text']}"
    return ""


def format_all_summary(results: list[dict[str, Any]]) -> str:
    """Format compact 4-row side-by-side comparison matrix (<=76 cols, <=20 lines)."""
    lines: list[str] = [
        HEAVY,
        "KESTREL KC-88412 HANDOFFS: 2-TURN OWNERSHIP & CONTEXT COMPARISON (ADK 2.15)",
        RULE,
        "Pattern           | T2 First Handler  | Return Path       | Hist | LLM",
        RULE,
    ]
    short_map = {
        "Transfer (sub_agents / chat)": ("Transfer (chat)", "Manual transfer", "Full"),
        "AgentTool (skip_sum=False)": ("AgentTool (F)", "Tool -> dispatch", "None"),
        "Collab (mode='task')": ("Collab (task)", "Auto finish_task", "SubB"),
        "Collab (mode='single_turn')": ("Collab (1-turn)", "Auto inline/par", "SubB"),
    }
    for res in results:
        p_name, ret_short, hist_short = short_map.get(
            res["label"],
            (_short(res["label"], 17), _short(res["return_mode"], 17), "Spec"),
        )
        t2_first = res["t2_first_handler"]
        llm = f"{res['llm_calls_total']}({res['llm_calls_dispatch']}/{res['llm_calls_specialist']})"
        row = (
            f"{p_name:<17} | {t2_first:<17} | {ret_short:<17} | "
            f"{hist_short:<4} | {llm}"
        )
        lines.append(_short(row, MAX_WIDTH))

    lines.extend(
        [
            RULE,
            "Turn 1: 'My parcel KC-88412 is 38 hours late - can I get a refund?'",
            "Turn 2: 'Yes, please submit it and also tell me Denver hub hours.'",
            "Hist  : Full=shared root session | None=fresh runner | SubB=sub-branch",
            "LLM   : Total(Dispatch/Claims) across T1+T2 on real google-adk 2.15.1",
            "Key   : Transfer hands over T2; AgentTool/1-turn keep Dispatch;",
            "        Collab task lets Claims ask T1->T2 then auto-returns!",
            HEAVY,
        ]
    )
    return "\n".join(lines)


def inspect_wiring() -> str:
    """Inspect real google-adk 2.15.1 agent graphs offline ($0.00, 0 API calls)."""
    t_chat = build_transfer_agent(disallow_return=False)
    t_lock = build_transfer_agent(disallow_return=True)
    a_tool = build_agent_tool_agent(skip_summarization=False)
    c_task = build_collaborative_agent(collab_mode="task")
    c_1trn = build_collaborative_agent(collab_mode="single_turn")
    clone_proof = demonstrate_single_parent_clone()

    def _row(name: str, root: LlmAgent) -> str:
        spec = _find_specialist(root)
        d_tools = [
            type(t).__name__
            for t in root.tools
            if isinstance(t, BaseTool)
        ]
        s_tools = [
            t.name
            for t in spec.tools
            if isinstance(t, BaseTool)
        ]
        d_tag = d_tools[0] if d_tools else "transfer_to_agent"
        s_tag = ",".join(s_tools) if s_tools else type(spec._llm_flow).__name__
        parent = spec.parent_agent.name if spec.parent_agent else "None"
        return _short(
            f"{name:<12} | {str(spec.mode):<11} | {parent:<8} | "
            f"{d_tag:<20} | {s_tag}",
            MAX_WIDTH,
        )

    lines = [
        HEAVY,
        "ADK 2.15.1 OFFLINE WIRING AUDIT (Flows, Auto-Tools, Single-Parent Rule)",
        RULE,
        "Pattern      | Child Mode  | Parent   | Dispatch Tool/Flow   | Child",
        RULE,
        _row("Transfer", t_chat),
        _row("Xfer Locked", t_lock),
        _row("AgentTool", a_tool),
        _row("Collab Task", c_task),
        _row("Collab 1Turn", c_1trn),
        RULE,
        _short(f"Single-Parent Trap: {clone_proof['duplicate_error']}", MAX_WIDTH),
        _short(
            f"Fix via .clone()  : parent_one={clone_proof['parent_one']} | "
            f"cloned_parent={clone_proof['cloned_parent']}",
            MAX_WIDTH,
        ),
        "Note: disallow_transfer_to_parent=True -> leaf SingleFlow + T2 root",
        HEAVY,
    ]
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compare ADK 2.15.1 transfer, AgentTool, and collaborative handoffs."
    )
    parser.add_argument(
        "--pattern",
        choices=["transfer", "agent-tool", "collaborative", "all"],
        default="all",
        help="Which handoff pattern to execute (default: all).",
    )
    parser.add_argument(
        "--collab-mode",
        choices=["task", "single_turn"],
        default="task",
        help="Collaborative sub-agent mode when --pattern=collaborative.",
    )
    parser.add_argument(
        "--disallow-return",
        action="store_true",
        help="Set disallow_transfer_to_parent=True & disallow_transfer_to_peers=True.",
    )
    parser.add_argument(
        "--skip-summarization",
        action="store_true",
        help="Set skip_summarization=True on AgentTool.",
    )
    parser.add_argument(
        "--inspect-wiring",
        action="store_true",
        help="Run offline ADK 2.15.1 wiring & .clone() audit only.",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Call live Gemini models (gemini-3.8-flash + gemini-3.5-flash-lite).",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional path to save structured JSON trace results.",
    )
    return parser.parse_args(argv)


async def _run_cli(args: argparse.Namespace) -> int:
    if args.inspect_wiring:
        print(inspect_wiring())
        return 0

    if args.pattern == "all":
        results = [
            await run_pattern_trace("transfer", live=args.live),
            await run_pattern_trace("agent-tool", live=args.live),
            await run_pattern_trace(
                "collaborative", live=args.live, collab_mode="task"
            ),
            await run_pattern_trace(
                "collaborative", live=args.live, collab_mode="single_turn"
            ),
        ]
        print(format_all_summary(results))
        if args.json_out:
            args.json_out.write_text(json.dumps(results, indent=2), encoding="utf-8")
        return 0

    result = await run_pattern_trace(
        args.pattern,
        live=args.live,
        disallow_return=args.disallow_return,
        skip_summarization=args.skip_summarization,
        collab_mode=args.collab_mode,
    )
    print(format_single_trace(result))
    if args.json_out:
        args.json_out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    return asyncio.run(_run_cli(args))


if __name__ == "__main__":
    sys.exit(main())
