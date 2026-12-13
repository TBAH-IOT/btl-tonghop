#ifndef SPI_CMD_H
#define SPI_CMD_H

#include <stdint.h>

#define SPI_CMD_FORWARD    0x2933u
#define SPI_CMD_REVERSE    0x1904u
#define SPI_CMD_SPEED_UP   0x0224u
#define SPI_CMD_SPEED_DOWN 0x3C9Eu
#define SPI_CMD_STOP       0x0000u
#define SPI_CMD_HEARTBEAT  0xA55Au

#ifndef SPI_CMD_TIMEOUT_MS
#define SPI_CMD_TIMEOUT_MS 500u
#endif
#ifndef SPI_CMD_USE_WATCHDOG
#define SPI_CMD_USE_WATCHDOG 1
#endif

typedef enum {
    SPI_EVT_NONE = 0,
    SPI_EVT_FORWARD,
    SPI_EVT_REVERSE,
    SPI_EVT_SPEED_UP,
    SPI_EVT_SPEED_DOWN,
    SPI_EVT_STOP,
    SPI_EVT_HEARTBEAT,
    SPI_EVT_TIMEOUT_STOP,
    SPI_EVT_BAD_FRAME
} spi_evt_t;

typedef struct {
    uint8_t  buf[2];
    uint8_t  count;
    uint8_t  overflow;
    uint8_t  running;
    uint32_t last_valid_ms;
    uint32_t good_frames;
    uint32_t bad_frames;
} spi_cmd_t;

void      spi_cmd_init(spi_cmd_t *s, uint32_t now_ms);
void      spi_cmd_on_nss_falling(spi_cmd_t *s);
void      spi_cmd_on_byte(spi_cmd_t *s, uint8_t byte);
spi_evt_t spi_cmd_on_nss_rising(spi_cmd_t *s, uint32_t now_ms);
spi_evt_t spi_cmd_poll(spi_cmd_t *s, uint32_t now_ms);

#endif
