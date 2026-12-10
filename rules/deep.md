Deep review: take your time and look beyond the diff.
- Trace the effects of each change outside the changed lines: check the callers of changed functions,
  the users of changed data structures, and the other side of any changed protocol or interface.
- Check the change against the repository context: invariants, ownership rules, threading or clock
  model, and documented "never do X" rules.
- Consider failure paths: power loss, reset, timeout, partial write, retry, and reconnect.
- Prefer one well-argued serious finding over several shallow ones.
