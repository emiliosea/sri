"""Arma la placa del nodo de campo desde la netlist del esquemático (mismas referencias y redes)."""
import re, sys, pcbnew

NET, SALIDA = sys.argv[1], sys.argv[2]
FP = '/usr/share/kicad/footprints/'
X0, Y0, W, H = 100.0, 100.0, 56.0, 48.0   # contorno (mm)
import os
PROY = os.environ.get('SRI_PROYECTO', '')

# (x, y, rotación, cara) — todo por arriba (ensamble de una cara)
POS = {
    # ESP32-S3-MINI-1: antena al borde superior, sin cobre debajo
    'U1': (110.0, 109.8, 0, 'F'),
    'C9': (101.2, 107.4, 90, 'F'), 'C8': (101.2, 110.4, 90, 'F'), 'R11': (101.2, 113.6, 90, 'F'), 'JP1': (103.2, 121.65, 0, 'F'),
    'R10': (119.2, 105.6, 90, 'F'), 'C7': (120.6, 105.6, 90, 'F'),
    # LoRa E22 arriba a la derecha; SMA hacia arriba con la red de acople en medio
    'U5': (143.84, 117.0, 270, 'F'), 'J3': (137.0, 102.7, 90, 'F'),
    'R21': (137.0, 107.1, 90, 'F'), 'C18': (139.1, 106.1, 0, 'F'), 'C17': (139.1, 108.0, 0, 'F'),
    'C11': (150.2, 126.6, 0, 'F'), 'C10': (153.0, 127.0, 0, 'F'),
    'J6': (147.5, 104.4, 180, 'F'), 'R24': (143.6, 106.8, 0, 'F'),
    # Centro: zumbador, acelerómetro, temperatura y LED
    'BZ1': (124.8, 112.4, 0, 'F'), 'D3': (131.6, 112.6, 90, 'F'), 'R22': (131.6, 117.8, 90, 'F'),
    'Q3': (127.4, 119.6, 0, 'F'), 'R15': (123.4, 119.0, 90, 'F'), 'R16': (123.4, 121.2, 90, 'F'),
    'U7': (120.2, 123.6, 0, 'F'), 'C14': (120.2, 126.0, 0, 'F'),
    'R13': (116.2, 122.0, 0, 'F'), 'R14': (116.2, 123.4, 0, 'F'),
    'U8': (131.0, 124.8, 0, 'F'), 'C15': (131.0, 126.9, 0, 'F'),
    'R18': (126.8, 123.0, 0, 'F'), 'D4': (126.8, 125.2, 0, 'F'),
    # Botones
    'SW5': (139.4, 129.4, 0, 'F'), 'R23': (145.2, 128.4, 0, 'F'), 'C19': (145.2, 130.0, 0, 'F'),
    'SW4': (131.5, 144.6, 0, 'F'), 'R17': (131.2, 140.4, 0, 'F'),
    # GPS abajo a la derecha (girado: su entrada de antena queda hacia el U.FL)
    'U6': (146.6, 139.4, 180, 'F'), 'J4': (137.8, 136.5, 0, 'F'),
    'C12': (154.4, 137.0, 90, 'F'), 'C13': (154.4, 140.4, 90, 'F'),
    'Q2': (138.0, 142.5, 0, 'F'), 'R12': (138.0, 145.6, 0, 'F'),
    # Energía abajo a la izquierda
    'SW1': (103.6, 127.8, 270, 'F'),
    'U4': (109.6, 124.0, 0, 'F'), 'C3': (109.6, 127.0, 0, 'F'), 'C4': (113.4, 123.8, 90, 'F'), 'C5': (113.4, 126.8, 90, 'F'),
    'D2': (110.0, 130.0, 0, 'F'), 'Q1': (110.0, 133.4, 0, 'F'), 'R5': (113.6, 129.6, 0, 'F'),
    'R8': (116.4, 125.4, 0, 'F'), 'R9': (116.4, 126.8, 0, 'F'),
    'R6': (116.4, 129.0, 0, 'F'), 'R7': (116.4, 130.4, 0, 'F'), 'C6': (116.4, 131.8, 0, 'F'),
    'U3': (122.4, 129.6, 0, 'F'), 'C1': (118.8, 129.6, 90, 'F'), 'C2': (126.0, 129.6, 90, 'F'), 'R3': (122.4, 132.2, 0, 'F'),
    'R4': (129.0, 131.4, 0, 'F'), 'D1': (129.0, 133.4, 0, 'F'),
    'J1': (121.6, 143.3, 0, 'F'), 'U2': (121.6, 135.8, 0, 'F'), 'R1': (117.4, 135.6, 90, 'F'), 'R2': (125.8, 135.6, 90, 'F'),
    'J2': (110.4, 142.6, 0, 'F'),
    'U9': (103.6, 135.3, 0, 'F'), 'Q4': (114.0, 134.6, 90, 'F'), 'Q5': (102.6, 139.8, 90, 'F'),
    'R19': (106.6, 134.6, 90, 'F'), 'C16': (106.9, 131.6, 90, 'F'), 'R20': (109.6, 136.4, 0, 'F'),
    'FID1': (142.4, 103.2, 0, 'F'), 'FID2': (133.6, 138.6, 0, 'F'), 'FID3': (148.0, 146.2, 0, 'F'),
    'H1': (153.2, 103.2, 0, 'F'), 'H2': (103.0, 145.0, 0, 'F'),
}

