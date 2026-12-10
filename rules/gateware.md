Gateware (Verilog on Lattice iCE40UP5K, yosys + nextpnr). Check especially:
- Clock-domain crossings: multi-bit values crossing clocks without a handshake or an
  existing CDC module; single-bit synchronizers missing; a pulse that latches a crossed value being
  the same pulse that consumes it (nonblocking assignment gives the consumer the previous value).
- Reset: registers that need a reset value but have none, mixed sync/async reset, reset released
  asynchronously into a running clock domain.
- Inferred latches from incomplete `always @*` assignments or missing `default` branches.
- Width mismatches and silent truncation or zero-extension, especially in counters and comparisons;
  signed vs unsigned arithmetic.
- FSMs: unreachable states, states with no exit, missing default transition, outputs that glitch.
- Serial outputs (SPI, QSPI, UART, DAC): data must be stable a half clock before the sampling edge;
  data changing on the same edge as its clock has zero setup and is placement-fragile.
- Off-by-one in bit counters and frame lengths; edge cases at the first and last bit of a frame.
- Resources and timing: the part has about 5K LUTs; wide multipliers, large muxes or deep
  combinational paths can fail timing at the target clock.
