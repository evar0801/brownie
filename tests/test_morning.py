"""朝の守りと7日枠のペース（[W-007]）の試験。トークン0。偽の claude と使用率の記録（state/usage.json）を %TEMP% の下に作る。

    python tests/test_morning.py     # 終了コード 0＝合格、1＝不合格

M1 起きる時刻の読み方: NIGHT_WAKE_AT が優先・wake_at.txt・0 で切る・読めない値は既定の 07:00（守りを黙って外さない）
M2 起きる時刻の決め方: 起動の後の最初のその時刻
M3 締め切り: 記録が無い＝起きる5時間前 ／ 今の5時間枠が起きる時刻までに戻る＝その枠の終わりまで（5時間前より早ければ5時間前）
   ／ 今の枠が起きる時刻より後に戻る＝5時間前
M4 締め切りの30分前からは夜を終える。セッションの時間切れの上限は締め切り
M5 司令塔の1歩: 締め切りを過ぎたら、セッションを起こさずに朝の守りを理由に夜を終える。守りの外なら今までどおり票が走る
P1 7日枠の線: 週の経過の割合どおり。追いつく時刻・傾き 0 で見ない
P2 新しい票の判定: 線以上なら止める（7日枠・線つき）。走り終えた票の評価役（follow）は止めない。NIGHT_WEEK_PACE=0 なら見ない
P3 司令塔の1歩: 線を超えている間は、セッションを起こさずに待つ（待った記録が台帳に残る）
"""
import datetime, importlib.util, json, os, shutil, subprocess, sys, tempfile, time

sys.stdout.reconfigure(encoding="utf-8")
NIGHT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="night_morning_")
EVAR = os.path.join(TMP, "evar")
HOME = os.path.join(TMP, "home")
os.makedirs(EVAR)
os.makedirs(os.path.join(HOME, "state"))
SCRIPT = os.path.join(TMP, "wt_script.json")
json.dump({}, open(SCRIPT, "w", encoding="utf-8"))
STARTED = os.path.join(HOME, "sessions_started.txt")

FAKE = os.path.join(TMP, "fake_claude.py")
open(FAKE, "w", encoding="utf-8").write(r'''
import json, os, sys
args = sys.argv[1:]
sid = args[args.index("--session-id") + 1] if "--session-id" in args else "s"
sys.stdin.buffer.read()
kind = os.environ.get("NIGHT_KIND", "")
res = "OK"
if kind not in ("review", "probe"):
    root = os.environ["NIGHT_WORK_ROOT"]
    with open(os.path.join(os.environ["NIGHT_HOME"], "sessions_started.txt"), "a", encoding="utf-8") as f:
        f.write(kind + "\n")
    with open(os.path.join(root, "made.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("made\n")
    with open(os.environ["NIGHT_PROGRESS"], "w", encoding="utf-8", newline="\n") as f:
        f.write("STATUS: done\n\n## ひとことで\n偽の作業役\n")
    res = "done"
print(json.dumps({"type": "result", "is_error": False, "total_cost_usd": 0, "num_turns": 1, "session_id": sid, "result": res}))
''')
os.environ.update(NIGHT_EVAR_ROOT=EVAR, NIGHT_HOME=HOME, NIGHT_JUDGE_INTERVAL_SEC="0", PYTHONUTF8="1", NIGHT_CLAUDE_BIN=FAKE,
                  NIGHT_WT_PY=os.path.join(NIGHT, "tests", "wt_stub.py"), WT_STUB_SCRIPT=SCRIPT, NIGHT_BOARD="0",
                  NIGHT_WATCH_HOME=os.path.join(TMP, "watch_home"), NIGHT_MIN_FREE_PCT="0", NIGHT_MIN_FREE_GB="0",
                  NIGHT_USAGE_PROBE_SEC="0", NIGHT_USAGE_WARN_PCT="0", NIGHT_STALE_DIRTY_HOURS="0",
                  NIGHT_GATE_TIMEOUT_SEC="120", NIGHT_WT_TIMEOUT_SEC="180")
for k in ("NIGHT_SELF_REPO", "NIGHT_MODEL", "NIGHT_LABEL", "NIGHT_WAKE_AT", "NIGHT_WEEK_PACE", "NIGHT_MORNING_MIN_SEC",
          "NIGHT_USAGE_HOLD_PCT", "NIGHT_USAGE_WEEK_HOLD_PCT", "NIGHT_MAX_HOURS", "NIGHT_END_AT",
          "WT_PROJECT", "WT_WORKTREE", "WT_BRANCH", "WT_BASE"):
    os.environ.pop(k, None)

