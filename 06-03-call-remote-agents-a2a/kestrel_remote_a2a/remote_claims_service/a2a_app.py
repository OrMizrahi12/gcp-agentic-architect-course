"""A2A v1.0 wrappers for Agent Runtime (A2aAgent) and local parity."""

from __future__ import annotations

import os
from typing import Any

from .agent import (
    build_claims_llm_agent,
    build_deterministic_claims_agent,
)

DEFAULT_LOCAL_HOST = "127.0.0.1"
DEFAULT_LOCAL_PORT = 8002
DEFAULT_LOCAL_TOKEN = "kestrel-local-iam-granted-token"


def build_agent_runtime_urls(
    project_id: str,
    location: str,
    engine_id: str,
    api_version: str = "v1beta1",
) -> dict[str, str]:
    """Return verified Agent Runtime A2A base, card, and message URLs."""
    base = (
        f"https://{location}-aiplatform.googleapis.com/{api_version}/"
        f"projects/{project_id}/locations/{location}/"
        f"reasoningEngines/{engine_id}/a2a"
    )
    return {
        "resource_name": (
            f"projects/{project_id}/locations/{location}/"
            f"reasoningEngines/{engine_id}"
        ),
        "a2a_base_url": base,
        "card_url": f"{base}/v1/card",
        "extended_card_url": f"{base}/extendedAgentCard",
        "send_message_url": f"{base}/v1/message:send",
        "tasks_url": f"{base}/v1/tasks",
    }


def build_claims_skill():
    """Return the A2A v1.0 AgentSkill for Kestrel Claims Specialist."""
    from a2a.types import AgentSkill

    return AgentSkill(
        id="adjudicate_delay_claim",
        name="Adjudicate Delay Claim",
        description=(
            "Evaluates delayed parcel SLA claims and computes refund "
            "credits for Kestrel Couriers."
        ),
        tags=["kestrel", "claims", "refunds", "a2a"],
        examples=[
            "Adjudicate delay claim for KC-88412 order ORD-7741 (30h).",
        ],
    )


def build_runtime_agent_card():
    """Build an Agent Runtime v1.0 AgentCard (HTTP+JSON primary)."""
    from a2a.types import AgentCapabilities, AgentCard, AgentInterface
    from a2a.utils.constants import (
        PROTOCOL_VERSION_CURRENT,
        TransportProtocol,
    )

    return AgentCard(
        name="Kestrel Claims Specialist",
        description=(
            "Independent Claims Specialist deployed on Agent Runtime "
            "and exposed over A2A v1.0."
        ),
        version="1.0.0",
        default_input_modes=["text/plain"],
        default_output_modes=["application/json", "text/plain"],
        capabilities=AgentCapabilities(
            streaming=False,
            extended_agent_card=True,
        ),
        supported_interfaces=[
            AgentInterface(
                url="http://localhost:9999/",
                protocol_binding=TransportProtocol.HTTP_JSON,
                protocol_version=PROTOCOL_VERSION_CURRENT,
            )
        ],
        skills=[build_claims_skill()],
    )


def build_adk_a2a_executor(use_deterministic: bool = False):
    """Build ADK's A2aAgentExecutor wrapping Kestrel Claims Runner."""
    from google.adk import Runner
    from google.adk.a2a.executor.a2a_agent_executor import A2aAgentExecutor
    from google.adk.artifacts import InMemoryArtifactService
    from google.adk.memory import InMemoryMemoryService
    from google.adk.sessions import InMemorySessionService

    agent = (
        build_deterministic_claims_agent()
        if use_deterministic
        else build_claims_llm_agent()
    )
    runner = Runner(
        app_name=agent.name,
        agent=agent,
        session_service=InMemorySessionService(),
        artifact_service=InMemoryArtifactService(),
        memory_service=InMemoryMemoryService(),
    )
    return A2aAgentExecutor(runner=runner)


def build_agent_runtime_a2a_app(use_deterministic: bool = False):
    """Wrap Kestrel Claims in Agent Runtime's A2aAgent template.

    Supports both google-cloud-agentplatform (>=2.10) and vertexai SDKs.
    Note: omits task_store_builder for single-instance lab simplicity;
    multi-instance production deployments should supply a shared store.
    """
    try:
        from agentplatform.frameworks.a2a import A2aAgent
    except ImportError:
        from vertexai.agent_engines.templates.a2a import A2aAgent

    card = build_runtime_agent_card()
    return A2aAgent(
        agent_card=card,
        agent_executor_builder=lambda: build_adk_a2a_executor(
            use_deterministic=use_deterministic
        ),
    )


