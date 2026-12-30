# Oberflaechentest, braucht python-playwright und Chrome/Chromium.
# ACHTUNG: Der Test klickt "In die Tastatur schreiben". SGK5 vorher ausstecken!
import os,sys
PROG=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','sgk5-makro')
import subprocess,re,os,json,shutil,sys,urllib.request,urllib.error
from playwright.sync_api import sync_playwright
import tempfile
T=tempfile.mkdtemp(prefix='sgk5-test-')
env={**os.environ,'HOME':T,'XDG_CONFIG_HOME':'','XDG_STATE_HOME':''}
pr=subprocess.Popen([sys.executable,os.path.join(PROG,'sgk5_makro.py'),'gui','--kein-browser'],stdout=subprocess.PIPE,text=True,env=env)
url=re.search(r'http\S+',pr.stdout.readline())[0]; base=url.split('/?')[0]
def code(u,h={},d=None):
    try: return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request(u,data=d,headers=h)).status
    except urllib.error.HTTPError as e: return e.code
print('ohne Cookie',code(base+'/'),code(base+'/api/konfig'),code(base+'/api/speichern',{'Content-Type':'application/json'},b'{}'),'falscher Start',code(base+'/?start=x'))
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.environ.get('CHROME') or next(filter(None,map(shutil.which,('google-chrome','google-chrome-stable','chromium'))),None),args=['--no-sandbox','--no-proxy-server']); c=b.new_context(viewport={'width':1100,'height':900}); g=c.new_page()
    err=[]; g.on('console',lambda m:m.type=='error' and err.append(m.text)); g.on('pageerror',lambda e:err.append(str(e)))
    g.goto(url); g.wait_for_selector('#tasten button'); print('Start erneut nutzbar?',code(url)); 
    ck=c.cookies()[0]; h={'Cookie':f"{ck['name']}={ck['value']}",'Content-Type':'application/json'}
    print('fremder Origin',code(base+'/api/speichern',{**h,'Origin':'http://evil.example'},b'{}'),'fremder Host',code(base+'/api/konfig',{**h,'Host':'evil.example'}))
    g.screenshot(path=T+'/1.png')
    # M1: Kombination aufnehmen
    g.click('text=Kombination drücken'); g.keyboard.down('Control'); g.keyboard.down('Shift'); g.keyboard.press('KeyM'); g.keyboard.up('Shift'); g.keyboard.up('Control')
    print('M1:',g.inner_text('#tasten button:nth-child(1) span'))
    # M2: Makro
    g.click('#tasten button:nth-child(2)'); g.select_option('#typ','makro'); g.click('text=Aufnahme starten'); g.keyboard.press('KeyA'); g.keyboard.press('KeyZ'); g.click('text=Aufnahme beenden')
    g.fill('#mtext','Grüße!'); g.click('text=An Tastenfolge anhängen'); g.wait_for_timeout(300)
    print('Schritte',g.locator('ol li').count(),g.inner_text('ol li:nth-child(3)').replace('\n',' '))
    g.screenshot(path=T+'/2.png',full_page=True)
    g.click('#tasten button:nth-child(3)'); g.select_option('#typ','medien')
    g.click('#tasten button:nth-child(4)'); g.select_option('#typ','programm'); g.click('#sp'); g.wait_for_timeout(300); print('leer:',g.inner_text('#meld'))
    g.fill('#ed input','konsole'); g.click('#tasten button:nth-child(5)'); g.select_option('#typ','profil'); g.click('#sp'); g.wait_for_timeout(300); print(g.inner_text('#meld'))
    g.click('#an'); g.wait_for_timeout(300); print(g.inner_text('#meld'))
    k=json.load(open(T+'/.config/sgk5-makro/config.json')); print([k['profile'][0][m]['typ'] for m in k['profile'][0]],k['profile'][0]['M1'],oct(os.stat(T+'/.config/sgk5-makro/config.json').st_mode))
    g.reload(); g.wait_for_selector('#tasten button'); g.click('#tasten button:nth-child(2)')
    g.emulate_media(color_scheme='dark'); g.set_viewport_size({'width':420,'height':850}); g.screenshot(path=T+'/3.png',full_page=True); print('Überlauf',g.evaluate('document.documentElement.scrollWidth-innerWidth'))
    g.click('#ende'); g.wait_for_timeout(500); print(g.inner_text('body')[:40].replace('\n',' '),'Fehler:',err); b.close()
print('beendet',pr.wait(5))
print('Bildschirmfotos:',T)
