import sys, pcbnew
pre, ses, salida = sys.argv[1:4]
b = pcbnew.LoadBoard(pre)
print('ses', pcbnew.ImportSpecctraSES(b, ses))
mm = pcbnew.FromMM
gnd = b.FindNet('/GND')
# Relleno de 3.3 V en In2 alrededor de las pistas internas
z3 = pcbnew.ZONE(b); z3.SetLayer(pcbnew.In2_Cu); z3.SetNet(b.FindNet('/+3V3')); z3.SetLocalClearance(mm(0.25)); z3.SetMinThickness(mm(0.2))
o3 = z3.Outline(); o3.NewOutline()
for x, y in [(100, 100), (156, 100), (156, 148), (100, 148)]: o3.Append(mm(x), mm(y))
b.Add(z3)
for capa in (pcbnew.F_Cu, pcbnew.B_Cu):
    z = pcbnew.ZONE(b); z.SetLayer(capa); z.SetNet(gnd); z.SetLocalClearance(mm(0.25)); z.SetMinThickness(mm(0.2)); z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    o = z.Outline(); o.NewOutline()
    for x, y in [(100, 100), (156, 100), (156, 148), (100, 148)]: o.Append(mm(x), mm(y))
    b.Add(z)
# Pistas sueltas que deja el ruteador (un extremo sin tocar nada de su red)
def toca(t, pt):
    capa = t.GetLayer(); net = t.GetNetCode()
    for p in b.GetPads():
        if p.GetNetCode() == net and p.IsOnLayer(capa) and p.HitTest(pt): return True
    for o in b.GetTracks():
        if o is t or o.GetNetCode() != net: continue
        if o.GetClass() == 'PCB_VIA':
            if o.HitTest(pt): return True
        elif o.GetLayer() == capa and o.HitTest(pt): return True
    for zn in b.Zones():
        if zn.GetNetCode() == net and zn.IsOnLayer(capa) and zn.HitTestFilledArea(capa, pt): return True
    return False
for _ in range(10):
    quitar = [t for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK' and not (toca(t, t.GetStart()) and toca(t, t.GetEnd()))]
    if not quitar: break
    for t in quitar: b.Remove(t)
    print('pistas sueltas quitadas', len(quitar))
# Serigrafía: referencias de pasivos chicos en la capa de ensamble; sin referencia en barrenos
for f in b.GetFootprints():
    r = f.GetReference(); ref = f.Reference()
    if r[0] in 'RC' and r[:2] != 'CO':
        ref.SetLayer(pcbnew.B_Fab if f.IsFlipped() else pcbnew.F_Fab)
        ref.SetTextSize(pcbnew.VECTOR2I(mm(0.5), mm(0.5))); ref.SetTextThickness(mm(0.08))
        ref.SetPosition(f.GetPosition())
    elif r[0] == 'H' or r.startswith('FID'): ref.SetVisible(False)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(salida, b)
print('pistas', sum(1 for t in b.GetTracks() if t.GetClass() == 'PCB_TRACK'), 'vias', sum(1 for t in b.GetTracks() if t.GetClass() == 'PCB_VIA'))
