#!/usr/bin/env python3
"""
Bereitet die Verspätungsdaten der letzten 30 Tage für die Web-App auf.

Quelle: piebro/deutsche-bahn-data auf Hugging Face (DB Timetables API, CC BY 4.0).
Ergebnis (im Ordner site/data):
  meta.json          Zeitraum und Liste der Tage
  pools.json         Stichprobe je Zuggattung als Rückfallebene
  t/<n>.json         Shards: pro Zugnummer die Verspätungen je Halt und Tag

Aufruf:  python scripts/build_data.py [--out site/data] [--files a.parquet b.parquet]
"""

import argparse
import json
import os
import sys
import urllib.request
from datetime import timedelta
from pathlib import Path

import duckdb

HF_TREE = "https://huggingface.co/api/datasets/piebro/deutsche-bahn-data/tree/main/monthly_processed_data"
HF_FILE = "https://huggingface.co/datasets/piebro/deutsche-bahn-data/resolve/main/monthly_processed_data/{}"
SHARDS = 500
WINDOW_DAYS = 30


def latest_files(n=2, workdir=Path("hf")):
    workdir.mkdir(exist_ok=True)
    with urllib.request.urlopen(HF_TREE, timeout=60) as r:
        tree = json.load(r)
    names = sorted(x["path"].split("/")[-1] for x in tree
                   if x.get("type") == "file" and x["path"].endswith(".parquet"))
    out = []
    for name in names[-n:]:
        dst = workdir / name
        if not dst.exists():
            print("lade", name, flush=True)
            urllib.request.urlretrieve(HF_FILE.format(name), dst)
        out.append(str(dst))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="site/data")
    ap.add_argument("--files", nargs="*")
    args = ap.parse_args()
    files = args.files or latest_files()
    out = Path(args.out)
    (out / "t").mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    con.execute("SET preserve_insertion_order = false")
    lst = "[" + ",".join("'" + f.replace("'", "''") + "'" for f in files) + "]"
    con.execute(f"CREATE VIEW raw AS SELECT * FROM read_parquet({lst}, union_by_name = true)")
    maxd = con.execute("SELECT max(CAST(coalesce(departure_planned_time, arrival_planned_time) AS DATE)) FROM raw").fetchone()[0]
    fromd = maxd - timedelta(days=WINDOW_DAYS - 1)
    days = [(fromd + timedelta(days=i)).isoformat() for i in range(WINDOW_DAYS)]
    print("Zeitraum", fromd, "bis", maxd, flush=True)

    con.execute(f"""
      CREATE TABLE r AS
      SELECT ltrim(CAST(train_number AS VARCHAR), '0') AS tn,
             upper(CAST(train_type AS VARCHAR)) AS tt,
             CAST(eva AS VARCHAR) AS eva,
             any_value(CAST(station_name AS VARCHAR)) AS sn,
             CAST(date_diff('day', DATE '{fromd}', CAST(coalesce(departure_planned_time, arrival_planned_time) AS DATE)) AS INTEGER) AS di,
             any_value(date_diff('minute', departure_planned_time, departure_change_time)) AS dd,
             any_value(date_diff('minute', arrival_planned_time, arrival_change_time)) AS ad,
             bool_or(coalesce(departure_is_canceled, false) OR coalesce(arrival_is_canceled, false)) AS cx,
             min(strftime(coalesce(departure_planned_time, arrival_planned_time), '%H:%M')) AS hm
      FROM raw
      WHERE NOT coalesce(is_replacement_train, false)
        AND regexp_full_match(CAST(train_number AS VARCHAR), '[0-9]+')
        AND CAST(coalesce(departure_planned_time, arrival_planned_time) AS DATE) BETWEEN DATE '{fromd}' AND DATE '{maxd}'
      GROUP BY ALL
    """)
    # GROUP BY ALL fasst gleiche Zugnummer, Gattung, Halt und Tag zusammen
    n = con.execute("SELECT count(*) FROM r").fetchone()[0]
    print("Zeilen", n, flush=True)

    # Pro (Zug, Gattung, Halt) 30 Werte als Text: leere Stelle = an diesem Tag kein Halt
    con.execute(f"""
      CREATE TABLE s AS
      WITH k AS (SELECT DISTINCT tn, tt, eva FROM r),
           g AS (SELECT k.*, d.di FROM k CROSS JOIN range({WINDOW_DAYS}) d(di)),
           j AS (SELECT g.tn, g.tt, g.eva, g.di, r.sn, r.dd, r.ad, r.cx, r.hm
                 FROM g LEFT JOIN r USING (tn, tt, eva, di))
      SELECT tn, tt, eva, any_value(sn) AS sn, min(hm) AS hm,
             string_agg(coalesce(CAST(dd AS VARCHAR), ''), ',' ORDER BY di) AS p,
             string_agg(coalesce(CAST(ad AS VARCHAR), ''), ',' ORDER BY di) AS a,
             string_agg(CASE WHEN cx IS NULL THEN '-' WHEN cx THEN '1' ELSE '0' END, '' ORDER BY di) AS c
      FROM j GROUP BY tn, tt, eva
    """)

    shards = {}
    cur = con.execute("SELECT tn, tt, eva, sn, hm, p, a, c FROM s ORDER BY tn, tt, hm")
    while True:
        batch = cur.fetchmany(50000)
        if not batch:
            break
        for tn, tt, eva, sn, hm, p, a, c in batch:
            sh = int(tn) % SHARDS if tn else 0
            trains = shards.setdefault(sh, {})
            recs = trains.setdefault(tn or "0", [])
            rec = next((x for x in recs if x["t"] == tt), None)
            if rec is None:
                rec = {"t": tt, "s": []}
                recs.append(rec)
            rec["s"].append([eva, sn or "", hm or "", p, a, c])
    for sh, trains in shards.items():
        with open(out / "t" / f"{sh}.json", "w", encoding="utf-8") as f:
            json.dump(trains, f, ensure_ascii=False, separators=(",", ":"))

    pools = {}
    for tt, dd, ad, cx in con.execute("""
        SELECT tt, dd, ad, cx FROM (SELECT * FROM r) USING SAMPLE reservoir(60000 ROWS) REPEATABLE (7)""").fetchall():
        pools.setdefault(tt, []).append([dd, ad, 1 if cx else 0])
    with open(out / "pools.json", "w", encoding="utf-8") as f:
        json.dump({k: v[:2000] for k, v in pools.items() if len(v) >= 200}, f, separators=(",", ":"))
    with open(out / "meta.json", "w", encoding="utf-8") as f:
        json.dump({"from": str(fromd), "to": str(maxd), "days": days, "shards": SHARDS,
                   "quelle": "piebro/deutsche-bahn-data (DB Timetables API, CC BY 4.0)"}, f)
    size = sum(p.stat().st_size for p in (out / "t").glob("*.json"))
    print(f"fertig: {len(shards)} Shards, {size/1e6:.1f} MB", flush=True)


if __name__ == "__main__":
    sys.exit(main())
