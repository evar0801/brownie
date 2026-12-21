"""ログイン切れの見分けと知らせの試験（[W-005]。偽の claude・wt.py のスタブ・手元の HTTP サーバー・トークン0・約1分）。

    python tests/test_auth.py [--only A0,A2]
    終了コード 0＝全項目合格、1＝不合格

A0 見分けと期限の読み取り（runner.auth_broken・auth_days_left）: 2026-10-13 の実物の文を拾う／利用上限・成功を拾わない／期限までの日数
A1 始める前に切れている: 小さな1往復が認証のエラー → 夜を始めず、理由をログに書き、スマホへ1通送る
A2 夜の途中で切れる: 仕分けが認証のエラー → 確かめ直しても切れている → 理由つきで夜を終え（黙って待たない）、報告の停止理由に載り、スマホへ1通送る
A3 1回だけのエラー: 仕分けが認証のエラー → 確かめ直したら通る → 夜を終えず、仕分けをやり直して票を進める
砂場は BrownieProject/sandbox/<日時>_auth_<項目>/。通知は NIGHT_NO_TOAST=1 で出さない。スマホの送り先は手元のサーバーに向ける。
"""
import datetime, http.server, json, os, subprocess, sys, tempfile, threading, time

sys.stdout.reconfigure(encoding="utf-8")
NIGHT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ONLY = set(sys.argv[sys.argv.index("--only") + 1].split(",")) if "--only" in sys.argv else None
REAL = "Failed to authenticate: OAuth session expired and could not be refreshed"
fails = []
_UNIT = tempfile.mkdtemp(prefix="auth_unit_")
os.makedirs(os.path.join(_UNIT, "evar"))
os.environ.update(NIGHT_HOME=os.path.join(_UNIT, "home"), NIGHT_EVAR_ROOT=os.path.join(_UNIT, "evar"),
                  NIGHT_CRED_FILE=os.path.join(_UNIT, "cred.json"), NIGHT_NO_TOAST="1")
os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN", None)


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what, flush=True)
    if not ok:
        fails.append(what)


def on(n):
    return ONLY is None or n in ONLY


def sh(args, cwd):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")


posts = []


class Handler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8", "replace")
        try:
            posts.append(json.loads(body))
        except ValueError:
            posts.append({"raw": body})
        self.send_response(200)
        self.end_headers()

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()


def sandbox(name, items):
    run = os.path.join(NIGHT, "sandbox", f"{datetime.datetime.now():%Y-%m-%d_%H%M%S}_auth_{name}")
    evar, home = os.path.join(run, "evar"), os.path.join(run, "home")
    os.makedirs(os.path.join(home, "state"))
    os.makedirs(evar)
    for c in (["git", "init", "-q", "-b", "master"], ["git", "config", "user.name", "t"], ["git", "config", "user.email", "t@local"]):
        sh(c, evar)
    open(os.path.join(evar, ".gitignore"), "w").write("/*/\n")
    sh(["git", "add", ".gitignore"], evar)
    sh(["git", "commit", "-qm", "root"], evar)
    d = os.path.join(evar, "ProjA")
    os.makedirs(d)
    for rel, body in {"CLAUDE.md": "# 試験\n", "DECISIONS.md": "# DECISIONS\n",
                      "PENDING.md": "# PENDING\n\n" + "".join(f"- [ ] {x}\n" for x in items)}.items():
        open(os.path.join(d, rel), "w", encoding="utf-8", newline="\n").write(body)
    for c in (["git", "init", "-q", "-b", "master"], ["git", "config", "user.name", "t"], ["git", "config", "user.email", "t@local"],
              ["git", "add", "-A"], ["git", "commit", "-qm", "init"]):
        sh(c, d)
    sp = os.path.join(run, "wt_script.json")
    json.dump({}, open(sp, "w", encoding="utf-8"))
    nf = os.path.join(run, "notify.json")
    json.dump({"kind": "ntfy", "url": f"http://127.0.0.1:{srv.server_address[1]}/brownie-test"}, open(nf, "w", encoding="utf-8"))
    return run, evar, home, sp, nf


