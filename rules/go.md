Go. Check especially:
- Goroutine leaks: goroutines blocked forever on a channel or I/O with no cancel path.
- Context: not passed down, ignored after cancellation, or a background context used where the
  caller's context should be.
- Errors: ignored errors, errors wrapped without %w where callers use errors.Is/As, nil error
  returned with an invalid value.
- Data races: maps or slices shared between goroutines without a lock; loop variables captured by
  goroutines; a mutex copied by value.
- Resource cleanup: missing Close on files, response bodies, and connections; defer inside loops.
- Slices: append aliasing a shared backing array; out-of-range indexing on input-derived lengths.
- CLI and API compatibility: changed flags, output formats or JSON fields that scripts depend on.
