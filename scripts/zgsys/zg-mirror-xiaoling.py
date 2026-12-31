#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zg-mirror-xiaoling.py — 通信矩阵 P1：扫描小灵 DSH transcript → 追加 channels/user-xiaoling + mirror
在 NAS 上运行（需要 zstdcat）。去重 state 存 <bus-dir>/state/mirror-xiaoling.json。
用法: python3 zg-mirror-xiaoling.py [--session ZSTD] [--bus-dir DIR] [--limit 300]
说明: 首次运行只回填最近 --limit 轮（默认 300 个事件），之后增量。
"""
import argparse, datetime, hashlib, json, os, subprocess

DEFAULT_SESSION = os.environ.get("ZG_XIAOLING_SESSION", "")  # 路径含个人会话 id，请用 --session 或环境变量传入
DEFAULT_BUS = os.environ.get("ZG_BUS_DIR", "./agent-bus")


def ts_of(j, data):
    for src in (j, data):
        for k in ("ts", "time", "timestamp", "createdAt"):
            if isinstance(src, dict) and src.get(k) is not None:
                v = src[k]
                try:
                    v = float(v)
                    if v > 1e12:
                        v /= 1000.0
                    if v > 1e9:
                        return datetime.datetime.fromtimestamp(v).astimezone()
                except Exception:
                    pass
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session", default=DEFAULT_SESSION)
    ap.add_argument("--bus-dir", default=DEFAULT_BUS)
    ap.add_argument("--limit", type=int, default=300)
    a = ap.parse_args()
    state_dir = os.path.join(a.bus_dir, "state")
    os.makedirs(state_dir, exist_ok=True)
    state_p = os.path.join(state_dir, "mirror-xiaoling.json")
    seen = set()
    if os.path.exists(state_p):
        try:
            seen = set(json.load(open(state_p, encoding="utf-8")).get("seen", []))
        except Exception:
            seen = set()

    events = []
    try:
        p = subprocess.Popen(["zstdcat", a.session], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        for raw in p.stdout:
            try:
                j = json.loads(raw)
            except Exception:
                continue
            typ = j.get("type")
            if typ not in ("user/message", "assistant/message"):
                continue
            data = j.get("data") or {}
            turn = data.get("turn")
            if typ == "user/message":
                src = data.get("source") or {}
                if src.get("kind") not in (None, "user"):
                    continue
                content = data.get("content") or []
            else:
                msg = data.get("message") or {}
                content = msg.get("content") or []
            parts = []
            for c in (content if isinstance(content, list) else []):
                if isinstance(c, dict) and c.get("type") == "text" and c.get("text"):
                    parts.append(c["text"])
            text = "\n".join(parts).strip()
            if not text:
                continue
            role = "user" if typ == "user/message" else "assistant"
            t = ts_of(j, data)
            events.append((t, turn, role, text, j.get("seq")))
        p.wait()
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        raise SystemExit(1)

    if a.limit and len(events) > a.limit:
        events = events[-a.limit:]

    out_ch = os.path.join(a.bus_dir, "channels", "user-xiaoling")
    out_mi = os.path.join(a.bus_dir, "mirror")
    os.makedirs(out_ch, exist_ok=True)
    os.makedirs(out_mi, exist_ok=True)
    added_ch = added_mi = 0
    pend_user = None
    for t, turn, role, text, seq in events:
        now = t or datetime.datetime.now().astimezone()
        date = now.strftime("%Y-%m-%d")
        h = hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:12]
        key = "%s:%s:%s" % (seq if turn is None else turn, role, h)
        if key in seen:
            continue
        seen.add(key)
        # channel row
        chp = os.path.join(out_ch, date + ".jsonl")
        n = sum(1 for _ in open(chp, encoding="utf-8")) if os.path.exists(chp) else 0
        rec = {"id": "c-%s-%04d" % (date.replace("-", ""), n + 1),
               "ts": now.isoformat(timespec="seconds"), "channel": "user-xiaoling",
               "from": ("user" if role == "user" else "xiaoling"),
               "to": ("xiaoling" if role == "user" else "user"),
               "kind": "chat", "project": "", "task_id": "",
               "text": text[:2000], "ref": "ds:session-xxx:turn:%s" % turn}
        with open(chp, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        added_ch += 1
        if role == "user":
            pend_user = (now, text, turn)
        else:
            if pend_user is not None:
                ut, utext, uturn = pend_user
                mrow = {"ts": ut.isoformat(timespec="seconds"), "agent": "xiaoling", "project": "",
                        "user_msg": utext[:200], "reply_digest": text[:200],
                        "thread_ref": "ds:session-xxx:turn:%s->%s" % (uturn, turn), "files": []}
                mp = os.path.join(out_mi, "xiaoling-%s.jsonl" % date)
                with open(mp, "a", encoding="utf-8") as f:
                    f.write(json.dumps(mrow, ensure_ascii=False) + "\n")
                added_mi += 1
                pend_user = None
    json.dump({"seen": sorted(seen)}, open(state_p, "w", encoding="utf-8"), ensure_ascii=False)
    print(json.dumps({"ok": True, "events": len(events), "added_channel": added_ch,
                      "added_mirror": added_mi, "total_seen": len(seen)}, ensure_ascii=False))


if __name__ == "__main__":
    main()

