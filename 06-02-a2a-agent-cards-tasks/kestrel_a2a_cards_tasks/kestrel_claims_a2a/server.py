"""Expose Kestrel Claims Specialist over A2A v1.0 using ADK 2.15.1 to_a2a().

Run locally at $0.00/hr idle:
  uv run --with "google-adk[a2a]==2.15.1" \\
    uvicorn kestrel_claims_a2a.server:a2a_app --host 127.0.0.1 --port 8001

Set KESTREL_A2A_MODE=llm to serve the live Gemini 3.8 Flash root_agent;
default KESTREL_A2A_MODE=deterministic runs claims_flow_agent locally
through the exact same ADK A2aAgentExecutor and to_a2a() Starlette stack.
"""

from __future__ import annotations

import json
import os
from typing import Any

from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    HTTPAuthSecurityScheme,
    Part,
    SecurityRequirement,
    SecurityScheme,
    StringList,
    TaskStatusUpdateEvent,
)
from google.adk.a2a.executor.a2a_agent_executor import A2aAgentExecutor
from google.adk.a2a.executor.config import (
    A2aAgentExecutorConfig,
    ExecuteInterceptor,
)
from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.protobuf.struct_pb2 import Struct, Value

from .agent import claims_flow_agent, root_agent

DEFAULT_HOST = os.getenv("KESTREL_A2A_HOST", "127.0.0.1")
DEFAULT_PORT = int(os.getenv("KESTREL_A2A_PORT", "8001"))


def build_claims_agent_card(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    protocol: str = "http",
    extended_enabled: bool = False,
) -> AgentCard:
    """Build an explicit A2A v1.0 AgentCard for Kestrel Claims Specialist."""
    base_url = f"{protocol}://{host}:{port}/"
    return AgentCard(
        name="Kestrel Claims Specialist",
        description=(
            "Opaque Kestrel Couriers specialist that adjudicates parcel "
            "delay and cold-chain claims over A2A v1.0."
        ),
        version="1.0.0",
        supported_interfaces=[
            AgentInterface(
                url=base_url,
                protocol_binding="JSONRPC",
                protocol_version="1.0",
            )
        ],
        capabilities=AgentCapabilities(
            streaming=True,
            push_notifications=False,
            extended_agent_card=extended_enabled,
        ),
        default_input_modes=["text/plain", "application/json"],
        default_output_modes=["text/plain", "application/json"],
        security_schemes={
            "bearerAuth": SecurityScheme(
                http_auth_security_scheme=HTTPAuthSecurityScheme(
                    scheme="Bearer",
                    bearer_format="JWT",
                    description=(
                        "OIDC or OAuth 2.0 Bearer token for partner agents."
                    ),
                )
            )
        },
        security_requirements=[
            SecurityRequirement(schemes={"bearerAuth": StringList(list=[])})
        ],
        skills=[
            AgentSkill(
                id="adjudicate-delay-claim",
                name="Adjudicate Delay Claim",
                description=(
                    "Evaluate parcel delay and cold-chain claims and emit a "
                    "structured claim_decision.json Artifact."
                ),
                tags=["claims", "delay", "cold-chain"],
                examples=[
                    "Process delay claim for parcel KC-88412",
                    "Order ID is ORD-7741, confirm thermal breach",
                ],
                input_modes=["text/plain", "application/json"],
                output_modes=["application/json", "text/plain"],
            ),
            AgentSkill(
                id="verify-claim-evidence",
                name="Verify Claim Evidence",
                description=(
                    "Pause in TASK_STATE_INPUT_REQUIRED when order_id or "
                    "thermal confirmation is missing, then resume same task."
                ),
                tags=["claims", "verification", "input-required"],
                examples=[
                    "Order ID is ORD-7741, confirm thermal breach",
                ],
                input_modes=["text/plain"],
                output_modes=["application/json"],
            ),
        ],
    )


def build_extended_agent_card(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    protocol: str = "http",
) -> AgentCard:
    """Extended card returned only after auth via GetExtendedAgentCard."""
    card = build_claims_agent_card(
        host=host,
        port=port,
        protocol=protocol,
        extended_enabled=True,
    )
    card.skills.append(
        AgentSkill(
            id="override-escalation-cap",
            name="Override Escalation Cap",
            description=(
                "Supervisor-only skill hidden from public /.well-known/"
                "agent-card.json and exposed via GetExtendedAgentCard."
            ),
            tags=["claims", "supervisor", "restricted"],
            examples=["Approve cap override for claim CLM-88412"],
        )
    )
    return card


async def attach_structured_artifact_part(
    _exec_ctx: Any,
    a2a_event: Any,
    _adk_event: Any,
) -> Any:
    """Promote JSON claim decision text into a typed A2A v1.0 data Part."""
    if not isinstance(a2a_event, TaskStatusUpdateEvent):
        return a2a_event
    message = a2a_event.status.message
    if message is None:
        return a2a_event

    updated_parts: list[Part] = []
    for part in message.parts:
        raw = (part.text or "").strip()
        if raw.startswith('{"claim_id":'):
            try:
                payload = json.loads(raw)
                struct = Struct()
                struct.update(payload)
                updated_parts.append(
                    Part(
                        data=Value(struct_value=struct),
                        filename="claim_decision.json",
                        media_type="application/json",
                    )
                )
                continue
            except json.JSONDecodeError:
                pass
        updated_parts.append(part)

    del message.parts[:]
    message.parts.extend(updated_parts)
    return a2a_event


def create_a2a_app(
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    mode: str | None = None,
    use_auto_card: bool = False,
):
    """Build the Starlette A2A ASGI application via ADK's to_a2a()."""
    selected = (
        mode or os.getenv("KESTREL_A2A_MODE", "deterministic")
    ).lower()
    agent = root_agent if selected == "llm" else claims_flow_agent
    if agent is None:
        raise RuntimeError("google-adk[a2a]==2.15.1 is required.")

    executor_cfg = A2aAgentExecutorConfig(
        execute_interceptors=[
            ExecuteInterceptor(after_event=attach_structured_artifact_part)
        ]
    )

    if use_auto_card:
        return to_a2a(
            agent,
            host=host,
            port=port,
            agent_executor_factory=lambda runner: A2aAgentExecutor(
                runner=runner,
                config=executor_cfg,
            ),
        )

    card = build_claims_agent_card(host=host, port=port)
    return to_a2a(
        agent,
        host=host,
        port=port,
        agent_card=card,
        agent_executor_factory=lambda runner: A2aAgentExecutor(
            runner=runner,
            config=executor_cfg,
        ),
    )


# Default ASGI entrypoint for uvicorn
a2a_app = create_a2a_app()
