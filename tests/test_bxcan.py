#!/usr/bin/env python3
# compiles can_init of the STM32F4 CAN driver for the host
import os
import subprocess
import tempfile
import unittest

BXCAN = os.path.realpath(os.path.join(os.path.dirname(__file__), "../board/drivers/bxcan.h"))

STUBS = """
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#define REGISTER_INTERRUPT(...)
#define CANIF_FROM_CAN_NUM(n) (&cans[n])
#define CAN_TSR_ABRQ0 0x80U
typedef struct { unsigned TSR; } CAN_TypeDef;
static CAN_TypeDef cans[3];
static unsigned aborted_before_restart;
static bool llcan_init(CAN_TypeDef *can) { (void)can; return true; }
// the controller restarts in here: the abort of a waiting frame must be requested before
static bool can_set_speed(uint8_t number) { aborted_before_restart += (cans[number].TSR == CAN_TSR_ABRQ0) ? 1U : 0U; return true; }
static void process_can(uint8_t number) { (void)number; }
"""

MAIN = """
int main(void) {
  for (uint8_t i = 0U; i < 3U; i++) { (void)can_init(i); }
  printf("%u", aborted_before_restart);
  return 0;
}
"""


class TestCanInit(unittest.TestCase):
  def test_restart_cancels_waiting_frame(self):
    with open(BXCAN) as f:
      source = f.read()
    start = source.index("bool can_init(uint8_t can_number)")
    can_init = source[start:source.index("\n}\n", start) + 3]
    with tempfile.TemporaryDirectory() as d:
      c, binary = os.path.join(d, "test.c"), os.path.join(d, "test")
      with open(c, "w") as f:
        f.write(STUBS + can_init + MAIN)
      subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", c, "-o", binary], check=True)
      self.assertEqual(subprocess.check_output([binary], text=True), "3")


if __name__ == "__main__":
  unittest.main()
