#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zg-memory-fuse.py — 记忆融合 P1 骨架（2026-12-31）
目标: 各 agent 独立记忆/台账里的「公共事实」→ 总记忆 brain/common/<主题>.md + CHANGELOG
用法: python zg-memory-fuse.py [--brain-dir DIR] [--src DIR ...] [--snapshot]
当前阶段: 收集 + 去重 + 写 CHANGELOG + snapshot；「哪些是公共事实」先按规则/标记过滤（[[public]] 或文件名含 公共/总记忆），
其余进 _staging 人工/总管复核后再入 common（避免把私有内容灌进总记忆）。
"""
import argparse, datetime, hashlib, json, os, re, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_BRAIN = os.path.join(os.path.dirname(os.path.dirname(HERE)), "brain")
# 本地默认来源（NAS brain 同步后可用 --src 指向 NAS 路径；本机 memory 目录）
DEFAULT_SRC = [os.path.join(os.path.dirname(os.path.dirname(HERE)), "docs")]

PUBLIC_HINT = re.compile(r"公共|总记忆|public|common", re.I)


def iter_md(srcs, max_age_days=7):
    cutoff = datetime.datetime.now().timestamp() - max_age_days * 86400
    for src in srcs:
        if os.path.isfile(src):
            yield src
            continue
        for dp, _, fns in os.walk(src):
            if any(x in dp for x in ("node_modules", ".git", "downloads", "tmp", "workspaces")):
                continue
            for fn in fns:
                if not fn.endswith(".md"):
                    continue
                p = os.path.join(dp, fn)
                try:
                    if os.path.getmtime(p) >= cutoff:
                        yield p
                except Exception:
                    pass


def clean(md):
    # 去掉 code block，抽标题+要点
    md = re.sub(r"```.*?```", "", md, flags=re.S)
    lines = [ln.strip() for ln in md.splitlines() if ln.strip()]
    title = ""
    bullets = []
    for ln in lines:
        if ln.startswith("#") and not title:
            title = ln.lstrip("#").strip()
        elif ln.startswith("- ") or ln.startswith("* "):
            bullets.append(ln[2:].strip()[:200])
        if len(bullets) >= 12:
            break
    return title, bullets


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--brain-dir", default=DEFAULT_BRAIN)
    ap.add_argument("--src", action="append", default=[])
    ap.add_argument("--snapshot", action="store_true")
    ap.add_argument("--max-age-days", type=int, default=7)
    a = ap.parse_args()
    brain = a.brain_dir
    common = os.path.join(brain, "common")
    staging = os.path.join(brain, "_staging")
    os.makedirs(common, exist_ok=True)
    os.makedirs(staging, exist_ok=True)
    srcs = a.src or DEFAULT_SRC
    state_p = os.path.join(brain, "_staging", "fuse-state.json")
    state = {}
    if os.path.exists(state_p):
        try:
            state = json.load(open(state_p, encoding="utf-8"))
        except Exception:
            state = {}
    processed = state.get("processed", {})
    added, skipped = 0, 0
    today = datetime.date.today().strftime("%Y-%m-%d")
    changelog_p = os.path.join(common, "CHANGELOG.md")
    for p in iter_md(srcs, a.max_age_days):
        try:
            b = open(p, "rb").read()
        except Exception:
            continue
        h = hashlib.sha1(b).hexdigest()[:16]
        if processed.get(p) == h:
            skipped += 1
            continue
        try:
            md = b.decode("utf-8", "replace")
        except Exception:
            continue
        title, bullets = clean(md)
        if not bullets:
            processed[p] = h
            skipped += 1
            continue
        is_public = bool(PUBLIC_HINT.search(p)) or bool(re.search(r"公共|总记忆|public fact", md[:500], re.I))
        row = {"ts": today, "src": p, "title": title, "bullets": bullets, "hash": h}
        dest = os.path.join(staging, ("public-%s-%s.json" % (today, h)) if is_public else ("cand-%s-%s.json" % (today, h)))
        json.dump(row, open(dest, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        processed[p] = h
        added += 1
        if is_public:
            # 追加到 common/总记忆-待复核.md 的候选段（总管复核后入正式主题文件）
            with open(os.path.join(common, "总记忆-待复核.md"), "a", encoding="utf-8") as f:
                f.write("\n### %s（%s）\n来源: `%s`\n" % (title or os.path.basename(p), today, p))
                for bl in bullets:
                    f.write("- %s\n" % bl)
    state["processed"] = processed
    state["last_run"] = datetime.datetime.now().isoformat(timespec="seconds")
    json.dump(state, open(state_p, "w", encoding="utf-8"), ensure_ascii=False)
    if added:
        with open(changelog_p, "a", encoding="utf-8") as f:
            f.write("\n- %s 记忆融合：新增候选 %d 条（skipped %d）\n" % (today, added, skipped))
    if a.snapshot:
        snap = os.path.join(brain, "snapshot", today)
        os.makedirs(snap, exist_ok=True)
        for sub in ("common",):
            s = os.path.join(brain, sub)
            if os.path.isdir(s):
                dst = os.path.join(snap, sub)
                if os.path.exists(dst):
                    shutil.rmtree(dst)
                shutil.copytree(s, dst)
    print(json.dumps({"ok": True, "added": added, "skipped": skipped, "brain": brain}, ensure_ascii=False))


if __name__ == "__main__":
    main()

