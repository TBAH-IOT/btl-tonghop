#include "spi_cmd.h"

void spi_cmd_init(spi_cmd_t *s, uint32_t now_ms)
{
    s->count = 0;
    s->overflow = 0;
    s->running = 0;
    s->last_valid_ms = now_ms;
    s->good_frames = 0;
    s->bad_frames = 0;
}

void spi_cmd_on_nss_falling(spi_cmd_t *s)
{
    s->count = 0;
    s->overflow = 0;
}

void spi_cmd_on_byte(spi_cmd_t *s, uint8_t byte)
{
    if (s->count < 2u) {
        s->buf[s->count++] = byte;
    } else {
        s->overflow = 1;
    }
}

spi_evt_t spi_cmd_on_nss_rising(spi_cmd_t *s, uint32_t now_ms)
{
    uint8_t complete = (uint8_t)(s->count == 2u && !s->overflow);
    uint16_t word = (uint16_t)(((uint16_t)s->buf[0] << 8) | s->buf[1]);
    spi_evt_t evt;

    s->count = 0;
    s->overflow = 0;
    if (!complete) {
        s->bad_frames++;
        return SPI_EVT_BAD_FRAME;
    }
    switch (word) {
    case SPI_CMD_FORWARD:    evt = SPI_EVT_FORWARD;    s->running = 1; break;
    case SPI_CMD_REVERSE:    evt = SPI_EVT_REVERSE;    s->running = 1; break;
    case SPI_CMD_SPEED_UP:   evt = SPI_EVT_SPEED_UP;   break;
    case SPI_CMD_SPEED_DOWN: evt = SPI_EVT_SPEED_DOWN; break;
    case SPI_CMD_STOP:       evt = SPI_EVT_STOP;       s->running = 0; break;
    case SPI_CMD_HEARTBEAT:  evt = SPI_EVT_HEARTBEAT;  break;
    default:
        s->bad_frames++;
        return SPI_EVT_BAD_FRAME;
    }
    s->good_frames++;
    s->last_valid_ms = now_ms;
    return evt;
}

spi_evt_t spi_cmd_poll(spi_cmd_t *s, uint32_t now_ms)
{
#if SPI_CMD_USE_WATCHDOG
    if (s->running && (uint32_t)(now_ms - s->last_valid_ms) >= SPI_CMD_TIMEOUT_MS) {
        s->running = 0;
        return SPI_EVT_TIMEOUT_STOP;
    }
#else
    (void)s;
    (void)now_ms;
#endif
    return SPI_EVT_NONE;
}
