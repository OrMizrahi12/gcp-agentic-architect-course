#!/usr/bin/env python3
"""Deterministic state-machine simulator for Kestrel Couriers' Refund Verification Flow.

Models Google Cloud Conversational Agents (Dialogflow CX) concepts faithfully:
  - 5-step Page Lifecycle:
      1. Entry fulfillment (runs once on page activation)
      2. Form pre-fill (copies matching session/intent params into form params)
      3. Evaluate in-scope state handlers (transition target exits immediately)
      4. Prompt next unfilled required form parameter (unless a reprompt ran)
      5. Send response queue and wait for user input -> fill param -> loop to step 3
  - 3-phase Handler Evaluation Order:
      Phase 1: Intent routes (page -> page groups -> flow -> flow groups)
      Phase 2: Condition-only routes (page -> page groups -> flow [Start Page ONLY])
      Phase 3: Event handlers (parameter reprompt -> page -> flow)
  - Consumption & stopping rules:
      * Intents and events are consumed on first match.
      * Conditions are NOT consumed; multiple routes without transitions all run.
      * Any handler with a transition target halts evaluation immediately.
      * webhook.error.* fires only when the failing route had NO transition target.
  - CX Agent Studio Flow-Based Agent black-box handoff:
      * Maps explicit input variables in before DetectIntent, runs until END_SESSION,
        and returns only mapped output variables back to the parent router.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any, Callable


TRACKING_ID_PATTERN = re.compile(r"^KSL-[0-9]{4}$")

REFUND_REASON_SYNONYMS: dict[str, str] = {
    "damaged": "damaged",
    "broken": "damaged",
    "crushed": "damaged",
    "cracked": "damaged",
    "late": "late",
    "delayed": "late",
    "overdue": "late",
    "missed delivery": "late",
    "lost": "lost",
    "missing": "lost",
    "never arrived": "lost",
}

CANCEL_TRAINING_PHRASES: tuple[str, ...] = (
    "cancel this refund",
    "never mind, cancel the refund",
    "stop the refund process",
    "actually, forget the refund",
    "i changed my mind, cancel it",
    "abort refund verification",
)

START_PAGE = "START_PAGE"
END_SESSION = "END_SESSION"


@dataclass
class TurnResult:
    active_page: str
    responses: list[str]
    execution_steps: list[str]
    session_params: dict[str, Any]
    session_ended: bool


def match_intent(utterance: str) -> str | None:
    norm = utterance.strip().lower()
    if norm in CANCEL_TRAINING_PHRASES or "cancel" in norm or "abort refund" in norm:
        return "refund.cancel"
    return None


def parse_tracking_id(utterance: str) -> str | None:
    cleaned = utterance.strip().upper()
    if TRACKING_ID_PATTERN.match(cleaned):
        return cleaned
    return None


def parse_order_amount(utterance: str) -> float | None:
    cleaned = utterance.strip().lstrip("$").replace(",", "")
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return value if value >= 0 else None


def parse_refund_reason(utterance: str) -> str | None:
    cleaned = utterance.strip().lower()
    return REFUND_REASON_SYNONYMS.get(cleaned)


def _fmt_amount(amount: Any) -> str:
    if isinstance(amount, (int, float)):
        if float(amount).is_integer():
            return str(int(amount))
        return f"{amount:g}"
    return str(amount)


@dataclass
class Route:
    name: str
    scope: str  # "page" | "flow"
    intent: str | None = None
    condition: Callable[[dict[str, Any], dict[str, Any]], bool] | None = None
    response: str | None = None
    presets: dict[str, Any] = field(default_factory=dict)
    target: str | None = None
    webhook_error: str | None = None  # optional simulated webhook event

    @property
    def is_intent_route(self) -> bool:
        return self.intent is not None

    @property
    def is_condition_only(self) -> bool:
        return self.intent is None and self.condition is not None


@dataclass
class EventHandler:
    name: str
    scope: str  # "parameter" | "page" | "flow"
    event: str
    response: str
    presets: dict[str, Any] = field(default_factory=dict)
    target: str | None = None


@dataclass
class FormParameter:
    name: str
    parser: Callable[[str], Any]
    prompt: str
    required: bool = True
    reprompt_handlers: list[EventHandler] = field(default_factory=list)


@dataclass
class Page:
    name: str
    entry_fulfillment: Callable[[dict[str, Any]], str] | None = None
    form_params: list[FormParameter] = field(default_factory=list)
    routes: list[Route] = field(default_factory=list)
    event_handlers: list[EventHandler] = field(default_factory=list)


class RefundVerificationFlow:
    """Deterministic implementation of Kestrel's Default Start Flow."""

    def __init__(
        self,
        *,
        initial_session_params: dict[str, Any] | None = None,
        extra_flow_condition_routes: list[Route] | None = None,
        simulate_verify_webhook_timeout: bool = False,
        verify_webhook_has_target: bool = False,
    ) -> None:
        self.session_params: dict[str, Any] = dict(initial_session_params or {})
        self.active_page: str = START_PAGE
        self.page_form_values: dict[str, Any] = {}
        self.prompted_param: str | None = None
        self.param_no_match_counts: dict[str, int] = {}
        self.session_ended: bool = False
        self._simulate_verify_webhook_timeout = simulate_verify_webhook_timeout
        self._verify_webhook_has_target = verify_webhook_has_target

        self.flow_routes: list[Route] = [
            Route(
                name="flow:refund.cancel",
                scope="flow",
                intent="refund.cancel",
                response="Flow-level cancellation: ending your refund request now.",
                presets={"refund_decision": "cancelled", "escalation_required": "false"},
                target=END_SESSION,
            ),
            Route(
                name="flow:true->Collect Order Info",
                scope="flow",
                condition=lambda s, p: True,
                target="Collect Order Info",
            ),
        ]
        if extra_flow_condition_routes:
            self.flow_routes.extend(extra_flow_condition_routes)

        self.flow_event_handlers: list[EventHandler] = [
            EventHandler(
                name="flow:sys.no-match-default",
                scope="flow",
                event="sys.no-match-default",
                response="I didn't catch that. You can provide your refund details or say cancel to stop.",
            ),
            EventHandler(
                name="flow:sys.no-input-default",
                scope="flow",
                event="sys.no-input-default",
                response="I didn't receive a response. Please reply with your refund details or say cancel.",
            ),
            EventHandler(
                name="flow:webhook.error",
                scope="flow",
                event="webhook.error",
                response="Our refund backend hit an unexpected error. Routing you to a specialist.",
                presets={"refund_decision": "escalated", "escalation_required": "true"},
                target="Escalate to Human",
            ),
        ]

        verify_routes: list[Route] = []
        if simulate_verify_webhook_timeout:
            verify_routes.append(
                Route(
                    name="page:verify_webhook_call",
                    scope="page",
                    condition=lambda s, p: True,
                    target="Confirm Refund" if verify_webhook_has_target else None,
                    webhook_error="webhook.error.timeout",
                )
            )
        verify_routes.extend(
            [
                Route(
                    name="page:order_amount > 50",
                    scope="page",
                    condition=lambda s, p: float(s.get("order_amount", 0)) > 50,
                    presets={"refund_decision": "escalated", "escalation_required": "true"},
                    target="Escalate to Human",
                ),
                Route(
                    name="page:order_amount <= 50",
                    scope="page",
                    condition=lambda s, p: float(s.get("order_amount", 0)) <= 50,
                    presets={"refund_decision": "approved", "escalation_required": "false"},
                    target="Confirm Refund",
                ),
            ]
        )

        self.pages: dict[str, Page] = {
            START_PAGE: Page(name=START_PAGE),
            "Collect Order Info": Page(
                name="Collect Order Info",
                entry_fulfillment=lambda s: "I'll walk you through our refund verification step by step.",
                form_params=[
                    FormParameter(
                        name="tracking_id",
                        parser=parse_tracking_id,
                        prompt="What is your Kestrel tracking number, formatted like KSL-1042?",
                        reprompt_handlers=[
                            EventHandler(
                                name="param:tracking_id:sys.no-match-1",
                                scope="parameter",
                                event="sys.no-match-1",
                                response=(
                                    "That doesn't match a Kestrel tracking number. "
                                    "Please enter KSL followed by four digits, like KSL-1042."
                                ),
                            ),
                            EventHandler(
                                name="param:tracking_id:sys.no-match-2",
                                scope="parameter",
                                event="sys.no-match-2",
                                response=(
                                    "I still can't validate that tracking format, "
                                    "so I'm transferring you to a specialist."
                                ),
                                presets={"refund_decision": "escalated", "escalation_required": "true"},
                                target="Escalate to Human",
                            ),
                        ],
                    ),
                    FormParameter(
                        name="order_amount",
                        parser=parse_order_amount,
                        prompt="What was the total order amount in US dollars?",
                    ),
                    FormParameter(
                        name="refund_reason",
                        parser=parse_refund_reason,
                        prompt="What is the reason for the refund: damaged, late, or lost?",
                    ),
                ],
                routes=[
                    Route(
                        name="page:Collect Order Info:refund.cancel",
                        scope="page",
                        intent="refund.cancel",
                        response="Refund verification cancelled during order collection. Nothing was submitted.",
                        presets={"refund_decision": "cancelled", "escalation_required": "false"},
                        target=END_SESSION,
                    ),
                    Route(
                        name='page:$page.params.status = "FINAL"',
                        scope="page",
                        condition=lambda s, p: p.get("status") == "FINAL",
                        target="Verify Eligibility",
                    ),
                ],
            ),
            "Verify Eligibility": Page(
                name="Verify Eligibility",
                entry_fulfillment=lambda s: (
                    f"Checking refund eligibility for parcel {s.get('tracking_id')}, "
                    f"order amount ${_fmt_amount(s.get('order_amount'))}, "
                    f"reason: {s.get('refund_reason')}."
                ),
                routes=verify_routes,
                event_handlers=[
                    EventHandler(
                        name="page:Verify Eligibility:webhook.error.timeout",
                        scope="page",
                        event="webhook.error.timeout",
                        response=(
                            "Our refund verification service timed out. "
                            "Routing you to a specialist so you don't lose progress."
                        ),
                        presets={"refund_decision": "escalated", "escalation_required": "true"},
                        target="Escalate to Human",
                    )
                ],
            ),
            "Confirm Refund": Page(
                name="Confirm Refund",
                entry_fulfillment=lambda s: (
                    f"Approved: your ${_fmt_amount(s.get('order_amount'))} refund for parcel "
                    f"{s.get('tracking_id')} ({s.get('refund_reason')}) is confirmed. "
                    f"Reference number: REF-{s.get('tracking_id')}."
                ),
                routes=[
                    Route(
                        name="page:Confirm Refund:true->END_SESSION",
                        scope="page",
                        condition=lambda s, p: True,
                        target=END_SESSION,
                    )
                ],
            ),
            "Escalate to Human": Page(
                name="Escalate to Human",
                entry_fulfillment=lambda s: (
                    f"Order {s.get('tracking_id')} is ${_fmt_amount(s.get('order_amount'))} "
                    f"or needs manual verification, so I've escalated your case to a "
                    f"Kestrel refund supervisor."
                ),
                routes=[
                    Route(
                        name="page:Escalate to Human:true->END_SESSION",
                        scope="page",
                        condition=lambda s, p: True,
                        target=END_SESSION,
                    )
                ],
            ),
        }

    def _form_status(self, page: Page) -> dict[str, Any]:
        if not page.form_params:
            return {"status": "FINAL"}
        all_filled = all(
            (not fp.required) or (fp.name in self.page_form_values)
            for fp in page.form_params
        )
        return {"status": "FINAL" if all_filled else "INCOMPLETE"}

    def _enter_page(self, page_name: str, responses: list[str], steps: list[str]) -> None:
        self.active_page = page_name
        self.page_form_values = {}
        self.prompted_param = None
        self.param_no_match_counts = {}
        if page_name == END_SESSION:
            self.session_ended = True
            steps.append("transition:END_SESSION")
            return
        page = self.pages[page_name]
        steps.append(f"enter:{page.name}")
        # Step 1: Entry fulfillment (runs once when page becomes active)
        if page.entry_fulfillment is not None:
            responses.append(page.entry_fulfillment(self.session_params))
            steps.append(f"entry_fulfillment:{page.name}")
        # Step 2: Form pre-fill from session parameters
        for fp in page.form_params:
            if fp.name in self.session_params and self.session_params[fp.name] not in (None, ""):
                self.page_form_values[fp.name] = self.session_params[fp.name]
                steps.append(f"prefill:{fp.name}={self.session_params[fp.name]}")

    def _evaluate_handlers(
        self,
        *,
        intent: str | None,
        event: str | None,
        reprompt_param: FormParameter | None,
        responses: list[str],
        steps: list[str],
    ) -> tuple[str | None, bool]:
        """Execute official 3-phase Handler Evaluation Order.

        Returns (transition_target, reprompt_handler_ran).
        """
        page = self.pages[self.active_page]
        page_status = self._form_status(page)
        reprompt_ran = False

        # Phase 1: Intent routes (page-level -> flow-level; intent consumed on first match)
        if intent is not None:
            intent_candidates = [r for r in page.routes if r.is_intent_route] + [
                r for r in self.flow_routes if r.is_intent_route
            ]
            for route in intent_candidates:
                if route.intent != intent:
                    continue
                if route.condition is not None and not route.condition(self.session_params, page_status):
                    continue
                steps.append(f"phase1:matched:{route.name}")
                self.session_params.update(route.presets)
                if route.response:
                    responses.append(route.response)
                # Intent is consumed on first match; transition halts evaluation immediately
                if route.target:
                    return route.target, reprompt_ran
                break

        # Phase 2: Condition-only routes (page-level -> flow-level [Start Page ONLY])
        cond_candidates = [r for r in page.routes if r.is_condition_only]
        if self.active_page == START_PAGE:
            cond_candidates += [r for r in self.flow_routes if r.is_condition_only]

        triggered_webhook_event: str | None = None
        for route in cond_candidates:
            if route.condition is not None and route.condition(self.session_params, page_status):
                steps.append(f"phase2:matched:{route.name}")
                self.session_params.update(route.presets)
                if route.response:
                    responses.append(route.response)
                if route.webhook_error:
                    # Official rule: webhook.error.* fires ONLY when the failing route has NO transition target
                    if route.target is None:
                        triggered_webhook_event = route.webhook_error
                        steps.append(f"webhook_error_raised:{route.webhook_error}")
                        break
                    steps.append("webhook_error_swallowed:route_had_target")
                if route.target:
                    return route.target, reprompt_ran

        active_event = triggered_webhook_event or event

        # Phase 3: Event handlers (parameter reprompt -> page -> flow; event consumed on first match)
        if active_event is not None:
            if reprompt_param is not None and active_event.startswith(("sys.no-match", "sys.no-input")):
                # Official rule: during form filling, no-match/no-input checks parameter reprompts ONLY
                candidates = list(reprompt_param.reprompt_handlers)
            else:
                candidates = list(page.event_handlers) + list(self.flow_event_handlers)

            matched_handler = self._match_event_handler(candidates, active_event)
            if matched_handler is not None:
                steps.append(f"phase3:matched:{matched_handler.name}")
                self.session_params.update(matched_handler.presets)
                responses.append(matched_handler.response)
                if matched_handler.scope == "parameter":
                    reprompt_ran = True
                if matched_handler.target:
                    return matched_handler.target, reprompt_ran

        return None, reprompt_ran

    @staticmethod
    def _match_event_handler(candidates: list[EventHandler], event: str) -> EventHandler | None:
        # Exact event name first (respecting scope ordering), then generic prefix fallback (e.g. webhook.error)
        for handler in candidates:
            if handler.event == event:
                return handler
        if event.startswith("webhook.error."):
            for handler in candidates:
                if handler.event == "webhook.error":
                    return handler
        if event.startswith("sys.no-match-"):
            for handler in candidates:
                if handler.event == "sys.no-match-default":
                    return handler
        if event.startswith("sys.no-input-"):
            for handler in candidates:
                if handler.event == "sys.no-input-default":
                    return handler
        return None

    def send(self, utterance: str) -> TurnResult:
        if self.session_ended:
            raise RuntimeError("Session already reached END_SESSION.")

        responses: list[str] = []
        steps: list[str] = []
        intent = match_intent(utterance)
        event: str | None = None
        reprompt_param: FormParameter | None = None

        # Step 5 resume: fill prompted form parameter unless a matched intent overrides
        if self.prompted_param is not None and intent is None:
            page = self.pages[self.active_page]
            fp = next(p for p in page.form_params if p.name == self.prompted_param)
            if not utterance.strip():
                event = "sys.no-input-default"
                reprompt_param = fp
            else:
                parsed = fp.parser(utterance)
                if parsed is not None:
                    self.page_form_values[fp.name] = parsed
                    self.session_params[fp.name] = parsed
                    self.param_no_match_counts[fp.name] = 0
                    steps.append(f"form_fill:{fp.name}={parsed}")
                    self.prompted_param = None
                else:
                    count = self.param_no_match_counts.get(fp.name, 0) + 1
                    self.param_no_match_counts[fp.name] = count
                    event = f"sys.no-match-{count}"
                    reprompt_param = fp
                    steps.append(f"form_no_match:{fp.name}:{event}")

        # Step 3 -> transition loop (handles multi-hop deterministic transitions within a single turn)
        for _ in range(16):
            target, reprompt_ran = self._evaluate_handlers(
                intent=intent,
                event=event,
                reprompt_param=reprompt_param,
                responses=responses,
                steps=steps,
            )
            # Intents and events only apply to the first evaluation cycle in a turn
            intent = None
            event = None
            reprompt_param = None

            if target is not None:
                self._enter_page(target, responses, steps)
                if self.session_ended:
                    break
                continue

            # Step 4: Prompt for next unfilled required parameter (unless a reprompt handler ran)
            if not reprompt_ran:
                page = self.pages[self.active_page]
                unfilled = next(
                    (fp for fp in page.form_params if fp.required and fp.name not in self.page_form_values),
                    None,
                )
                if unfilled is not None:
                    self.prompted_param = unfilled.name
                    responses.append(unfilled.prompt)
                    steps.append(f"prompt:{unfilled.name}")
            break

        return TurnResult(
            active_page=self.active_page,
            responses=responses,
            execution_steps=steps,
            session_params=dict(self.session_params),
            session_ended=self.session_ended,
        )


