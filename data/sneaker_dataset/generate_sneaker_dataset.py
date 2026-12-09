"""Synthetic dataset of a sneaker shop (demo tenant) for the diploma platform.
Tables follow FINAL_MASTER Appendix C (products, inventory, customers,
customer_identities, orders, order_items); catalog attributes and returns are
kept in separate extension files. All sales, prices and people are synthetic."""
import sys, uuid, json, numpy as np, pandas as pd
from pathlib import Path
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(2026)
NS = uuid.UUID("6f1c2b1e-0000-4000-8000-000000000000")
BIZ = str(uuid.uuid5(NS, "demo-sneaker-shop-almaty"))
uid = lambda *k: str(uuid.uuid5(NS, "|".join(map(str, k))))
START, END = pd.Timestamp("2023-01-01"), pd.Timestamp("2025-12-31")
days = pd.date_range(START, END, freq="D"); T = len(days)

# ---------------- catalog: brand, model, category, gender, base price KZT, popularity, trend, launch ----------------
# trend: 'stable', 'rising', 'fading', 'hype' (peak then decay), 'peak2024' (Samba/Gazelle-type wave)
M = [
 ("Nike","Air Force 1 '07","lifestyle","U",62990,10,"stable",None),
 ("Nike","Air Max 90","lifestyle","U",74990,6,"stable",None),
 ("Nike","Air Max 270","lifestyle","U",79990,4,"fading",None),
 ("Nike","Dunk Low Retro","lifestyle","U",64990,8,"fading",None),
 ("Nike","Air Jordan 1 Low","lifestyle","U",69990,6,"stable",None),
 ("Nike","Pegasus 41","running","U",72990,4,"hype","2024-06-01"),
 ("Nike","Cortez","lifestyle","U",49990,3,"rising",None),
 ("Nike","P-6000","lifestyle","U",57990,3,"rising",None),
 ("Nike","Vomero 5","lifestyle","U",84990,3,"rising",None),
 ("Nike","Air Max Plus","lifestyle","M",89990,2,"stable",None),
 ("Adidas","Samba OG","lifestyle","U",54990,9,"peak2024",None),
 ("Adidas","Gazelle","lifestyle","U",52990,6,"peak2024",None),
 ("Adidas","Campus 00s","lifestyle","U",54990,6,"hype","2023-03-01"),
 ("Adidas","Superstar","lifestyle","U",47990,5,"stable",None),
 ("Adidas","Stan Smith","lifestyle","U",44990,4,"fading",None),
 ("Adidas","Forum Low","lifestyle","U",49990,3,"fading",None),
 ("Adidas","Ultraboost Light","running","U",89990,3,"stable",None),
 ("Adidas","SL 72","lifestyle","U",44990,3,"hype","2024-04-01"),
 ("Adidas","Handball Spezial","lifestyle","U",52990,4,"hype","2024-02-01"),
 ("New Balance","530","lifestyle","U",49990,8,"stable",None),
 ("New Balance","574","lifestyle","U",44990,5,"stable",None),
 ("New Balance","550","lifestyle","U",57990,5,"fading",None),
 ("New Balance","9060","lifestyle","U",84990,4,"rising",None),
 ("New Balance","2002R","lifestyle","U",74990,4,"stable",None),
 ("New Balance","1906R","lifestyle","U",79990,3,"rising",None),
 ("New Balance","327","lifestyle","U",47990,3,"fading",None),
 ("Asics","Gel-1130","lifestyle","U",49990,5,"rising",None),
 ("Asics","Gel-Kayano 14","lifestyle","U",74990,4,"rising",None),
 ("Asics","Gel-NYC","lifestyle","U",64990,3,"hype","2023-09-01"),
 ("Asics","Gel-Nimbus 26","running","U",79990,2,"hype","2024-02-01"),
 ("Puma","Suede Classic","lifestyle","U",37990,3,"stable",None),
 ("Puma","Palermo","lifestyle","U",42990,4,"hype","2024-03-01"),
 ("Puma","Speedcat OG","lifestyle","U",44990,3,"hype","2025-03-01"),
 ("Puma","RS-X","lifestyle","U",47990,2,"fading",None),
 ("Converse","Chuck 70 Hi","lifestyle","U",39990,5,"stable",None),
 ("Converse","Chuck Taylor All Star Low","lifestyle","U",29990,5,"stable",None),
 ("Vans","Old Skool","lifestyle","U",32990,5,"stable",None),
 ("Vans","Knu Skool","lifestyle","U",37990,3,"hype","2023-10-01"),
 ("Salomon","XT-6","outdoor","U",99990,2,"rising",None),
 ("On","Cloud 5","running","U",79990,3,"rising",None),
 ("Hoka","Clifton 9","running","U",74990,3,"hype","2023-02-01"),
 ("Reebok","Club C 85","lifestyle","U",34990,3,"stable",None),
]
COLORS = ["White","Black","White/Black","Grey","Beige","Navy","Green","Red/White","Cream","Brown"]
SIZES = [36,37,38,39,40,41,42,43,44,45,46]
# size demand: mix of women's (~38) and men's (~42.5) distributions
def size_probs(male_share):
    s = np.array(SIZES, float)
    p = (1-male_share)*np.exp(-0.5*((s-38)/1.1)**2) + male_share*np.exp(-0.5*((s-42.5)/1.2)**2)
    return p/p.sum()

