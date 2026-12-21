"""Extend the synthetic sneaker shop from 2026-01-01 up to a given day (default: today).

The 2023-2025 rows written by generate_sneaker_dataset.py are kept exactly as they are: the
new period is generated with its own random seed from the same catalogue, demand model and
calendar, then appended. Writes, into the dataset folder:
  - the full tables (orders.csv, order_items.csv, customers.csv, ... now up to END), and
  - *_2026.csv files with only the new rows, for appending to a database that already holds
    2023-2025, plus inventory.csv recounted on END.
Usage:  python extend_to_date.py <dataset_dir> [YYYY-MM-DD] [last_hour_local]
"""

import json
import re
import shutil
import sys
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(sys.argv[1])
END = pd.Timestamp(sys.argv[2]) if len(sys.argv) > 2 else pd.Timestamp.now().normalize()
LAST_HOUR = int(sys.argv[3]) if len(sys.argv) > 3 else 23  # no orders after this hour on END
BASE_START, NEW_START = pd.Timestamp("2023-01-01"), pd.Timestamp("2026-01-01")
rng = np.random.default_rng(20261221)
NS = uuid.UUID("6f1c2b1e-0000-4000-8000-000000000000")
uid = lambda *k: str(uuid.uuid5(NS, "|".join(map(str, k))))  # noqa: E731

# Same catalogue as the base generator (read from its source, so the two never diverge).
src = (Path(__file__).parent / "generate_sneaker_dataset.py").read_text(encoding="utf-8")
M = eval(re.search(r"^M = (\[.*?^\])", src, re.S | re.M).group(1))  # noqa: S307
SIZES = [36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46]
SHOP_DAILY_PAIRS = 58.0

products = pd.read_csv(OUT / "products.csv")
attrs = pd.read_csv(OUT / "product_attributes.csv")
orders_old = pd.read_csv(OUT / "orders.csv")
if pd.to_datetime(orders_old.created_at).max() >= pd.Timestamp("2026-01-01", tz="UTC"):
    sys.exit("orders.csv already contains 2026: restore the 2025 files first")
BIZ = products.business_id.iat[0]

# Keep the original 2025 files once, so nothing is lost.
backup = OUT / "_base_2023_2025"
if not backup.exists():
    backup.mkdir()
    for name in ("orders", "order_items", "customers", "customer_identities", "order_channels",
                 "returns_exchanges", "inventory", "weekly_model_sales", "calendar"):
        shutil.copy2(OUT / f"{name}.csv", backup / f"{name}.csv")
    shutil.copy2(OUT / "stats.json", backup / "stats.json")

days = pd.date_range(NEW_START, END, freq="D")
T = len(days)
yr = (days - BASE_START).days.values / 365.25
t = (days - BASE_START).days.values
doy, dow, mon = (np.asarray(days.dayofyear), np.asarray(days.dayofweek), np.asarray(days.month))


def trend_curve(kind, launch):
    if kind == "stable":
        c = np.ones(T) * (1 + 0.08 * yr)
    elif kind == "rising":
        c = 0.45 + 0.55 * yr
    elif kind == "fading":
        c = 1.35 - 0.35 * yr
    elif kind == "peak2024":
        c = 0.6 + 0.9 * np.exp(-0.5 * ((yr - 1.4) / 0.55) ** 2)
    else:
        start = (pd.Timestamp(launch) - BASE_START).days
        x = np.clip(t - start, 0, None)
        c = np.where(t < start, 0.0, 0.4 + 1.6 * np.exp(-x / 120.0))
    return c if kind == "hype" else np.clip(c, 0.05, None)


season = 1 + 0.18 * np.sin(2 * np.pi * (doy - 80) / 365.25) + 0.12 * np.sin(4 * np.pi * (doy - 60) / 365.25)
weekly = np.array([0.85, 0.85, 0.9, 0.95, 1.1, 1.25, 1.1])[dow]
day = np.asarray(days.day)
back_to_school = np.where((mon == 8) & (day >= 15) | (mon == 9) & (day <= 10), 1.35, 1.0)
bf, ny, hol, promo = np.ones(T), np.ones(T), np.ones(T), np.zeros(T, int)
y = 2026
bfd = pd.Timestamp(y, 11, 1) + pd.offsets.Week(weekday=4) * 4
m = (days >= bfd - pd.Timedelta(days=1)) & (days <= bfd + pd.Timedelta(days=3))
bf[m], promo[m] = 2.4, 1
m = (days >= pd.Timestamp(y, 12, 15)) & (days <= pd.Timestamp(y, 12, 30))
ny[m] = 1.5
for d in [(1, 1), (1, 2), (3, 8), (3, 21), (3, 22), (3, 23), (5, 1), (5, 7), (5, 9), (7, 6),
          (8, 30), (10, 25), (12, 16)]:
    hol[days == pd.Timestamp(y, *d)] = 0.7
