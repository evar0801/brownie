"""クエストボードの取り込み（runner.add_board_ticket・quest_settle・[W-006]）の試験。トークン0。
使い捨てのリポジトリとボード（NEXTJOB_DIR）を %TEMP% の下に作り、本物の ~/.claude/tools/nextjob.py を読む。

    python tests/test_board.py     # 終了コード 0＝合格、1＝不合格

B1 取れるクエストの絞り込み: 大きさ L・Workspace の外・ブラウニーが2回試した・git 管理外・書くファイルが作業中と重なる・
   合流しないプロジェクトは取らない。取れるのはボードの順
B2 司令塔の1歩: 仕分けの票が尽きたら、クエストを1件だけ取って今夜の票にする。ボードは「ブラウニーの作業中」になる
B3 作業が済んだ票: クエストのブランチ claude/quest-q-<n> に残り、本流は動かない。ボードは確認待ち（review）。
   作業コピーは外れる。作業役への説明は「本流へは入れない」になっている。nextjob.py land で本流へ入れられる
B4 作業が済まなかった票: ボードは未着手に戻り、理由が残る。同じ夜には取り直さず、残り物の再開もしない
B5 夜の締め: 途中で夜が終わったクエストを、ブラウニーの作業中のまま残さない
B6 NIGHT_BOARD=0 なら取らない
"""
import datetime, importlib.util, json, os, shutil, subprocess, sys, tempfile

sys.stdout.reconfigure(encoding="utf-8")
NIGHT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="night_board_")
EVAR = os.path.join(TMP, "evar")
HOME = os.path.join(TMP, "home")
BOARD_DIR = os.path.join(TMP, "nextjobs")
os.makedirs(EVAR)
os.makedirs(os.path.join(HOME, "state"))
os.makedirs(BOARD_DIR)
SCRIPT = os.path.join(TMP, "wt_script.json")
json.dump({}, open(SCRIPT, "w", encoding="utf-8"))
MODE = os.path.join(HOME, "fake_mode.txt")   # done＝1ファイル作って done ／ blocked＝何もせず blocked
NEXTJOB_PY = os.path.join(os.path.expanduser("~"), ".claude", "tools", "nextjob.py")

FAKE = os.path.join(TMP, "fake_claude.py")
open(FAKE, "w", encoding="utf-8").write(r'''
import json, os, sys
args = sys.argv[1:]
sid = args[args.index("--session-id") + 1] if "--session-id" in args else "s"
prompt = sys.stdin.buffer.read().decode("utf-8", "replace")
kind = os.environ.get("NIGHT_KIND", "")
res = "OK"
if kind != "review":
    home = os.environ["NIGHT_HOME"]
    open(os.path.join(home, "last_prompt.txt"), "w", encoding="utf-8").write(prompt)
    mode = open(os.path.join(home, "fake_mode.txt"), encoding="utf-8").read().strip()
    root = os.environ["NIGHT_WORK_ROOT"]
    with open(os.path.join(home, "sessions_started.txt"), "a", encoding="utf-8") as f:
        f.write(os.path.basename(root) + "\n")
    if mode == "done":
        with open(os.path.join(root, "made_" + os.path.basename(root) + ".txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write("made\n")
        st = "STATUS: done\n\n## ひとことで\n偽の作業役がクエストを片付けた\n"
    else:
        st = "STATUS: blocked\n\n## ひとことで\n偽の作業役が止まった\n"
    with open(os.environ["NIGHT_PROGRESS"], "w", encoding="utf-8", newline="\n") as f:
        f.write(st)
    res = mode
print(json.dumps({"type": "result", "is_error": False, "total_cost_usd": 0, "num_turns": 1, "session_id": sid, "result": res}))
''')
os.environ.update(NIGHT_EVAR_ROOT=EVAR, NIGHT_HOME=HOME, NIGHT_JUDGE_INTERVAL_SEC="0", PYTHONUTF8="1", NIGHT_CLAUDE_BIN=FAKE,
                  NIGHT_WT_PY=os.path.join(NIGHT, "tests", "wt_stub.py"), WT_STUB_SCRIPT=SCRIPT, NEXTJOB_DIR=BOARD_DIR,
                  NIGHT_NEXTJOB_PY=NEXTJOB_PY, NIGHT_NO_MERGE_PROJECTS="NoMerge",
                  NIGHT_WATCH_HOME=os.path.join(TMP, "watch_home"), NIGHT_MIN_FREE_PCT="0", NIGHT_MIN_FREE_GB="0",
                  NIGHT_USAGE_PROBE_SEC="0", NIGHT_USAGE_HOLD_PCT="0", NIGHT_USAGE_WARN_PCT="0", NIGHT_STALE_DIRTY_HOURS="0",
                  NIGHT_GATE_TIMEOUT_SEC="120", NIGHT_WT_TIMEOUT_SEC="180", NIGHT_PRECHECK_POLL_SEC="1")
