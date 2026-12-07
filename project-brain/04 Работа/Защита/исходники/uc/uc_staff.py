exec(open('uc/uc.py').read().split('P=[]')[0])
W,H=1180,700
P=[]
P.append('<rect x="300" y="30" width="580" height="640" rx="6" fill="#fff" stroke="#000000" stroke-width="1.6"/><text x="590" y="56" text-anchor="middle" font-size="17" font-weight="bold">Multi-Agent Platform: staff dashboard</text>')
P.append(actor(110,80,'Business owner'))
P.append(actor(110,330,'Human operator'))
P.append(actor(110,540,'Administrator'))
P.append(actor(1070,120,'Keycloak','system'))
P.append(actor(1070,420,'Forecasting\nservice','system'))
U={'login':(760,120,'Sign in'),
   'report':(470,110,'View sales report'),'ask':(470,190,'Ask Analytics agent\nabout sales'),
   'fc':(760,260,'Get sales forecast'),'smm':(470,270,'Get drafts of posts\nand promotions (SMM)'),
   'docs':(470,350,'Manage knowledge\ndocuments'),
   'hand':(470,440,'Take over handed-off\nconversation'),'conv':(760,440,'View conversation\nhistory and context'),
   'access':(470,540,'Manage staff access'),'cfg':(470,620,'Configure channels and\nbusiness profile')}
for k,(x,y,t) in U.items(): P.append(uc(x,y,t,w=210))
for k in ['report','ask','smm','docs']:
    x,y,_=U[k]; P.append(line(140,140,x-105,y,arrow=False))
for k in ['hand']:
    x,y,_=U[k]; P.append(line(140,390,x-105,y,arrow=False))
for k in ['access','cfg']:
    x,y,_=U[k]; P.append(line(140,600,x-105,y,arrow=False))
P.append(line(690,252,578,195,True,'«extend»',lx=650,ly=208))
P.append(line(576,440,654,440,True,'«include»',ly=426))
P.append(line(865,120,1035,140))
P.append(line(865,260,1035,450))
P.append('<rect x="905" y="560" width="260" height="100" fill="#ffffff" stroke="#000000"/>'+''.join(f'<text x="915" y="{584+i*21}" font-size="14">{l}</text>' for i,l in enumerate(['Every staff use case includes','«Sign in». The SMM agent only','prepares drafts; the owner','decides what to publish.'])))
svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="Liberation Serif, Times New Roman"><defs><marker id="a" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto"><path d="M0,0 L10,4 L0,8" fill="none" stroke="#000000" stroke-width="1.5"/></marker></defs><rect width="{W}" height="{H}" fill="#fff"/>{"".join(P)}</svg>'
open('uc/uc_staff.html','w').write(f'<html><body style="margin:0">{svg}</body></html>')
