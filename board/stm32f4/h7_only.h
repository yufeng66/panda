#pragma once

// main.c calls these on every board, but the F4 has no such hardware or no driver for it.
// Empty stand-ins keep the shared code free of guards. None of these checks run on this board.

// The state of the safety code has no memory protection on F4. The critical section stays:
// no interrupt may see or change the safety state while the safety code runs.
void mpu_safety_open(void) {
  ENTER_CRITICAL();
}

void mpu_safety_close(void) {
  EXIT_CRITICAL();
}

static void mpu_init(void) {}
static void mpu_check(void) {}

static void clock_check_init(void) {}
static void clock_check(void) {}
static void check_option_bytes(void) {}

static void self_test_init(void) {}
static void self_test_tick(void) {}

static void dts_init(void) {}
