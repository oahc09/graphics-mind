"""Original PCF/PCSS teaching fixture and experiment. SPDX-License-Identifier: CC0-1.0"""
from contextlib import closing
import sqlite3

from migration.sources import check, digest, packed
from . import index

DB = index.HOME / ".local/demo.sqlite"
DOCS = {
    "PCF": dict(principle="固定半径内逐点比较深度，再取可见比例。",
                limit="固定核无法反映遮挡物与接收面的间距变化。"),
    "PCSS": dict(principle="先搜索遮挡物，用平均深度估算半影，再按可变半径做 PCF。",
                 limit="须用同一光空间的线性正深度。稀疏采样可能漏掉遮挡物，搜索也有额外开销。")
}


def experiment():
    # One-dimensional toy kernel, depths in metres, radius in texels.
    depths = [9, 9, 4, 4, 4, 9, 9]
    receiver = 8
    blockers = [z for z in depths if z < receiver]
    mean = sum(blockers) / len(blockers)
    radius = round(3 * (receiver - mean) / mean)
    def visibility(r):
        kernel = depths[3-r:4+r]
        return sum(receiver <= z for z in kernel) / len(kernel)
    results = dict(PCF=visibility(1), PCSS=visibility(radius))
    check(results == {"PCF": 0, "PCSS": 4/7}, "可见率不符")
    return dict(depth_m=depths, receiver_m=receiver, light_radius_texels=3,
                radius_texels=dict(PCF=1, PCSS=radius), visibility=results,
                scope="一维合成样例，无偏移，不代表画质或性能")


def run(args):
    docs = dict(DOCS, **{"DEMO-01": experiment()})
    version = digest(packed(docs))
    info = dict(scope="demo", license="CC0-1.0", review="unreviewed", version=version)
    if args.cmd == "index":
        with index.replacement(DB) as tmp, closing(sqlite3.connect(tmp)) as db:
            db.executescript("""
                CREATE TABLE docs(source, id TEXT COLLATE NOCASE PRIMARY KEY, row, data);
                CREATE TABLE edges(source, start, relation, end, row);
            """)
            for key, body in docs.items():
                row = packed(dict(source="demo", record_id=key, **info))
                db.execute("INSERT INTO docs VALUES(?,?,?,?)", ("demo", key, row, packed(body)))
                if key in DOCS:
                    db.execute("INSERT INTO edges VALUES(?,?,?,?,?)",
                               ("demo", key, "illustrated_by", "DEMO-01", row))
            db.commit()
        return dict(info, records=len(docs))
    check(DB.exists(), "请先执行 --demo index rebuild")
    with closing(index.snapshot(DB)) as db:
        def get(key):
            record = index.lookup(db, {"mapping": {}}, key)["primary"]
            check(record["origin"]["version"] == version and record["data"] == docs[key.upper()],
                  "请重新执行 --demo index rebuild")
            return record
        if args.cmd == "knowledge" and args.action == "get" and len(args.queries) == 1:
            return dict(info, primary=get(args.queries[0]))
        if args.cmd == "algorithm" and args.action == "compare" and sorted(
                k.upper() for k in args.queries) == sorted(DOCS):
            return dict(info, comparison=[get(k) for k in args.queries], evidence=get("DEMO-01"))
        if args.cmd == "graph" and len(args.queries) == 1:
            return dict(info, trace=index.trace(db, args.queries[0], args.depth, args.rel, args.direction),
                        evidence=get("DEMO-01"))
    raise ValueError("示例仅支持 index rebuild、knowledge get、algorithm compare 和 graph trace")