def night(run, evar, home, sp, nf, usage, wall=90, stop_when="作業票が尽きた"):
    us = os.path.join(run, "usage_script.json")
    json.dump(usage, open(us, "w", encoding="utf-8"))
    env = dict(os.environ, NIGHT_EVAR_ROOT=evar, NIGHT_HOME=home, NIGHT_CLAUDE_BIN=os.path.join(NIGHT, "tests", "fake_claude.py"),
               NIGHT_WT_PY=os.path.join(NIGHT, "tests", "wt_stub.py"), WT_STUB_SCRIPT=sp, WT_STUB_LOG=os.path.join(run, "stub.jsonl"),
               NIGHT_WATCH_HOME=os.path.join(run, "watch_home"), NIGHT_MIN_FREE_PCT="0", NIGHT_MIN_FREE_GB="0",
               NIGHT_JUDGE_INTERVAL_SEC="0", NIGHT_MAX_TRIAGE="1", NIGHT_BUDGET_USD="1000", NIGHT_IDLE_POLL_SEC="2",
               NIGHT_END_AT="", NIGHT_MAX_HOURS="10", FAKE_CLAUDE_SLEEP="0.2", PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
               FAKE_USAGE_SCRIPT=us, NIGHT_USAGE_MARGIN_SEC="1", NIGHT_AUTH_PREFLIGHT="1", NIGHT_NOTIFY_FILE=nf, NIGHT_NO_TOAST="1")
    for k in ("NIGHT_MODEL", "NIGHT_RUNNER", "NIGHT_PROGRESS", "NIGHT_KIND", "NIGHT_SELF_REPO", "NIGHT_LABEL", "NIGHT_RUN_ID", "NIGHT_CRED_FILE",
              "NIGHT_USAGE_WARN_PCT", "NIGHT_USAGE_HOLD_PCT", "NIGHT_USAGE_WEEK_HOLD_PCT", "NIGHT_USAGE_WAIT", "NIGHT_USAGE_PROBE_SEC", "NIGHT_USAGE_RETRY_SEC", "NIGHT_USAGE_PROBE_MODEL"):
        env.pop(k, None)
    state = os.path.join(home, "state")
    del posts[:]
    con = open(os.path.join(run, "console.log"), "w", encoding="utf-8")
    t0 = time.time()
    p = subprocess.Popen([sys.executable, "-u", os.path.join(NIGHT, "runner.py")], env=env, stdout=con, stderr=subprocess.STDOUT)
    hung, stopped = False, False
    read = lambda: open(os.path.join(state, "runner.log"), encoding="utf-8", errors="replace").read() if os.path.exists(os.path.join(state, "runner.log")) else ""
    while p.poll() is None:
        if time.time() - t0 > wall:
            hung = True
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
            break
        time.sleep(0.5)
        if stop_when and not stopped and stop_when in read():
            open(os.path.join(state, "STOP"), "w").close()
            stopped = True
    p.wait()
    con.close()
    rows = [json.loads(l) for l in open(os.path.join(state, "ledger.jsonl"), encoding="utf-8")] if os.path.exists(os.path.join(state, "ledger.jsonl")) else []
    reports, rep = os.path.join(home, "reports"), ""
    for f in sorted(os.listdir(reports)) if os.path.isdir(reports) else []:
        if f.endswith(".md") and "詳細" not in f:
            rep = open(os.path.join(reports, f), encoding="utf-8").read()
    console = open(os.path.join(run, "console.log"), encoding="utf-8", errors="replace").read()
    return {"rows": rows, "log": read(), "console": console, "sec": time.time() - t0, "hung": hung, "stopped": stopped, "report": rep,
            "posts": list(posts)}


OK = {"u": 0.1, "resetsAt": int(time.time()) + 3600}
BAD = {"auth": True, "bare": True}

