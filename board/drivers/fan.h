#ifndef BOARD_DRIVERS_FAN_H
#define BOARD_DRIVERS_FAN_H

#include "board/drivers/drivers.h"

struct fan_state_t fan_state;

static const uint8_t FAN_TICK_FREQ = 8U;
#ifdef STM32F4
static const uint8_t FAN_STALL_THRESHOLD_MIN = 3U; // seconds
static const uint8_t FAN_STALL_THRESHOLD_MAX = 8U; // seconds
#endif

void fan_set_power(uint8_t percentage) {
  if (percentage > 0U) {
    fan_state.power = CLAMP(percentage, 20U, 100U);
  } else {
    fan_state.power = 0U;
  }
}

#ifdef STM32F4
// The fan driver of the comma three can get stuck. Without tach pulses for some seconds,
// switch the fan off for one tick to restart it, and wait longer before each next try.
static bool fan_stall_tick(uint16_t fan_rpm_fast) {
  bool stalled = false;
  if (current_board->fan_stall_recovery && (fan_state.power > 0U)) {
    fan_state.stall_counter = (fan_rpm_fast == 0U) ? MIN(fan_state.stall_counter + 1U, 254U) : 0U;
    if (fan_state.stall_counter > (fan_state.stall_threshold * FAN_TICK_FREQ)) {
      stalled = true;
      fan_state.stall_counter = 0U;
      fan_state.stall_threshold = CLAMP(fan_state.stall_threshold + 2U, FAN_STALL_THRESHOLD_MIN, FAN_STALL_THRESHOLD_MAX);
    }
  } else {
    fan_state.stall_counter = 0U;
    fan_state.stall_threshold = FAN_STALL_THRESHOLD_MIN;
  }
  return stalled;
}
#endif

void fan_init(void) {
  #ifdef STM32F4
  fan_state.stall_threshold = FAN_STALL_THRESHOLD_MIN;
  #endif
  fan_state.cooldown_counter = current_board->fan_enable_cooldown_time * FAN_TICK_FREQ;
  llfan_init();
}

// Call this at FAN_TICK_FREQ
void fan_tick(void) {
  if (current_board->has_fan) {
    // Measure fan RPM
    uint16_t fan_rpm_fast = fan_state.tach_counter * (60U * FAN_TICK_FREQ / 4U);   // 4 interrupts per rotation
    fan_state.tach_counter = 0U;
    fan_state.rpm = (fan_rpm_fast + (3U * fan_state.rpm)) / 4U;

    // Cooldown counter to prevent noise on tachometer line.
    if (fan_state.power > 0U) {
      fan_state.cooldown_counter = current_board->fan_enable_cooldown_time * FAN_TICK_FREQ;
    } else {
      if (fan_state.cooldown_counter > 0U) {
        fan_state.cooldown_counter--;
      }
    }

    // Set PWM and enable line
    pwm_set(TIM3, 3, fan_state.power);
    bool fan_enabled = (fan_state.power > 0U) || (fan_state.cooldown_counter > 0U);
    #ifdef STM32F4
    fan_enabled = fan_enabled && !fan_stall_tick(fan_rpm_fast);
    #endif
    current_board->set_fan_enabled(fan_enabled);
  }
}

#endif  // BOARD_DRIVERS_FAN_H
