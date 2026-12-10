Firmware (C on STM32, FreeRTOS, lwIP). Check especially:
- State shared between ISRs/tasks and main code: missing `volatile`, non-atomic read-modify-write,
  missing critical section, or a FreeRTOS call that is not the `FromISR` variant inside an ISR.
- Blocking calls, heap allocation, printf/logging or long loops inside ISRs or high-priority callbacks.
- DMA: buffer alignment, cache coherency on Cortex-M33/M7 (clean before TX, invalidate after RX, buffer
  size a multiple of the cache line), buffers on the stack, buffers reused before the transfer finished.
- Integer overflow and wraparound in timing math (tick counters, microsecond conversions, sample counts),
  signed/unsigned mixing, and shifts by the type width or more.
- HAL return codes ignored; timeouts that can be zero or infinite; error paths that leave a peripheral,
  lock or semaphore held.
- Buffer bounds: length checks on data from USB, network, UART or flash; off-by-one in copies;
  missing NUL termination.
- Stack use: large local arrays in tasks with small stacks, recursion.
- Watchdog: long operations that can starve it, or code paths that feed it while stuck.
- Flash, boot and update paths: a power loss at any point must not brick the device; check ordering of
  erase, write, verify and the commit flag.