for a, b in [((3, 1), (3, 10)), ((6, 10), (6, 20)), ((8, 20), (8, 31)), ((11, 11), (11, 11))]:
    m = (days >= pd.Timestamp(y, *a)) & (days <= pd.Timestamp(y, *b))
    promo[m] = 1
shop_level = season * weekly * back_to_school * np.where(promo == 1, 1.45, 1.0) * bf * ny * hol


def size_probs(male_share):
    s = np.array(SIZES, float)
    p = (1 - male_share) * np.exp(-0.5 * ((s - 38) / 1.1) ** 2) + male_share * np.exp(
        -0.5 * ((s - 42.5) / 1.2) ** 2
    )
    return p / p.sum()


# Demand per model, split over its existing SKUs with the base generator's weights.
attrs["ci"] = attrs.sku.str.extract(r"-[A-Z]+(\d)-\d+$")[0].astype(int)
price_of = dict(zip(products.id, products.unit_price))  # 2025 list price, unchanged in 2026
total_pop = sum(row[5] for row in M)
lines = []
for mi, (brand, model, cat, g, price, pop, kind, launch) in enumerate(M):
    model_id = f"M{mi + 1:02d}"
    sub = attrs[attrs.model_id == model_id].reset_index(drop=True)
    ncol = sub.ci.max() + 1
    cw = np.array([0.5, 0.3, 0.2][:ncol])
    cw = cw / cw.sum()
    sp = size_probs(0.55 if cat != "running" else 0.6)
    w = np.array([cw[r.ci] * sp[SIZES.index(r.size_eu)] for r in sub.itertuples()])
    w = w / w.sum()
    lam = SHOP_DAILY_PAIRS * pop / total_pop * trend_curve(kind, launch) * shop_level
    units = rng.negative_binomial(3.0, 3.0 / (3.0 + np.clip(lam, 1e-6, None)))
    for di in np.nonzero(units)[0]:
        alloc = rng.multinomial(units[di], w)
        disc = (0.25 if bf[di] > 1 else 0.15) if promo[di] else 0.0
        for j in np.nonzero(alloc)[0]:
            pid = sub.product_id.iat[j]
            lines += [(di, pid, round(price_of[pid] * (1 - disc), -1), promo[di])] * int(alloc[j])
lines = pd.DataFrame(lines, columns=["di", "product_id", "unit_price", "promo"])
lines = lines.sample(frac=1, random_state=2).sort_values("di", kind="stable").reset_index(drop=True)

