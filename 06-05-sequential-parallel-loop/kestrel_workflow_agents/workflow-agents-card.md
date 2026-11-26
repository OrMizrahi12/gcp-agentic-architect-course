# Exam Card: Sequential, Parallel & Loop Agents (Section 3.3)

Verified against google-adk 2.15.1 & adk.dev (2026-11-26).

## 1. Orchestration Comparison
Pattern         | Router LLM | Execution Order   | Best Fit
----------------|------------|-------------------|-------------------------
SequentialAgent | 0 calls    | Strict A -> B -> C| Fixed linear pipelines
ParallelAgent   | 0 calls    | Concurrent fan-out| Independent I/O lookups
LoopAgent       | 0 calls    | Repeat until exit | Draft-critique loops
LlmAgent Router | >= 1 call  | Model decides     | Open-ended triage (L6.4)
Workflow Graph  | Optional   | Conditional DAG   | Dynamic routes/joins 6.6

Note (ADK 2.x): Sequential/Parallel/Loop are marked deprecated in favor
of Workflow graphs, yet continue to work, remain named on Section 3.3,
and still fit inside LlmAgent.sub_agents (where Workflow cannot yet go).

## 2. State Passing & Concurrency Rules
- SequentialAgent passes ONE InvocationContext + session.state (incl.
  temp:) through every stage; write with output_key, read with {key}.
- Optional placeholder {key?} substitutes "" when absent (vital on
  LoopAgent pass 1 before critic feedback exists, avoiding KeyError).
- ParallelAgent isolates conversation branch history per sub-agent,
  NOT session.state: every branch shares ONE session.state dict.
- Always give each parallel branch a DISTINCT output_key (parcel_data,
  weather_data, customs_data), then place a synthesizer AFTER it inside
  an outer SequentialAgent. Wall time = max(branches), not sum.

## 3. LoopAgent Exit Contract
- LoopAgent does NOT decide when to stop by itself.
- Early exit: a tool (exit_loop / approve_draft) or callback sets
  actions.escalate = True (plus skip_summarization = True).
- Safety cap: max_iterations defaults to None (infinite risk!). Always
  set max_iterations (e.g. 3) to cap runaway token spend.

## 4. Four Named Section 3.3 Exam Traps
1. Shared output_key in ParallelAgent: two branches writing the SAME
   key cause a last-writer-wins race; slower branch overwrites faster.
2. Omitting max_iterations on LoopAgent: default is None, so if the
   critic never sets actions.escalate=True, the loop runs indefinitely.
3. Expecting ParallelAgent to synthesize results: it only interleaves
   event streams; wrap [ParallelAgent, synthesizer] in SequentialAgent.
4. Forcing dynamic conditional routing into SequentialAgent: fixed list
   order cannot branch on runtime data; move to a Graph Workflow (6.6).
