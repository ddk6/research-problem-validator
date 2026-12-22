"""Create research records, pivot paper boundaries and check readiness for mechanism review."""

import argparse
import csv
from itertools import chain, combinations
import json
from pathlib import Path
import sys


TABLES = {
    "evidence": "id,kind,source,locator,observation",
    "boundaries": "paper,condition,assumption,result,limit,evidence",
    "trials": "family,method,block,outcome,estimate,evidence",
    "mechanisms": "id,mechanism,requires,residual,evidence",
}
CHECKS = {
    "context": ("paper", "field", "data"),
    "problem_search": ("search",),
    "data": ("data",),
    "protocol": ("protocol",),
    "diagnosis": ("run",),
    "mechanism_search": ("search",),
}
CHECK_KINDS = {kind for kinds in CHECKS.values() for kind in kinds}
FAMILIES = ("simple", "mature", "fixes")
RESULTS = ("works", "fails", "mixed", "untested", "incomparable")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def initialize(folder):
    folder.mkdir(parents=True, exist_ok=False)
    for name, fields in TABLES.items():
        (folder / (name + ".csv")).write_text(fields + "\n", encoding="utf-8")
    review = {
        "question": "",
        "plan": {k: [] for k in ("blocks", *FAMILIES)},
        "checks": {k: {"result": "pending", "refs": [], "reason": ""} for k in CHECKS},
    }
    (folder / "review.json").write_text(
        json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def rows(folder, name):
    fields = TABLES[name].split(",")
    with (folder / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        require(reader.fieldnames == fields, f"{name}.csv 表头应为 {TABLES[name]}")
        for row in reader:
            require(None not in row and all((v or "").strip() for v in row.values()),
                    f"{name}.csv 第 {reader.line_num} 行缺字段或有多余列")
            yield {k: v.strip() for k, v in row.items()}


def by_id(folder, name):
    index = {}
    for row in rows(folder, name):
        key = row["id"]
        require(key not in index, f"{name}.csv 中的 ID 重复 {key}")
        index[key] = row
    return index


def evidence_index(folder):
    index = by_id(folder, "evidence")
    for key, row in index.items():
        require(row["kind"] in CHECK_KINDS, f"证据 {key} 的 kind 无效")
    return index


def reference(index, key, kinds):
    require(isinstance(key, str) and key in index, f"未知证据 ID {key}")
    require(index[key]["kind"] in kinds, f"证据 {key} 应属于 {kinds}")


def boundary_table(folder, index):
    cells = {}
    for row in rows(folder, "boundaries"):
        key = row["paper"], row["condition"]
        require(key not in cells, f"重复单元格 {key}，请拆分条件或合并证据")
        require(row["result"] in RESULTS, f"边界判断无效 {key}")
        reference(index, row["evidence"], ("paper",))
        cells[key] = f'{row["result"]} [{row["evidence"]}]'
    conditions = sorted({c for _, c in cells})
    table = [["paper", *conditions]]
    for paper in sorted({p for p, _ in cells}):
        table.append([paper, *(cells.get((paper, c), "?") for c in conditions)])
    return table


def unique_list(items, label):
    require(isinstance(items, list) and all(isinstance(s, str) and s.strip() == s
            and s for s in items) and len(items) == len(set(items)), f"{label} 应为无重复的非空字符串列表")


def read_review(folder, index):
    review = json.loads((folder / "review.json").read_text(encoding="utf-8-sig"))
    require(isinstance(review, dict) and isinstance(review.get("question"), str),
            "review.json 缺少 question")
    plan = review.get("plan")
    require(isinstance(plan, dict) and set(plan) == {"blocks", *FAMILIES}, "plan 字段不完整")
    for key, items in plan.items():
        unique_list(items, key)
    unique_list(plan["simple"] + plan["mature"] + plan["fixes"], "方法 ID")
    checks = review.get("checks")
    require(isinstance(checks, dict) and set(checks) == set(CHECKS), "checks 字段不完整")
    for key, kinds in CHECKS.items():
        entry = checks[key]
        require(isinstance(entry, dict) and set(entry) == {"result", "reason", "refs"},
                f"{key} 需要 result、reason、refs")
        require(entry["result"] in ("pass", "stop", "mixed", "pending"), f"{key} 判断无效")
        unique_list(entry["refs"], key)
        for ref in entry["refs"]:
            reference(index, ref, CHECK_KINDS)
        require(isinstance(entry["reason"], str), f"{key} reason 应为文字")
        if entry["result"] != "pending":
            require(entry["reason"].strip() and any(index[r]["kind"] in kinds for r in entry["refs"]),
                    f"{key} 需要理由和至少一种相应证据 {kinds}")
    return review


def trials(folder, index, plan):
    logged = {}
    used = set()
    for row in rows(folder, "trials"):
        family, method, block = (row[k] for k in ("family", "method", "block"))
        key = family, method, block
        require(family in FAMILIES and method in plan[family] and block in plan["blocks"],
                f"未在 plan 登记 {key}")
        require(key not in logged, f"重复实验 {key}")
        require(row["outcome"] in ("met", "gap", "unclear"), f"实验判断无效 {key}")
        ref = row["evidence"]
        reference(index, ref, ("run",))
        require(ref not in used, f"实验引用重复 {ref}，请逐条定位")
        used.add(ref)
        logged[key] = row["outcome"]
    return logged, used


def decision(status, stage, reason):
    return {"status": status, "stage": stage, "reason": reason}


def assess_checks(checks, keys):
    for key in keys:
        check = checks[key]
        result = check["result"]
        if result == "pass":
            continue
        if result == "stop" and key in ("context", "problem_search", "mechanism_search"):
            return decision("deprioritize", key, check["reason"])
        if result in ("mixed", "stop"):
            return decision("revisit", key, check["reason"])
        return decision("pending", key, check["reason"] or "缺少可复核判断")


def assess_methods(plan, logged, families):
    stage = "+".join(families)
    blocks = plan["blocks"]
    if len(blocks) < 2:
        return decision("pending", stage, "自动检查至少需要两组独立复核记录")
    missing, uncertain = [], []
    for family in families:
        if not plan[family]:
            missing.append(family)
        for method in plan[family]:
            values = [logged.get((family, method, block)) for block in blocks]
            if all(value == "met" for value in values):
                return decision("deprioritize", family, f"{method} 在所有登记组达标")
            if None in values:
                missing.append(f"{family}/{method}")
            elif any(value != "gap" for value in values):
                uncertain.append(f"{family}/{method}")
    if uncertain:
        return decision("revisit", stage, "结果不确定或不一致 " + ", ".join(uncertain))
    if missing:
        return decision("pending", stage, "缺少完整记录 " + ", ".join(missing))


def require_new_record(checks, index, stage, kind, earlier):
    if not any(index[ref]["kind"] == kind and ref not in earlier for ref in checks[stage]["refs"]):
        return decision("pending", stage, "需要单独定位的干预实验或本轮查新记录")


def assess(folder, index):
    review = read_review(folder, index)
    plan, checks = review["plan"], review["checks"]
    logged, trial_refs = trials(folder, index, plan)
    matrix = boundary_table(folder, index)
    if not review["question"].strip():
        return decision("pending", "question", "先明确问题及约束")
    if len(matrix) < 2:
        return decision("pending", "boundaries", "尚无文献边界记录")
    return (
        assess_checks(checks, ("context", "problem_search", "data", "protocol"))
        or assess_methods(plan, logged, ("simple", "mature"))
        or assess_checks(checks, ("diagnosis",))
        or require_new_record(checks, index, "diagnosis", "run", trial_refs)
        or assess_methods(plan, logged, ("fixes",))
        or assess_checks(checks, ("mechanism_search",))
        or require_new_record(checks, index, "mechanism_search", "search",
                              checks["problem_search"]["refs"])
        or decision("ready_for_mechanisms", "review", "记录满足机制探索的形式条件，仍需核对原始证据")
    )


def pair_table(folder, index):
    status = assess(folder, index)
    require(status["status"] == "ready_for_mechanisms", f"暂不生成机制矩阵 {status}")
    pool = by_id(folder, "mechanisms")
    require(len(pool) >= 2, "双向配对至少需要两项机制，单机制可直接人工评审")
    for row in pool.values():
        reference(index, row["evidence"], ("paper", "run"))
    yield ["A", "B", "donor", "target", "intervention", "requires", "target_residual",
           "donor_evidence", "target_evidence"]
    for a, b in combinations(sorted(pool), 2):
        for source, target in ((a, b), (b, a)):
            donor, base = pool[source], pool[target]
            yield [a, b, source, target, donor["mechanism"], donor["requires"],
                   base["residual"], donor["evidence"], base["evidence"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "boundaries", "assess", "pairs"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--out", type=Path, help="写到新文件，默认输出到终端")
    args = parser.parse_args()
    if args.action == "init":
        require(args.out is None, "init 不接受 --out")
        initialize(args.folder)
        return
    index = evidence_index(args.folder)
    if args.action == "assess":
        result = json.dumps(assess(args.folder, index), ensure_ascii=False, indent=2)
    else:
        table = (boundary_table if args.action == "boundaries" else pair_table)(args.folder, index)
        iterator = iter(table)
        result = chain([next(iterator)], iterator)  # Validate before creating the output file.
    output = args.out.open("x", encoding="utf-8", newline="") if args.out else sys.stdout
    try:
        if args.action == "assess":
            print(result, file=output)
        else:
            writer = csv.writer(output, lineterminator="\n")
            writer.writerows(result)
    finally:
        if args.out:
            output.close()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, csv.Error) as error:
        print(f"无法完成检查 {error}", file=sys.stderr)
        sys.exit(2)