# Customers: 22% of 2026 orders come from customers who already bought (2023-2026).
cust_old = pd.read_csv(OUT / "customers.csv")
ident_old = pd.read_csv(OUT / "customer_identities.csv")
old_ids = cust_old.id.tolist()
old_channel = dict(zip(ident_old.customer_id, ident_old.channel))
first_names = re.search(r"first_names = (\[.*?\])", src).group(1)
first_names, last_init = eval(first_names), list("АБГДЕЖЗИКЛМНОПРСТУШ")  # noqa: S307
CH, CHP = ["INSTAGRAM", "WHATSAPP", "TELEGRAM", "WEB"], [0.38, 0.27, 0.15, 0.20]
hour_w = np.array([1, 0.5, .3, .2, .2, .3, .6, 1.2, 2, 3, 4, 5, 5.5, 5.5, 5.5, 5.5, 6, 6.5, 7, 7.5, 7, 6, 4, 2])
new_cust, orders, items = [], [], []
city = rng.choice(["ALA", "AST", "SHY", "KRG", "AKT", "OTHER"], 100000, p=[0.52, 0.2, 0.08, 0.05, 0.04, 0.11])
i, oi, n = 0, 0, len(lines)
while i < n:
    di = lines.di.iat[i]
    size = rng.choice([1, 2, 3], p=[0.82, 0.15, 0.03])
    grp = lines.iloc[i:i + size]
    grp = grp[grp.di == di]
    i += len(grp)
    if rng.random() < 0.22:
        pool = old_ids if (not new_cust or rng.random() < 0.7) else [c["id"] for c in new_cust]
        cid = pool[int(rng.integers(0, len(pool)))]
        channel = old_channel.get(cid) or next(c["channel"] for c in new_cust if c["id"] == cid)
    else:
        k = len(new_cust)
        cid = uid("customer-2026", k)
        channel = str(rng.choice(CH, p=CHP))
        new_cust.append(dict(id=cid, channel=channel, k=k,
                             display_name=f"{rng.choice(first_names)} {rng.choice(last_init)}."))
    d = days[di]
    hours = hour_w[: LAST_HOUR + 1] if d == END else hour_w
    hour = int(rng.choice(range(len(hours)), p=hours / hours.sum()))
    ts = (d + pd.Timedelta(hours=hour, minutes=int(rng.integers(0, 60))) - pd.Timedelta(hours=5))
    ts = ts.strftime("%Y-%m-%dT%H:%M:%SZ")
    oid = uid("order-2026", oi)
    status = "CREATED" if (END - d).days < 1 else ("NEEDS_ATTENTION" if rng.random() < 0.01 else "CONFIRMED")
    c3 = city[oi % 100000]
    orders.append(dict(business_id=BIZ, id=oid, customer_id=cid, status=status, currency="KZT",
                       delivery_reference=f"{'COURIER' if c3 in ('ALA', 'AST') else 'KAZPOST'}-{c3}-{oi + 300000}",
                       created_at=ts, updated_at=ts, version=1, channel=channel, promo_day=int(grp.promo.iat[0])))
    for r in grp.itertuples():
        items.append(dict(business_id=BIZ, id=uid("item-2026", oid, len(items)), order_id=oid,
                          product_id=r.product_id, quantity=1,
                          reserved_qty=1 if status != "NEEDS_ATTENTION" else 0,
                          unit_price=float(r.unit_price), created_at=ts, updated_at=ts, version=1))
    oi += 1
orders, items = pd.DataFrame(orders), pd.DataFrame(items)
first = orders.groupby("customer_id").created_at.min()
nc = pd.DataFrame(new_cust)
cust_new = pd.DataFrame(dict(business_id=BIZ, id=nc.id, display_name=nc.display_name,
                             contact_reference=[f"synthetic-contact-2026-{k:05d}" for k in nc.k],
                             created_at=nc.id.map(first), updated_at=nc.id.map(first), version=1))
ident_new = pd.DataFrame(dict(business_id=BIZ, id=[uid("ident-2026", c) for c in nc.id], customer_id=nc.id,
                              channel=nc.channel, external_user_id=[f"syn26-{ch.lower()}-{k:06d}" for k, ch in zip(nc.k, nc.channel)],
                              link_method="FIRST_CONTACT", created_at=nc.id.map(first), updated_at=nc.id.map(first), version=1))

# Returns and exchanges of 2026 orders (requested no later than END).
sizes = dict(zip(attrs.product_id, attrs.size_eu))
it = items.merge(orders[["id", "created_at", "status"]].rename(columns={"id": "order_id", "created_at": "oc"}), on="order_id")
rets = []
for r in it[it.status == "CONFIRMED"].sample(frac=0.065, random_state=8).itertuples():
    reason = rng.choice(["SIZE_TOO_SMALL", "SIZE_TOO_LARGE", "DEFECT", "CHANGED_MIND", "COLOR_NOT_AS_EXPECTED"],
                        p=[0.38, 0.27, 0.08, 0.17, 0.10])
    typ = "EXCHANGE" if reason.startswith("SIZE") and rng.random() < 0.8 else "RETURN"
    dd = pd.Timestamp(r.oc) + pd.Timedelta(days=int(rng.integers(2, 14)))
    if dd.tz_localize(None) > END + pd.Timedelta(hours=LAST_HOUR - 5):
        continue
    rets.append(dict(id=uid("ret-2026", r.id), order_id=r.order_id, order_item_id=r.id, product_id=r.product_id,
                     original_size_eu=sizes[r.product_id], type=typ, reason=reason,
                     requested_at=dd.strftime("%Y-%m-%dT%H:%M:%SZ"),
                     resolution=("SIZE_SWAPPED" if typ == "EXCHANGE" else ("REFUNDED" if reason != "DEFECT" else "REFUNDED_AFTER_INSPECTION"))))
rets = pd.DataFrame(rets)