spec = importlib.util.spec_from_file_location("runner", os.path.join(NIGHT, "runner.py"))
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
uw = runner.usage_window
runner.GATE_KEY = os.urandom(32)
runner.RUN_ID = "test-run"
runner.NIGHT = "2099-01-01"
runner.toast = lambda *a, **k: None
waits = []
runner.sleep_watch = lambda sec: waits.append(sec)
runner.judge_tick = lambda *x, **k: None
fails = []
H = 3600


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what, flush=True)
    if not ok:
        fails.append(what)


def sh(args, cwd):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True, encoding="utf-8").stdout


def usage(five=None, week=None):
    """five / week = (utilization 0〜1, resetsAt)。None はその窓の記録なし"""
    wins = {}
    if five:
        wins["five_hour"] = {"utilization": five[0], "resetsAt": five[1]}
    if week:
        wins["seven_day"] = {"utilization": week[0], "resetsAt": week[1]}
    runner.write_json(runner.USAGE_FILE, {"at": time.time(), "status": "allowed", "windows": wins})


def started():
    return open(STARTED, encoding="utf-8").read().split() if os.path.exists(STARTED) else []


def make_repo(root):
    os.makedirs(root)
    open(os.path.join(root, "a.txt"), "w").write("1\n")
    sh(["git", "init", "-q", "-b", "master"], root)
    sh(["git", "config", "user.name", "t"], root)
    sh(["git", "config", "user.email", "t@example.invalid"], root)
    sh(["git", "add", "."], root)
    sh(["git", "commit", "-q", "-m", "init"], root)
    return root


def put_ticket(root, tid):
    runner.write_json(runner.TONIGHT, {"night": runner.night_date(), "skipped": [], "tickets": [
        {"id": tid, "title": tid, "kind": "run", "effort": "low", "priority": 1, "project_dir": root, "files": [os.path.join(root, "made.txt")],
         "source": os.path.join(root, "PENDING.md") + ":1", "goal": "g", "done_check": "d", "status": "pending", "sessions": 0}]})