if on("A0"):
    print("A0 見分けと期限の読み取り", flush=True)
    sys.path.insert(0, NIGHT)
    import runner
    check(runner.auth_broken({"is_error": True, "result": REAL}), "2026-10-13 の実物の文を認証のエラーと見分ける")
    check(runner.auth_broken({"is_error": True, "result": "x", "api_error_status": 401}), "401 を認証のエラーと見分ける")
    check(not runner.auth_broken({"is_error": True, "result": "You've hit your usage limit. Your limit will reset at 5am"}), "利用上限を認証のエラーと取り違えない")
    check(not runner.auth_broken({"is_error": False, "result": REAL}), "成功した結果の本文に同じ文があっても拾わない")
    check(not runner.hit_usage_limit({"is_error": True, "result": REAL}), "実物の文を利用上限と取り違えない")
    check(runner.auth_days_left() is None, "資格情報ファイルが無ければ、期限は「分からない」")
    json.dump({"claudeAiOauth": {"refreshTokenExpiresAt": int((time.time() + 2 * 86400) * 1000)}}, open(os.environ["NIGHT_CRED_FILE"], "w"))
    left = runner.auth_days_left()
    check(left is not None and 1.9 < left < 2.1, f"期限までの日数を読む（{left}）")
    os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = "x"
    check(runner.auth_days_left() is None, "長く持つトークンで動かしているときは、資格情報ファイルの期限を見ない")
    os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN")

if on("A1"):
    print("A1 始める前に切れている", flush=True)
    sb = sandbox("A1", ["argparse の説明を1行足す"])
    open(os.path.join(sb[2], "state", "STOP"), "w").close()  # 前の回の「止める」の残り（本番ではいつもある）。あっても確かめられること
    r = night(*sb, {"by_kind": {"probe": [BAD]}, "default": OK}, wall=40, stop_when=None)
    check(not r["hung"] and r["sec"] < 30, f"すぐ終わった（{r['sec']:.0f}秒）")
    check("ログインが切れているので始めない" in r["log"] and "claude auth login" in r["log"], "理由と直し方をログに書いた")
    check("ブラウニーを開始" not in r["log"] and not any(x.get("kind") == "triage" for x in r["rows"]), "夜を始めていない（仕分けも起こしていない）")
    check(len(r["posts"]) == 1 and "ログイン切れ" in r["posts"][0].get("title", "") and r["posts"][0].get("topic") == "brownie-test",
          f"スマホへ1通送った（{[p.get('title') for p in r['posts']]}）")
    check("Traceback" not in r["log"] + r["console"], "例外が出ていない")

if on("A2"):
    print("A2 夜の途中で切れる", flush=True)
    r = night(*sandbox("A2", ["argparse の説明を1行足す"]), {"by_kind": {"probe": [OK, BAD], "triage": [BAD]}, "default": OK}, wall=60)
    check(not r["hung"] and not r["stopped"], f"黙って待たずに、自分で夜を終えた（{r['sec']:.0f}秒）")
    check("ブラウニーを終了: ログインが切れている" in r["log"], "夜を終える理由がログイン切れ")
    check("停止理由: **ログインが切れている" in r["report"] and "claude auth login" in r["report"], "朝の報告の停止理由に、理由と直し方が載った")
    check(sum(x.get("kind") == "triage" for x in r["rows"]) == 1, "仕分けを繰り返していない")
    check(len(r["posts"]) == 1 and "ログイン切れで止まりました" in r["posts"][0].get("title", ""), f"スマホへ1通送った（{[p.get('title') for p in r['posts']]}）")
    check("Traceback" not in r["log"] + r["console"], "例外が出ていない")

if on("A3"):
    print("A3 1回だけのエラー", flush=True)
    r = night(*sandbox("A3", ["argparse の説明を1行足す"]), {"by_kind": {"triage": [BAD]}, "default": OK}, wall=90)
    check(not r["hung"], f"固まっていない（{r['sec']:.0f}秒）")
    check("確かめ直したら通ったので続ける" in r["log"], "確かめ直して、通ったので続けた")
    check(sum(x.get("kind") == "triage" for x in r["rows"]) == 2, "仕分けをやり直した")
    check(any(x.get("kind") == "work" and x.get("status") == "done" for x in r["rows"]), "票が進んだ")
    check("ブラウニーを終了: 「ブラウニーを止める」が押された" in r["log"], "ログイン切れを理由に夜を終えていない")
    check("Traceback" not in r["log"] + r["console"], "例外が出ていない")

srv.shutdown()
print("合格" if not fails else f"不合格 {len(fails)} 件: " + " ／ ".join(fails), flush=True)
sys.exit(1 if fails else 0)