t = np.arange(T); yr = (days - START).days.values/365.25
doy = np.asarray(days.dayofyear); dow = np.asarray(days.dayofweek); mon = np.asarray(days.month)
def trend_curve(kind, launch):
    if kind == "stable": c = np.ones(T)*(1+0.08*yr)
    elif kind == "rising": c = 0.45 + 0.55*yr
    elif kind == "fading": c = 1.35 - 0.35*yr
    elif kind == "peak2024": c = 0.6 + 0.9*np.exp(-0.5*((yr-1.4)/0.55)**2)
    else:  # hype: zero before launch, spike, decay to 40%
        L = (pd.Timestamp(launch) - START).days
        x = np.clip(t - L, 0, None)
        c = np.where(t < L, 0.0, 0.4 + 1.6*np.exp(-x/120.0))
    return c if kind == 'hype' else np.clip(c, 0.05, None)

# shop-level calendar effects (Almaty sneaker shop)
season = 1 + 0.18*np.sin(2*np.pi*(doy-80)/365.25) + 0.12*np.sin(4*np.pi*(doy-60)/365.25)  # spring + autumn peaks
weekly = np.array([0.85,0.85,0.9,0.95,1.1,1.25,1.1])[dow]
back_to_school = np.where((mon==8)&(np.asarray(days.day)>=15) | (mon==9)&(np.asarray(days.day)<=10), 1.35, 1.0)
bf = np.ones(T); ny = np.ones(T); hol = np.ones(T); promo = np.zeros(T, int)
for y in (2023,2024,2025):
    nov = pd.Timestamp(y,11,1); bfd = nov + pd.offsets.Week(weekday=4)*4   # 4th Friday of Nov
    m = (days >= bfd - pd.Timedelta(days=1)) & (days <= bfd + pd.Timedelta(days=3)); bf[m] = 2.4; promo[m] = 1
    m = (days >= pd.Timestamp(y,12,15)) & (days <= pd.Timestamp(y,12,30)); ny[m] = 1.5
    for d in [(1,1),(1,2),(3,8),(3,21),(3,22),(3,23),(5,1),(5,7),(5,9),(7,6),(8,30),(10,25),(12,16)]:
        hol[days == pd.Timestamp(y,*d)] = 0.7
    for (a,b) in [((3,1),(3,10)),((6,10),(6,20)),((8,20),(8,31)),((11,11),(11,11))]:  # spring sale, summer sale, school, 11.11
        m = (days >= pd.Timestamp(y,*a)) & (days <= pd.Timestamp(y,*b)); promo[m] = 1
promo_mult = np.where(promo==1, 1.45, 1.0)*bf
shop_level = season*weekly*back_to_school*promo_mult*ny*hol
SHOP_DAILY_PAIRS = 58.0   # average pairs per day at popularity 1 normalisation below

