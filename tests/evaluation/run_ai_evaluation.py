#!/usr/bin/env python
"""Unified AI evaluation runner (E01-E20).

Runs the permanent backend/frontend AI evaluation tests, maps results to the
case registry, and emits JSON+Markdown evidence. No live AI calls.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = ROOT / "tests" / "evaluation" / "ai_evaluation_registry.json"
OUT_DIR = ROOT / "docs" / "remediation" / "evidence" / "stage-03" / "unified"

BACKEND_FILES = [
    "backend/tests/test_ai_evaluation_resume_profile.py",
    "backend/tests/test_ai_evaluation_gap_roadmap.py",
    "backend/tests/test_ai_evaluation_mentor_interviews.py",
    "backend/tests/test_ai_evaluation_reliability.py",
    "backend/tests/test_ai_reliability_batch4a.py",
    "backend/tests/test_ai_reliability_batch4a_retry_after.py",
    "backend/tests/test_ai_quota_concurrency.py",
    "backend/tests/test_batch4b3_feature_quota.py",
    "backend/tests/test_ai_usage_accounting.py",
    "backend/tests/test_voice_quota_api.py",
]
FRONTEND_FILES = [
    "lib/interview/voice-turn.eval.test.ts",
    "lib/llm-reliability.test.ts",
    "lib/llm-batch4a.test.ts",
    "lib/llm-quota.test.ts",
]


def load_registry(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("registry.cases must be a non-empty list")
    ids = [c.get("case_id") for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate case_id in registry")
    required_e = {f"E{i:02d}" for i in range(1, 21)}
    required_r = {f"R{i:02d}" for i in range(1, 26)}
    allowed = required_e | required_r
    if not required_e.issubset(set(ids)):
        raise ValueError(f"registry must contain exactly required E cases {sorted(required_e)}; missing {sorted(required_e - set(ids))}")
    unknown = set(ids) - allowed
    if unknown:
        raise ValueError(f"registry has unknown case ids: {sorted(unknown)}")
    for c in cases:
        for k in ["case_id", "feature", "required_behavior", "backend_tests", "frontend_tests", "known_limitations"]:
            if k not in c:
                raise ValueError(f"case {c.get('case_id')} missing {k}")
        if not isinstance(c["backend_tests"], list) or not isinstance(c["frontend_tests"], list):
            raise ValueError(f"case {c['case_id']} tests must be lists")
    return data


def run_cmd(cmd: list[str], cwd: Path, timeout: int = 1800) -> dict:
    started = time.time()
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout, shell=False)
    return {
        "command": cmd,
        "cwd": str(cwd),
        "exit_code": proc.returncode,
        "duration_seconds": round(time.time() - started, 3),
        "stdout": (proc.stdout or '')[-20000:],
        "stderr": (proc.stderr or '')[-20000:],
    }


def parse_junit(xml_path: Path) -> dict:
    if not xml_path.exists():
        return {"error": f"missing junit xml: {xml_path}", "tests": [], "summary": {}}
    try:
        tree = ET.parse(xml_path)
    except Exception as e:
        return {"error": f"invalid junit xml {xml_path}: {e}", "tests": [], "summary": {}}
    root = tree.getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    tests = []
    for suite in suites:
        for case in suite.iter("testcase"):
            name = case.attrib.get("name", "")
            classname = case.attrib.get("classname", "")
            file_attr = case.attrib.get("file", "")
            time_s = float(case.attrib.get("time", "0") or 0)
            status = "PASS"
            message = ""
            if case.find("failure") is not None:
                node = case.find("failure")
                status = "FAIL"
                message = ((node.attrib.get("message") or "") + "\n" + (node.text or ""))[:1000]
            elif case.find("error") is not None:
                node = case.find("error")
                status = "FAIL"
                message = ((node.attrib.get("message") or "") + "\n" + (node.text or ""))[:1000]
            elif case.find("skipped") is not None:
                node = case.find("skipped")
                status = "SKIPPED"
                message = ((node.attrib.get("message") or "") + "\n" + (node.text or ""))[:1000]
            tests.append({"name": name, "classname": classname, "file": file_attr, "time": time_s, "status": status, "message": message})
    summary = {
        "tests": len(tests),
        "passed": sum(1 for t in tests if t["status"] == "PASS"),
        "failed": sum(1 for t in tests if t["status"] == "FAIL"),
        "skipped": sum(1 for t in tests if t["status"] == "SKIPPED"),
    }
    return {"error": None, "tests": tests, "summary": summary}


def normalize_backend_nodeid(test: dict) -> str:
    classname = test.get("classname", "")
    name = test.get("name", "")
    file_attr = (test.get("file", "") or "").replace("\\", "/")
    if file_attr:
        path = file_attr[2:] if file_attr.startswith("./") else file_attr
        idx = path.find("backend/")
        if idx >= 0:
            path = path[idx:]
        return f"{path}::{name}"
    mod = classname.replace(".", "/") + ".py"
    idx = mod.find("backend/")
    if idx >= 0:
        mod = mod[idx:]
    return f"{mod}::{name}"


def backend_matches(expected: str, actual_nodes: set[str]) -> tuple[bool, str | None]:
    if expected in actual_nodes:
        return True, expected
    for n in actual_nodes:
        if n.startswith(expected + "["):
            return True, n
    exp_name = expected.split("::")[-1]
    exp_file = expected.split("::")[0].split("/")[-1]
    for n in actual_nodes:
        if n.endswith("::" + exp_name) and exp_file in n.split("::")[0]:
            return True, n
    return False, None


def frontend_matches(expected: str, test: dict) -> bool:
    name = (test.get("name") or "").lower()
    classname = (test.get("classname") or "").lower().replace("\\", "/")
    file_attr = (test.get("file") or "").lower().replace("\\", "/")
    if "::" in expected:
        exp_file, exp_name = expected.split("::", 1)
        exp_file_l = exp_file.lower()
        file_ok = (not exp_file_l) or exp_file_l in file_attr or exp_file_l in classname or file_attr.endswith(exp_file_l) or classname.endswith(exp_file_l.split("/")[-1].replace(".ts","").replace(".tsx",""))
        exp_name_l = exp_name.lower().strip()
        # exact/contains name match
        if exp_name_l == name or exp_name_l in name or name in exp_name_l:
            return file_ok
        # token/key match (for suite-level mapping like "E15 ...")
        tokens = [t for t in exp_name_l.replace("(", " ").replace(")", " ").replace("/", " ").split() if t]
        key = tokens[0] if tokens else exp_name_l
        return file_ok and key in name
    # file-only mapping
    exp_l = expected.lower()
    return exp_l in file_attr or exp_l in classname or file_attr.endswith(exp_l)


def map_case(case: dict, backend_tests: list[dict], frontend_tests: list[dict]) -> dict:
    backend_nodes = {normalize_backend_nodeid(t): t for t in backend_tests}
    backend_node_set = set(backend_nodes.keys())
    mapped = []
    missing = []
    for expected in case.get("backend_tests", []):
        ok, actual = backend_matches(expected, backend_node_set)
        if not ok:
            missing.append({"expected": expected, "kind": "backend"})
            mapped.append({"expected": expected, "kind": "backend", "status": "MISSING", "actual": None})
        else:
            t = backend_nodes[actual]
            mapped.append({"expected": expected, "kind": "backend", "status": t["status"], "actual": actual, "time": t["time"], "message": t.get("message", "")})
    for expected in case.get("frontend_tests", []):
        matches = [t for t in frontend_tests if frontend_matches(expected, t)]
        if not matches:
            missing.append({"expected": expected, "kind": "frontend"})
            mapped.append({"expected": expected, "kind": "frontend", "status": "MISSING", "actual": None})
        else:
            statuses = [m["status"] for m in matches]
            status = "FAIL" if "FAIL" in statuses else ("SKIPPED" if all(s == "SKIPPED" for s in statuses) else "PASS")
            mapped.append({"expected": expected, "kind": "frontend", "status": status, "actual": [m["name"] for m in matches], "count": len(matches), "messages": [m.get("message", "") for m in matches if m.get("message")]})

    statuses = [m["status"] for m in mapped]
    if not mapped:
        execution_status = "NOT_EXECUTED"
    elif any(s == "MISSING" for s in statuses):
        execution_status = "NOT_EXECUTED"
    elif any(s == "FAIL" for s in statuses):
        execution_status = "FAIL"
    elif any(s == "SKIPPED" for s in statuses):
        execution_status = "BLOCKED"
    elif all(s == "PASS" for s in statuses):
        execution_status = "PASS"
    else:
        execution_status = "BLOCKED"

    limitations = case.get("known_limitations") or []
    has_limits = len(limitations) > 0
    if execution_status == "PASS" and not has_limits:
        acceptance_status = "VERIFIED"
    elif execution_status == "PASS" and has_limits:
        acceptance_status = "PARTIAL"
    elif execution_status == "FAIL":
        acceptance_status = "FAILED"
    else:
        acceptance_status = "UNVERIFIED"

    return {
        "case_id": case["case_id"],
        "feature": case["feature"],
        "required_behavior": case["required_behavior"],
        "execution_status": execution_status,
        "acceptance_status": acceptance_status,
        "mapped_tests": mapped,
        "missing_tests": missing,
        "known_limitations": limitations,
    }


def build_markdown(report: dict) -> str:
    lines = []
    s = report["summary"]
    lines.append(f"# Unified AI Evaluation Report ({report['run_id']})")
    lines.append("")
    lines.append(f"- Generated: {report['generated_at']}")
    lines.append(f"- Execution: {s['execution_pass']} PASS / {s['execution_fail']} FAIL / {s['execution_blocked']} BLOCKED / {s['execution_not_executed']} NOT_EXECUTED")
    lines.append(f"- Acceptance: {s['acceptance_verified']} VERIFIED / {s['acceptance_partial']} PARTIAL / {s['acceptance_unverified']} UNVERIFIED / {s['acceptance_failed']} FAILED")
    lines.append(f"- Backend tests: {s['backend_passed']}/{s['backend_total']} passed (skipped={s['backend_skipped']}, failed={s['backend_failed']})")
    lines.append(f"- Frontend tests: {s['frontend_passed']}/{s['frontend_total']} passed (skipped={s['frontend_skipped']}, failed={s['frontend_failed']})")
    lines.append("")
    lines.append("| Case | Feature | Execution | Acceptance | Notes |")
    lines.append("|---|---|---|---|---|")
    for c in report["cases"]:
        notes = "; ".join(c.get("known_limitations", [])[:2])
        if c["missing_tests"]:
            notes = ("MISSING TESTS; " + notes).strip()
        lines.append(f"| {c['case_id']} | {c['feature']} | {c['execution_status']} | {c['acceptance_status']} | {notes} |")
    lines.append("")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--registry", default=str(REGISTRY_PATH))
    ap.add_argument("--out-dir", default=str(OUT_DIR))
    ap.add_argument("--run-id", default=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    ap.add_argument("--skip-frontend", action="store_true")
    ap.add_argument("--skip-backend", action="store_true")
    ap.add_argument("--strict-acceptance", action="store_true", help="exit 2 when any case is not fully VERIFIED")
    args = ap.parse_args(argv)

    registry = load_registry(Path(args.registry))
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    run_id = args.run_id
    py = sys.executable
    backend_junit = out_dir / f"{run_id}-backend-junit.xml"
    frontend_junit = out_dir / f"{run_id}-frontend-junit.xml"

    backend_run = None
    frontend_run = None
    if not args.skip_backend:
        cmd = [py, "-m", "pytest", *BACKEND_FILES, "-q", f"--junitxml={backend_junit}"]
        backend_run = run_cmd(cmd, ROOT)
        (out_dir / f"{run_id}-backend.stdout.txt").write_text(backend_run["stdout"], encoding="utf-8")
        (out_dir / f"{run_id}-backend.stderr.txt").write_text(backend_run["stderr"], encoding="utf-8")
    if not args.skip_frontend:
        npx = "npx.cmd" if os.name == "nt" else "npx"
        cmd = [npx, "vitest", "run", *FRONTEND_FILES, "--reporter=default", "--reporter=junit", f"--outputFile={frontend_junit}"]
        frontend_run = run_cmd(cmd, ROOT / "frontend")
        (out_dir / f"{run_id}-frontend.stdout.txt").write_text(frontend_run["stdout"], encoding="utf-8")
        (out_dir / f"{run_id}-frontend.stderr.txt").write_text(frontend_run["stderr"], encoding="utf-8")

    backend_parsed = parse_junit(backend_junit) if not args.skip_backend else {"error": None, "tests": [], "summary": {"tests": 0, "passed": 0, "failed": 0, "skipped": 0}}
    frontend_parsed = parse_junit(frontend_junit) if not args.skip_frontend else {"error": None, "tests": [], "summary": {"tests": 0, "passed": 0, "failed": 0, "skipped": 0}}

    cases = [map_case(c, backend_parsed["tests"], frontend_parsed["tests"]) for c in registry["cases"]]

    issues = []
    if backend_parsed.get("error"):
        issues.append(backend_parsed["error"])
    if frontend_parsed.get("error"):
        issues.append(frontend_parsed["error"])
    if backend_run and backend_run["exit_code"] != 0 and backend_parsed["summary"].get("tests", 0) == 0:
        issues.append("backend subprocess failed with no collected tests")
    if frontend_run and frontend_run["exit_code"] != 0 and frontend_parsed["summary"].get("tests", 0) == 0:
        issues.append("frontend subprocess failed with no collected tests")
    for c in cases:
        if c["missing_tests"]:
            issues.append(f"{c['case_id']} missing mapped tests: {c['missing_tests']}")
        if any(m["status"] == "SKIPPED" for m in c["mapped_tests"]):
            issues.append(f"{c['case_id']} has skipped mandatory tests")
    seen = {}
    for c in registry["cases"]:
        for t in c.get("backend_tests", []) + c.get("frontend_tests", []):
            seen.setdefault(t, []).append(c["case_id"])
    dups = {t: ids for t, ids in seen.items() if len(ids) > 1}
    if dups:
        issues.append(f"duplicate test mappings: {dups}")

    summary = {
        "total_cases": len(cases),
        "execution_pass": sum(1 for c in cases if c["execution_status"] == "PASS"),
        "execution_fail": sum(1 for c in cases if c["execution_status"] == "FAIL"),
        "execution_blocked": sum(1 for c in cases if c["execution_status"] == "BLOCKED"),
        "execution_not_executed": sum(1 for c in cases if c["execution_status"] == "NOT_EXECUTED"),
        "acceptance_verified": sum(1 for c in cases if c["acceptance_status"] == "VERIFIED"),
        "acceptance_partial": sum(1 for c in cases if c["acceptance_status"] == "PARTIAL"),
        "acceptance_unverified": sum(1 for c in cases if c["acceptance_status"] == "UNVERIFIED"),
        "acceptance_failed": sum(1 for c in cases if c["acceptance_status"] == "FAILED"),
        "backend_total": backend_parsed["summary"].get("tests", 0),
        "backend_passed": backend_parsed["summary"].get("passed", 0),
        "backend_failed": backend_parsed["summary"].get("failed", 0),
        "backend_skipped": backend_parsed["summary"].get("skipped", 0),
        "frontend_total": frontend_parsed["summary"].get("tests", 0),
        "frontend_passed": frontend_parsed["summary"].get("passed", 0),
        "frontend_failed": frontend_parsed["summary"].get("failed", 0),
        "frontend_skipped": frontend_parsed["summary"].get("skipped", 0),
        "issues": issues,
    }

    report = {
        "run_id": run_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "command": " ".join(sys.argv),
        "registry": str(Path(args.registry)),
        "backend_run": backend_run,
        "frontend_run": frontend_run,
        "backend_junit": str(backend_junit) if not args.skip_backend else None,
        "frontend_junit": str(frontend_junit) if not args.skip_frontend else None,
        "summary": summary,
        "cases": cases,
    }
    json_path = out_dir / f"{run_id}-report.json"
    md_path = out_dir / f"{run_id}-report.md"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    md_path.write_text(build_markdown(report), encoding="utf-8")
    print(json.dumps({"run_id": run_id, "json": str(json_path), "md": str(md_path), **summary}, indent=2))

    execution_bad = summary["execution_fail"] > 0 or summary["execution_not_executed"] > 0 or summary["execution_blocked"] > 0
    acceptance_bad = summary["acceptance_failed"] > 0 or summary["acceptance_unverified"] > 0 or summary["acceptance_partial"] > 0
    if execution_bad or issues:
        return 1
    if args.strict_acceptance and acceptance_bad:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
