#include "main.h"
#include "spi_cmd.h"

extern SPI_HandleTypeDef hspi1;

#define NSS_SENSE_PORT GPIOB
#define NSS_SENSE_PIN  GPIO_PIN_0

static spi_cmd_t g_cmd;
static volatile spi_evt_t g_pending = SPI_EVT_NONE;

void motor_forward(void);
void motor_reverse(void);
void motor_speed_up(void);
void motor_speed_down(void);
void motor_stop(void);

void spi_link_start(void)
{
    spi_cmd_init(&g_cmd, HAL_GetTick());
    motor_stop();
    SET_BIT(hspi1.Instance->CR2, SPI_CR2_RXNEIE);
    __HAL_SPI_ENABLE(&hspi1);
}

void SPI1_IRQHandler(void)
{
    SPI_TypeDef *spi = hspi1.Instance;
    while (spi->SR & SPI_SR_RXNE) {
        spi_cmd_on_byte(&g_cmd, (uint8_t)spi->DR);
    }
    if (spi->SR & SPI_SR_OVR) {
        (void)spi->DR;
        (void)spi->SR;
        g_cmd.overflow = 1;
    }
}

void HAL_GPIO_EXTI_Callback(uint16_t pin)
{
    SPI_TypeDef *spi = hspi1.Instance;
    spi_evt_t evt;

    if (pin != NSS_SENSE_PIN) {
        return;
    }
    if (HAL_GPIO_ReadPin(NSS_SENSE_PORT, NSS_SENSE_PIN) == GPIO_PIN_RESET) {
        spi_cmd_on_nss_falling(&g_cmd);
        return;
    }
    while (spi->SR & SPI_SR_RXNE) {
        spi_cmd_on_byte(&g_cmd, (uint8_t)spi->DR);
    }
    evt = spi_cmd_on_nss_rising(&g_cmd, HAL_GetTick());
    if (evt == SPI_EVT_STOP) {
        motor_stop();
    }
    if (evt != SPI_EVT_BAD_FRAME && evt != SPI_EVT_HEARTBEAT) {
        g_pending = evt;
    }
}

void spi_link_task(void)
{
    spi_evt_t evt;

    __disable_irq();
    evt = g_pending;
    g_pending = SPI_EVT_NONE;
    if (evt == SPI_EVT_NONE) {
        evt = spi_cmd_poll(&g_cmd, HAL_GetTick());
    }
    __enable_irq();

    switch (evt) {
    case SPI_EVT_FORWARD:      motor_forward();    break;
    case SPI_EVT_REVERSE:      motor_reverse();    break;
    case SPI_EVT_SPEED_UP:     motor_speed_up();   break;
    case SPI_EVT_SPEED_DOWN:   motor_speed_down(); break;
    case SPI_EVT_STOP:
    case SPI_EVT_TIMEOUT_STOP: motor_stop();       break;
    default: break;
    }
}