prod_rows, attr_rows, skus = [], [], []
model_demand = {}
total_pop = sum(m[5] for m in M)
for mi,(brand,model,cat,g,price,pop,kind,launch) in enumerate(M):
    ncol = 3 if pop >= 5 else 2
    cols = list(rng.choice(COLORS, ncol, replace=False)); cols[0] = "White" if "White" not in cols else cols[0]
    cw = np.array([0.5,0.3,0.2][:ncol]); cw = cw/cw.sum()
    curve = trend_curve(kind, launch)
    model_id = f"M{mi+1:02d}"
    lam_model = SHOP_DAILY_PAIRS*pop/total_pop*curve*shop_level
    # model-specific price changes: +7% list price rise in 2025
    for ci,col in enumerate(cols):
        male = 0.55 if cat != "running" else 0.6
        sp = size_probs(male)
        for s in SIZES:
            sku = f"{brand[:3].upper()}-{model_id}-{col[:3].upper().replace('/','')}{ci}-{s}"
            pid = uid("product", sku)
            name = f"{brand} {model} {col} EU {s}"
            skus.append(dict(pid=pid, sku=sku, model_id=model_id, ci=ci, size=s, base=price, w=cw[ci]*sp[SIZES.index(s)]))
            prod_rows.append(dict(business_id=BIZ, id=pid, sku=sku, name=name, unit_price=float(round(price*1.07,-1)), currency="KZT",
                                  active=not (kind=="fading" and ci==ncol-1), created_at=(pd.Timestamp(launch) if launch else START).strftime("%Y-%m-%dT00:00:00Z"),
                                  updated_at="2025-01-01T00:00:00Z", version=2))
            attr_rows.append(dict(product_id=pid, sku=sku, model_id=model_id, brand=brand, model=model, colorway=col, size_eu=s,
                                  category=cat, gender="unisex", launch_date=launch or "", trend_type=kind,
                                  list_price_2023_2024_kzt=price, list_price_2025_kzt=round(price*1.07,-1)))
    model_demand[model_id] = (lam_model, cols, cw)

sku_df = pd.DataFrame(skus)
# ---------------- generate daily demand per SKU, then split into orders ----------------
k = 3.0
lines = []   # date, product_id, qty, unit_price, promo
for model_id,(lam_model, cols, cw) in model_demand.items():
    units_model = rng.negative_binomial(k, k/(k+np.clip(lam_model,1e-6,None)))
    sub = sku_df[sku_df.model_id==model_id]; w = sub.w.values/sub.w.sum()
    for di in np.nonzero(units_model)[0]:
        alloc = rng.multinomial(units_model[di], w)
        d = days[di]
        for j in np.nonzero(alloc)[0]:
            r = sub.iloc[j]
            lp = r.base*(1.07 if d.year==2025 else 1.0)
            disc = 0.0
            if promo[di]: disc = 0.25 if bf[di]>1 else 0.15
            for _ in range(alloc[j]):
                lines.append((di, r.pid, round(lp*(1-disc),-1), promo[di]))
lines = pd.DataFrame(lines, columns=["di","product_id","unit_price","promo"])
lines = lines.sample(frac=1, random_state=1).sort_values("di", kind="stable").reset_index(drop=True)

# customers: pool grows over time; 30% of orders from repeat customers
N_CUST = 60000
first_names = ["Айдана","Алихан","Дамир","Аружан","Ерлан","Мадина","Нурлан","Асель","Тимур","Жанель","Арман","Дана","Санжар","Камила","Ильяс","Алина","Даурен","Айгерим","Руслан","Диана","Максим","Анна","Артём","Екатерина","Бекзат","Томирис","Ербол","Сабина","Данияр","Карина"]
last_init = list("АБГДЕЖЗИКЛМНОПРСТУШ")
CH = ["INSTAGRAM","WHATSAPP","TELEGRAM","WEB"]; CHP = [0.38,0.27,0.15,0.20]
cust = pd.DataFrame({"id":[uid("customer",i) for i in range(N_CUST)]})
cust["display_name"] = [f"{rng.choice(first_names)} {rng.choice(last_init)}." for _ in range(N_CUST)]
cust["channel"] = rng.choice(CH, N_CUST, p=CHP)
cust["contact_reference"] = [f"synthetic-contact-{i:05d}" for i in range(N_CUST)]

