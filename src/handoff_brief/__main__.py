"""Command line for the handoff brief library."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from handoff_brief.compress import compress_text
from handoff_brief.eval.harness import evaluate_all
from handoff_brief.eval.report import write_report
from handoff_brief.eval.tasks import INVOICE_TOTAL_CENTS
from handoff_brief.mcp_server import main as serve_main
from handoff_brief.render import render_brief
from handoff_brief.tokens import count_tokens


def _repo_root() -> Path:
    cwd = Path.cwd()
    for candidate in (cwd, *cwd.parents):
        if (candidate / "pyproject.toml").exists() and (candidate / "src" / "handoff_brief").exists():
            return candidate
    return cwd


def _cmd_compress(path: Path, markdown: bool) -> None:
    text = path.read_text(encoding="utf-8")
    brief = compress_text(text)
    if markdown:
        print(render_brief(brief), end="")
    else:
        print(json.dumps(brief.to_dict(), indent=2, sort_keys=True))


def _cmd_eval(root: Path) -> None:
    report = evaluate_all()
    write_report(report, root)
    print(f"Wrote {root / 'results' / 'RESULTS.md'}")
    print(f"Wrote {root / 'X_POST.md'}")


def _cmd_demo() -> None:
    report = evaluate_all()
    example = report["examples"]["invoice_close"]
    brief_tokens = count_tokens(example["brief_markdown"])
    log_tokens = count_tokens(example["transcript"])
    jsonl_tokens = count_tokens(example["jsonl"])
    invoice_rows = [
        row
        for row in report["rows"]
        if row["task_id"] == "invoice_close"
    ]
    print("invoice_close is mid-task after ingest, dedupe, provisional tax, and the ACME exemption.")
    print(f"The closing total the verifier expects is {INVOICE_TOTAL_CENTS} cents.")
    print(f"Brief: {brief_tokens} cl100k tokens.")
    print(f"Structured event log: {jsonl_tokens} cl100k tokens.")
    print(f"Full transcript, including simulated tool output: {log_tokens} cl100k tokens.")
    print()
    for row in invoice_rows:
        print(
            f"{row['condition']}: success={str(row['success']).lower()} "
            f"wasted_redo={row['wasted_redo_steps']} "
            f"context_tokens={row['context_tokens']}"
        )
    print()
    print(example["brief_markdown"])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="handoff-brief")
    sub = parser.add_subparsers(dest="cmd", required=True)

    compress = sub.add_parser("compress", help="Fold a task log into a brief")
    compress.add_argument("path", type=Path)
    compress.add_argument("--markdown", action="store_true")

    eval_parser = sub.add_parser("eval", help="Run the handoff comparison and write results")
    eval_parser.add_argument("--root", type=Path, default=None)

    sub.add_parser("demo", help="Print the invoice example and its measured comparison")
    sub.add_parser("serve", help="Run the MCP server on stdio")

    args = parser.parse_args(argv)
    if args.cmd == "compress":
        _cmd_compress(args.path, args.markdown)
    elif args.cmd == "eval":
        _cmd_eval(args.root or _repo_root())
    elif args.cmd == "demo":
        _cmd_demo()
    elif args.cmd == "serve":
        serve_main()
    else:
        parser.error(f"unknown command {args.cmd}")


if __name__ == "__main__":
    main()
