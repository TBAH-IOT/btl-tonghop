#include <assert.h>
#include <stdio.h>
#include "spi_cmd.h"

static spi_evt_t frame(spi_cmd_t *s, const uint8_t *bytes, int n, uint32_t now)
{
    int i;
    spi_cmd_on_nss_falling(s);
    for (i = 0; i < n; i++) spi_cmd_on_byte(s, bytes[i]);
    return spi_cmd_on_nss_rising(s, now);
}

int main(void)
{
    spi_cmd_t s;
    const uint8_t fwd[] = {0x29, 0x33}, rev[] = {0x19, 0x04}, up[] = {0x02, 0x24}, down[] = {0x3C, 0x9E};
    const uint8_t stop[] = {0x00, 0x00}, hb[] = {0xA5, 0x5A}, swapped[] = {0x33, 0x29};
    const uint8_t one[] = {0x29}, three[] = {0x29, 0x33, 0x00}, junk[] = {0x12, 0x34};

    spi_cmd_init(&s, 0);
    assert(spi_cmd_poll(&s, 10000) == SPI_EVT_NONE);
    assert(frame(&s, fwd, 2, 100) == SPI_EVT_FORWARD && s.running);
    assert(frame(&s, up, 2, 150) == SPI_EVT_SPEED_UP);
    assert(frame(&s, down, 2, 200) == SPI_EVT_SPEED_DOWN);
    assert(frame(&s, rev, 2, 250) == SPI_EVT_REVERSE);
    assert(frame(&s, hb, 2, 600) == SPI_EVT_HEARTBEAT);
    assert(spi_cmd_poll(&s, 1099) == SPI_EVT_NONE);
    assert(spi_cmd_poll(&s, 1100) == SPI_EVT_TIMEOUT_STOP && !s.running);
    assert(spi_cmd_poll(&s, 5000) == SPI_EVT_NONE);
    assert(frame(&s, hb, 2, 5100) == SPI_EVT_HEARTBEAT && !s.running);

    assert(frame(&s, fwd, 2, 6000) == SPI_EVT_FORWARD);
    assert(frame(&s, stop, 2, 6100) == SPI_EVT_STOP && !s.running);
    assert(spi_cmd_poll(&s, 9000) == SPI_EVT_NONE);

    assert(frame(&s, one, 1, 9100) == SPI_EVT_BAD_FRAME);
    assert(frame(&s, three, 3, 9200) == SPI_EVT_BAD_FRAME);
    assert(frame(&s, junk, 2, 9300) == SPI_EVT_BAD_FRAME);
    assert(frame(&s, swapped, 2, 9400) == SPI_EVT_BAD_FRAME);
    assert(!s.running && s.bad_frames == 4);

    spi_cmd_on_nss_falling(&s);
    spi_cmd_on_byte(&s, 0x29);
    assert(spi_cmd_on_nss_rising(&s, 9500) == SPI_EVT_BAD_FRAME);
    assert(frame(&s, fwd, 2, 9600) == SPI_EVT_FORWARD);

    assert(frame(&s, junk, 2, 10050) == SPI_EVT_BAD_FRAME);
    assert(spi_cmd_poll(&s, 10100) == SPI_EVT_TIMEOUT_STOP);

    spi_cmd_init(&s, 0xFFFFFF00u);
    assert(frame(&s, fwd, 2, 0xFFFFFF80u) == SPI_EVT_FORWARD);
    assert(spi_cmd_poll(&s, 0x00000010u) == SPI_EVT_NONE);
    assert(spi_cmd_poll(&s, 0x00000180u) == SPI_EVT_TIMEOUT_STOP);

    printf("spi_cmd: all tests passed (%lu good, %lu bad)\n", (unsigned long)s.good_frames, (unsigned long)s.bad_frames);
    return 0;
}
