Python. Check especially:
- Exception handling: bare or broad `except` that hides real errors, exceptions swallowed without a
  signal to the caller, cleanup missing on the error path.
- Resource cleanup: files, sockets, serial ports and subprocesses not closed (use context managers);
  threads that never stop.
- Public SDK compatibility (embeddedci-python, MCP tools): a changed function signature, default,
  return type, exception type or tool schema that breaks existing callers without a deprecation path.
- Mutable default arguments; shared state between instances or threads without a lock.
- Async: blocking calls inside async functions; tasks created and never awaited.
- Input from the network, a device or a file used without validation (lengths, types, ranges).
- Units and scaling: volts vs millivolts, seconds vs milliseconds, bytes vs samples.
