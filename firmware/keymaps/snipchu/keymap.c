/* keymap.c */
#include QMK_KEYBOARD_H

enum bunnyboard_layers { _PLOVER, };
const uint16_t PROGMEM keymaps[][MATRIX_ROWS][MATRIX_COLS] = {

    /* bunnyboard plover layout
    *  ,------------------------------------------------.
    *  | # | T | P | H | * |    | * | F | P | L | T | D |
    *  | S | K | W | R | * |    | * | R | B | G | S | Z |
    *  `-------|FN | A | O |    | E | U | # |-----------'
    *          `----------------------------'
    *
    * FN ist der Befehlsschluessel (STN_FN = Gemini-Slot 0). Er reist im
    * selben Paket wie der Chord, ist aber keine Steno-Taste: Lapwing kennt
    * ihn nicht, also kann kein Textstroke je ein Befehl werden. Die
    * untere linke #-Taste entfaellt dafuer; # bleibt oben links und unten
    * rechts erreichbar.
    */

    [_PLOVER] = LAYOUT(
        STN_N1,  STN_TL,  STN_PL,  STN_HL,  STN_ST1,        STN_ST3,  STN_FR,  STN_PR,  STN_LR,  STN_TR,  STN_DR,
        STN_S1,  STN_KL,  STN_WL,  STN_RL,  STN_ST2,        STN_ST4,  STN_RR,  STN_BR,  STN_GR,  STN_SR,  STN_ZR,
                          STN_FN,  STN_A,   STN_O,          STN_E,    STN_U,   STN_N2
    ),
};

bool process_record_user(uint16_t keycode, keyrecord_t *record) {
  return true;
}
