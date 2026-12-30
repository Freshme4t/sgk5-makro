# Kerntests ohne Tastatur: python3 tests/test_kern.py
import os,sys
PROG=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','sgk5-makro')
import sys,os,json,tempfile,pathlib,struct,threading,time
sys.path.insert(0,PROG); sys.dont_write_bytecode=True
import sgk5_makro as S
# Deskriptor-Parser: kuenstlicher Deskriptor mit den Reportgroessen der Tastatur
def feat(i,n,kind=0xB1): return bytes((0x85,i,0x75,8,0x95,n-1,0x09,0,kind,2))
d=b'\x06\x0b\x00\x09\x00\xa1\x01'+b''.join(feat(i,n) for i,n in{4:3,5:3,6:0xe0,8:0x9a,9:0x82}.items())+feat(3,5,0x81)+b'\xc0'
g=S.report_groessen(d); print(g); assert g['feature']=={4:3,5:3,6:0xe0,8:0x9a,9:0x82} and g['input']=={3:5}
with tempfile.TemporaryDirectory() as t:
    for n,i in(('hidraw0','0003:0000046D:0000C52B'),('hidraw3','0003:00001017:0000A002')):
        q=pathlib.Path(t,n,'device'); q.mkdir(parents=True); (q/'uevent').write_text(f'HID_ID={i}\nHID_NAME=x\n'); (q/'report_descriptor').write_bytes(d)
    r=S.finde_schnittstellen(t); print(r[0][0],len(r)); assert len(r)==1
class T(S.Tastatur):
    def __init__(s,st=(3,3,1)): s.groessen=g['feature']; s.log=[]; s.st=list(st); s.k=0
    def setzen(s,x): s.log.append(x); s.k=0
    def lesen(s,r,n): v=s.st[min(s.k,len(s.st)-1)]; s.k+=1; return bytes((4,v,0))
S.time.sleep=lambda x:None
R=S.profil_reports(0,S.standard()['profile'][0])
for st,exp in(((3,3,1),[]),((0,),['0x06: Status 0','0x08: Status 0'])):
    t=T(st); assert t.schreiben(R)==exp and t.log==R
try: T((3,)).schreiben(R); assert 0
except S.Fehler as e: print('ok:',e)
t=T(); t.groessen={**t.groessen,8:200}
try: t.schreiben(R); assert 0
except S.Fehler as e: assert not t.log; print('ok, nichts gesendet:',e)
# Text
for l in('de','us'):
    z=S._zeichen(l); assert all(c in S.TASTEN for c,_ in z.values()),[c for c,_ in z.values() if c not in S.TASTEN]
print([hex(x['taste']) for x in S.text_zu_schritten('zY@','de') if x['ab']])
# haengende Tasten
a=S.pruefe_aktion({'typ':'makro','schritte':[{'taste':0xE0,'ab':True,'pause':5},{'taste':4,'ab':True,'pause':5}]},'x'); print(a['schritte'])
for bad in({'typ':'kombi','tasten':[]},{'typ':'kombi','tasten':[True]},{'typ':'x'},{'typ':'programm','befehl':' '},{'typ':'makro','schritte':[{'taste':4,'ab':True,'pause':1}]*51},None):
    try: S.pruefe_aktion(bad,'M1'); print('NICHT ABGELEHNT',bad)
    except S.Fehler as e: print('ok:',e)
# Dienst
with tempfile.TemporaryDirectory() as t:
    S.KONFIG=pathlib.Path(t,'c.json'); S.ZUSTAND=pathlib.Path(t,'z'); k=S.standard(); k['profile'][1]['M3']={'typ':'programm','befehl':'konsole'}; S.speichern(k)
    f=lambda h:S.befehl_fuer(*S.ereignis(bytes.fromhex(h)))
    assert f('0300400300') is None; assert f('0300100200') is None; assert S.aktuelles_profil()==1
    assert f('0300400300')=='konsole'; assert f('0300400301') is None; print('Dienst ok')
# Vorlagen
import collections
alle=[(n,c) for g in S.STRATAGEMS.values() for n,c in g.items()]
assert len({n for n,_ in alle})==len(alle) and max(collections.Counter(c for _,c in alle).values())==1
for n,c in alle:
    a=S.stratagem(n); assert S.pruefe_aktion(a,n)==a and len(n)<=23 and n.isascii()
    r=S.makro_report(0,0,a); assert r[0x1D]==2+2*len(c) and all(r[0x1E+2*i]&127 in(4,5) for i in range(r[0x1D]))
    assert ''.join({0x52:'U',0x51:'D',0x50:'L',0x4F:'R'}[s['taste']] for s in a['schritte'][2:] if s['ab'])==c
print('Vorlagen ok:',len(alle))
