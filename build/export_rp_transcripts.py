"""Export local Claude Code RP transcripts so they can be reviewed in the repo.

RP 세션은 사용자 PC의 Claude Code에서 돌아간다. 클라우드에서 작업하는 세션은
그 전사를 읽을 방법이 없으므로, 이 스크립트로 전사를 저장소 안의 문서로 뽑아
브랜치에 올린 뒤 함께 본다.

기록에서 **대화만** 가져온다. 시스템 프롬프트, 도구 호출, 도구 결과, 내부 사고,
서브에이전트(sidechain) 기록은 제외한다. 남는 것은 사용자가 친 입력과 RP 응답뿐이다.

    python3 build/export_rp_transcripts.py            # 어떤 세션이 있는지만 본다
    python3 build/export_rp_transcripts.py --apply    # state/rp-logs/ 에 기록한다
    python3 build/export_rp_transcripts.py --apply --session 01AuUe --session 01UzUab

기본값은 이 저장소 폴더 이름이 들어간 프로젝트 기록만 훑는다. 다른 경로에서
RP를 돌렸다면 `--match` 로 폴더 이름 일부를 지정한다.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "state" / "rp-logs"
DEFAULT_PROJECTS = Path.home() / ".claude" / "projects"

# 대화가 아니라 자동으로 끼어드는 안내문이다. RP 전사에는 남기지 않는다.
NOISE_RE = re.compile(
    r"<system-reminder>.*?</system-reminder>"
    r"|<command-name>.*?</command-message>"
    r"|<local-command-stdout>.*?</local-command-stdout>",
    re.S,
)
STATUS_BAR_RE = re.compile(r"^\*\*\[ 📅.*\]\*\*$", re.M)


def clean(text: str) -> str:
    return NOISE_RE.sub("", text).strip()


def turn_text(entry: dict) -> str:
    """Return the conversational text of one transcript entry, or ''."""
    message = entry.get("message") or {}
    content = message.get("content")
    if isinstance(content, str):
        return clean(content)
    if not isinstance(content, list):
        return ""
    # 도구 결과가 섞인 항목은 대화 턴이 아니다.
    if any(block.get("type") == "tool_result" for block in content):
        return ""
    parts = [
        block.get("text", "")
        for block in content
        if block.get("type") == "text"
    ]
    return clean("\n".join(parts))


def read_session(path: Path) -> dict | None:
    turns: list[tuple[str, str]] = []
    meta: dict = {"path": path, "session_id": path.stem}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("isSidechain") or entry.get("isMeta"):
            continue
        kind = entry.get("type")
        if kind not in {"user", "assistant"}:
            continue
        meta.setdefault("cwd", entry.get("cwd"))
        meta.setdefault("branch", entry.get("gitBranch"))
        meta.setdefault("started", entry.get("timestamp"))
        if entry.get("timestamp"):
            meta["ended"] = entry["timestamp"]
        text = turn_text(entry)
        if not text:
            continue
        role = "사용자" if kind == "user" else "RP"
        turns.append((role, text))
    if not turns:
        return None
    meta["turns"] = turns
    replies = [text for role, text in turns if role == "RP"]
    meta["reply_count"] = len(replies)
    meta["input_count"] = len(turns) - len(replies)
    meta["reply_chars"] = [len(text) for text in replies]
    return meta


def when(stamp: str | None) -> str:
    if not stamp:
        return "?"
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).strftime(
            "%Y-%m-%d %H:%M"
        )
    except ValueError:
        return stamp


def render(meta: dict) -> str:
    chars = meta["reply_chars"]
    lines = [
        f"# RP 전사 — {meta['session_id']}",
        "",
        f"- 기간: {when(meta.get('started'))} ~ {when(meta.get('ended'))} (UTC)",
        f"- 작업 폴더: `{meta.get('cwd')}`  브랜치: `{meta.get('branch')}`",
        f"- 턴: 사용자 {meta['input_count']} / RP {meta['reply_count']}",
    ]
    if chars:
        lines.append(
            f"- RP 응답 길이: 평균 {statistics.mean(chars):.0f}자 · "
            f"중앙값 {statistics.median(chars):.0f}자 · 최대 {max(chars)}자"
        )
    lines.append("")
    index = 0
    for role, text in meta["turns"]:
        if role == "사용자":
            index += 1
            lines += [f"## T{index} · 사용자", "", text, ""]
        else:
            size = len(text)
            statusbar = "있음" if STATUS_BAR_RE.search(text) else "없음"
            lines += [
                f"## T{index} · RP ({size}자, 상태창 {statusbar})",
                "",
                text,
                "",
            ]
    return "\n".join(lines).rstrip() + "\n"


def render_index(sessions: list[dict]) -> str:
    lines = [
        "# RP 전사 목록",
        "",
        "`build/export_rp_transcripts.py` 가 로컬 Claude Code 기록에서 뽑아 둔 것이다.",
        "대화만 담겨 있고 시스템 프롬프트·도구 호출은 들어 있지 않다.",
        "",
        "| 세션 | 기간(UTC) | 사용자 | RP | 평균 응답 | 최대 응답 |",
        "|---|---|---|---|---|---|",
    ]
    for meta in sessions:
        chars = meta["reply_chars"]
        average = f"{statistics.mean(chars):.0f}자" if chars else "-"
        longest = f"{max(chars)}자" if chars else "-"
        lines.append(
            f"| `{meta['session_id'][:12]}` | {when(meta.get('started'))} | "
            f"{meta['input_count']} | {meta['reply_count']} | {average} | {longest} |"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="파일로 기록한다")
    parser.add_argument("--projects-dir", type=Path, default=DEFAULT_PROJECTS)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--match",
        default=ROOT.name,
        help="프로젝트 폴더 이름에 포함된 문자열 (기본값: 이 저장소 폴더 이름)",
    )
    parser.add_argument(
        "--session",
        action="append",
        default=[],
        help="세션 id 의 일부. 여러 번 줄 수 있다. 없으면 전부 대상으로 한다",
    )
    parser.add_argument(
        "--min-turns", type=int, default=2, help="RP 응답이 이 수보다 적으면 건너뛴다"
    )
    args = parser.parse_args()

    if not args.projects_dir.is_dir():
        print(f"기록 폴더가 없다: {args.projects_dir}")
        return 1

    needle = args.match.lower()
    files = sorted(
        path
        for directory in args.projects_dir.iterdir()
        if directory.is_dir() and needle in directory.name.lower()
        for path in directory.glob("*.jsonl")
    )
    if args.session:
        files = [
            path for path in files
            if any(token.lower() in path.stem.lower() for token in args.session)
        ]
    if not files:
        print(f"'{args.match}' 에 해당하는 기록을 찾지 못했다: {args.projects_dir}")
        return 1

    sessions = []
    for path in files:
        meta = read_session(path)
        if not meta:
            continue
        if meta["reply_count"] < args.min_turns:
            continue
        sessions.append(meta)

    sessions.sort(key=lambda meta: meta.get("started") or "")
    if not sessions:
        print("대화가 담긴 세션이 없다.")
        return 1

    for meta in sessions:
        chars = meta["reply_chars"]
        average = f"{statistics.mean(chars):.0f}" if chars else "0"
        print(
            f"{meta['session_id'][:12]}  {when(meta.get('started'))}  "
            f"사용자 {meta['input_count']:3d} / RP {meta['reply_count']:3d}  "
            f"평균 {average}자"
        )

    if not args.apply:
        print(f"\n{len(sessions)}개 세션. 기록하려면 --apply 를 붙인다.")
        return 0

    args.out.mkdir(parents=True, exist_ok=True)
    for meta in sessions:
        stamp = when(meta.get("started")).split(" ")[0]
        name = f"{stamp}-{meta['session_id'][:12]}.md"
        (args.out / name).write_text(render(meta), encoding="utf-8", newline="\n")
    (args.out / "INDEX.md").write_text(
        render_index(sessions), encoding="utf-8", newline="\n"
    )
    print(f"\n{len(sessions)}개 세션을 {args.out.relative_to(ROOT)} 에 기록했다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
