# Cognara minimal agent loop

This package owns the bounded execution loop used after F/G has produced a
published plan. It replaces the WeKnora AgentEngine dependency without porting
its free-form tools, browser, terminal, sandbox, skills or knowledge base.

Security and execution properties:

- only tools in the caller-supplied immutable registry are callable;
- unknown tools, invalid arguments, duplicate call IDs and calls over budget
  fail before any executor runs;
- contiguous read-only calls run in parallel up to an explicit limit;
- writes form barriers: all earlier reads complete, then exactly one write
  executes at a time;
- per-tool timeouts and panics are isolated;
- result bytes are bounded and UTF-8 safe;
- a failed, timed-out or panicking write is treated as an unknown outcome and
  stops the loop rather than replaying or continuing blindly;
- model rounds, tool-call count, argument size and result size have hard limits;
- tool arguments and tool results are never logged by this package.

The caller remains responsible for G1 authorization, application release
version checks, evidence persistence and the actual tool implementations.
