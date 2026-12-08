import copy, sys, uuid, json
sys.path.insert(0, sys.path[0])
from sx import parse, dump, find, libsym, pins, Q
from diseno import PARTES, BANDERAS

PROY = sys.argv[1]           # ruta sin extensión
U = lambda: Q(uuid.uuid4())
RAIZ = U()

def plano(lib, nombre):
    """Símbolo de biblioteca aplanado (resuelve 'extends') y renombrado lib:nombre."""
    s = copy.deepcopy(libsym(lib, nombre))
    ext = find(s, 'extends')
    if ext:
        padre = plano(lib, ext[0][1])
        hijo_props = {p[1]: p for p in find(s, 'property')}
        nuevo = [x for x in padre if not (isinstance(x, list) and x and x[0] == 'property')]
        props = []
        for p in find(padre, 'property'):
            props.append(hijo_props.pop(p[1], p))
        props += list(hijo_props.values())
        base = ext[0][1]
        out = ['symbol', nombre]
        for x in nuevo[2:]:
            if isinstance(x, list) and x and x[0] == 'symbol':
                x = copy.deepcopy(x); x[1] = Q(x[1].replace(base + '_', nombre + '_', 1))
            out.append(x)
        # propiedades después de los flags
        i = next(k for k, x in enumerate(out) if isinstance(x, list) and x[0] == 'symbol')
        s = out[:i] + props + out[i:]
    s = copy.deepcopy(s)
    s[1] = Q(nombre)
    return s

def con_lib(s, lib):
    s = copy.deepcopy(s); s[1] = Q(f'{lib}:{s[1]}'); return s

def efecto(h=False, just=None):
    e = ['effects', ['font', ['size', '1.27', '1.27']]]
    if just: e.append(['justify', just])
    if h: e.append(['hide', 'yes'])
    return e

def prop(nombre, valor, x, y, h=False, just=None):
    return ['property', Q(nombre), Q(valor), ['at', f'{x:.2f}', f'{y:.2f}', '0'], efecto(h, just)]

libs = {}
cuerpo = []
red_de = {}        # (ref, pin) -> red
for ref, lid, val, fp, mapa, (x, y) in PARTES:
    x, y = round(x / 2.54) * 2.54, round(y / 2.54) * 2.54
    lib, nom = lid.split(':')
    if lid not in libs:
        libs[lid] = con_lib(plano(lib, nom), lib)
    sym = libs[lid]
    fp_def = next((p[2] for p in find(sym, 'property') if p[1] == 'Footprint'), '')
    fp = fp or fp_def
    ps = pins(lib, nom)
    ys = [p['y'] for p in ps] or [0]
    top, bot = y - max(ys) - 3.5, y - min(ys) + 3.5
    if not ps: top, bot = y - 4, y + 4
    inst = ['symbol', ['lib_id', Q(lid)], ['at', f'{x:.2f}', f'{y:.2f}', '0'], ['unit', '1'],
            ['exclude_from_sim', 'no'], ['in_bom', 'no' if ref[0] == 'H' or ref.startswith('FID') or ref.startswith('JP') else 'yes'], ['dnp', 'yes' if val == 'NM' else 'no'], ['on_board', 'yes'],
            ['uuid', U()],
            prop('Reference', ref, x, top), prop('Value', val, x, bot),
            prop('Footprint', fp, x, y, True), prop('Datasheet', '', x, y, True)]
    vistos = set()
    for p in ps:
        if p['num'] in vistos: continue
        vistos.add(p['num'])
        inst.append(['pin', Q(p['num']), ['uuid', U()]])
    inst.append(['instances', ['project', Q('nodo-campo'), ['path', Q('/' + RAIZ), ['reference', Q(ref)], ['unit', '1']]]])
    cuerpo.append(inst)
    for p in ps:
        px, py = x + p['x'], y - p['y']
        red = mapa.get(p['num'])
        if red is None:
            if p['type'] == 'no_connect': continue
            cuerpo.append(['no_connect', ['at', f'{px:.2f}', f'{py:.2f}'], ['uuid', U()]])
            continue
        red_de[(ref, p['num'])] = red
        ang = (int(p['ang']) + 180) % 360
        just = 'right' if ang == 180 else 'left' if ang == 0 else ('left' if ang == 90 else 'right')
        cuerpo.append(['label', Q(red), ['at', f'{px:.2f}', f'{py:.2f}', str(ang)],
                       ['effects', ['font', ['size', '1', '1']], ['justify', just, 'bottom']], ['uuid', U()]])
    faltan = set(mapa) - {p['num'] for p in ps}
    if faltan: raise SystemExit(f'{ref}: pines inexistentes {faltan}')

# Banderas de energía
libs['power:PWR_FLAG'] = con_lib(plano('power', 'PWR_FLAG'), 'power')
for i, red in enumerate(BANDERAS):
    x, y = round((30 + i * 18) / 2.54) * 2.54, 271.78
    cuerpo.append(['symbol', ['lib_id', Q('power:PWR_FLAG')], ['at', f'{x}', f'{y}', '0'], ['unit', '1'],
                   ['exclude_from_sim', 'no'], ['in_bom', 'yes'], ['on_board', 'yes'], ['dnp', 'no'], ['uuid', U()],
                   prop('Reference', f'#FLG0{i+1}', x, y + 3, True), prop('Value', 'PWR_FLAG', x, y - 4),
                   prop('Footprint', '', x, y, True), prop('Datasheet', '', x, y, True),
                   ['pin', Q('1'), ['uuid', U()]],
                   ['instances', ['project', Q('nodo-campo'), ['path', Q('/' + RAIZ), ['reference', Q(f'#FLG0{i+1}')], ['unit', '1']]]]])
    cuerpo.append(['label', Q(red), ['at', f'{x}', f'{y}', '270'],
                   ['effects', ['font', ['size', '1', '1']], ['justify', 'right', 'bottom']], ['uuid', U()]])

titulo = ['title_block', ['title', Q('SRI - Nodo de campo')], ['date', Q('2026-12-08')], ['rev', Q('C')],
          ['company', Q('Sistema de Respuesta Inmediata')],
          ['comment', '1', Q('ESP32-S3-MINI-1 + LoRa SX1262 (E22-900M22S, SMA) + GPS L76K + QMA6100P ±32 g + TMP102 + botón accionador')],
          ['comment', '2', Q('Conexiones por etiqueta de red: misma etiqueta = misma red')]]
sch = ['kicad_sch', ['version', '20250114'], ['generator', Q('eeschema')], ['generator_version', Q('9.0')],
       ['uuid', RAIZ], ['paper', Q('A3')], titulo, ['lib_symbols'] + list(libs.values())] + cuerpo + \
      [['sheet_instances', ['path', Q('/'), ['page', Q('1')]]], ['embedded_fonts', 'no']]
open(PROY + '.kicad_sch', 'w').write(dump(sch) + '\n')
print('símbolos', len(PARTES), 'redes', len(set(red_de.values())))
