#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zg-bus-hawkes.py — Hawkes 自激点过程分析（Agent 矩阵调度 I-01，2027-01-02）

读 bus.db（sqlite，只读）：
  1) 任务到达基本统计（CV / 聚集度 / 按小时 / 按 target 耗时）
  2) 指数核 Hawkes 网格 MLE：λ(t)=μ + Σ α·e^{−β(t−t_j)}，分支比 n=α/β（<1 稳定；→1 临界易爆；>1 爆炸）
  3) 简单预测回测：Hawkes 强度预测"未来 1 小时任务数" vs 全局平均率（MAE）
用法: python zg-bus-hawkes.py [--db path] [--json out.json]
"""
import argparse
import bisect
import datetime
import json
import math
import sqlite3
import statistics
import sys


def load_times(db):
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    try:
        rows = c.execute("select ts from events where type='task.created' order by ts").fetchall()
        ts = [r["ts"] for r in rows]
        if not ts:
            ts = [r["created_at"] for r in c.execute("select created_at from tasks order by created_at").fetchall()]
    except Exception:
        ts = []
    return c, sorted(set(ts))


def stats(ts):
    n = len(ts)
    out = {"n": n}
    if n < 3:
        return out
    out["span_h"] = round((ts[-1] - ts[0]) / 3600.0, 1)
    out["from"] = str(datetime.datetime.fromtimestamp(ts[0]))
    out["to"] = str(datetime.datetime.fromtimestamp(ts[-1]))
    gaps = [ts[i + 1] - ts[i] for i in range(n - 1)]
    mean_g = statistics.mean(gaps)
    sd = statistics.pstdev(gaps) if len(gaps) > 1 else 0.0
    out["gap_mean_s"] = round(mean_g, 1)
    out["gap_median_s"] = round(statistics.median(gaps), 1)
    out["cv"] = round(sd / mean_g, 2) if mean_g else None
    rate = n / float(max(1, ts[-1] - ts[0]))
    out["rate_per_hour"] = round(rate * 3600, 2)
    for W in (60, 300, 1800):
        cnts = [bisect.bisect_right(ts, t + W) - bisect.bisect_left(ts, t + 1) for t in ts]
        out["pairs_within_%ds" % W] = {"mean_per_event": round(statistics.mean(cnts), 2),
                                        "max": max(cnts),
                                        "poisson_expect": round(rate * W, 3)}
    return out


def hawkes_ll(ts, mu, alpha, beta):
    """指数核 Hawkes 对数似然（时间归一到 t0=0，单位秒）"""
    t0 = ts[0]
    T = ts[-1] - t0
    if T <= 0:
        return -1e18
    ll = 0.0
    R = 0.0
    prev = 0
    for ti in ts:
        t = ti - t0
        R = math.exp(-beta * (t - prev)) * (R + (1.0 if prev > 0 else 0.0)) if prev > 0 else 0.0
        lam = mu + alpha * R
        if lam <= 0:
            return -1e18
        ll += math.log(lam)
        prev = t
    # 补偿项 ∫0^T λ(s) ds
    ll -= mu * T
    ll -= (alpha / beta) * sum(1.0 - math.exp(-beta * (T - (ti - t0))) for ti in ts)
    return ll


def fit_hawkes(ts):
    """网格搜索 MLE；返回 {mu, alpha, beta, n, ll}（时间单位秒）"""
    if len(ts) < 10:
        return None
    t0 = ts[0]
    xx = [t - t0 for t in ts]
    T = xx[-1]
    if T <= 0:
        return None
    rate = len(xx) / float(T)
    best = None
    # β 网格：特征时间 ~ 10s..2000s
    betas = [1.0 / tau for tau in (20, 60, 180, 600, 1800)]
    ns = [0.05, 0.15, 0.3, 0.5, 0.7, 0.85, 0.95]
    mus = [rate * f for f in (0.05, 0.2, 0.5, 0.8, 0.98)]
    for beta in betas:
        for n in ns:
            alpha = n * beta
            for mu in mus:
                ll = hawkes_ll(ts, mu, alpha, beta)
                if best is None or ll > best["ll"]:
                    best = {"mu": mu, "alpha": alpha, "beta": beta, "n": n, "ll": ll}
    return best


def backtest(ts, model):
    """用 Hawkes 强度预测"事件后 1 小时内的任务数" vs 全局平均；用最后 15% 事件做检验"""
    if not model or len(ts) < 20:
        return None
    n_test = max(3, len(ts) // 7)
    test_idx = list(range(len(ts) - n_test, len(ts)))
    mu, alpha, beta = model["mu"], model["alpha"], model["beta"]
    span = ts[-1] - ts[0]
    rate = len(ts) / float(max(1, span))
    err_h, err_r = [], []
    W = 3600.0
    for i in test_idx:
        hist = ts[:i]
        t = ts[i] - ts[0]
        # 期望未来 W 内事件数：∫_t^{t+W} λ(s) ds = μW + Σ_j (α/β)(1 − e^{−β(s−t_j)})|... 近似用 α/β·e^{−β(t−t_j)}·(1−e^{−βW})
        exc = 0.0
        for tj in hist[-50:]:
            exc += (alpha / beta) * math.exp(-beta * (t - (tj - ts[0]))) * (1.0 - math.exp(-beta * W))
        pred_h = mu * W + exc
        pred_r = rate * W
        actual = sum(1 for k in range(i + 1, len(ts)) if ts[k] - ts[i] <= W)
        err_h.append(abs(pred_h - actual))
        err_r.append(abs(pred_r - actual))
    return {"n_test": n_test,
            "mae_hawkes": round(statistics.mean(err_h), 2),
            "mae_naive_rate": round(statistics.mean(err_r), 2)}


def target_stats(c):
    from collections import defaultdict
    rows = c.execute("select target, started_at, finished_at from tasks").fetchall()
    dur = defaultdict(list)
    cnt = defaultdict(int)
    for r in rows:
        cnt[r["target"]] += 1
        if r["started_at"] and r["finished_at"]:
            dur[r["target"]].append(r["finished_at"] - r["started_at"])
    return {k: {"n": cnt[k], "avg_dur_s": round(statistics.mean(dur[k]), 1) if dur.get(k) else None}
            for k in cnt}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="bus.db")
    ap.add_argument("--dispatch-log", default="", help="可选：ZG DSH 派单日志 jsonl（小灵派单），合并进事件流")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    c, ts = load_times(a.db)
    if a.dispatch_log:
        try:
            extra = []
            for ln in open(a.dispatch_log, encoding="utf-8"):
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    r = json.loads(ln)
                    if r.get("ok", True) and r.get("ts"):
                        extra.append(int(r["ts"]))
                except Exception:
                    pass
            ts = sorted(set(ts) | set(extra))
        except Exception as e:
            sys.stderr.write("dispatch-log read err: %s\n" % e)
    out = {"stats": stats(ts)}
    h = fit_hawkes(ts)
    if h:
        out["hawkes"] = {k: (round(v, 6) if isinstance(v, float) else v) for k, v in h.items()}
        out["backtest"] = backtest(ts, h)
    out["targets"] = target_stats(c)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if a.json:
        json.dump(out, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    # 人话结论
    st = out["stats"]
    print("\n=== 结论 ===")
    print(f"任务 {st.get('n')} 条，CV={st.get('cv')}（泊松≈1；>1 成串）")
    if h:
        print(f"Hawkes MLE: μ={h['mu']:.2e}/s  β={h['beta']:.4f}/s(特征时间{1/h['beta']:.0f}s)  n=α/β={h['n']}")
        print("分支比 n<1（稳定自激）；越接近 1 越容易'一阵一阵'爆发")
    if out.get("backtest"):
        bt = out["backtest"]
        print(f"预测回测（最后 {bt['n_test']} 个事件）: Hawkes MAE={bt['mae_hawkes']} vs 全局均率 MAE={bt['mae_naive_rate']}（越小越准）")


if __name__ == "__main__":
    main()
