#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zg-gh-sync.py — 财神每日巡检：本地脱敏副本 ↔ GitHub 仓库 diff，有变化自动提交推送
用法: python3 zg-gh-sync.py --dir <脱敏副本目录> [--repo macowei/agent-matrix] [--branch main] [--token-file PATH] [--dry-run]
说明: 只推送脱敏副本目录内容；文件名含 token/secret/.env/.pem/.key/credential/password 的一律跳过并告警。
依赖: 仅 Python 标准库 + GitHub REST API（Git Data API）。
"""
import argparse, base64, hashlib, json, os, sys, urllib.error, urllib.request

BLOCK = ("token", "secret", ".env", ".pem", ".key", "credential", "password")


def api(method, url, token, body=None):
    h = {"Authorization": "token " + token, "Accept": "application/vnd.github+json", "User-Agent": "zg-gh-sync"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read().decode()[:500]}


def blob_sha(b):
    return hashlib.sha1(b"blob %d\x00" % len(b) + b).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--repo", default="macowei/agent-matrix")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--token-file", default="")
    ap.add_argument("--message-prefix", default="sync: 财神自动同步")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    tok_file = a.token_file or next((p for p in (
        os.environ.get("ZG_GH_TOKEN_FILE", ""),
        os.path.expanduser("~/config/gh-token")) if p and os.path.exists(p)), "")
    if not tok_file:
        raise SystemExit("token file not found")
    token = open(tok_file, encoding="utf-8").read().strip()
    root = os.path.abspath(a.dir)
    if not os.path.isdir(root):
        raise SystemExit("dir not found: " + root)

    local = {}
    skipped = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in (".git", "__pycache__", "node_modules")]
        for fn in fns:
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, root).replace("\\", "/")
            low = rel.lower()
            if any(k in low for k in BLOCK):
                skipped.append(rel)
                continue
            b = open(p, "rb").read()
            local[rel] = {"sha": blob_sha(b), "bytes": b}

    base = "https://api.github.com/repos/" + a.repo
    st, ref = api("GET", base + "/git/ref/heads/" + a.branch, token)
    if st != 200:
        raise SystemExit("get ref failed: %s %s" % (st, ref))
    head = ref["object"]["sha"]
    st, cm = api("GET", base + "/git/commits/" + head, token)
    if st != 200:
        raise SystemExit("get commit failed: %s %s" % (st, cm))
    tree_sha = cm["tree"]["sha"]
    st, tr = api("GET", base + "/git/trees/" + tree_sha + "?recursive=1", token)
    if st != 200:
        raise SystemExit("get tree failed: %s %s" % (st, tr))
    remote = {x["path"]: x["sha"] for x in tr.get("tree", []) if x.get("type") == "blob"}

    added = sorted(p for p in local if p not in remote)
    modified = sorted(p for p in local if p in remote and remote[p] != local[p]["sha"])
    deleted = sorted(p for p in remote if p not in local)
    summary = {"added": added, "modified": modified, "deleted": deleted, "skipped": skipped}
    if not (added or modified or deleted):
        print(json.dumps({"ok": True, "changed": False, "head": head, "skipped": skipped}, ensure_ascii=False))
        return
    if a.dry_run:
        print(json.dumps({"ok": True, "dry_run": True, "head": head, "changes": summary}, ensure_ascii=False))
        return

    entries = []
    for p in added + modified:
        st, bl = api("POST", base + "/git/blobs", token,
                     {"content": base64.b64encode(local[p]["bytes"]).decode(), "encoding": "base64"})
        if st != 201:
            raise SystemExit("create blob failed %s: %s" % (p, bl))
        entries.append({"path": p, "mode": "100644", "type": "blob", "sha": bl["sha"]})
    for p in deleted:
        entries.append({"path": p, "mode": "100644", "type": "blob", "sha": None})
    st, nt = api("POST", base + "/git/trees", token, {"base_tree": tree_sha, "tree": entries})
    if st != 201:
        raise SystemExit("create tree failed: %s %s" % (st, nt))
    msg = "%s（+%d 改 %d 删 %d）" % (a.message_prefix, len(added), len(modified), len(deleted))
    st, nc = api("POST", base + "/git/commits", token, {"message": msg, "tree": nt["sha"], "parents": [head]})
    if st != 201:
        raise SystemExit("create commit failed: %s %s" % (st, nc))
    st, nr = api("PATCH", base + "/git/refs/heads/" + a.branch, token, {"sha": nc["sha"], "force": False})
    if st != 200:
        raise SystemExit("update ref failed: %s %s" % (st, nr))
    print(json.dumps({"ok": True, "changed": True, "commit": nc["sha"], "message": msg, "changes": summary}, ensure_ascii=False))


if __name__ == "__main__":
    main()
