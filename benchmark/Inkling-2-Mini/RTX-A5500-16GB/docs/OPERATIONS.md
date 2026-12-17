# Operations

## Ownership

Exactly one lifecycle controller owns the engine and the public shim.  On this
host it is a small Python controller started by a per-user scheduled task every
two minutes; the task is idempotent (`ensure`), never starts a second engine, and
refuses to fight a foreign listener.

```
start   start the guard and wait for the public health contract
ensure  idempotent task entry point (start only if not already running)
stop    stop guard, shim and engine, then verify the ports are free
status  JSON snapshot of pids, identity, n_ctx and health
guard   the supervisor loop (internal)
```

The guard enforces a crash budget of 3 engine starts per hour, then backs off for
10 minutes.  It never reboots the host and never kills a process it does not own.

## Health contract

The public port (8080) is **not** the engine.  It is a shim that fails closed:

- probes upstream `/health` and `/props` (one-second cache)
- requires `n_ctx == 237568`
- requires the model basename to match the pinned GGUF
- requires the alias to be `inkling-2-mini-iq3s-200k`
- requires `/v1/models` to return that id
- answers `503 {"loaded": false, "reason": ...}` otherwise

Public `/health` therefore returns:

```json
{"status":"ok","loaded":true,"max_context":237568,
 "model":"inkling-2-mini-iq3s-200k","identity_verified":true}
```

A raw `llama-server /health` returns only `{"status":"ok"}`, which is why the
shim exists; a client watchdog that requires `loaded` would otherwise reject a
perfectly healthy engine.

`/v1/models` returns exactly the real model id.  Legacy clients that pin an
older model name still work: `llama-server` does not validate the request
`model` field, and the response reports the real id.

Streaming is verified to be incremental: deltas must arrive over a spread of at
least 0.2 s, not one buffered blob at the end.

## Cutover and rollback

Two-state switch, each direction a single scripted action:

- **Activate**: create the ownership lock, disable the incumbent's supervisor
  (its contract is "lock present → do nothing"), stop the incumbent through its
  own supervised stop task if it owns 8080, start the Inkling task, wait for the
  health contract.
- **Roll back**: disable the Inkling task, stop the controller, remove the
  ownership lock, start the incumbent's owner task, verify its identity.
  Measured on this host: 27 s, `loaded=true`, `ctx=262144`, incumbent model id.

The incumbent's files, tasks and model pack are never deleted, so rollback is a
task toggle plus a verified start.

## Acceptance

Run against the live port; all checks must pass:

1. `/health`: `loaded`, `max_context=237568`, real model id, `identity_verified`
2. `/v1/models`: exactly the real model id
3. `/props`: `n_ctx=237568`
4. plain chat answers correctly
5. SSE deltas arrive incrementally (≥ 4 deltas, spread > 0.2 s)
6. a synthetic tool call is emitted with the right name/arguments
7. a tool result continues the conversation
8. the legacy model name is accepted and answered with the real id

Lifecycle gates (cold start, engine kill, shim kill, stale PID, port collision,
stop releases ports) were exercised with a real engine on private ports:
14/14 pass, cold start 38.8 s, engine recovery 34 s, shim recovery 2 s.

## Soak

A 30-minute probe for 24 h appends one JSON line per sample: health identity, a
16-token chat that must answer, available RAM, VRAM, temperature.  Summary mode
reports uptime percentage and the failure tail.  Keep it running after any
configuration change; an idle endpoint is not a soak.
