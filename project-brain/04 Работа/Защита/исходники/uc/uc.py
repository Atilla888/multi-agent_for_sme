# Customer-side UML use case diagram (SVG) consistent with the decided scope.
W,H=1180,640
def actor(x,y,name,stereo=None):
    s=f'<g stroke="#000000" stroke-width="2" fill="none"><circle cx="{x}" cy="{y}" r="13" fill="#ffffff"/><line x1="{x}" y1="{y+13}" x2="{x}" y2="{y+50}"/><line x1="{x-22}" y1="{y+26}" x2="{x+22}" y2="{y+26}"/><line x1="{x}" y1="{y+50}" x2="{x-18}" y2="{y+80}"/><line x1="{x}" y1="{y+50}" x2="{x+18}" y2="{y+80}"/></g>'
    t=''.join(f'<text x="{x}" y="{y+100+i*19}" text-anchor="middle" font-size="16">{l}</text>' for i,l in enumerate(name.split('\n')))
    if stereo: t=f'<text x="{x}" y="{y-22}" text-anchor="middle" font-size="15" font-style="italic">«{stereo}»</text>'+t
    return s+t
def uc(x,y,text,w=190,h=56):
    ls=text.split('\n')
    t=''.join(f'<text x="{x}" y="{y+5-(len(ls)-1)*9+i*18}" text-anchor="middle" font-size="16">{l}</text>' for i,l in enumerate(ls))
    return f'<ellipse cx="{x}" cy="{y}" rx="{w/2}" ry="{h/2}" fill="#ffffff" stroke="#000000" stroke-width="1.6"/>'+t
def line(x1,y1,x2,y2,dash=False,label=None,arrow=True,lx=None,ly=None):
    d=' stroke-dasharray="7 5"' if dash else ''
    m=' marker-end="url(#a)"' if arrow else ''
    s=f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#000000" stroke-width="1.6"{d}{m}/>'
    if label:
        s+=f'<text x="{lx if lx else (x1+x2)/2}" y="{ly if ly else (y1+y2)/2-6}" text-anchor="middle" font-size="14" fill="#000000">{label}</text>'
    return s
P=[]
P.append(f'<rect x="300" y="30" width="560" height="580" rx="6" fill="#fff" stroke="#000000" stroke-width="1.6"/><text x="580" y="56" text-anchor="middle" font-size="17" font-weight="bold">Multi-Agent Platform</text>')
P.append(actor(110,90,'Channel\n(WhatsApp / Web chat)','system'))
P.append(actor(110,360,'Customer'))
P.append(actor(1060,440,'Human operator'))
U={'send':(470,110,'Send message\nvia channel'),'verify':(730,110,'Verify webhook\nsignature'),
   'ask':(470,215,'Ask about product,\nprice and stock'),'order':(470,320,'Place order'),
   'reserve':(730,250,'Reserve inventory'),'clar':(730,360,'Answer clarification\nquestion'),
   'status':(470,425,'Check order /\ndelivery status'),'policy':(470,530,'Ask about returns\nand policy'),
   'esc':(730,505,'Escalate to\nhuman operator')}
for k,(x,y,t) in U.items(): P.append(uc(x,y,t))
P.append(line(150,150,372,118))
for k in ['send','ask','order','status','policy']:
    x,y,_=U[k]; P.append(line(140,410,x-97,y,arrow=False))
P.append(line(566,110,632,110,True,'«include»',ly=96))
P.append(line(640,262,552,305,True,'«extend»',lx=600,ly=272))
P.append(line(640,355,566,325,True,'«extend»',lx=610,ly=330))
P.append(line(650,495,560,330,True,None)); 
P.append(line(640,505,566,428,True,None))
P.append(line(640,515,566,530,True,'«extend»',lx=600,ly=548))
P.append('<text x="650" y="440" text-anchor="middle" font-size="14" fill="#000000">«extend»</text>')
P.append(line(826,505,1030,480))
P.append('<rect x="880" y="40" width="270" height="120" fill="#ffffff" stroke="#000000"/>'+''.join(f'<text x="892" y="{66+i*21}" font-size="14">{l}</text>' for i,l in enumerate(['The router and the Sales and','Support agents are internal','components of the platform, not','actors. Analytics and SMM are','staff use cases.'])))
svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="Liberation Serif, Times New Roman"><defs><marker id="a" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto"><path d="M0,0 L10,4 L0,8" fill="none" stroke="#000000" stroke-width="1.5"/></marker></defs><rect width="{W}" height="{H}" fill="#fff"/>{"".join(P)}</svg>'
open('uc_customer.html','w').write(f'<html><body style="margin:0">{svg}</body></html>')
