import json, os, random, datetime as dt
from uuid import uuid4, UUID
import psycopg
random.seed(7)
c=json.load(open('/tmp/shots-creds.json')); B=UUID(c['business_id'])
db=psycopg.connect(os.environ['MIGRATOR_DATABASE_URL'], autocommit=True)
q=lambda s,*a: db.execute(s,a)
q("UPDATE products SET name='Органайзер для стола', sku='SKU-ORG-02', unit_price=7900 WHERE business_id=%s AND id=%s", B, UUID(c['product_id']))
names={'SKU-LAMP-42':'Настольная лампа Slate','SKU-CHAIR-11':'Рабочее кресло Graphite','SKU-SHELF-07':'Настенная полка, дуб 80 см'}
for sku,n in names.items(): q("UPDATE products SET name=%s WHERE business_id=%s AND sku=%s", n,B,sku)
for sku,n,p,qty in [('SKU-MUG-03','Керамическая кружка 350 мл',4900,40),('SKU-RUG-15','Ковёр 160×230',64000,5)]:
    pid=uuid4(); q("INSERT INTO products(business_id,id,sku,name,unit_price,currency,active,updated_at) VALUES (%s,%s,%s,%s,%s,'KZT',true,now())",B,pid,sku,n,p)
    q("INSERT INTO inventory(business_id,id,product_id,available_qty,reserved_qty,updated_at) VALUES (%s,%s,%s,%s,0,now())",B,uuid4(),pid,qty)
q("UPDATE inventory SET available_qty=12 WHERE business_id=%s AND product_id=%s",B,UUID(c['product_id']))
prods=db.execute("SELECT id,unit_price FROM products WHERE business_id=%s",(B,)).fetchall()
wa=db.execute("SELECT id FROM integrations WHERE business_id=%s AND channel='WHATSAPP'",(B,)).fetchone()[0]
web=uuid4(); q("INSERT INTO integrations(business_id,id,channel,provider_account_id,secret_reference,mode,enabled,updated_at) VALUES (%s,%s,'WEB','web-chat-demo','env:WEB_CHAT_SECRET','SANDBOX',true,now())",B,web)
people=[('Айгерим С.','WHATSAPP'),('Данияр К.','WHATSAPP'),('Мария Л.','WEB'),('Ерлан Т.','WHATSAPP'),('Асель Н.','WEB'),('Тимур Б.','WHATSAPP'),('Ольга П.','WEB'),('Нурлан А.','WHATSAPP')]
cust=[]
for i,(n,ch) in enumerate(people):
    cid=uuid4(); iid=uuid4()
    q("INSERT INTO customers(business_id,id,display_name,contact_reference,updated_at) VALUES (%s,%s,%s,%s,now())",B,cid,n,f'+7 701 555 {10+i:02d} {20+i:02d}' if ch=='WHATSAPP' else None)
    q("INSERT INTO customer_identities(business_id,id,customer_id,channel,external_user_id,link_method,updated_at) VALUES (%s,%s,%s,%s,%s,'FIRST_CONTACT',now())",B,iid,cid,ch,f'demo-{i}')
    cust.append((cid,iid,ch))
now=dt.datetime(2026,12,7,12,0,tzinfo=dt.timezone.utc)
convs=[(0,'OPEN',['Здравствуйте! Есть настольная лампа Slate? Нужно 2 штуки.'],25),
       (1,'OPEN',['Сәлеметсіз бе, 1052 тапсырысым қайда?'],40),
       (2,'OPEN',['Добрый день, сколько стоит доставка полки в Алматы?'],70),
       (3,'ESCALATED',['короче не то пришло'],95),
       (4,'OPEN',['Hello, is the Graphite work chair in stock?'],130)]
for k,status,msgs,mins in convs:
    cid,iid,ch=cust[k]; conv=uuid4(); t=now-dt.timedelta(minutes=mins)
    q("INSERT INTO conversations(business_id,id,customer_id,identity_id,status,created_at,updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s)",B,conv,cid,iid,status,t,t)
    for m in msgs:
        q("INSERT INTO messages(business_id,id,conversation_id,integration_id,provider_message_id,direction,body,status,correlation_id,created_at,updated_at) VALUES (%s,%s,%s,%s,%s,'INBOUND',%s,'RECEIVED',%s,%s,%s)",B,uuid4(),conv,wa if ch=='WHATSAPP' else web,f'pm-{uuid4().hex[:10]}',m,uuid4(),t,t)
start=dt.datetime(2026,11,8,4,0,tzinfo=dt.timezone.utc)
n=0
for day in range(30):
    for _ in range(random.choice([0,1,1,2,2,3])):
        cid=cust[random.randrange(len(cust))][0]; oid=uuid4()
        t=start+dt.timedelta(days=day,hours=random.randint(0,11),minutes=random.randint(0,59))
        q("INSERT INTO orders(business_id,id,customer_id,status,currency,created_at,updated_at) VALUES (%s,%s,%s,'CONFIRMED','KZT',%s,%s)",B,oid,cid,t,t)
        for pid,price in random.sample(prods,random.choice([1,1,2])):
            qty=random.choice([1,1,1,2,3])
            q("INSERT INTO order_items(business_id,id,order_id,product_id,quantity,reserved_qty,unit_price,created_at,updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",B,uuid4(),oid,pid,qty,qty,price,t,t)
        n+=1
print('orders',n)