sys.path.insert(0, sys.path[0])
from sx import parse, find
raiz = parse(open(NET).read())[0]
comps = []
for c in find(find(raiz, 'components')[0], 'comp'):
    g = lambda k: find(c, k)[0][1]
    ts = [x for x in find(c, 'tstamps')][-1][1]
    comps.append((g('ref'), g('value'), g('footprint'), ts))
nets = {}
for n in find(find(raiz, 'nets')[0], 'net'):
    nombre = find(n, 'name')[0][1]
    for nd in find(n, 'node'):
        nets[(find(nd, 'ref')[0][1], find(nd, 'pin')[0][1])] = nombre
b = pcbnew.BOARD()
ds = b.GetDesignSettings()
ds.SetBoardThickness(pcbnew.FromMM(1.6))
mm = pcbnew.FromMM
P = lambda x, y: pcbnew.VECTOR2I(mm(x), mm(y))

# Contorno con esquinas redondeadas
r = 3.0
pts = [(X0 + r, Y0), (X0 + W - r, Y0), (X0 + W, Y0 + r), (X0 + W, Y0 + H - r), (X0 + W - r, Y0 + H), (X0 + r, Y0 + H), (X0, Y0 + H - r), (X0, Y0 + r)]
for i in range(0, 8, 2):
    s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_SEGMENT); s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1))
    s.SetStart(P(*pts[i])); s.SetEnd(P(*pts[i + 1])); b.Add(s)
for cx, cy, a in [(X0 + W - r, Y0 + r, 0), (X0 + W - r, Y0 + H - r, 90), (X0 + r, Y0 + H - r, 180), (X0 + r, Y0 + r, 270)]:
    s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_ARC); s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(mm(0.1))
    import math
    a0 = math.radians(a - 90); a1 = math.radians(a)
    s.SetArcGeometry(P(cx + r * math.cos(a0), cy + r * math.sin(a0)),
                     P(cx + r * math.cos((a0 + a1) / 2), cy + r * math.sin((a0 + a1) / 2)),
                     P(cx + r * math.cos(a1), cy + r * math.sin(a1)))
    b.Add(s)

netobj = {}
def red(n):
    if n not in netobj:
        netobj[n] = pcbnew.NETINFO_ITEM(b, n); b.Add(netobj[n])
    return netobj[n]

faltan = [ref for ref, *_ in comps if ref not in POS]
if faltan: raise SystemExit(f'sin posición: {faltan}')
for ref, val, fpid, ts in comps:
    lib, nom = fpid.split(':')
    f = pcbnew.FootprintLoad((os.path.join(PROY, 'SRI.pretty') if lib == 'SRI' else FP + lib + '.pretty'), nom)
    f.SetFPID(pcbnew.LIB_ID(lib, nom))
    f.SetReference(ref); f.SetValue(val)
    f.SetPath(pcbnew.KIID_PATH('/' + ts))
    b.Add(f)
    x, y, rot, cara = POS[ref]
    if cara == 'B': f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    f.SetPosition(P(x, y)); f.SetOrientationDegrees(rot)
    if val == 'NM': f.SetDNP(True)
    for pad in f.Pads():
        if ref.startswith('FID'): pad.SetLocalClearance(mm(0.6))
        n = nets.get((ref, pad.GetNumber()))
        if n: pad.SetNet(red(n))

b.SetCopperLayerCount(4)
for f in b.GetFootprints():
    for z in f.Zones(): z.SetLayerSet(pcbnew.LSET.AllCuMask())

# Clases de red: energía más ancha, RF 50 ohm aparte
ns = ds.m_NetSettings
def clase(nombre, ancho, holgura, redes):
    nc = pcbnew.NETCLASS(nombre); nc.SetTrackWidth(mm(ancho)); nc.SetClearance(mm(holgura))
    nc.SetViaDiameter(mm(0.6)); nc.SetViaDrill(mm(0.3))
    ns.SetNetclass(nombre, nc)
    for n in redes: ns.SetNetclassPatternAssignment(n, nombre)
d = ns.GetDefaultNetclass(); d.SetTrackWidth(mm(0.2)); d.SetClearance(mm(0.15)); d.SetViaDiameter(mm(0.6)); d.SetViaDrill(mm(0.3))
clase('Energia', 0.4, 0.15, ['/VBUS', '/VBAT', '/VSYS', '/BUZ_N', '/BAT_N', '/BAT_MID'])
clase('Alimentacion', 0.3, 0.15, ['/GPS_VCC'])
clase('RF', 0.35, 0.3, ['/LORA_ANT', '/LORA_RF', '/GPS_ANT'])
ds.m_MinThroughDrill = mm(0.2); ds.m_HoleClearance = mm(0.15); ds.m_CopperEdgeClearance = mm(0.0)