for k in ("NIGHT_SELF_REPO", "NIGHT_MODEL", "NIGHT_LABEL", "NIGHT_BOARD", "NIGHT_BOARD_MAX", "NIGHT_BOARD_SIZES", "NIGHT_BOARD_TRIES",
          "NIGHT_MAX_HOURS", "NIGHT_END_AT", "WT_PROJECT", "WT_WORKTREE", "WT_BRANCH", "WT_BASE"):
    os.environ.pop(k, None)

spec = importlib.util.spec_from_file_location("runner", os.path.join(NIGHT, "runner.py"))
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
runner.GATE_KEY = os.urandom(32)
runner.RUN_ID = "test-run"
runner.NIGHT = "2099-01-01"
runner.toast = lambda *a, **k: None
runner.sleep_watch = lambda sec: None
runner.judge_tick = lambda *x, **k: None
fails = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what, flush=True)
    if not ok:
        fails.append(what)


def sh(args, cwd):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True, encoding="utf-8").stdout


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def make_repo(root):
    write(os.path.join(root, "a.txt"), "1\n")
    write(os.path.join(root, "DECISIONS.md"), "# d\n")
    sh(["git", "init", "-q", "-b", "master"], root)
    sh(["git", "config", "user.name", "t"], root)
    sh(["git", "config", "user.email", "t@example.invalid"], root)
    sh(["git", "add", "."], root)
    sh(["git", "commit", "-q", "-m", "init"], root)
    return root


def job(n, project, size="M", files="", status="open", **kw):
    return dict({"id": f"Q-{n}", "text": f"クエスト{n}の本文。完了の判定: made がある", "files": files, "status": status,
                 "added": "2099-01-01 00:00", "project": project, "size": size, "git": True}, **kw)


def board():
    return {j["id"]: j for j in json.load(open(os.path.join(BOARD_DIR, "board.json"), encoding="utf-8"))["jobs"]}


def tonight():
    return {t["id"]: t for t in runner.read_json(runner.TONIGHT, {"tickets": []})["tickets"]}


def nextjob(*args):
    return subprocess.run([sys.executable, NEXTJOB_PY, *args], capture_output=True, text=True, encoding="utf-8",
                          env=dict(os.environ, PYTHONUTF8="1"))


def started_count():
    p = os.path.join(HOME, "sessions_started.txt")
    return len(open(p, encoding="utf-8").read().split()) if os.path.exists(p) else 0


