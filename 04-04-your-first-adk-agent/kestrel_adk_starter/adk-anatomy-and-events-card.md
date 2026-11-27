# Kestrel Dispatch — ADK Anatomy & Events Card (Section 3.1)

## 1. ADK Agent Package Layout (google-adk 2.15.1)
  kestrel_dispatch/             # Valid Python identifier (no hyphens!)
    __init__.py                 # from . import agent as agent
    agent.py                    # Defines required root_agent = Agent(...)
    .env                        # Local Vertex/Agent Platform env vars
    .gitignore                  # Excludes .env and .adk/

  Required env vars (local ADC via gcloud auth application-default login):
    GOOGLE_GENAI_USE_ENTERPRISE=TRUE   (former name: ..._USE_VERTEXAI)
    GOOGLE_CLOUD_PROJECT=<your-project-id>
    GOOGLE_CLOUD_LOCATION=global       (+10% on non-global regions)

## 2. FunctionTool Schema Rules
  - Plain Python functions in tools=[...] auto-wrap as FunctionTool.
  - ADK builds the LLM schema from: function name + parameter type hints
    + default values + Google-style docstring (single tool description).
  - Required vs Optional: NO default value = REQUIRED. Typing Optional[T]
    WITHOUT `= None` stays REQUIRED! *args and **kwargs are ignored.
  - Always return a structured dict with "status": "ok" or "error" +
    "error_message" for expected misses so Gemini can recover cleanly.
  - Non-dict returns (e.g., raw str) auto-wrap into {"result": ...}.

## 3. Local Run Modes (adk run vs adk web vs Runner)
  Mode              | Command / API             | Best Used For
  ------------------+---------------------------+-------------------------
  Terminal CLI      | adk run kestrel_dispatch  | Quick chat, --jsonl, CI
  Browser Dev UI    | adk web --port 8000       | Events, Trace, State UI
                    | (run from PARENT folder!) | DEV ONLY - NEVER PROD!
  Programmatic      | Runner + InMemorySession  | Tests, custom event loop
                    | Service -> run_async()    | & embedding in services

## 4. Event Anatomy (google.adk.events.Event)
  - author: "user" or agent name ("kestrel_dispatch")
  - invocation_id / id: links all events in one turn; unique per event
  - event.get_function_calls(): LLM tool requests (.name, .args)
  - event.get_function_responses(): tool result dicts (.name, .response)
  - event.is_final_response(): True on the concluding reply for the turn
  - event.actions: state_delta, artifact_delta, transfer_to_agent,
    escalate, skip_summarization (ADK 2.0 adds node_info and output)

## 5. Four Named Section 3.1 Exam Traps
  TRAP 1 - Missing root_agent or hyphenated folder name:
    AgentLoader imports `<pkg>.agent` and looks for `root_agent`. Naming
    it `my_agent` or using `kestrel-dispatch` breaks `adk run`/`adk web`.
  TRAP 2 - Incomplete function signatures or missing docstrings:
    Omitting type hints or docstrings starves Gemini of schema context;
    `Optional[str]` without a default value is still REQUIRED.
  TRAP 3 - Using `adk web` in production (or wrong working directory):
    `adk web` must run from the PARENT directory and is strictly for
    local debugging. Production uses Agent Runtime, Cloud Run, or GKE.
  TRAP 4 - Unstructured strings or broad BaseException catches:
    Return `{"status": "error", "error_message": ...}` for expected user
    misses; in ADK 2.0 let transient failures propagate for RetryConfig
    and NEVER catch BaseException (breaks HITL NodeInterruptedError).