def run_cx_agent_studio_handoff(
    cx_variables: dict[str, Any],
    user_turns: list[str],
    *,
    input_mapping: tuple[str, ...] = ("tracking_id", "order_amount"),
    output_mapping: tuple[str, ...] = ("refund_reason", "refund_decision", "escalation_required"),
) -> tuple[dict[str, Any], list[TurnResult]]:
    """Simulate CX Agent Studio handing off to the flow as an encapsulated black box."""
    flow_inputs = {k: cx_variables[k] for k in input_mapping if k in cx_variables}
    flow = RefundVerificationFlow(initial_session_params=flow_inputs)
    history: list[TurnResult] = []

    for utterance in user_turns:
        result = flow.send(utterance)
        history.append(result)
        if result.session_ended:
            break

    if not flow.session_ended:
        raise RuntimeError("Flow did not reach END_SESSION before user turns exhausted.")

    updated_cx_variables = dict(cx_variables)
    for key in output_mapping:
        if key in flow.session_params:
            updated_cx_variables[key] = flow.session_params[key]
    return updated_cx_variables, history


def _demo() -> None:
    print("=== Kestrel Refund Verification Flow — Deterministic Simulator Demo ===")
    updated, turns = run_cx_agent_studio_handoff(
        cx_variables={"tracking_id": "KSL-1042", "order_amount": 38.5},
        user_turns=["It arrived two days late, please refund it", "late"],
    )
    for idx, turn in enumerate(turns, start=1):
        print(f"Turn {idx} | active_page={turn.active_page} | ended={turn.session_ended}")
        for line in turn.responses:
            print(f"  Agent: {line}")
        print(f"  Steps: {', '.join(turn.execution_steps)}")
    print("Returned CX Agent Studio variables:", updated)


if __name__ == "__main__":
    _demo()
