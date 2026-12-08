#!/bin/bash
# Regenera esquemático, placa ruteada y revisiones del nodo de campo desde diseno.py.
# Uso: FREEROUTING=/ruta/freerouting-2.1.0.jar ./regenerar.sh
# (Freerouting 2.1.0 corre con Java 21: https://github.com/freerouting/freerouting/releases)
set -e
AQUI="$(cd "$(dirname "$0")" && pwd)"; P="$AQUI/.."; T="$(mktemp -d)"
: "${FREEROUTING:?indica la ruta del .jar de Freerouting en FREEROUTING}"
cd "$AQUI"
SRI_PROYECTO="$P" python3 hacer_sch.py "$P/nodo-campo"
kicad-cli sch erc -o "$T/erc.rpt" "$P/nodo-campo.kicad_sch" >/dev/null; tail -1 "$T/erc.rpt"
kicad-cli sch export netlist -o "$T/nodo.net" "$P/nodo-campo.kicad_sch" >/dev/null
cp "$P/nodo-campo.kicad_dru" "$T/pre.kicad_dru"
python3 hacer_pcb.py "$T/nodo.net" "$T/pre.kicad_pcb" | grep -v '^$'
python3 -c "import pcbnew,sys; pcbnew.ExportSpecctraDSN(pcbnew.LoadBoard('$T/pre.kicad_pcb'),'$T/pre.dsn')"
java -jar "$FREEROUTING" -de "$T/pre.dsn" -do "$T/pre.ses" -mp 100 --gui.enabled=false > "$T/fr.log" 2>&1 || true
grep -oE "\([0-9]+ unrouted\)" "$T/fr.log" | tail -1
python3 -c "import json;p=json.load(open('$T/pre.kicad_pro'));p['meta']['filename']='nodo-campo.kicad_pro';json.dump(p,open('$P/nodo-campo.kicad_pro','w'),indent=2)"
python3 importar.py "$T/pre.kicad_pcb" "$T/pre.ses" "$P/nodo-campo.kicad_pcb" | grep -v '^$'
kicad-cli pcb drc --schematic-parity -o "$T/drc.rpt" "$P/nodo-campo.kicad_pcb" >/dev/null
for i in 1 2; do
  python3 limpiar.py "$P/nodo-campo.kicad_pcb" "$T/drc.rpt" | grep quitadas
  kicad-cli pcb drc --schematic-parity -o "$T/drc.rpt" "$P/nodo-campo.kicad_pcb" | grep Found
done
echo "Reporte DRC: $T/drc.rpt"
