import re
class Bare(str): pass
class Q(str): pass
BARE={'yes','no','left','right','bottom','top','mirror'}
def parse(s):
    tok=re.findall(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+',s)
    st=[[]]
    for t in tok:
        if t=='(': st.append([])
        elif t==')': x=st.pop(); st[-1].append(x)
        else: st[-1].append(Q(t[1:-1].replace('\\"','"')) if t.startswith('"') else Bare(t))
    return st[0]
def dump(x,ind=0):
    if not isinstance(x,list):
        return q(x)
    return '('+' '.join(dump(i) if k else str(i) for k,i in enumerate(x))+')'
def q(a):
    if not isinstance(a,Q): return str(a)
    if True:
        return '"'+a.replace('\\','\\\\').replace('"','\\"')+'"'
    return str(a)
def find(x,key):
    return [i for i in x if isinstance(i,list) and i and i[0]==key]
LIB='/usr/share/kicad/symbols/'
_cache={}
def libsym(lib,name):
    if lib not in _cache:
        import os
        ruta = os.path.join(os.environ.get('SRI_PROYECTO', ''), 'sri.kicad_sym') if lib == 'SRI' else LIB + lib + '.kicad_sym'
        _cache[lib] = parse(open(ruta).read())[0]
    root=_cache[lib]
    for s in find(root,'symbol'):
        if s[1]==name: return s
    raise KeyError(lib+':'+name)
def pins(lib,name):
    s=libsym(lib,name); out=[]
    ext=find(s,'extends')
    if ext: return pins(lib,ext[0][1])
    for sub in find(s,'symbol'):
        unit=int(sub[1].split('_')[-2])
        for p in find(sub,'pin'):
            at=find(p,'at')[0]; nm=find(p,'name')[0][1]; nu=find(p,'number')[0][1]
            out.append(dict(unit=unit,type=p[1],x=float(at[1]),y=float(at[2]),ang=float(at[3]),name=nm,num=nu,length=float(find(p,'length')[0][1])))
    return out
