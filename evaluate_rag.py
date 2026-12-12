import json
import time
from pathlib import Path
from app.rag import search

def run(cases):
    results=[]
    for case in cases:
        start=time.perf_counter()
        docs=search(case["query"])
        matches=[i for i,d in enumerate(docs) if case["expected"] and case["expected"] in d["text"] and (not case.get("expected_source") or d["source"]==case["expected_source"])]
        passed=bool(matches) if case["expected"] else not docs
        results.append({"query":case["query"],"passed":passed,"expected":case["expected"],"expected_source":case.get("expected_source"),"reciprocal_rank":1/(matches[0]+1) if matches else 0,"ms":round((time.perf_counter()-start)*1000,2),"sources":[d["source"] for d in docs],"failure_reason":None if passed else "相关内容/指定来源未召回，或无答案问题出现误召回"})
    return {"passed":sum(r["passed"] for r in results),"total":len(results),"cases":results}

def evaluate():
    root=Path(__file__).resolve().parent / "evaluation"
    regression=run(json.loads((root/"cases.json").read_text(encoding="utf-8")))
    challenge=run(json.loads((root/"challenges.json").read_text(encoding="utf-8")))
    report={"scope":"仅检索评估，非模型生成正确率；挑战集单独报告，不作为回归门禁", "regression":regression,"challenges":challenge}
    (root/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    lines=["# RAG 检索评估报告", "", report["scope"], "", "| 集合 | 通过 | 总数 |", "| --- | --- | --- |", f"| 回归集 | {regression['passed']} | {regression['total']} |", f"| 挑战集 | {challenge['passed']} | {challenge['total']} |", "", "## 失败案例", ""]
    failures=[r for group in [regression,challenge] for r in group["cases"] if not r["passed"]]
    lines += [f"- {r['query']}：{r['failure_reason']}；实际来源：{', '.join(r['sources']) or '无'}" for r in failures] or ["无失败用例；样例规模有限，仍需独立业务测试集。"]
    lines += ["", "## 局限与下一步", "", "样例为人工构造，不是真实生产分布；同义表达和不相关问题仍可能误召回。关键词加来源断言只能评估检索近似效果。需增加商品/渠道过滤、语义检索、重排序和生成依据检查，再用未参与调优的脱敏业务集验收。"]
    (root/"REPORT.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(f"Regression: {regression['passed']}/{regression['total']}; challenges: {challenge['passed']}/{challenge['total']}")
    return regression
if __name__ == "__main__":
    r=evaluate()
    raise SystemExit(0 if r["passed"]==r["total"] else 1)
