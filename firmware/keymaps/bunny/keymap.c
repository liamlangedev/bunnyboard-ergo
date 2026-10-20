/* Plain 28-key keymap: every switch emits one distinct character.
 * Row 0 -> a..k, Row 1 -> l..v, Row 2 -> w,x,y,z,1,2
 */
#include QMK_KEYBOARD_H

const uint16_t PROGMEM keymaps[][MATRIX_ROWS][MATRIX_COLS] = {
    [0] = LAYOUT(
        KC_A, KC_B, KC_C, KC_D, KC_E,      KC_F, KC_G, KC_H, KC_I, KC_J, KC_K,
        KC_L, KC_M, KC_N, KC_O, KC_P,      KC_Q, KC_R, KC_S, KC_T, KC_U, KC_V,
                          KC_W, KC_X, KC_Y,      KC_Z, KC_1, KC_2
    )
};