try:
    print("M1 起きる時刻の読み方", flush=True)
    check(runner.wake_clock() == (7, 0), "M1 何も無ければ 07:00")
    open(runner.WAKE_FILE, "w").write("6:30\n")
    check(runner.wake_clock() == (6, 30), "M1 wake_at.txt を読む")
    os.environ["NIGHT_WAKE_AT"] = "8:15"
    check(runner.wake_clock() == (8, 15), "M1 NIGHT_WAKE_AT が優先")
    os.environ["NIGHT_WAKE_AT"] = "0"
    check(runner.wake_clock() is None, "M1 0 で切る")
    os.environ["NIGHT_WAKE_AT"] = "25:99"
    check(runner.wake_clock() == (7, 0), "M1 読めない値は既定の 07:00")
    os.environ.pop("NIGHT_WAKE_AT")
    os.remove(runner.WAKE_FILE)

    print("M2 起きる時刻の決め方", flush=True)
    d = datetime.datetime(2099, 1, 1, 23, 0)
    check(runner.compute_wake(d) == datetime.datetime(2099, 1, 2, 7, 0).timestamp(), "M2 23:00 に始めたら翌朝 07:00")
    d = datetime.datetime(2099, 1, 2, 3, 0)
    check(runner.compute_wake(d) == datetime.datetime(2099, 1, 2, 7, 0).timestamp(), "M2 03:00 に始めたら同じ朝の 07:00")

    print("M3 締め切り", flush=True)
    now = time.time()
    runner.WAKE_TS = now + 10 * H
    quiet = runner.WAKE_TS - 5 * H
    usage()
    check(runner.morning_cap() == quiet, "M3 5時間枠の記録が無い＝起きる5時間前")
    usage(five=(0.3, now + 2 * H))
    check(runner.morning_cap() == quiet, "M3 今の枠が5時間前より早く戻る＝5時間前（そこまでは新しい枠を始めてよい）")
    runner.WAKE_TS = now + 4 * H
    quiet = runner.WAKE_TS - 5 * H
    usage(five=(0.3, now + 2 * H))
    check(abs(runner.morning_cap() - (now + 2 * H - runner.USAGE_MARGIN_SEC)) < 1, "M3 今の枠が起きる時刻までに戻る＝その枠の終わりまで")
    usage(five=(0.3, now + 4.5 * H))
    check(runner.morning_cap() == quiet, "M3 今の枠が起きる時刻より後に戻る＝5時間前（もう過ぎている）")

    print("M4 夜を終える判定とセッションの上限", flush=True)
    usage(five=(0.3, now + 2 * H))
    check(not runner.morning_closed() and not runner.night_over(), "M4 締め切りまで2時間あれば続ける")
    check(abs(runner.session_end_cap() - (now + 2 * H - runner.USAGE_MARGIN_SEC)) < 1, "M4 セッションの時間切れの上限は締め切り")
    usage(five=(0.3, now + 20 * 60))
    check(runner.morning_closed() and runner.night_over(), "M4 締め切りまで30分を切ったら夜を終える")
    runner.WAKE_TS = None
    check(runner.morning_cap() is None and not runner.morning_closed() and runner.session_end_cap() is None, "M4 守りが無ければ何もしない")

    print("M5 司令塔の1歩", flush=True)
    a = make_repo(os.path.join(EVAR, "ProjA"))
    put_ticket(a, "t-m")
    usage()
    runner.WAKE_TS = time.time() + 3 * H        # 起きる5時間前はもう過ぎている・今の枠は無い
    st = {"triaged": 99, "last_hash": None}
    r = runner.step(st, datetime.datetime.now())
    check(r is not None and "朝に5時間枠を残すため" in r and started() == [], f"M5 締め切りを過ぎたら、セッションを起こさずに夜を終える（{r}）")
    runner.WAKE_TS = time.time() + 12 * H
    r = runner.step(st, datetime.datetime.now())
    check(r is None and started() == ["run"], f"M5 守りの外なら今までどおり票が走る（{started()}）")

    print("P1 7日枠の線", flush=True)
    now = time.time()
    reset = now + 5 * 86400                     # 7日のうち2日が過ぎた＝線は約28.6%
    pc = uw.week_pace({"windows": {"seven_day": {"utilization": 0.20, "resetsAt": reset}}}, now)
    check(abs(pc["line"] - 200 / 7) < 0.01 and abs(pc["pct"] - 20) < 1e-9, f"P1 線は週の経過の割合どおり（{pc['line']:.2f}%）")
    pc = uw.week_pace({"windows": {"seven_day": {"utilization": 0.40, "resetsAt": reset}}}, now)
    check(abs(pc["until"] - (reset - 7 * 86400 + 0.4 * 7 * 86400)) < 1, "P1 線が使用率に追いつく時刻")
    check(uw.week_pace({"windows": {"seven_day": {"utilization": 0.4, "resetsAt": reset}}}, now, 0) is None and uw.week_pace({}, now) is None,
          "P1 傾き 0・記録なしは見ない")
    fresh = now + 7 * 86400 - 3600              # 7日枠が戻って1時間＝線は約0.6%
    usage(week=(0.01, fresh))
    check(runner.usage_over() is None, "P1 週の始まりは下限（5%）までは使える（線がほぼ 0% でも一切動けなくはならない）")
    usage(week=(0.06, fresh))
    check((runner.usage_over() or {}).get("pace") == 5, "P1 下限を超えたら止める")

    print("P2 新しい票の判定", flush=True)
    usage(week=(0.20, reset))
    check(runner.usage_over() is None, "P2 線より下なら止めない")
    usage(week=(0.40, reset))
    v = runner.usage_over()
    check(v and v["window"] == "seven_day" and v["pct"] == 40 and v["pace"] == 29, f"P2 線以上なら止める（{v}）")
    check(runner.usage_over(follow=True) is None, "P2 走り終えた票の評価役・解消役は止めない")
    runner.WEEK_PACE = 0
    check(runner.usage_over() is None, "P2 NIGHT_WEEK_PACE=0 なら見ない")
    runner.WEEK_PACE = 1.0

    print("P3 司令塔の1歩", flush=True)
    put_ticket(a, "t-p")
    n = len(started())
    w0 = len(waits)
    r = runner.step(st, datetime.datetime.now())
    holds = [x for x in runner.ledger_rows() if x.get("kind") == "usage_hold" and x.get("window") == "seven_day"]
    check(r is None and len(started()) == n and len(waits) == w0 + 1 and holds, f"P3 線を超えている間は、セッションを起こさずに待つ（待ち {waits[w0:]}）")
    log_text = runner.read_text(os.path.join(runner.STATE, "runner.log"))
    check("週の経過の線 29%" in log_text, "P3 待つ理由に線が出る")
finally:
    p = os.path.join(EVAR, "ProjA")
    if os.path.isdir(p):
        runner.git(["worktree", "prune"], p)
    shutil.rmtree(TMP, ignore_errors=True)

print(f"\n不合格: {len(fails)} 件が落ちた" if fails else "\n合格")
sys.exit(1 if fails else 0)
