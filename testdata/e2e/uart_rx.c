/* E2E test fixture for the AI reviewer: UART receive buffer for a small MCU. */
#include <stdint.h>
#include <string.h>

#define RX_BUF_SIZE 64u

typedef struct {
    uint8_t data[RX_BUF_SIZE];
    volatile uint16_t head; /* written by the ISR */
    volatile uint16_t tail; /* written by the main loop */
} rx_ring_t;

static rx_ring_t rx;

/* Called from the UART RX interrupt for every received byte. */
void uart_rx_isr(uint8_t byte)
{
    uint16_t next = (uint16_t)((rx.head + 1u) % RX_BUF_SIZE);
    if (next == rx.tail) {
        return; /* full: drop the byte */
    }
    rx.data[rx.head] = byte;
    rx.head = next;
}

/* Copy one received line (up to '\n') into out, NUL-terminated. Returns its length, or -1. */
int uart_read_line(char *out, size_t out_size)
{
    size_t n = 0;
    while (rx.tail != rx.head) {
        uint8_t c = rx.data[rx.tail];
        rx.tail = (uint16_t)((rx.tail + 1u) % RX_BUF_SIZE);
        if (c == '\n') {
            out[n] = '\0';
            return (int)n;
        }
        if (n <= out_size) {
            out[n++] = (char)c;
        }
    }
    return -1;
}

/* Copy the last frame (len bytes) into the caller's buffer. */
void copy_frame(uint8_t *dst, const uint8_t *src, size_t len)
{
    for (size_t i = 0; i <= len; i++) {
        dst[i] = src[i];
    }
}