# Planos: GND en In1 y en ambas caras; +3V3 en In2
def plano(nombre, capa, prioridad=0):
    z = pcbnew.ZONE(b); z.SetLayer(capa); z.SetNet(red(nombre)); z.SetAssignedPriority(prioridad)
    z.SetLocalClearance(mm(0.25)); z.SetMinThickness(mm(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    o = z.Outline(); o.NewOutline()
    for px, py in [(X0, Y0), (X0 + W, Y0), (X0 + W, Y0 + H), (X0, Y0 + H)]: o.Append(mm(px), mm(py))
    b.Add(z)
plano('/GND', pcbnew.In1_Cu)   # In2 queda para pistas; el relleno de 3.3 V se agrega después del ruteo

# Sin vías a menos de 0.8 mm del borde
for x1, y1, x2, y2 in [(X0, Y0, X0 + W, Y0 + 0.8), (X0, Y0 + H - 0.8, X0 + W, Y0 + H), (X0, Y0, X0 + 0.8, Y0 + H), (X0 + W - 0.8, Y0, X0 + W, Y0 + H)]:
    k = pcbnew.ZONE(b); k.SetIsRuleArea(True); k.SetDoNotAllowVias(True); k.SetDoNotAllowTracks(False)
    k.SetDoNotAllowPads(False); k.SetDoNotAllowCopperPour(False) if hasattr(k,'SetDoNotAllowCopperPour') else k.SetDoNotAllowZoneFills(False); k.SetDoNotAllowFootprints(False)
    k.SetLayerSet(pcbnew.LSET.AllCuMask())
    o = k.Outline(); o.NewOutline()
    for px, py in [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]: o.Append(mm(px), mm(py))
    b.Add(k)

# Logo SRI (pixel art de 9 x 9): chico arriba, junto a la antena (la serigrafía no es cobre); grande abajo
LOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sri-logo.svg')
PIX = [(int(x), int(y)) for x, y in re.findall(r'<rect x="(\d+)" y="(\d+)" width="1" height="1"', open(LOGO).read())]
def logo(lx, ly, px, capa):
    for x, y in PIX:
        s = pcbnew.PCB_SHAPE(b); s.SetShape(pcbnew.SHAPE_T_RECT); s.SetLayer(capa); s.SetFilled(True); s.SetWidth(0)
        s.SetStart(P(lx + x * px, ly + y * px)); s.SetEnd(P(lx + (x + 1) * px, ly + (y + 1) * px)); b.Add(s)
def texto(t, x, y, capa, tam, grueso, izq=True):
    tx = pcbnew.PCB_TEXT(b); tx.SetText(t); tx.SetPosition(P(x, y)); tx.SetLayer(capa)
    tx.SetTextSize(pcbnew.VECTOR2I(mm(tam), mm(tam))); tx.SetTextThickness(mm(grueso))
    if capa == pcbnew.B_SilkS: tx.SetMirrored(True)
    if izq: tx.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_RIGHT if capa == pcbnew.B_SilkS else pcbnew.GR_TEXT_H_ALIGN_LEFT)
    b.Add(tx)
logo(122.0, 100.5, 0.42, pcbnew.F_SilkS)
texto('SRI', 126.3, 101.9, pcbnew.F_SilkS, 1.3, 0.22); texto('rev C', 126.3, 103.6, pcbnew.F_SilkS, 0.7, 0.12)
logo(118.0, 110.0, 1.3, pcbnew.B_SilkS)
texto('SRI', 116.0, 115.0, pcbnew.B_SilkS, 3.0, 0.5)
texto('NODO DE CAMPO', 116.0, 119.0, pcbnew.B_SilkS, 1.2, 0.2)
texto('rev C - 2026', 116.0, 121.2, pcbnew.B_SilkS, 1.0, 0.16)

pcbnew.SaveBoard(SALIDA, b)

# Revisión de traslapes de courtyard
cy = []
for f in b.GetFootprints():
    for capa in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
        c = f.GetCourtyard(capa)
        if c.OutlineCount(): cy.append((f.GetReference(), capa, c))
mal = []
for i in range(len(cy)):
    for j in range(i + 1, len(cy)):
        a, b2 = cy[i], cy[j]
        if a[1] != b2[1]: continue
        if a[0] == 'U1' or b2[0] == 'U1':  # el courtyard de U1 incluye la zona de la antena
            pass
        if a[2].Collide(b2[2]): mal.append((a[0], b2[0]))
print('traslapes:', mal)
print('componentes', len(comps), 'redes', len(set(nets.values())))
