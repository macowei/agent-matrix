#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zg-divergence-radar.py — 多节点对比 · 分歧雷达（Agent 矩阵 V2 新模块，纯标准库、零依赖、可离线）

给同一个问题、≥2 个 Agent/模型 的回答 → 自动切分歧点 → 输出：
  - 共识（≥2 个节点说法一致） → 可采信
  - 分歧（不同节点的说法对不上） → 需复核
  - 独有（只有 1 个节点提到） → 别漏
  - 一致度 agreement（0~1）
  - 建议（一致度低 / 有分歧 → 复核）

用法:
  python3 zg-divergence-radar.py --in answers.json --out report.md [--out-json report.json]
  python3 zg-divergence-radar.py --selftest

输入 JSON:
  {"question": "...", "answers": [{"node": "xiaoling", "text": "..."}, {"node": "laoma", "text": "..."}]}

边界（写死）：只报「一致 / 不一致」，不报「谁对」；一致 ≠ 对（没有外部锚时只提示复核）。
"""
import argparse
import difflib
import json
import re
import sys

SIM_THRESHOLD = 0.72     # 文本相似度阈值：≥ 视为同一条 claim
SHARE_KW_MIN = 2         # 关键词重叠下限（中文 2-gram / 英文词）→ 视为「在说同一件事但说法对不上」
MAX_CLAIM_LEN = 300
CONTAIN_MIN_CLAIM_KW = 6  # 关键词包含法（同义改写）生效的最小关键词数
CONTAIN_RATIO = 0.6       # 交集 / 较小词集 ≥ 此值 → 视为同义（同一条 claim）


def norm_text(s):
    s = s.strip().lower()
    s = re.sub(r"^[\s\-\*•·\d\.、\)）\(（]+", "", s)         # 去掉列表序号/项目符号
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"[，。；;！!？?、,.：:（）()\[\]【】\"'“”‘’]", "", s)
    return s.strip()


def split_claims(text):
    """把回答拆成最小可比较的 claim（按换行/句末标点切）"""
    text = (text or "").strip()
    if not text:
        return []
    parts = re.split(r"[\n\r]+|(?<=[。！？!?；;])", text)
    out, seen = [], set()
    for p in parts:
        t = p.strip()
        if len(t) < 4:
            continue
        n = norm_text(t)
        if not n or n in seen:
            continue
        seen.add(n)
        out.append(t[:MAX_CLAIM_LEN])
    return out


def keywords(claim):
    """粗糙但有效的关键词：中文取 2-gram，英文/数字取词"""
    s = norm_text(claim)
    kws = set()
    cjk = re.findall(r"[\u4e00-\u9fff]+", s)
    for seg in cjk:
        for i in range(len(seg) - 1):
            kws.add(seg[i:i + 2])
    for w in re.findall(r"[a-z0-9_]{2,}", s):
        kws.add(w)
    return kws


def similar(a, b):
    na, nb = norm_text(a), norm_text(b)
    if na == nb:
        return 1.0
    ratio = difflib.SequenceMatcher(None, na, nb).ratio()
    if ratio >= SIM_THRESHOLD:
        return ratio
    # 同义改写兜底：关键词包含度（一条的绝大多数词被另一条覆盖）
    ka, kb = keywords(a), keywords(b)
    if min(len(ka), len(kb)) >= CONTAIN_MIN_CLAIM_KW:
        inter = ka & kb
        if len(inter) / float(min(len(ka), len(kb))) >= CONTAIN_RATIO:
            return SIM_THRESHOLD
    return ratio


class Claim(object):
    def __init__(self, node, text):
        self.node = node
        self.text = text
        self.norm = norm_text(text)
        self.kw = keywords(text)


def analyze(question, answers, sim_threshold=SIM_THRESHOLD, share_kw_min=SHARE_KW_MIN):
    """核心：切 claim → 聚类 → 一致/分歧/独有"""
    claims = []
    for ans in answers:
        node = str(ans.get("node") or "?")
        for t in split_claims(ans.get("text") or ""):
            claims.append(Claim(node, t))

    # 1) 同 claim 聚类（跨节点相似度 ≥ 阈值）——并查集
    parent = list(range(len(claims)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i in range(len(claims)):
        for j in range(i + 1, len(claims)):
            if claims[i].node == claims[j].node:
                continue  # 同节点内部不合并（不同节点才算「一致」）
            if similar(claims[i].text, claims[j].text) >= sim_threshold:
                union(i, j)

    clusters = {}
    for i, c in enumerate(claims):
        clusters.setdefault(find(i), []).append(c)

    consensus, unique = [], []
    for cl in clusters.values():
        nodes = sorted(set(c.node for c in cl))
        item = {"nodes": nodes, "texts": [{"node": c.node, "text": c.text} for c in cl]}
        if len(nodes) >= 2:
            item["n_nodes"] = len(nodes)
            consensus.append(item)
        else:
            unique.append(item)

    # 2) 分歧：不同节点、不同 cluster 的 claim，但关键词重叠 ≥ share_kw_min（在说同一件事、说法对不上）
    disputes = []
    for i, ci in enumerate(claims):
        for j, cj in enumerate(claims):
            if i >= j or ci.node == cj.node:
                continue
            if find(i) == find(j):
                continue  # 已算一致
            kwi, kwj = ci.kw, cj.kw
            if not kwi or not kwj:
                continue
            inter = kwi & kwj
            if len(inter) >= share_kw_min:
                jac = len(inter) / float(len(kwi | kwj))
                if jac >= 0.08:
                    disputes.append({
                        "a": {"node": ci.node, "text": ci.text},
                        "b": {"node": cj.node, "text": cj.text},
                        "shared_keywords": sorted(inter)[:8],
                        "jaccard": round(jac, 3),
                    })

    # 去重分歧（按 a/b 文本对）
    seen_d = set()
    dd = []
    for d in disputes:
        key = (d["a"]["node"], d["a"]["text"], d["b"]["node"], d["b"]["text"])
        if key in seen_d:
            continue
        seen_d.add(key)
        dd.append(d)

    total = len(consensus) + len(dd) + len(unique)
    agreement = (len(consensus) / float(total)) if total else 1.0

    recs = []
    if dd:
        recs.append("有 %d 处分歧点：建议复核这些点（交总管/更强模型/人工），别直接采信任何一方" % len(dd))
    if agreement < 0.6 and total:
        recs.append("一致度偏低（%.2f < 0.6）：多节点结论不集中，建议整体复核" % agreement)
    if not recs:
        recs.append("各节点说法一致，无分歧点（注意：一致 ≠ 对，重大结论仍需外部锚验一次）")

    return {
        "question": question,
        "nodes": [str(a.get("node") or "?") for a in answers],
        "n_claims": len(claims),
        "agreement": round(agreement, 3),
        "consensus": consensus,
        "disputes": dd,
        "unique": unique,
        "recommendations": recs,
        "summary": {"consensus": len(consensus), "disputes": len(dd), "unique": len(unique)},
    }


def to_markdown(r):
    L = []
    L.append("# 分歧雷达报告 · Divergence Radar")
    L.append("")
    L.append("**问题**：%s" % r["question"])
    L.append("")
    L.append("**节点**：%s ｜ **一致度**：**%.2f** ｜ 共识 %d / 分歧 %d / 独有 %d" % (
        "、".join(r["nodes"]), r["agreement"], r["summary"]["consensus"],
        r["summary"]["disputes"], r["summary"]["unique"]))
    L.append("")
    L.append("## 建议")
    for s in r["recommendations"]:
        L.append("- %s" % s)
    L.append("")
    L.append("## 共识（≥2 节点一致）")
    if r["consensus"]:
        for c in r["consensus"]:
            L.append("- [%d 节点：%s] %s" % (c["n_nodes"], "、".join(c["nodes"]), c["texts"][0]["text"]))
    else:
        L.append("- （无）")
    L.append("")
    L.append("## 分歧点（需复核）")
    if r["disputes"]:
        for i, d in enumerate(r["disputes"], 1):
            L.append("%d. 【%s】%s" % (i, d["a"]["node"], d["a"]["text"]))
            L.append("   ↔ 【%s】%s" % (d["b"]["node"], d["b"]["text"]))
            L.append("   （共同关键词：%s）" % "、".join(d["shared_keywords"]))
    else:
        L.append("- （无）")
    L.append("")
    L.append("## 单节点独有（别漏）")
    if r["unique"]:
        for u in r["unique"]:
            L.append("- 【%s】%s" % (u["nodes"][0], u["texts"][0]["text"]))
    else:
        L.append("- （无）")
    L.append("")
    L.append("> 说明：本报告只报「一致 / 不一致」，不判断谁对；一致 ≠ 对。")
    return "\n".join(L)


def selftest():
    answers = [
        {"node": "xiaoling", "text": "开机慢的主要原因是启动项太多。\n建议禁用不必要的开机自启。\n另外 C 盘快满了，可以清理临时文件。"},
        {"node": "laoma", "text": "开机启动项太多导致开机慢。\n建议禁用不必要的开机自启。\nC 盘快满了，需要清理临时文件。"},
        {"node": "doubao", "text": "开机慢可能是硬盘老化引起的。\n建议更换 SSD。"},
    ]
    r = analyze("电脑开机慢怎么办？", answers)
    md = to_markdown(r)
    ok = True
    # 期望：至少 1 条共识（禁用不必要的开机自启 / C盘清理），至少 1 处分歧（启动项太多 vs 硬盘老化）
    if not r["consensus"]:
        print("[FAIL] 应有共识 claim"); ok = False
    if not r["disputes"]:
        print("[FAIL] 应有分歧点（启动项太多 vs 硬盘老化）"); ok = False
    if r["summary"]["unique"] < 1:
        print("[FAIL] 应有独有 claim（更换 SSD）"); ok = False
    if not (0.0 <= r["agreement"] <= 1.0):
        print("[FAIL] agreement 越界"); ok = False
    print(md)
    print("\nSELFTEST %s（一致度 %.2f，共识 %d / 分歧 %d / 独有 %d）" % (
        "ALL PASS" if ok else "FAIL", r["agreement"], r["summary"]["consensus"],
        r["summary"]["disputes"], r["summary"]["unique"]))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description="多节点对比 · 分歧雷达（只报一致/不一致，不判谁对）")
    ap.add_argument("--in", dest="inp", help="输入 JSON 文件")
    ap.add_argument("--out", dest="out_md", help="输出 markdown 报告")
    ap.add_argument("--out-json", dest="out_json", help="输出 JSON 结果")
    ap.add_argument("--sim-threshold", type=float, default=SIM_THRESHOLD)
    ap.add_argument("--share-kw-min", type=int, default=SHARE_KW_MIN)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    if not a.inp:
        ap.error("需要 --in answers.json（或用 --selftest 自测）")
    j = json.load(open(a.inp, encoding="utf-8"))
    answers = j.get("answers") or []
    if len(answers) < 2:
        print("警告：只有 %d 个节点（分歧雷达需要 ≥2 个节点对比）" % len(answers), file=sys.stderr)
    r = analyze(j.get("question") or "", answers, sim_threshold=a.sim_threshold, share_kw_min=a.share_kw_min)
    md = to_markdown(r)
    print(md)
    if a.out_md:
        open(a.out_md, "w", encoding="utf-8").write(md)
    if a.out_json:
        json.dump(r, open(a.out_json, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
