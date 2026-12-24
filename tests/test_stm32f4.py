#!/usr/bin/env python3
# compiles the STM32F4 only parts of the drivers for the host
import re
import os
import subprocess
import tempfile
import unittest

BOARD = os.path.realpath(os.path.join(os.path.dirname(__file__), "../board"))


def read(fn):
  with open(os.path.join(BOARD, fn)) as f:
    return f.read()


def run_c(source, *flags):
  with tempfile.TemporaryDirectory() as d:
    c, binary = os.path.join(d, "test.c"), os.path.join(d, "test")
    with open(c, "w") as f:
      f.write(source)
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-DSTM32F4", *flags, c, "-o", binary], check=True)
    return subprocess.check_output([binary], text=True).split()


class TestFanStallRecovery(unittest.TestCase):
  def _resets(self, tick, recovery="true"):
    fan = read("drivers/fan.h").replace('#include "board/drivers/drivers.h"', "")
    state = re.search(r"struct fan_state_t \{.*?\};", read("drivers/drivers.h"), re.S).group()
    return [int(x) for x in run_c("""
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#define MIN(a,b) ((a)<(b)?(a):(b))
#define CLAMP(x,a,b) ((x)<(a)?(a):((x)>(b)?(b):(x)))
#define TIM3 0
static unsigned tick, pwm;
static void set_fan_enabled(bool on) { if (!on && (pwm > 0U)) printf("%u ", tick); }
static struct { bool has_fan, fan_stall_recovery; uint8_t fan_enable_cooldown_time; void (*set_fan_enabled)(bool); }
  board = {true, """ + recovery + """, 3U, set_fan_enabled}, *current_board = &board;
static void llfan_init(void) {}
static void pwm_set(int timer, int channel, uint8_t value) { (void)timer; (void)channel; pwm = value; }
""" + state + "\n" + fan + """
int main(void) {
  fan_init();
  fan_set_power(30U);
  for (tick = 1U; tick <= 240U; tick++) {
    """ + tick + """
    fan_tick();
  }
  return 0;
}
""")]

  def test_stalled(self):
    # restarts the fan, with a longer wait each time
    self.assertEqual(self._resets(""), [25, 66, 123, 188])

  def test_running(self):
    self.assertEqual(self._resets("if ((tick % 24U) == 0U) fan_state.tach_counter = 1U;"), [])

  def test_other_boards(self):
    self.assertEqual(self._resets("", recovery="false"), [])


class TestCanInit(unittest.TestCase):
  def test_power_save_keeps_interrupts_off(self):
    # llcan_init turns the interrupts on. in power save only the main controller may have them
    source = read("drivers/bxcan.h")
    start = source.index("bool can_init(uint8_t can_number)")
    can_init = source[start:source.index("\n}\n", start) + 3]
    out = run_c("""
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#define HARNESS_STATUS_FLIPPED 2U
#define REGISTER_INTERRUPT(...)
#define CANIF_FROM_CAN_NUM(n) (&cans[n])
#define CAN_TSR_ABRQ0 0x80U
typedef struct { int irq; unsigned TSR; } CAN_TypeDef;
static CAN_TypeDef cans[3];
static unsigned aborted_before_restart;
static struct { unsigned status; } harness;
static bool power_save_enabled;
static void llcan_irq_disable(CAN_TypeDef *can) { can->irq = 0; }
static bool llcan_init(CAN_TypeDef *can) { can->irq = 1; return true; }
// the controller restarts in here: the abort of a waiting frame must be requested before
static bool can_set_speed(uint8_t number) { aborted_before_restart += (cans[number].TSR == CAN_TSR_ABRQ0) ? 1U : 0U; return true; }
static void process_can(uint8_t number) { (void)number; }
""" + can_init + """
int main(void) {
  for (unsigned saving = 0U; saving < 2U; saving++) {
    for (harness.status = 1U; harness.status <= 2U; harness.status++) {
      power_save_enabled = (saving != 0U);
      for (uint8_t i = 0U; i < 3U; i++) { cans[i].TSR = 0U; (void)can_init(i); }
      printf("%d%d%d ", cans[0].irq, cans[1].irq, cans[2].irq);
    }
  }
  printf("%u", aborted_before_restart);
  return 0;
}
""")
    # the last number: every one of the 12 restarts cancelled a frame that waits in the send mailbox first
    self.assertEqual(out, ["111", "111", "100", "001", "12"])


if __name__ == "__main__":
  unittest.main()
