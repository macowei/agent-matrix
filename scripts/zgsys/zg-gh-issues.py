#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zg-gh-issues.py — 每日巡检：读 GitHub 仓库 issues/评论 → docs/data/gh-feedback.json（供 EVO/总管）
用法: python3 zg-gh-issues.py [--repo macowei/agent-matrix] [--token-file PATH] [--out PATH] [--state PATH]
设计给财神/本地 27B 流程用（纯 API，无 LLM）。token 文件 chmod 600，不进仓库。
输出 JSON: {fetched_at, repo, issue_count, comment_count, new_since_last, issues:[{number,title,state,user,created_at,updated_at,body,comments:[{user,created_at,body}]}], digest_text}
digest_text 是给 27B 打分/摘要的紧凑文本（每条截断）。
"""
import argparse, datetime, json, os, urllib.request

DEFAULT_TOKEN_FILES = [
    os.environ.get("ZG_GH_TOKEN_FILE", ""),
    os.path.expanduser("~/config/gh-token"),
]


def api(url, token):
    req = urllib.request.Request(url, headers={
        "Authorization": "token " + token,
        "Accept": "application/vnd.github+json",
        "User-Agent": "zg-gh-issues",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="macowei/agent-matrix")
    ap.add_argument("--token-file", default="")
    ap.add_argument("--out", default="docs/data/gh-feedback.json")
    ap.add_argument("--state", default="")
    ap.add_argument("--max-issues", type=int, default=50)
    a = ap.parse_args()
    tok_file = a.token_file or next((p for p in DEFAULT_TOKEN_FILES if p and os.path.exists(p)), "")
    if not tok_file or not os.path.exists(tok_file):
        raise SystemExit("token file not found; pass --token-file")
    token = open(tok_file, encoding="utf-8").read().strip()
    state_p = a.state or (a.out + ".state")
    last = 0
    if os.path.exists(state_p):
        try:
            last = int(json.load(open(state_p, encoding="utf-8")).get("last_issue_updated_epoch", 0))
        except Exception:
            last = 0
    issues = api("https://api.github.com/repos/%s/issues?state=all&per_page=%d&sort=updated&direction=desc" % (a.repo, a.max_issues), token)
    out_issues = []
    new_cnt = 0
    max_ts = last
    digest = []
    for it in issues:
        if "pull_request" in it:
            continue  # 只看 issue/评论；PR 另行处理
        num = it.get("number")
        updated = it.get("updated_at") or ""
        try:
            ts = int(datetime.datetime.strptime(updated, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc).timestamp())
        except Exception:
            ts = 0
        comments = []
        if it.get("comments", 0) > 0:
            try:
                cs = api("https://api.github.com/repos/%s/issues/%d/comments?per_page=50" % (a.repo, num), token)
                for c in cs:
                    comments.append({"user": (c.get("user") or {}).get("login"), "created_at": c.get("created_at"),
                                     "body": (c.get("body") or "")[:1200]})
            except Exception as e:
                comments.append({"user": "?", "created_at": "", "body": "<comments fetch failed: %s>" % e})
        body = (it.get("body") or "")[:2000]
        row = {"number": num, "title": it.get("title"), "state": it.get("state"),
               "user": (it.get("user") or {}).get("login"), "created_at": it.get("created_at"),
               "updated_at": updated, "body": body, "comments": comments}
        out_issues.append(row)
        touched = ts > last or any((c.get("created_at") or "")[:19].replace("T", " ").replace("-", "") for c in comments)
        if ts > last:
            new_cnt += 1
        if ts > max_ts:
            max_ts = ts
        digest.append("#%s [%s] %s — %s\n%s\n%s" % (
            num, it.get("state"), it.get("title"), row["user"], body[:600],
            "\n".join("  ↳ %s: %s" % (c["user"], c["body"][:400]) for c in comments[:10])))
    now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    res = {"fetched_at": now, "repo": a.repo, "issue_count": len(out_issues),
           "comment_count": sum(len(x["comments"]) for x in out_issues),
           "new_since_last": new_cnt, "issues": out_issues, "digest_text": "\n---\n".join(digest)[:12000]}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(res, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump({"last_issue_updated_epoch": max_ts, "fetched_at": now}, open(state_p, "w", encoding="utf-8"))
    print(json.dumps({"ok": True, "issues": res["issue_count"], "comments": res["comment_count"],
                      "new_since_last": new_cnt, "out": a.out}, ensure_ascii=False))


if __name__ == "__main__":
    main()
