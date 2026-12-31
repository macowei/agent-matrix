#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zg-watch-channels.py — 盯 channels/ 与 mirror/ 目录，有新行就打印并退出（事件驱动，供总管后台挂）
用法: python3 zg-watch-channels.py --bus-dir DIR --state FILE [--timeout 1800] [--interval 2] [--max-lines 5]
退出码: 0=有新行  124=超时无新行
"""
import argparse, json, os, time

DEFAULT_BUS = os.environ.get("ZG_BUS_DIR", "./agent-bus")


def snap(bus):
    out = {}
    for sub in ("channels", "mirror"):
        root = os.path.join(bus, sub)
        if not os.path.isdir(root):
            continue
        for dp, _, fns in os.walk(root):
            for fn in fns:
                if not fn.endswith(".jsonl"):
                    continue
                p = os.path.join(dp, fn)
                try:
                    out[p] = sum(1 for _ in open(p, "rb"))
                except Exception:
                    pass
    # also inbox files
    ib = os.path.join(bus, "inbox")
    if os.path.isdir(ib):
        for fn in os.listdir(ib):
            p = os.path.join(ib, fn)
            try:
                out[p] = os.path.getsize(p)
            except Exception:
                pass
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bus-dir", default=DEFAULT_BUS)
    ap.add_argument("--state", required=True)
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--interval", type=float, default=2.0)
    ap.add_argument("--max-lines", type=int, default=5)
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.state) or ".", exist_ok=True)
    base = snap(a.bus_dir)
    if os.path.exists(a.state):
        try:
            base = json.load(open(a.state, encoding="utf-8"))
        except Exception:
            pass
    else:
        json.dump(base, open(a.state, "w", encoding="utf-8"))
    deadline = time.time() + a.timeout
    while time.time() < deadline:
        time.sleep(a.interval)
        cur = snap(a.bus_dir)
        changed = [p for p, n in cur.items() if n > base.get(p, 0)]
        if changed:
            print("CHAN_EVENT files=%d" % len(changed))
            for p in changed:
                try:
                    lines = open(p, encoding="utf-8").read().splitlines()
                    start = base.get(p, 0)
                    for ln in lines[start:start + a.max_lines]:
                        print("NEW %s :: %s" % (os.path.basename(p), ln[:500]))
                except Exception as e:
                    print("READ_ERR", p, e)
            json.dump(cur, open(a.state, "w", encoding="utf-8"))
            return
        base = cur
    print("CHAN_TIMEOUT")
    raise SystemExit(124)


if __name__ == "__main__":
    main()