# Stock recounted on END from the last weeks of demand, as in the base generator.
since = (END - pd.Timedelta(days=50)).strftime("%Y-%m-%d")
recent = items[items.created_at >= since].groupby("product_id").quantity.sum()
inv = []
for pid in attrs.product_id:
    qty = int(rng.poisson(max(recent.get(pid, 0) * 1.2, 2.5)))
    if rng.random() < 0.07:
        qty = 0
    if sizes[pid] in (36, 46) and rng.random() < 0.3:
        qty = 0
    res = int(min(qty, rng.binomial(qty, 0.05))) if qty else 0
    inv.append(dict(business_id=BIZ, id=uid("inv", pid), product_id=pid, available_qty=qty - res, reserved_qty=res,
                    created_at="2023-01-01T00:00:00Z", updated_at=(END + pd.Timedelta(hours=LAST_HOUR - 5)).strftime("%Y-%m-%dT%H:00:00Z"),
                    version=2))
inv = pd.DataFrame(inv)

# Write the 2026-only rows (for a database append) and the full tables.
o_cols = [c for c in orders.columns if c not in ("channel", "promo_day")]
orders[o_cols].to_csv(OUT / "orders_2026.csv", index=False)
items.to_csv(OUT / "order_items_2026.csv", index=False)
cust_new.to_csv(OUT / "customers_2026.csv", index=False)
ident_new.to_csv(OUT / "customer_identities_2026.csv", index=False)
chan_new = orders[["id", "channel", "promo_day"]].rename(columns={"id": "order_id"})
b = OUT / "_base_2023_2025"
pd.concat([pd.read_csv(b / "orders.csv"), orders[o_cols]]).to_csv(OUT / "orders.csv", index=False)
pd.concat([pd.read_csv(b / "order_items.csv"), items]).to_csv(OUT / "order_items.csv", index=False)
pd.concat([pd.read_csv(b / "customers.csv"), cust_new]).to_csv(OUT / "customers.csv", index=False)
pd.concat([pd.read_csv(b / "customer_identities.csv"), ident_new]).to_csv(OUT / "customer_identities.csv", index=False)
pd.concat([pd.read_csv(b / "order_channels.csv"), chan_new]).to_csv(OUT / "order_channels.csv", index=False)
pd.concat([pd.read_csv(b / "returns_exchanges.csv"), rets]).to_csv(OUT / "returns_exchanges.csv", index=False)
inv.to_csv(OUT / "inventory.csv", index=False)
cal_new = pd.DataFrame({"date": days, "promo": promo, "black_friday": (bf > 1).astype(int), "public_holiday": (hol < 1).astype(int)})
pd.concat([pd.read_csv(b / "calendar.csv", parse_dates=["date"]), cal_new]).to_csv(OUT / "calendar.csv", index=False)

# Weekly model sales over the whole period (confirmed only), as the base generator writes them.
all_o = pd.read_csv(OUT / "orders.csv")
all_i = pd.read_csv(OUT / "order_items.csv")
fi = all_i.drop(columns=["created_at"]).merge(all_o[["id", "status", "created_at"]].rename(columns={"id": "order_id"}), on="order_id")
fi = fi[fi.status == "CONFIRMED"].merge(attrs[["product_id", "model_id", "brand", "model"]], on="product_id")
fi["date"] = (pd.to_datetime(fi.created_at) + pd.Timedelta(hours=5)).dt.tz_localize(None).dt.normalize()
fi["week_start"] = fi.date - pd.to_timedelta(fi.date.dt.dayofweek, unit="D")
fi.groupby(["model_id", "brand", "model", "week_start"]).agg(
    units=("quantity", "sum"), revenue_kzt=("unit_price", "sum")).reset_index().to_csv(OUT / "weekly_model_sales.csv", index=False)

stats = dict(business_id=BIZ, models=len(M), skus=len(attrs), customers=len(cust_old) + len(cust_new),
             orders=len(all_o), order_items=len(all_i), pairs=int(all_i.quantity.sum()),
             revenue_kzt=float(all_i.unit_price.sum()), returns=len(pd.read_csv(OUT / "returns_exchanges.csv")),
             sold_out_skus=int((inv.available_qty == 0).sum()), period_end=str(END.date()),
             added_2026=dict(orders=len(orders), order_items=len(items), customers=len(cust_new), returns=len(rets)))
json.dump(stats, open(OUT / "stats.json", "w"), indent=2, ensure_ascii=False)
print(json.dumps(stats, ensure_ascii=False))