try:
    a = make_repo(os.path.join(EVAR, "ProjA"))
    nm = make_repo(os.path.join(EVAR, "NoMerge"))
    out = make_repo(os.path.join(TMP, "Outside"))
    nogit = os.path.join(EVAR, "NoGit")
    os.makedirs(nogit)
    head0 = sh(["git", "rev-parse", "HEAD"], a).strip()
    json.dump({"queue": "board", "members": {}, "jobs": [
        job(1, a, "S", "q1.txt"),
        job(2, a, "L"),
        job(3, out),
        job(4, a, brownie_tries=2),
        job(5, nogit),
        job(8, a, "S", "busy.txt", status="taken", by="someone"),
        job(9, a, "S", "busy.txt"),
        job(10, nm),
        job(6, a, "M", "q6.txt"),
    ]}, open(os.path.join(BOARD_DIR, "board.json"), "w", encoding="utf-8"), ensure_ascii=False)

    print("B1 取れるクエストの絞り込み", flush=True)
    got = [j["id"] for j in runner.board_candidates()]
    check(got == ["Q-1", "Q-6"], f"B1 取れるのは Q-1・Q-6 だけ（{got}）")

    print("B2 司令塔の1歩でクエストを取る", flush=True)
    write(MODE, "done")
    st = {"triaged": runner.MAX_TRIAGE_PER_NIGHT, "last_hash": None}
    r = runner.step(st, datetime.datetime.now())
    T, B = tonight(), board()
    check(r is None and list(T) == ["quest-q-1"] and T["quest-q-1"]["status"] == "pending",
          f"B2 1件だけ今夜の票になる（{list(T)}）")
    check(B["Q-1"]["status"] == "taken" and B["Q-1"].get("by") == "brownie" and B["Q-1"].get("brownie_tries") == 1,
          f"B2 ボードはブラウニーの作業中になる（{B['Q-1'].get('status')}・{B['Q-1'].get('by')}・{B['Q-1'].get('brownie_tries')}）")
    check(started_count() == 0, "B2 取るだけではセッションを起こさない")

    print("B3 作業が済んだ票", flush=True)
    runner.step(st, datetime.datetime.now())
    T, B = tonight(), board()
    t = T["quest-q-1"]
    files = sh(["git", "ls-tree", "-r", "--name-only", "claude/quest-q-1"], a).split()
    check((t.get("outcome") or {}).get("kind") == "hold" and (t.get("merge") or {}).get("state") == "quest_review",
          f"B3 票は保留（確認待ち）になる（{t.get('outcome')}・{(t.get('merge') or {}).get('state')}）")
    check(any(f.startswith("made_") for f in files) and sh(["git", "rev-parse", "HEAD"], a).strip() == head0,
          f"B3 成果はクエストのブランチにあり、本流は動かない（{files}）")
    check(B["Q-1"]["status"] == "review" and B["Q-1"].get("branch") == "claude/quest-q-1" and "ブラウニー" in B["Q-1"].get("note", ""),
          f"B3 ボードは確認待ちになり、メモが残る（{B['Q-1'].get('status')}・{B['Q-1'].get('note')}）")
    check(not os.path.isdir(t.get("worktree") or "") and "quest-q-1" not in sh(["git", "worktree", "list"], a),
          "B3 作業コピーは外れる")
    prompt = open(os.path.join(HOME, "last_prompt.txt"), encoding="utf-8").read()
    check("クエストボードの仕事（Q-1）" in prompt and "本流へは入れない" in prompt and "wt.py finish）を通して入れる" not in prompt,
          "B3 作業役への説明は「本流へは入れない」になっている")
    check("nextjob.py\" land board Q-1" in ((t.get("outcome") or {}).get("how") or ""), "B3 朝の報告に、本流へ入れる命令が出る")
    rep = open(runner.write_report(datetime.datetime.now(), None), encoding="utf-8").read()
    check("quest-q-1" in rep and "land board Q-1" in rep, "B3 報告の1枚目に、確認待ちのクエストが出る")
    r_land = nextjob("land", "board", "Q-1")
    landed = "made_" in sh(["git", "ls-tree", "-r", "--name-only", "HEAD"], a)
    check(r_land.returncode == 0 and landed and board()["Q-1"]["status"] == "done",
          f"B3 nextjob.py land で本流へ入れられる（終了コード {r_land.returncode}: {(r_land.stdout + r_land.stderr).strip()[-200:]}）")

    print("B4 作業が済まなかった票", flush=True)
    write(MODE, "blocked")
    for _ in range(4):
        runner.step(st, datetime.datetime.now())
        if (tonight().get("quest-q-6") or {}).get("outcome"):
            break
    T, B = tonight(), board()
    t6 = T.get("quest-q-6") or {}
    check(t6.get("status") == "blocked" and (t6.get("outcome") or {}).get("kind") == "failed",
          f"B4 止まった票は失敗になる（{t6.get('status')}・{t6.get('outcome')}）")
    check(B["Q-6"]["status"] == "open" and not B["Q-6"].get("by") and "ブラウニーが試して戻した" in B["Q-6"].get("note", "")
          and B["Q-6"].get("brownie_tries") == 1,
          f"B4 ボードは未着手に戻り、理由が残る（{B['Q-6'].get('status')}・{B['Q-6'].get('note')}）")
    n = started_count()
    runner.step(st, datetime.datetime.now())
    runner.step(st, datetime.datetime.now())
    check(sorted(tonight()) == ["quest-q-1", "quest-q-6"] and started_count() == n and board()["Q-6"]["status"] == "open",
          f"B4 同じ夜には取り直さず、残り物の再開もしない（{sorted(tonight())}）")

    print("B5 夜の締め", flush=True)
    d = json.load(open(os.path.join(BOARD_DIR, "board.json"), encoding="utf-8"))
    d["jobs"].append(job(11, a, "S", "q11.txt"))
    json.dump(d, open(os.path.join(BOARD_DIR, "board.json"), "w", encoding="utf-8"), ensure_ascii=False)
    check(runner.add_board_ticket() == 1 and board()["Q-11"]["status"] == "taken", "B5 3件目を取る")
    runner.finalize_night("試験の終わり")
    t11 = tonight()["quest-q-11"]
    check(board()["Q-11"]["status"] == "open" and t11.get("quest_settled") and (t11.get("outcome") or {}).get("kind") == "failed",
          f"B5 途中で終わったクエストは未着手に戻る（{board()['Q-11'].get('status')}）")

    print("B6 NIGHT_BOARD=0", flush=True)
    d = json.load(open(os.path.join(BOARD_DIR, "board.json"), encoding="utf-8"))
    d["jobs"].append(job(12, a, "S", "q12.txt"))
    json.dump(d, open(os.path.join(BOARD_DIR, "board.json"), "w", encoding="utf-8"), ensure_ascii=False)
    runner.BOARD_ON = False
    check(runner.add_board_ticket() == 0 and runner.board_candidates() == [] and board()["Q-12"]["status"] == "open",
          "B6 切ってあれば取らない")
    runner.BOARD_ON = True
finally:
    for r in (os.path.join(EVAR, "ProjA"), os.path.join(EVAR, "NoMerge")):
        if os.path.isdir(r):
            runner.git(["worktree", "prune"], r)
    shutil.rmtree(TMP, ignore_errors=True)

print(f"\n不合格: {len(fails)} 件が落ちた" if fails else "\n合格")
sys.exit(1 if fails else 0)
