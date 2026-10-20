#!/usr/bin/env bash
# Wartet auf das RP2040-Bootloader-Laufwerk und kopiert die Firmware.
#
# Das Board kommt nur per doppeltem Reset in den Bootloader (RP2040 hat keinen
# Software-Weg aus der laufenden Firmware). Dieses Skript wartet, bis das
# Laufwerk erscheint, kopiert das UF2 und prueft, dass das Board als serieller
# Port zurueckkommt.
#
# Aufruf: firmware/flash.sh [pfad/zur.uf2]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UF2="${1:-$ROOT/bunnyboard_snipchu.uf2}"
TIMEOUT="${FLASH_TIMEOUT:-180}"

[[ -f "$UF2" ]] || { echo "UF2 fehlt: $UF2" >&2; exit 1; }

echo "UF2: $UF2 ($(stat -c%s "$UF2") Bytes)"
echo "Warte bis ${TIMEOUT}s auf das Bootloader-Laufwerk ..."
echo "  -> Board: Reset doppelt druecken (oder BOOT halten, dann Reset)."

deadline=$((SECONDS + TIMEOUT))
mount=""
while (( SECONDS < deadline )); do
    for candidate in /run/media/"$USER"/RPI-RP2 /media/"$USER"/RPI-RP2 /mnt/RPI-RP2; do
        if [[ -d "$candidate" ]]; then mount="$candidate"; break 2; fi
    done
    sleep 1
done

if [[ -z "$mount" ]]; then
    echo "Kein Bootloader-Laufwerk gefunden. Nichts geflasht." >&2
    exit 1
fi

echo "Laufwerk: $mount"
# Vor dem Kopieren pruefen, dass es wirklich der RP2040-Bootloader ist.
if [[ ! -f "$mount/INFO_UF2.TXT" ]]; then
    echo "$mount sieht nicht wie ein RP2040-Bootloader aus (INFO_UF2.TXT fehlt)." >&2
    exit 1
fi

echo "Kopiere ..."
cp "$UF2" "$mount/"
sync

echo "Kopiert. Warte auf den seriellen Port ..."
deadline=$((SECONDS + 30))
while (( SECONDS < deadline )); do
    if compgen -G "/dev/ttyACM*" > /dev/null; then
        echo "Board ist zurueck: $(ls /dev/ttyACM* | tr '\n' ' ')"
        exit 0
    fi
    sleep 1
done

echo "Kopiert, aber kein /dev/ttyACM* — Board neu einstecken und pruefen." >&2
exit 1
