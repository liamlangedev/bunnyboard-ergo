/* stuck: which GPIO is shorted to GND?
 *
 * No row is ever driven. Every exposed GPIO is an input with a pull-up.
 * A pin that reads LOW in that state has a hard path to ground somewhere:
 * a solder bridge, a damaged switch, or a shorted diode.
 *
 * This needs no multimeter and no interpretation. Touch nothing.
 *
 * Reporting (same encoding as the pin probe, decoded by tools/bunny_live.py):
 *   pins  0..11  no modifier   -> F13 + pin          (F13..F24)
 *   pins 12..22  LEFT CTRL     -> F13 + (pin - 12)
 *   pins 26..28  LEFT ALT      -> F13 + (pin - 26)
 *
 * A pin is reported once when it first reads LOW, and again every 30 s while
 * it stays LOW, so the GUI keeps showing the live set.
 * Heartbeat: bare LEFT_SHIFT every 10 s, so "firmware dead" is distinguishable
 * from "no pin shorted".
 */
#include QMK_KEYBOARD_H

const uint16_t PROGMEM keymaps[][MATRIX_ROWS][MATRIX_COLS] = {
    [0] = LAYOUT(
        KC_A, KC_B, KC_C, KC_D, KC_E,      KC_F, KC_G, KC_H, KC_I, KC_J, KC_K,
        KC_L, KC_M, KC_N, KC_O, KC_P,      KC_Q, KC_R, KC_S, KC_T, KC_U, KC_V,
                          KC_W, KC_X, KC_Y,      KC_Z, KC_1, KC_2
    )
};

static const uint8_t PINS[] = {
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11,
    12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22,
    26, 27, 28,
};
#define NPINS (sizeof(PINS) / sizeof(PINS[0]))

static bool     low_state[NPINS];
static bool     reported[NPINS];
static uint32_t t_boot;

void matrix_init_custom(void) {
    for (uint8_t i = 0; i < NPINS; i++) {
        palSetLineMode(PINS[i], PAL_MODE_INPUT_PULLUP);
    }
    /* Let the pull-ups settle before the first read. */
    for (volatile int i = 0; i < 50000; i++) {
    }
}

void keyboard_post_init_user(void) {
    t_boot = timer_read32();
}

/* No QMK matrix scan: we only want the idle electrical state. */
bool matrix_scan_custom(matrix_row_t current_matrix[]) {
    (void)current_matrix;
    return false;
}

static void report_pin(uint8_t pin) {
    if (pin < 12) {
        tap_code(KC_F13 + pin);
    } else if (pin < 23) {
        register_code(KC_LEFT_CTRL);
        tap_code(KC_F13 + (pin - 12));
        unregister_code(KC_LEFT_CTRL);
    } else {
        register_code(KC_LEFT_ALT);
        tap_code(KC_F13 + (pin - 26));
        unregister_code(KC_LEFT_ALT);
    }
}

void housekeeping_task_user(void) {
    uint32_t el = timer_elapsed32(t_boot);

    /* Read the idle state of every pin. */
    for (uint8_t i = 0; i < NPINS; i++) {
        bool low = (palReadLine(PINS[i]) == PAL_LOW);
        if (!low) {
            low_state[i]  = false;
            reported[i]   = false;
            continue;
        }
        low_state[i] = true;
        if (!reported[i]) {
            reported[i] = true;
            report_pin(PINS[i]);
        }
    }

    /* Heartbeat: bare modifier, no text, no shortcut. */
    static uint32_t t_beat;
    if (el > 4000 && timer_elapsed32(t_beat) > 10000) {
        t_beat = timer_read32();
        tap_code(KC_LEFT_SHIFT);
    }

    /* Re-announce every 30 s so the GUI reflects the current set. */
    static uint32_t t_again;
    if (el > 4000 && timer_elapsed32(t_again) > 30000) {
        t_again = timer_read32();
        for (uint8_t i = 0; i < NPINS; i++) {
            if (low_state[i]) report_pin(PINS[i]);
        }
    }
}