def create_local_a2a_app(
    host: str = DEFAULT_LOCAL_HOST,
    port: int = DEFAULT_LOCAL_PORT,
    require_bearer_token: str | None = None,
    use_deterministic: bool = True,
) -> Any:
    """Create a local uvicorn ASGI A2A v1.0 app for port 8002 parity.

    When require_bearer_token is set, enforces an IAM-style bearer gate
    that returns HTTP 403 PERMISSION_DENIED on missing/invalid tokens.
    """
    from a2a.types import AgentCapabilities, AgentCard, AgentInterface
    from a2a.utils.constants import (
        PROTOCOL_VERSION_CURRENT,
        TransportProtocol,
    )
    from google.adk.a2a.utils.agent_to_a2a import to_a2a

    agent = (
        build_deterministic_claims_agent()
        if use_deterministic
        else build_claims_llm_agent()
    )
    card = AgentCard(
        name="kestrel_claims_specialist",
        description=(
            "Remote Kestrel Couriers Claims Specialist over A2A v1.0."
        ),
        version="1.0.0",
        default_input_modes=["text/plain"],
        default_output_modes=["application/json", "text/plain"],
        capabilities=AgentCapabilities(streaming=False),
        supported_interfaces=[
            AgentInterface(
                url=f"http://{host}:{port}",
                protocol_binding=TransportProtocol.JSONRPC,
                protocol_version=PROTOCOL_VERSION_CURRENT,
            )
        ],
        skills=[build_claims_skill()],
    )
    inner_app = to_a2a(agent, host=host, port=port, agent_card=card)
    if not require_bearer_token:
        return inner_app

    expected_header = f"Bearer {require_bearer_token}"

    async def iam_gate_asgi(scope, receive, send):
        if scope["type"] == "http":
            hdrs = {
                k.decode("latin1").lower(): v.decode("latin1")
                for k, v in scope.get("headers", [])
            }
            if hdrs.get("authorization", "") != expected_header:
                body = (
                    b'{"error":{"code":403,"status":"PERMISSION_DENIED",'
                    b'"message":"Caller lacks '
                    b'aiplatform.reasoningEngines.query"}}'
                )
                await send(
                    {
                        "type": "http.response.start",
                        "status": 403,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode()),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": body})
                return
        await inner_app(scope, receive, send)

    return iam_gate_asgi


def deploy_to_agent_runtime(
    project_id: str,
    location: str,
    staging_bucket: str,
    display_name: str = "kestrel-claims-a2a",
) -> dict[str, str]:
    """Deploy Kestrel Claims A2aAgent with Agent Identity to Runtime."""
    import agentplatform
    from agentplatform import types

    client = agentplatform.Client(
        project=project_id,
        location=location,
        http_options={"api_version": "v1beta1"},
    )
    a2a_agent = build_agent_runtime_a2a_app(use_deterministic=False)
    remote = client.runtimes.create(
        agent=a2a_agent,
        config={
            "display_name": display_name,
            "description": a2a_agent.agent_card.description,
            "identity_type": types.IdentityType.AGENT_IDENTITY,
            "requirements": [
                "google-adk[a2a]>=2.15.1",
                "a2a-sdk>=1.3.1",
                "google-cloud-agentplatform[adk,a2a]>=2.10.0",
                "cloudpickle>=3.0.0",
                "pydantic>=2.0.0",
            ],
            "extra_packages": ["./remote_claims_service"],
            "staging_bucket": staging_bucket,
            "env_vars": {
                "GOOGLE_GENAI_USE_ENTERPRISE": "TRUE",
                "GOOGLE_GENAI_USE_VERTEXAI": "TRUE",
                "GOOGLE_CLOUD_LOCATION": "global",
            },
            "min_instances": 1,
            "max_instances": 1,
        },
    )
    resource_name = remote.api_resource.name
    engine_id = resource_name.split("/")[-1]
    effective_id = getattr(
        remote.api_resource.spec, "effective_identity", ""
    )
    info = build_agent_runtime_urls(project_id, location, engine_id)
    info["engine_id"] = engine_id
    info["claims_engine_id"] = engine_id
    info["claims_card_url"] = info["card_url"]
    info["effective_identity"] = effective_id
    return info


if __name__ == "__main__":
    mode = os.getenv("KESTREL_A2A_MODE", "local")
    if mode == "deploy":
        proj = os.environ["GOOGLE_CLOUD_PROJECT"]
        loc = os.getenv("AGENT_RUNTIME_LOCATION") or os.getenv(
            "GOOGLE_CLOUD_LOCATION", "us-central1"
        )
        if loc == "global":
            loc = "us-central1"
        bucket = os.getenv("STAGING_BUCKET", f"gs://{proj}-a2a-staging")
        result = deploy_to_agent_runtime(proj, loc, bucket)
        for k, v in result.items():
            print(f"{k.upper()}={v}")
    else:
        import uvicorn

        token = os.getenv("KESTREL_REQUIRE_TOKEN", DEFAULT_LOCAL_TOKEN)
        app = create_local_a2a_app(
            host=DEFAULT_LOCAL_HOST,
            port=DEFAULT_LOCAL_PORT,
            require_bearer_token=token,
        )
        uvicorn.run(app, host=DEFAULT_LOCAL_HOST, port=DEFAULT_LOCAL_PORT)
