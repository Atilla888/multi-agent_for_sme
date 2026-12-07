import json, os, datetime as dt
from uuid import uuid4, UUID
import psycopg
from psycopg.types.json import Jsonb
c=json.load(open('/tmp/shots-creds.json')); B=UUID(c['business_id'])
db=psycopg.connect(os.environ['MIGRATOR_DATABASE_URL'], autocommit=True)
def conv(name):
    return db.execute("SELECT c.id, m.id, m.integration_id, m.created_at FROM conversations c JOIN customers u ON u.business_id=c.business_id AND u.id=c.customer_id JOIN messages m ON m.conversation_id=c.id AND m.direction='INBOUND' WHERE c.business_id=%s AND u.display_name=%s ORDER BY m.created_at LIMIT 1",(B,name)).fetchone()
def msg(cid, integ, direction, body, t, status):
    mid=uuid4()
    db.execute("INSERT INTO messages(business_id,id,conversation_id,integration_id,provider_message_id,direction,body,status,correlation_id,created_at,updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
               (B,mid,cid,integ,f'pm-{uuid4().hex[:10]}',direction,body,status,uuid4(),t,t))
    return mid
def run(mid, t, mode, status, agent, conf, reason, handoffs=0, tools=()):
    rid=uuid4()
    db.execute("INSERT INTO agent_runs(business_id,id,message_id,mode,status,active_agent,resume_revision,step_count,handoff_count,retry_count,deadline,budget_state,execution_metadata,routing_confidence,reason_code,created_at,updated_at) VALUES (%s,%s,%s,%s,%s,%s,0,%s,%s,0,%s,%s,%s,%s,%s,%s,%s)",
               (B,rid,mid,mode,status,agent,len(tools)+1,handoffs,t+dt.timedelta(minutes=2),Jsonb({}),Jsonb({'demo':'mockup'}),conf,reason,t,t))
    for i,tool in enumerate(tools):
        db.execute("INSERT INTO tool_calls(business_id,id,run_id,tool_name,attempt,status,duration_ms,result_summary,created_at,updated_at) VALUES (%s,%s,%s,%s,1,'SUCCEEDED',%s,%s,%s,%s)",(B,uuid4(),rid,tool,120+40*i,Jsonb({}),t,t))
    return rid
m=dt.timedelta(minutes=1)
# 1 Aigerim: offer + confirmation + order
cid,mid,integ,t=conv('Айгерим С.')
run(mid,t,'ADAPTIVE_MULTI','SUCCEEDED','Consultant','HIGH','CLARIFICATION_REQUIRED',tools=('search_products','check_inventory'))
msg(cid,integ,'OUTBOUND','Да, настольная лампа Slate есть в наличии, 24 900 ₸ за штуку. Оформить заказ на 2 штуки на сумму 49 800 ₸? Ответьте «да», чтобы подтвердить.',t+m,'DELIVERED')
m2=msg(cid,integ,'INBOUND','да',t+3*m,'PROCESSED')
run(m2,t+3*m,'ADAPTIVE_MULTI','SUCCEEDED','Consultant','HIGH','AUTONOMOUS_SUCCESS',tools=('create_order',))
msg(cid,integ,'OUTBOUND','Заказ ORD-1061 создан: 2 × «Настольная лампа Slate», 49 800 ₸. Товар зарезервирован за вами на 24 часа. Оплатить можно по ссылке: northhome.kz/pay/ORD-1061. Как только оплата поступит, я пришлю подтверждение.',t+4*m,'DELIVERED')
# payment webhook (planned FR-PAY-001): the executor marks the order paid, the system notifies the customer
msg(cid,integ,'OUTBOUND','Оплата 49 800 ₸ по заказу ORD-1061 получена. Заказ передан в сборку, мы напишем, когда он будет отправлен.',t+10*m,'DELIVERED')
# 2 Daniyar (kk): support
cid,mid,integ,t=conv('Данияр К.')
run(mid,t,'ADAPTIVE_MULTI','SUCCEEDED','Support','HIGH','AUTONOMOUS_SUCCESS',tools=('get_order',))
msg(cid,integ,'OUTBOUND','Сәлеметсіз бе! 1052 тапсырысыңыз расталған және жеткізуге берілді. Күтілетін жеткізу күні — 9 желтоқсан.',t+m,'DELIVERED')
# 3 Maria: two tasks -> split
cid,mid,integ,t=conv('Мария Л.')
db.execute("UPDATE messages SET body=%s WHERE business_id=%s AND id=%s",('Сколько стоит полка из дуба? И где мой заказ 1047?',B,mid))
run(mid,t,'ADAPTIVE_MULTI','SUCCEEDED','Support','MEDIUM','AUTONOMOUS_SUCCESS',handoffs=1,tools=('search_products','check_inventory','get_order'))
msg(cid,integ,'OUTBOUND','Настенная полка из дуба (80 см) стоит 31 500 ₸, сейчас её нет в наличии. Заказ 1047 подтверждён и собирается на складе.',t+m,'DELIVERED')
# 4 Erlan: low confidence -> human
cid,mid,integ,t=conv('Ерлан Т.')
rid=run(mid,t,'ADAPTIVE_MULTI','WAITING_HUMAN',None,'LOW','CONTROLLED_ESCALATION')
db.execute("INSERT INTO escalations(business_id,id,run_id,reason_code,status,expected_resume_revision,updated_at) VALUES (%s,%s,%s,'LOW_ROUTING_CONFIDENCE','OPEN',0,%s)",(B,uuid4(),rid,t))
msg(cid,integ,'OUTBOUND','Передаю ваш вопрос сотруднику, он ответит в течение часа.',t+m,'DELIVERED')
# 5 Asel (en)
cid,mid,integ,t=conv('Асель Н.')
run(mid,t,'ADAPTIVE_MULTI','SUCCEEDED','Consultant','HIGH','CLARIFICATION_REQUIRED',tools=('search_products','check_inventory'))
msg(cid,integ,'OUTBOUND','Yes, the Graphite work chair is in stock (3 left), 89,000 ₸. Would you like to order one?',t+m,'DELIVERED')
print('ok')
