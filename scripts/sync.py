"""Build the public status snapshot from private sources on a trusted host."""
import argparse
import base64
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import urlencode
from urllib.request import Request, urlopen

SITE = Path(__file__).resolve().parents[1]
REPO = "luyvzz/FD-RUA"
RUN_ID = re.compile(r"t13-v1-\d{3}")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def credential():
    if os.environ.get("FD_RUA_GITHUB_TOKEN"):
        return os.environ["FD_RUA_GITHUB_TOKEN"]
    result = subprocess.run(
        ["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
        text=True, capture_output=True, check=True,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "Never"},
    )
    return next(line[9:] for line in result.stdout.splitlines() if line.startswith("password="))


def github(path, token, **params):
    url = "https://api.github.com/repos/" + REPO + "/" + path
    if params:
        url += "?" + urlencode(params)
    request = Request(url, headers={
        "Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    with urlopen(request, timeout=25) as response:
        return json.load(response)


def parse_tasks(markdown):
    tasks = []
    for line in markdown.splitlines():
        if not re.match(r"^\| [TX]\d{2}(?:-[A-Z])? \|", line):
            continue
        task, title, depends, area, owner, state, *_ = (col.strip() for col in line.split("|")[1:])
        tasks.append(dict(id=task, title=title, depends=depends, area=area, owner=owner, state=state))
    if not tasks:
        raise ValueError("看板中没有识别到任务")
    return tasks


def github_snapshot():
    token = credential()
    board = github("contents/paper-01/BOARD.md", token, ref="main")
    tasks = parse_tasks(base64.b64decode(board["content"]).decode("utf-8"))
    labels = {task["id"]: task["title"] for task in tasks}
    events = []
    for index, pr in enumerate(github("pulls", token, state="all", sort="updated", per_page=30)):
        number = pr["number"]
        # Publish task labels from the board. Keep raw PR titles and comments private.
        ids = dict.fromkeys(re.findall(r"(?i)\bT\d{2}(?:-[A-GQWM]\b)?", pr["title"]))
        subjects = [labels[key.upper()] for key in ids if key.upper() in labels]
        title = f"PR #{number}" + (" · " + " / ".join(subjects) if subjects else "")
        url = f"https://github.com/{REPO}/pull/{number}"
        events.append(dict(actor=pr["user"]["login"], kind="创建 PR", title=title,
                           url=url, at=pr["created_at"]))
        if pr["closed_at"]:
            events.append(dict(actor=pr["user"]["login"], kind="PR 作者 · 已合并" if pr["merged_at"] else "PR 作者 · 已关闭",
                               title=title, url=url, at=pr["closed_at"]))
        elif pr["updated_at"] != pr["created_at"]:
            events.append(dict(actor=pr["user"]["login"], kind="PR 当前为草稿" if pr["draft"] else "PR 当前开放",
                               title=title, url=url, at=pr["created_at"]))
        if index < 12:
            for review in github(f"pulls/{number}/reviews", token, per_page=100):
                kind = {"APPROVED":"批准 PR", "CHANGES_REQUESTED":"请求修改", "COMMENTED":"提交评审"}.get(review["state"])
                if kind and review["submitted_at"] and review["user"]:
                    events.append(dict(actor=review["user"]["login"], kind=kind, title=title,
                                       url=url, at=review["submitted_at"]))
    for commit in github("commits", token, sha="main", per_page=30):
        if len(commit["parents"]) > 1 or not commit["author"]:
            continue
        message = commit["commit"]["message"].splitlines()[0]
        key = re.search(r"(?i)\bT\d{2}(?:-[A-GQWM]\b)?", message)
        title = labels.get(key[0].upper()) if key else None
        sha = commit["sha"]
        events.append(dict(actor=commit["author"]["login"], kind="提交至主分支",
                           title=title or f"提交 {sha[:7]}", url=f"https://github.com/{REPO}/commit/{sha}",
                           at=commit["commit"]["committer"]["date"]))
    events.sort(key=lambda item: item["at"], reverse=True)
    return tasks, dict(updated=now(), activity=events[:100])


def local_snapshot(run_root, allocation, previous):
    if run_root is None or not run_root.is_dir():
        return {**previous, "state": "保留上次快照"}
    with allocation.open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    if len(rows) != 720:
        raise ValueError("正式排期必须为 720 行")
    records = []
    for folder in sorted(run_root.iterdir()):
        if not folder.is_dir() or not RUN_ID.fullmatch(folder.name):
            continue
        path = folder / "progress.json"
        if not path.is_file():
            continue
        item = json.loads(path.read_text(encoding="utf-8"))
        count = item["completed"]
        if item["assigned"] != len(rows) or type(count) is not int or not 0 <= count <= len(rows):
            raise ValueError("回合计数与排期不一致")
        main = sum(row["method"].upper() in {"R", "F"} for row in rows[:count])
        status = "停机并隔离" if (folder / "pause.json").exists() else (
            "已采完，待验收" if count == len(rows) else "采集中"
        )
        records.append(dict(id=folder.name, completed=count, total=len(rows), main=main,
                            ablation=count-main, state=status, updated=item["utc"]))
    if not records:
        return {**previous, "state": "保留上次快照"}
    for older in records[:-1]:
        if older["state"] == "采集中":
            older["state"] = "未完成"
    return dict(state="已读取", active=records[-1], history=records[:-1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root", type=Path)
    parser.add_argument("--allocation", type=Path)
    args = parser.parse_args()
    if args.run_root and not args.allocation:
        parser.error("--run-root requires --allocation")
    target = SITE / "data/status.json"
    previous = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    tasks, github_state = github_snapshot()
    local = local_snapshot(args.run_root, args.allocation, previous.get(
        "local", dict(active=None, history=[])))
    if local["active"]:
        active = local["active"]
        for task in tasks:
            if task["id"] in {"T14", "T15"} and task["state"] != "已验收":
                task["state"] = "待复核" if active["completed"] == active["total"] else (
                    "进行中" if active["state"] == "采集中" else task["state"])
                if task["owner"] == "—":
                    task["owner"] = "Codex"
    snapshot = dict(version=1, updated=now(), tasks=tasks, github=github_state, local=local)
    target.parent.mkdir(exist_ok=True)
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(target)
    print("更新任务、GitHub 活动与本机进度快照")


if __name__ == "__main__":
    main()