# group lines into orders: 82% single pair, 15% two, 3% three
orders, items = [], []
i = 0; n = len(lines); seen = 0
city = rng.choice(["ALA","AST","SHY","KRG","AKT","OTHER"], 100000, p=[0.52,0.2,0.08,0.05,0.04,0.11])
oi = 0
while i < n:
    di = lines.di.iat[i]
    size = rng.choice([1,2,3], p=[0.82,0.15,0.03])
    grp = lines.iloc[i:i+size]; grp = grp[grp.di==di]; i += len(grp)
    if rng.random() < 0.22 and seen > 50: c = int(rng.integers(0, seen))
    else: c = seen if seen < N_CUST else int(rng.integers(0, N_CUST)); seen = min(seen+1, N_CUST)
    d = days[di]
    hour = int(rng.choice(range(24), p=np.array([1,0.5,.3,.2,.2,.3,.6,1.2,2,3,4,5,5.5,5.5,5.5,5.5,6,6.5,7,7.5,7,6,4,2])/sum([1,0.5,.3,.2,.2,.3,.6,1.2,2,3,4,5,5.5,5.5,5.5,5.5,6,6.5,7,7.5,7,6,4,2])))
    ts_local = d + pd.Timedelta(hours=hour, minutes=int(rng.integers(0,60)))
    ts = (ts_local - pd.Timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M:%SZ")   # Almaty UTC+5 -> UTC
    oid = uid("order", oi)
    days_left = (END - d).days
    status = "CREATED" if days_left < 1 else ("NEEDS_ATTENTION" if rng.random() < 0.01 else "CONFIRMED")
    orders.append(dict(business_id=BIZ, id=oid, customer_id=cust.id.iat[c], status=status, currency="KZT",
                       delivery_reference=f"{'COURIER' if city[oi%100000] in ('ALA','AST') else 'KAZPOST'}-{city[oi%100000]}-{oi+100000}",
                       created_at=ts, updated_at=ts, version=1, channel=cust.channel.iat[c], promo_day=int(grp.promo.iat[0])))
    for _,r in grp.iterrows():
        items.append(dict(business_id=BIZ, id=uid("item", oid, len(items)), order_id=oid, product_id=r.product_id, quantity=1,
                          reserved_qty=1 if status!="NEEDS_ATTENTION" else 0, unit_price=float(r.unit_price), created_at=ts, updated_at=ts, version=1))
    oi += 1
orders = pd.DataFrame(orders); items = pd.DataFrame(items)
used = orders.customer_id.unique()
cust = cust[cust.id.isin(used)].copy()
first = orders.groupby("customer_id").created_at.min()
cust_out = pd.DataFrame(dict(business_id=BIZ, id=cust.id, display_name=cust.display_name, contact_reference=cust.contact_reference,
                             created_at=cust.id.map(first), updated_at=cust.id.map(first), version=1))
ident = pd.DataFrame(dict(business_id=BIZ, id=[uid("ident",c) for c in cust.id], customer_id=cust.id, channel=cust.channel,
                          external_user_id=[f"syn-{ch.lower()}-{j:06d}" for j,ch in enumerate(cust.channel)],
                          link_method="FIRST_CONTACT", created_at=cust.id.map(first), updated_at=cust.id.map(first), version=1))

# returns / exchanges (extension file, not in canonical schema)
rets = []
it = items.merge(orders[["id","created_at","status"]].rename(columns={"id":"order_id","created_at":"ocreated"}), on="order_id")
it = it[it.status=="CONFIRMED"]
pick = it.sample(frac=0.065, random_state=7)
sizes_by_pid = dict(zip(sku_df.pid, sku_df["size"]))
for _,r in pick.iterrows():
    reason = rng.choice(["SIZE_TOO_SMALL","SIZE_TOO_LARGE","DEFECT","CHANGED_MIND","COLOR_NOT_AS_EXPECTED"], p=[0.38,0.27,0.08,0.17,0.10])
    typ = "EXCHANGE" if reason.startswith("SIZE") and rng.random()<0.8 else "RETURN"
    dd = pd.Timestamp(r.ocreated) + pd.Timedelta(days=int(rng.integers(2,14)))
    rets.append(dict(id=uid("ret", r.id), order_id=r.order_id, order_item_id=r.id, product_id=r.product_id,
                     original_size_eu=sizes_by_pid[r.product_id], type=typ, reason=reason, requested_at=dd.strftime("%Y-%m-%dT%H:%M:%SZ"),
                     resolution=("SIZE_SWAPPED" if typ=="EXCHANGE" else ("REFUNDED" if reason!="DEFECT" else "REFUNDED_AFTER_INSPECTION"))))
rets = pd.DataFrame(rets)

# inventory snapshot on 2025-12-31: depends on recent demand; some sizes sold out
recent = items[items.created_at >= "2025-11-01"].groupby("product_id").quantity.sum()
inv = []
for _,r in sku_df.iterrows():
    rd = recent.get(r.pid, 0)
    qty = int(rng.poisson(max(rd*1.2, 2.5)))
    if rng.random() < 0.07: qty = 0
    if r["size"] in (36,46) and rng.random()<0.3: qty = 0
    res = int(min(qty, rng.binomial(qty, 0.05))) if qty else 0
    inv.append(dict(business_id=BIZ, id=uid("inv", r.pid), product_id=r.pid, available_qty=qty-res, reserved_qty=res,
                    created_at="2023-01-01T00:00:00Z", updated_at="2025-12-31T18:00:00Z", version=1))
inv = pd.DataFrame(inv)

# weekly model-level sales for forecasting (confirmed orders only)
fi = items.drop(columns=["created_at"]).merge(orders[["id","status","created_at"]].rename(columns={"id":"order_id"}), on="order_id")
fi = fi[fi.status=="CONFIRMED"].merge(pd.DataFrame(attr_rows)[["product_id","model_id","brand","model"]], on="product_id")
fi["date"] = (pd.to_datetime(fi.created_at) + pd.Timedelta(hours=5)).dt.tz_localize(None).dt.normalize()
fi["week_start"] = fi.date - pd.to_timedelta(fi.date.dt.dayofweek, unit="D")
wk = fi.groupby(["model_id","brand","model","week_start"]).agg(units=("quantity","sum"), revenue_kzt=("unit_price","sum")).reset_index()
cal = pd.DataFrame({"date":days,"promo":promo,"black_friday":(bf>1).astype(int),"public_holiday":(hol<1).astype(int)})

pd.DataFrame(prod_rows).to_csv(OUT/"products.csv", index=False)
pd.DataFrame(attr_rows).to_csv(OUT/"product_attributes.csv", index=False)
inv.to_csv(OUT/"inventory.csv", index=False)
cust_out.to_csv(OUT/"customers.csv", index=False)
ident.to_csv(OUT/"customer_identities.csv", index=False)
orders.drop(columns=["channel","promo_day"]).to_csv(OUT/"orders.csv", index=False)
orders[["id","channel","promo_day"]].rename(columns={"id":"order_id"}).to_csv(OUT/"order_channels.csv", index=False)
items.to_csv(OUT/"order_items.csv", index=False)
rets.to_csv(OUT/"returns_exchanges.csv", index=False)
wk.to_csv(OUT/"weekly_model_sales.csv", index=False)
cal.to_csv(OUT/"calendar.csv", index=False)
stats = dict(business_id=BIZ, models=len(M), skus=len(sku_df), customers=len(cust_out), orders=len(orders), order_items=len(items),
             pairs=int(items.quantity.sum()), revenue_kzt=float(items.unit_price.sum()), returns=len(rets),
             sold_out_skus=int((inv.available_qty==0).sum()))
json.dump(stats, open(OUT/"stats.json","w"), indent=2, ensure_ascii=False); print(stats)
