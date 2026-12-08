import re, sys, pcbnew
pcb, rpt = sys.argv[1:3]
b = pcbnew.LoadBoard(pcb)
pistas = [t for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK']
quitar = []
# Segmentos repetidos (mismos extremos, capa y red) o de largo cero
vistos = set()
for t in pistas:
    a, z = (t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y)
    k = (t.GetNetCode(), t.GetLayer(), min(a, z), max(a, z))
    if k in vistos or a == z: quitar.append(t)
    else: vistos.add(k)
# Pistas con un extremo suelto según el DRC
txt = open(rpt).read()
for x, y, net, capa in re.findall(r'\[track_dangling\].*?\n.*?\n\s+@\(([\d.]+) mm, ([\d.]+) mm\): Track \[([^\]]+)\] on ([^\s,]+)', txt):
    pt = pcbnew.VECTOR2I(pcbnew.FromMM(float(x)), pcbnew.FromMM(float(y)))
    for t in pistas:
        if t not in quitar and t.GetNetname() == net and t.GetLayerName() == capa and (t.GetStart() == pt or t.GetEnd() == pt):
            quitar.append(t); break
for t in quitar: b.Remove(t)
print('pistas quitadas', len(quitar))
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(pcb, b)
