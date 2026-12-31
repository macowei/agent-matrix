#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zg-evo-crawl.py — 进化巡检 P1：每日抓取 AI / AI-Agent 资讯（只抓取+去重，不做 LLM）
用法: python zg-evo-crawl.py [--out-dir docs/data/evo] [--date YYYY-MM-DD]
源: hnrss / OpenAI RSS / Anthropic News / DeepSeek updates / hf-mirror 模型 / GitHub search / dev.to / arXiv
输出: <out>/raw/<date>/<source>.json 与 <out>/items-<date>.json
"""
import argparse, datetime, html, json, os, re, sys, time, urllib.request, urllib.parse
import xml.etree.ElementTree as ET

UA = "Mozilla/5.0 (compatible; zongguan-evo-crawl/1.0)"
OUT_DEFAULT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "docs", "data", "evo")


def fetch(url, timeout=20, headers=None):
    h = {"User-Agent": UA, "Accept": "*/*"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def strip_tags(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return " ".join(html.unescape(s).split())


def parse_rss(xml_text, source, limit=20):
    items = []
    try:
        root = ET.fromstring(xml_text.encode("utf-8", "replace"))
    except Exception:
        return items
    for it in root.iter():
        tag = it.tag.split("}")[-1].lower()
        if tag not in ("item", "entry"):
            continue
        def g(*names):
            for n in names:
                for c in it:
                    if c.tag.split("}")[-1].lower() == n and (c.text or "").strip():
                        return c.text.strip()
            return ""
        title = strip_tags(g("title"))
        link = g("link")
        if not link:
            for c in it:
                if c.tag.split("}")[-1].lower() == "link" and c.attrib.get("href"):
                    link = c.attrib["href"]; break
        desc = strip_tags(g("description", "summary", "content"))
        ts = g("pubdate", "published", "updated")
        if title and link:
            items.append({"source": source, "title": title, "url": link, "summary": desc[:300], "ts": ts})
        if len(items) >= limit:
            break
    return items


def src_hnrss():
    return parse_rss(fetch("https://hnrss.org/frontpage"), "hnrss", 20)


def src_openai():
    return parse_rss(fetch("https://openai.com/news/rss.xml"), "openai", 15)


def src_anthropic():
    h = fetch("https://www.anthropic.com/news")
    items, seen = [], set()
    for m in re.finditer(r'href="(/news/[a-z0-9\-]+)"', h):
        u = "https://www.anthropic.com" + m.group(1)
        if u in seen:
            continue
        seen.add(u)
        items.append({"source": "anthropic", "title": m.group(1).strip("/").replace("-", " "), "url": u, "summary": "", "ts": ""})
    return items[:15]


def src_deepseek():
    h = fetch("https://api-docs.deepseek.com/updates")
    t = strip_tags(h)
    items = []
    # headings / update titles (粗粒度：抓 h2/h3 文本)
    for m in re.finditer(r"<h[23][^>]*>(.*?)</h[23]>", h, re.S):
        title = strip_tags(m.group(1))
        if title:
            items.append({"source": "deepseek", "title": title, "url": "https://api-docs.deepseek.com/updates", "summary": "", "ts": ""})
    return items[:10] if items else [{"source": "deepseek", "title": "DeepSeek updates page", "url": "https://api-docs.deepseek.com/updates", "summary": t[:200], "ts": ""}]


def src_hf():
    j = json.loads(fetch("https://hf-mirror.com/api/models?sort=likes&direction=-1&limit=20"))
    out = []
    for m in j[:20]:
        mid = m.get("id") or m.get("modelId") or ""
        out.append({"source": "hf-mirror", "title": mid, "url": "https://hf-mirror.com/" + mid,
                    "summary": "likes=%s downloads=%s" % (m.get("likes"), m.get("downloads")), "ts": m.get("lastModified", "")})
    return out


def src_github():
    out = []
    queries = [
        '"claude code" OR "agent skills" in:name,description,readme',
        '"mcp server" OR "mcp" in:name,description',
        '"ai agent" in:name,description',
    ]
    for q in queries:
        u = "https://api.github.com/search/repositories?q=" + urllib.parse.quote(q) + "&sort=stars&order=desc&per_page=8"
        try:
            j = json.loads(fetch(u, timeout=20, headers={"Accept": "application/vnd.github+json"}))
        except Exception as e:
            out.append({"source": "github", "title": "ERR " + str(e)[:80], "url": u, "summary": "", "ts": ""})
            continue
        for r in j.get("items", [])[:8]:
            out.append({"source": "github", "title": r.get("full_name", ""),
                        "url": r.get("html_url", ""),
                        "summary": ("★%s %s" % (r.get("stargazers_count"), (r.get("description") or "")[:160])),
                        "ts": r.get("pushed_at", "")})
        time.sleep(1.2)
    return out


def src_devto():
    try:
        j = json.loads(fetch("https://dev.to/api/articles?tag=ai&top=7&per_page=15"))
    except Exception:
        return []
    return [{"source": "devto", "title": a.get("title", ""), "url": a.get("url", ""),
             "summary": (a.get("description") or "")[:200], "ts": a.get("published_at", "")} for a in j[:15]]


def src_arxiv():
    try:
        x = fetch("https://export.arxiv.org/api/query?search_query=cat:cs.AI+OR+cat:cs.CL&sortBy=submittedDate&sortOrder=descending&max_results=12", timeout=25)
    except Exception:
        return []
    return parse_rss(x, "arxiv", 12)


SOURCES = [("hnrss", src_hnrss), ("openai", src_openai), ("anthropic", src_anthropic), ("deepseek", src_deepseek),
           ("hf-mirror", src_hf), ("github", src_github), ("devto", src_devto), ("arxiv", src_arxiv)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=OUT_DEFAULT)
    ap.add_argument("--date", default="")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    date = a.date or datetime.date.today().strftime("%Y-%m-%d")
    rawd = os.path.join(a.out_dir, "raw", date)
    os.makedirs(rawd, exist_ok=True)
    all_items, seen, counts = [], set(), {}
    for name, fn in SOURCES:
        if a.only and name not in a.only.split(","):
            continue
        try:
            items = fn()
        except Exception as e:
            items = []
            print("SRC_ERR %s %s" % (name, str(e)[:120]), file=sys.stderr)
        counts[name] = len(items)
        json.dump(items, open(os.path.join(rawd, name + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        for it in items:
            u = (it.get("url") or "").strip()
            key = u or (it.get("source", "") + "|" + it.get("title", ""))
            if key in seen:
                continue
            seen.add(key)
            all_items.append(it)
    out = os.path.join(a.out_dir, "items-%s.json" % date)
    json.dump({"date": date, "counts": counts, "total_dedup": len(all_items), "items": all_items},
              open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({"ok": True, "date": date, "counts": counts, "total_dedup": len(all_items), "out": out}, ensure_ascii=False))


if __name__ == "__main__":
    main()
