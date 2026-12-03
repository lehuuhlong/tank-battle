#!/usr/bin/env python3
"""Battle City Online — CLI cho agent. Dữ liệu trận lưu ở ./bco-data/<CODE>/ (đổi bằng BCO_DATA_DIR).

  bco.py matches [--playing]            danh sách trận
  bco.py info CODE                      thông tin trận + bên top/bottom (gọi sớm để bật nút Sẵn sàng)
  bco.py rules CODE                     luật trận (đọc một lần)
  bco.py state CODE [--summary]         lưu state?map=true
  bco.py probe FILE --side S [--write]  dò tên trường state + thống kê bản đồ
  bco.py analyze FILE --side S [--strategy N]... [--param k=v]   bản đồ + quyết định của chiến thuật
  bco.py strategies                     danh sách chiến thuật + vai
  bco.py scout CODE | --file F          trinh sát bản đồ: địch sẽ đánh nhà ta từ hông nào, ta đánh hông nào (adaptive dùng)
  bco.py run [CODE] [--strategy N | --plan F] ...                 vòng chơi tự động (chạy nền)
  bco.py watch CODE [--seconds 25]      chờ + tóm tắt; mã thoát 3 = trận kết thúc, 4 = runner chết
  bco.py plan CODE 1:stop 1:move:up:4 2:fire:left:3               lệnh tay nhiều xe (TANK:DO[:DIR[:N]])
  bco.py order CODE TANK DO [DIR] [N]   một lệnh gấp
  bco.py stop CODE 1 2 | all            xoá kế hoạch xe
"""
import argparse
import collections
import json
import os
import subprocess
import sys
import time

from bco_core import (SCHEMA_PATH, ApiError, Client, find_map_rows, find_rejections, load_schema,
                      normalize, detect_side, render)
from bco_brain import (ROLE_HELP, STRATEGIES, TUNE, TUNE_FILE, Commander, apply_tune, read_jsonc, decide_all, defense_posts,
                       get_strategy, home_cost, scout, scout_line, summary_line, tune_values)

DATA_DIR = os.environ.get("BCO_DATA_DIR", os.path.join(os.getcwd(), "bco-data"))


# ---------------------------------------------------------------- helpers
def match_dir(code):
    d = os.path.join(DATA_DIR, str(code))
    os.makedirs(d, exist_ok=True)
    return d


def save_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return path


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def dump(obj):
    print(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=2))


def match_list(resp):
    if isinstance(resp, list):
        return resp
    for k in ("matches", "data", "items", "results"):
        if isinstance(resp, dict) and isinstance(resp.get(k), list):
            return resp[k]
    return []


def match_code(m):
    return next((str(m[k]) for k in ("code", "id", "match_code", "slug") if isinstance(m, dict) and m.get(k) is not None), None)


def resolve_code(client, code=None):
    if code and code != "-":
        return code
    playing = [m for m in match_list(client.matches()) if isinstance(m, dict) and m.get("playing")]
    if not playing:
        sys.exit("Không có trận nào playing=true. Truyền mã phòng.")
    return match_code(playing[0])


def side_file(code):
    return os.path.join(DATA_DIR, str(code), "side.txt")


def cached_side(code):
    p = side_file(code)
    return open(p, encoding="utf-8").read().strip() if os.path.exists(p) else None


def fetch_info(client, code):
    """GET /matches/{code} (with X-Agent-Model) → save match.json and side.txt. Returns (info, side)."""
    info = client.match(code)
    save_json(os.path.join(match_dir(code), "match.json"), info)
    side = detect_side(info)
    if side:
        open(side_file(code), "w", encoding="utf-8").write(side)
    return info, side


def parse_params(pairs):
    return {k.strip(): v.strip() for k, _, v in (p.partition("=") for p in pairs or [])}


def parse_step(tok):
    parts = tok.split(":")
    step = {"tank": int(parts[0]) if parts[0].isdigit() else parts[0], "do": parts[1]}
    if len(parts) > 2:
        step["direction"] = parts[2]
    if len(parts) > 3:
        step["count" if parts[1] == "fire" else "cells"] = int(parts[3])
    return step


def print_game(g):
    print(f"side={g.my_side} status={g.status} time_left={g.time_left} armor={g.armor_active} "
          f"score={g.my_score}-{g.enemy_score} base={g.my_base_hp}-{g.enemy_base_hp} map={g.grid.W}x{g.grid.H} items={len(g.items)}")
    for t in g.my_tanks:
        print(f"  ta   T{t.id} ({t.x},{t.y}) dir={t.dir} lives={t.lives} stars={t.stars} busy={t.busy}")
    for t in g.enemy_tanks:
        print(f"  địch T{t.id} ({t.x},{t.y}) dir={t.dir} lives={t.lives} shield={t.shield}")
    for w in g.warnings:
        print("  !", w)


# ---------------------------------------------------------------- commands
def cmd_matches(a):
    for m in match_list(Client().matches()):
        if a.playing and not m.get("playing"):
            continue
        print(match_code(m) if a.playing else (match_code(m), {k: v for k, v in m.items() if k in ("status", "playing", "opponent", "side")}))


def cmd_info(a):
    c = Client(model=a.model)
    code = resolve_code(c, a.code)
    info, side = fetch_info(c, code)
    dump(info)
    print(f"\n# phòng={code} side={side or 'KHÔNG RÕ — đọc JSON và dùng --side'}")


def cmd_rules(a):
    c = Client()
    code = resolve_code(c, a.code)
    rules = c.rules(code)
    save_json(os.path.join(match_dir(code), "rules.json"), rules)
    dump(rules)


def cmd_state(a):
    c = Client()
    code = resolve_code(c, a.code)
    st = c.state(code)
    save_json(os.path.join(match_dir(code), "state-latest.json"), st)
    if a.summary:
        print_game(normalize(st, a.side or cached_side(code)))
    else:
        dump(st)
    print(f"# đã lưu {os.path.join(match_dir(code), 'state-latest.json')}")


def cmd_probe(a):
    state = load_json(a.file)

    def walk(node, path, depth):
        if depth > 6:
            return
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, f"{path}.{k}" if path else k, depth + 1)
        elif isinstance(node, list):
            print(f"{path:45s} list[{len(node)}]")
            if node and not all(isinstance(x, str) for x in node):
                walk(node[0], f"{path}.0", depth + 1)
        else:
            r = repr(node)
            print(f"{path:45s} {r[:60] + ('…' if len(r) > 60 else '')}")

    print("== Các trường trong state ==")
    walk(state, "", 0)
    schema = load_schema()
    g = normalize(state, a.side, schema)
    print("\n== Adapter tìm thấy ==")
    for k, v in sorted(g.found.items()):
        print(f"  {k:14s} ← {v}")
    keys = ("status", "time_left", "armor_left", "my_tanks", "enemy_tanks", "my_base_hp", "enemy_base_hp",
            "my_score", "enemy_score", "events", "items", "map")
    print("\n== Chưa tìm thấy (điền trong references/state-schema.json) ==\n  " + (", ".join(k for k in keys if k not in g.found) or "không có"))
    rows = find_map_rows(state, schema)
    if rows:
        legend = schema.get("legend", {})
        print(f"\n== Bản đồ {len(rows[0])}x{len(rows)} ==")
        for ch, n in collections.Counter("".join(rows)).most_common():
            print(f"  '{ch}': {n:5d} → {legend.get(ch, 'CHƯA CÓ TRONG LEGEND')}")
    print("\n== Kết quả chuẩn hoá ==")
    print_game(g)
    if a.write:
        changed = [k for k, p in g.found.items() if k in schema and schema[k] is None and "[" not in p]
        for k in changed:
            schema[k] = g.found[k]
        save_json(SCHEMA_PATH, schema)
        print(f"\n# đã ghi {changed} vào {SCHEMA_PATH}")


def cmd_analyze(a):
    g = normalize(load_json(a.file), a.side)
    params = parse_params(a.param)
    if not a.no_map:
        ov = {t.pos: str(t.id)[-1] for t in g.my_tanks}
        ov.update({t.pos: "abcdefgh"[(int(t.id) - 1) % 8] if str(t.id).isdigit() else "e" for t in g.enemy_tanks})
        ov.update({g.my_base: "B", g.enemy_base: "X"})
        ov.update({(i.x, i.y): "*" for i in g.items})
        for p in defense_posts(g, {}):
            ov.setdefault(p, "+")
        print(render(g.grid, ov))
        print("1-4 xe ta (ô trên-trái) · a-d xe địch · B nhà ta · X nhà địch · * vật phẩm · + chốt thủ\n")
    print_game(g)
    for name in a.strategy or sorted(STRATEGIES):
        mem = {}
        decisions = decide_all(get_strategy(name, **params), g, mem)
        print(f"\n== {name}{' (phase=' + mem['adaptive_phase'] + ')' if mem.get('adaptive_phase') else ''} ==")
        for tid, d in sorted(decisions.items(), key=lambda kv: str(kv[0])):
            steps = " ; ".join(f"{s['do']} {s.get('direction', '')} {s.get('cells', s.get('count', ''))}".strip() for s in d.steps)
            print(f"  T{tid}: {d.job:45s} {steps or '(giữ nguyên)'}{'  [GẤP]' if d.urgent else ''}")


def scout_json(sc):
    return {k: v for k, v in sc.items() if k not in ("t", "routes")} | {"line": scout_line(sc)}


def cmd_scout(a):
    """Map scout (the same one adaptive uses each match): print it, draw the predicted enemy routes,
    save bco-data/CODE/scout.json."""
    if a.file:
        raw, side = load_json(a.file), a.side
    else:
        c = Client()
        code = resolve_code(c, a.code)
        raw, side = c.state(code), a.side or cached_side(code)
        save_json(os.path.join(match_dir(code), "state-latest.json"), raw)
    g = normalize(raw, side)
    memory = {}
    sc = scout(g, memory)
    ov = {p: "r" for p in sc["routes"]}
    ov.update({t.pos: str(t.id)[-1] for t in g.my_tanks})
    ov.update({e.pos: "e" for e in g.enemy_tanks})
    ov.update({tuple(p): "s" for p in sc["sources"] if tuple(p) not in ov})
    ov.update({g.my_base: "B", g.enemy_base: "X"})
    print(render(g.grid, ov))
    print("1-4 xe ta · e xe địch · s điểm xuất phát của địch · r đường địch dự đoán tới chỗ bắn nhà ta · B nhà ta · X nhà địch\n")
    print(scout_line(sc))
    print("xe gần nhà (đường tới chốt thủ): " + ", ".join(f"T{t.id} {home_cost(g, t, memory, 'defend'):.0f}" for t in sorted(g.alive_tanks(True), key=lambda t: str(t.id))))
    strat = get_strategy("adaptive")
    decisions = decide_all(strat, g, memory)
    print(f"adaptive lúc này (phase={memory.get('adaptive_phase')}): "
          + " | ".join(f"T{k}:{d.job.split('|')[0]}" for k, d in sorted(decisions.items(), key=lambda kv: str(kv[0]))))
    if not a.file:
        print(f"# đã lưu {save_json(os.path.join(match_dir(code), 'scout.json'), scout_json(sc))}")


def cmd_strategies(a):
    for name, cls in sorted(STRATEGIES.items()):
        print(f"■ {name}: {cls.summary}")
        for k, v in cls.params_help.items():
            print(f"    --param {k}=…  {v}")
    print("\nVai (dùng trong plan.json / --param roles=):")
    for k, v in ROLE_HELP.items():
        print(f"  {k:24s} {v}")


def cmd_tune(a):
    """No CODE: print the feature switches (tune.jsonc + overrides). With CODE: change them mid-match
    through control.json (the runner picks the file up on its next cycle)."""
    if not a.code:
        try:
            doc, notes = read_jsonc(TUNE_FILE)
        except (OSError, json.JSONDecodeError):
            doc, notes = {}, {}
        print("Tính năng (tune.jsonc; BCO_TUNE ghi đè). Đổi giữa trận: bco.py tune CODE key=value ...\n")
        for k in doc:
            if k.startswith("_"):
                continue
            print(f"■ {k} = {TUNE.get(k)}")
            for n in notes.get(k, []):
                print(f"    {n}")
        return
    changes = {}
    for kv in a.settings:
        k, _, v = kv.partition("=")
        if k not in TUNE or not _:
            sys.exit(f"tham số lạ hoặc thiếu '=': {kv} (xem: bco.py tune)")
        try:
            changes[k] = json.loads(v)
        except json.JSONDecodeError:
            changes[k] = v
    path = os.path.join(match_dir(a.code), "control.json")
    ctl = load_json(path) if os.path.exists(path) else {}
    ctl["tune"] = {**(ctl.get("tune") or {}), **changes}
    save_json(path, ctl)
    print(f"# đã ghi {path}: tune={ctl['tune']} (runner áp dụng ở nhịp sau)")


OVERRIDE_TAG = "bco.py role"


def cmd_role(a):
    """Change tank roles of a running `scripted` match: keeps one rule at the END of plan.json's rules
    with an empty `when` (always true, evaluated last → wins over the other rules). --reset removes it."""
    path = os.path.join(match_dir(a.code), "plan.json")
    if not os.path.exists(path):
        sys.exit(f"không có {path}: trận này không chạy scripted. Đổi chiến thuật: ghi control.json, vd "
                 f'{{"strategy": "fortress"}}')
    plan = load_json(path)
    rules = [r for r in plan.get("rules", []) if r.get("_from") != OVERRIDE_TAG]
    old = next((r for r in plan.get("rules", []) if r.get("_from") == OVERRIDE_TAG), None)
    roles = {} if a.reset or not old else dict(old.get("roles", {}))
    for kv in a.settings:
        k, sep, v = kv.partition("=")
        if not sep or not v:
            sys.exit(f"cần dạng XE=VAI, vd 4=defend hoặc *=siege: {kv}")
        base = v.removesuffix("+collect").split(":")[0]
        known = {r.split(" ")[0].split("/")[0].split(":")[0] for r in ROLE_HELP} | {"siege_left", "siege_right", "guard_left", "guard_right"}
        if base not in known:
            sys.exit(f"vai lạ: {v} (xem: bco.py strategies)")
        if k == "*":
            roles = {}
        roles[k] = v
    if roles:
        rules.append({"_from": OVERRIDE_TAG, "when": {}, "roles": roles})
    plan["rules"] = rules
    save_json(path, plan)
    print(f"# {path}: vai ép buộc = {roles or 'không (theo kế hoạch gốc)'} (runner áp dụng ở nhịp sau)")


def cmd_plan(a):
    c = Client()
    code = resolve_code(c, a.code)
    steps = json.loads(a.json)["steps"] if a.json else [parse_step(t) for t in a.steps]
    if not steps:
        sys.exit("Chưa có bước nào.")
    try:
        resp = c.plan(code, steps)
    except ApiError as e:
        resp = e.body
        print(f"HTTP {e.status}")
    dump(resp)
    for t, r in find_rejections(resp, [s["tank"] for s in steps]).items():
        print(f"# XE BỊ TỪ CHỐI T{t}: {r} → sửa rồi gửi lại riêng xe này")


def cmd_order(a):
    c = Client()
    code = resolve_code(c, a.code)
    step = {"tank": a.tank, "do": a.do}
    if a.direction:
        step["direction"] = a.direction
    if a.n is not None:
        step["count" if a.do == "fire" else "cells"] = a.n
    try:
        dump(c.order(code, step))
    except ApiError as e:
        print(f"HTTP {e.status}")
        dump(e.body)


def cmd_stop(a):
    c = Client()
    code = resolve_code(c, a.code)
    for t in ([1, 2, 3, 4] if a.tanks == ["all"] else [int(x) for x in a.tanks]):
        dump({t: c.stop(code, t)})


def runner_alive(code, max_age=6.0):
    """The runner rewrites state-latest.json every cycle: a fresh file = the runner is alive
    (works on Windows too, no PID tricks)."""
    p = os.path.join(DATA_DIR, str(code), "state-latest.json")
    return os.path.exists(p) and time.time() - os.path.getmtime(p) < max_age


def launch_detached(code, args):
    """Start `bco.py run CODE args...` as its own background process that keeps running after the
    calling shell / Claude Code command returns. Output goes to bco-data/CODE/runner.log."""
    mdir = match_dir(code)
    save_json(os.path.join(mdir, "runner.args.json"), {"args": args})
    log = open(os.path.join(mdir, "runner.log"), "a", encoding="utf-8")
    log.write(f"\n# ---- start {time.strftime('%H:%M:%S')}: run {code} {' '.join(args)}\n")
    log.flush()
    cmd = [sys.executable, os.path.abspath(__file__), "run", code] + args
    kw = dict(stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=os.getcwd(), env=dict(os.environ, BCO_DATA_DIR=DATA_DIR))
    if os.name == "nt":
        kw["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    proc = subprocess.Popen(cmd, **kw)
    return proc.pid


def cmd_run(a):
    if a.detach:
        client = Client()
        code = resolve_code(client, a.code)
        if runner_alive(code):
            print(f"# runner cho phòng {code} đang chạy rồi (state-latest.json vừa cập nhật). Đổi chiến thuật: sửa control.json / plan.json")
            return
        args = [x for x in sys.argv[2:] if x not in ("--detach", a.code or "")]
        pid = launch_detached(code, args)
        print(f"# runner chạy nền: pid={pid}, phòng={code}. Log: {os.path.join(match_dir(code), 'runner.log')}")
        print(f"# theo dõi: bco.py watch {code} --ensure    · dừng: ghi {{\"quit\": true}} vào control.json")
        return
    client = Client()
    code = resolve_code(client, a.code)
    mdir = match_dir(code)
    side = None
    try:  # always call this first: the room's Ready button unlocks once the agent called the API
        _, side = fetch_info(client, code)
    except ApiError as e:
        print("! GET /matches/{code} lỗi:", e, file=sys.stderr)
    side = a.side or side or cached_side(code)
    if not side:
        sys.exit("Không đoán được bên top/bottom. Chạy lại với --side.")
    if not os.path.exists(os.path.join(mdir, "rules.json")):
        try:
            save_json(os.path.join(mdir, "rules.json"), client.rules(code))
        except ApiError as e:
            print("! không đọc được rules:", e, file=sys.stderr)

    def with_defaults(name, prm):
        return dict(prm, plan=os.path.join(mdir, "plan.json")) if name == "scripted" and "plan" not in prm else prm

    name, params = a.strategy, parse_params(a.param)
    if a.plan:
        name, params["plan"] = "scripted", os.path.abspath(a.plan)
    params = with_defaults(name, params)
    cmd = Commander(client, code, get_strategy(name, **params), dry_run=a.dry_run, refresh_s=a.refresh,
                    log_path=os.path.join(mdir, "log.jsonl"), inline_stop=not a.separate_stop)
    print(f"# phòng={code} side={side} chiến thuật={name} {params} dry_run={a.dry_run}", flush=True)

    control = os.path.join(mdir, "control.json")
    ctl_mtime, paused, errors, waiting_logged = None, False, 0, False
    interval, seen429, last429 = a.interval, 0, -1e9  # adaptive pace: slow down on 429, recover after 10s
    lat_est, tick_est, last_round, margin = None, None, None, a.round_margin   # round sync (see --sync)
    # time limits: --max-wait-minutes before the match goes live, --max-minutes from then on
    deadline = time.time() + a.max_wait_minutes * 60
    live_seen, last_t0, last_scout = False, None, None
    while time.time() < deadline:
        t0 = time.time()
        if os.path.exists(control) and os.path.getmtime(control) != ctl_mtime:  # hot reload
            ctl_mtime = os.path.getmtime(control)
            try:
                ctl = load_json(control)
                if ctl.get("quit"):
                    print("# dừng theo control.json")
                    break
                paused = bool(ctl.get("pause"))
                if isinstance(ctl.get("tune"), dict) and ctl["tune"]:
                    apply_tune(tune_values(ctl["tune"]), "control.json")
                    print(f"# đổi tham số → {ctl['tune']}", flush=True)
                if ctl.get("strategy"):
                    new = with_defaults(ctl["strategy"], {k: str(v) for k, v in ctl.get("params", {}).items()})
                    if (ctl["strategy"], new) != (name, params):
                        name, params = ctl["strategy"], new
                        cmd.strategy = get_strategy(name, **params)
                        for tm in cmd.tanks.values():
                            tm["job"] = None
                        print(f"# đổi chiến thuật → {name} {params}", flush=True)
            except (json.JSONDecodeError, SystemExit) as e:
                print("! control.json lỗi:", e, file=sys.stderr)
        try:
            t_req = time.time()
            raw = client.state(code)
            t_fetch = time.time()
            errors = 0
        except ApiError as e:
            if e.status in (401, 404):  # wrong token / old room code: retrying will not help
                sys.exit(f"Dừng: {e}\n(404 thường kèm mã phòng hiện tại — chạy lại với mã đó)")
            errors += 1
            print("! state lỗi:", e, file=sys.stderr)
            time.sleep(1)
            continue
        except Exception as e:  # network hiccup: keep going
            errors += 1
            print("! state lỗi:", e, file=sys.stderr)
            if errors > 20:
                sys.exit("Quá nhiều lỗi liên tiếp.")
            time.sleep(1)
            continue
        save_json(os.path.join(mdir, "state-latest.json"), raw)
        game = normalize(raw, side)
        if game.finished:
            print(f"# TRẬN KẾT THÚC điểm {game.my_score}-{game.enemy_score} nhà {game.my_base_hp}-{game.enemy_base_hp}", flush=True)
            break
        if game.waiting:
            if a.once:
                print(f"# trận chưa bắt đầu (status={game.status})")
                break
            if not waiting_logged:
                print(f"# chờ trận bắt đầu (status={game.status})... bấm Sẵn sàng trên trang phòng", flush=True)
                waiting_logged = True
            # countdown: poll often so the first orders go out in the first round
            time.sleep(0.3 if str(game.status).lower() in ("preparing", "countdown", "starting") else 1.0)
            continue
        if not live_seen:
            live_seen = True
            deadline = time.time() + a.max_minutes * 60
            print("# trận bắt đầu", flush=True)
        if paused:
            time.sleep(interval)
            continue
        if client.n429 > seen429:
            seen429, last429 = client.n429, time.time()
            interval = min(2.0, interval * 1.5)
            print(f"# 429 — giãn nhịp lên {interval:.2f}s", flush=True)
        elif interval > a.interval and time.time() - last429 > 10:
            interval = max(a.interval, interval / 1.25)
        cmd.loop_stats = {"period_ms": round((t0 - last_t0) * 1000) if last_t0 else None,
                          "state_ms": round((t_fetch - t_req) * 1000), "round": game.round,
                          "keepalive": client.keepalive}
        last_t0 = t0
        report, rejected = cmd.step(game)
        sc = cmd.memory.get("_scout")
        if sc and (sc["home_side"], sc["home_focus"], sc["attack_side"]) != last_scout:
            last_scout = (sc["home_side"], sc["home_focus"], sc["attack_side"])
            save_json(os.path.join(mdir, "scout.json"), scout_json(sc))
            print("# " + scout_line(sc), flush=True)
        if not a.quiet:
            print(summary_line(game, report, rejected, cmd.memory), flush=True)
        if a.once:
            for tid, r in report.items():
                print(f"  T{tid}: {r}")
            break
        # late sync self-check: if our plan landed after the boundary it applies one round later → widen margin
        if cmd.last_applies_round is not None and game.round is not None:
            if cmd.last_applies_round > game.round + 1:
                margin = min(0.3, margin + 0.03)
            else:
                margin = max(a.round_margin, margin - 0.002)
            cmd.last_applies_round = None
        lat = time.time() - t0                             # this cycle: state fetch + decide + plan post
        lat_est = lat if lat_est is None else max(0.8 * lat_est + 0.2 * lat, lat * 0.9)
        if game.next_round_in_s is not None and interval <= a.interval and a.sync != "off":
            boundary = t_fetch + game.next_round_in_s           # when the server applies the next round
            if game.round is not None and last_round is not None and game.round > last_round[0]:
                obs = (boundary - last_round[1]) / (game.round - last_round[0])
                if 0.05 < obs < 2.0:
                    tick_est = obs if tick_est is None else 0.8 * tick_est + 0.2 * obs
            if game.round is not None:
                last_round = (game.round, boundary)
            tick = tick_est or 0.5
            if a.sync == "late":
                # Orders only take effect at a round boundary. Fetch the state as LATE as possible before it
                # (leaving our measured latency + a margin to decide and post), so the plan acts on the
                # freshest positions — same as a bot that "thinks" right before each round.
                lead = lat_est + margin
                wake = boundary
                while wake - lead <= time.time() + 0.01:
                    wake += tick
                wake -= lead
            else:  # "early": just after the round was applied
                wake = t_fetch + game.next_round_in_s + a.round_offset
            time.sleep(min(max(0.01, wake - time.time()), 1.0))
        else:
            time.sleep(max(0.02, interval - (time.time() - t0)))
    else:
        print(f"# hết thời gian chờ ({a.max_wait_minutes:g} phút) mà trận chưa bắt đầu — dừng" if not live_seen
              else f"# hết giới hạn {a.max_minutes:g} phút kể từ khi trận bắt đầu — dừng", flush=True)


def suggestions(code, recs, state):
    """Read the last watch window (log records) + the state and suggest ONE concrete command per issue.
    The agent runs them (SKILL.md §6). Each kind is suggested at most once per 60 s (suggest.json)."""
    r0, r = recs[0], recs[-1]
    strat = r.get("strategy")
    scripted = strat == "scripted"
    role_of = {k: ((v or {}).get("job") or "").split("|")[0].split(":")[-1] for k, v in r["decisions"].items()}
    out = []
    # deaths in the window: a tank present in one record and gone in the next
    died = {"me": 0, "enemy": 0}
    for a_, b_ in zip(recs, recs[1:]):
        died["me"] += len(set(a_["tanks"]) - set(b_["tanks"]))
        died["enemy"] += len(set(a_["enemies"]) - set(b_["enemies"]))
    my_hp0, my_hp = r0["base_hp"][0], r["base_hp"][0]
    home = ((state.get("bases") or {}).get("yours") or {})
    guards = [k for k, v in role_of.items() if v.startswith(("defend", "guard", "ambush"))]
    # 1) our eagle got hit and nobody guards it
    if None not in (my_hp0, my_hp) and my_hp < my_hp0 and not guards:
        if scripted and r["tanks"] and "x" in home:
            near = min(r["tanks"], key=lambda k: abs(r["tanks"][k][0] - home["x"]) + abs(r["tanks"][k][1] - home["y"]))
            out.append(("guard", f"nhà ta mất máu {my_hp0}→{my_hp}, không xe nào giữ nhà → bco.py role {code} {near}=defend"))
        elif not scripted and strat != "adaptive":
            out.append(("guard", f'nhà ta mất máu {my_hp0}→{my_hp} → ghi control.json {{"strategy": "adaptive"}} (tự thêm xe thủ)'))
    # 2) we lose many more tanks than we kill
    if died["me"] >= 3 and died["me"] >= died["enemy"] + 2:
        rushers = [k for k, v in role_of.items() if v.startswith(("rush", "siege", "stage"))] if scripted else []
        if rushers and not (r["armor"] is False and (r["base_hp"][1] or 9) <= 2):
            out.append(("losing", f"mất {died['me']} xe, hạ {died['enemy']} trong {len(recs)} nhịp → bớt lao lên: "
                                  f"bco.py role {code} {rushers[0]}=hunt+collect"))
        elif TUNE["block_bullets"] < 2:
            out.append(("losing", f"mất {died['me']} xe, hạ {died['enemy']} → bắn chặn cả khi né không kịp: bco.py tune {code} block_bullets=2"))
    # 3) score race (scripted plans have no automatic race phases; adaptive does it itself)
    lim, (me, en) = state.get("score_limit"), r["score"]
    if scripted and lim and None not in (me, en) and not r["armor"]:
        if lim - en <= 3000 and me - en <= -1500:
            out.append(("race", f"địch còn thiếu {lim - en} điểm tới mốc, ta kém {en - me} → dồn phá nhà: bco.py role {code} *=siege"))
        elif lim - me <= 3000 and me - en >= 1500 and len(guards) < 2:
            free = [k for k in sorted(r["tanks"]) if k not in guards][:2 - len(guards)]
            if free:
                out.append(("race", f"ta còn thiếu {lim - me} điểm, dẫn {me - en} → giữ an toàn: bco.py role {code} "
                                    + " ".join(f"{k}=defend" for k in free)))
    # 4) an enemy camps in one place the whole window: two hunters from two directions
    hunters = [k for k, v in role_of.items() if v.startswith("hunt")]
    span = (r.get("t") or 0) - (r0.get("t") or 0)
    try:
        cross_now = (load_json(os.path.join(DATA_DIR, str(code), "control.json")).get("tune") or {}).get("crossfire")
    except (OSError, json.JSONDecodeError, AttributeError):
        cross_now = None
    camper = None
    if span >= 12:
        for eid, pos in r["enemies"].items():
            if all(x["enemies"].get(eid) and abs(x["enemies"][eid][0] - pos[0]) + abs(x["enemies"][eid][1] - pos[1]) <= 1 for x in recs):
                camper = (eid, pos)
                break
    if camper and len(hunters) >= 2 and cross_now != 2:
        out.append(("camp", f"xe địch {camper[0]} đứng yên ở {tuple(camper[1])} suốt {span:.0f}s → 2 xe săn kẹp chéo: bco.py tune {code} crossfire=2"))
    elif not camper and cross_now == 2 and span >= 12:
        out.append(("camp", f"hết xe địch đứng yên → trả kẹp chéo về mặc định: bco.py tune {code} crossfire=1"))
    # 5) a tank of ours stuck on a moving job
    for k, p in r["tanks"].items():
        job = (r["decisions"].get(k) or {}).get("job") or ""
        moving = any(w in job for w in ("_go", "hunt:", "item:", "watch_go"))
        if moving and span >= 15 and all(x["tanks"].get(k) and x["tanks"][k][:2] == p[:2] for x in recs):
            out.append((f"stuck{k}", f"xe {k} đứng yên ở {tuple(p[:2])} {span:.0f}s dù đang '{job.split('|')[-1]}' → bco.py plan {code} {k}:stop"))
    # cool-down: the same kind of suggestion at most once per 60 s
    path = os.path.join(DATA_DIR, str(code), "suggest.json")
    try:
        seen = load_json(path)
    except (OSError, json.JSONDecodeError):
        seen = {}
    now, lines = time.time(), []
    for kind, text in out:
        if now - seen.get(kind, 0) >= 60:
            seen[kind] = now
            lines.append(text)
    if lines:
        save_json(path, seen)
    return lines


def cmd_watch(a):
    d = os.path.join(DATA_DIR, a.code)
    log_path, state_path = os.path.join(d, "log.jsonl"), os.path.join(d, "state-latest.json")
    pos = os.path.getsize(log_path) if os.path.exists(log_path) else 0
    recs, alerts, first, t_end = [], [], None, time.time() + a.seconds
    while time.time() < t_end:
        new = []
        if os.path.exists(log_path):
            with open(log_path, encoding="utf-8") as f:
                f.seek(pos)
                for line in f:
                    try:
                        new.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
                pos = f.tell()
        recs += new
        first = first or (recs[0] if recs else None)
        for r in new:
            if first and None not in (r["base_hp"][0], first["base_hp"][0]) and r["base_hp"][0] < first["base_hp"][0]:
                alerts.append(f"NHÀ TA MẤT MÁU: {first['base_hp'][0]}→{r['base_hp'][0]}")
                first = r
            if r.get("rejected"):
                alerts.append(f"bị từ chối: {r['rejected']}")
        if any(x.startswith("NHÀ TA") for x in alerts) or sum(x.startswith("bị từ chối") for x in alerts) >= 3:
            break
        time.sleep(1)

    try:
        state = load_json(state_path)
    except (OSError, json.JSONDecodeError):
        state = {}
    st = str(state.get("status", "")).lower() if isinstance(state, dict) else ""
    finished = st in ("finished", "ended", "over", "done")
    if finished:
        print("TRẬN KẾT THÚC · " + json.dumps({k: state.get(k) for k in ("status", "winner", "result", "reason") if state.get(k) is not None}, ensure_ascii=False))
    if recs:
        r = recs[-1]
        jobs = " | ".join(f"T{k}:{v.get('job', '').split('|')[-1][:28]}" for k, v in sorted(r["decisions"].items()))
        print(f"t={r['time_left']} giáp={'Y' if r['armor'] else 'N'} điểm {r['score'][0]}-{r['score'][1]} nhà {r['base_hp'][0]}-{r['base_hp'][1]} "
              f"{'phase=' + r['phase'] if r.get('phase') else ''} chiến thuật={r['strategy']} · {len(recs)} nhịp/{a.seconds:.0f}s")
        print("  xe ta:", r["tanks"], " địch:", r["enemies"])
        print("  việc:", jobs)
        try:
            print("  " + load_json(os.path.join(d, "scout.json"))["line"])
        except (OSError, json.JSONDecodeError, KeyError):
            pass
        for w in sorted(set(r.get("warnings") or [])):
            print("  ! cảnh báo:", w)
    for x in dict.fromkeys(alerts):
        print("  !", x)
    if recs and not finished:
        for line in suggestions(a.code, recs, state if isinstance(state, dict) else {}):
            print("  GỢI Ý:", line)
    if not finished and not runner_alive(a.code, 8.0):
        args_file = os.path.join(d, "runner.args.json")
        if a.ensure and os.path.exists(args_file):
            pid = launch_detached(a.code, load_json(args_file)["args"])
            print(f"! runner đã dừng — ĐÃ KHỞI ĐỘNG LẠI (pid={pid}). Xem lý do dừng trong {os.path.join(d, 'runner.log')}")
            sys.exit(0)
        print("! runner không chạy (state không được cập nhật). Chạy: bco.py run CODE --detach  (hoặc watch --ensure)")
        sys.exit(4)
    if not finished and not recs:
        print("trận vừa bắt đầu — gọi watch lại" if st in ("live", "playing", "running")
              else f"chờ trận bắt đầu (status={st or '?'}) — người dùng cần bấm Sẵn sàng")
        sys.exit(0)
    sys.exit(3 if finished else 0)


# ---------------------------------------------------------------- argparse
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("matches"); p.add_argument("--playing", action="store_true"); p.set_defaults(fn=cmd_matches)
    p = sub.add_parser("info"); p.add_argument("code", nargs="?"); p.add_argument("--model"); p.set_defaults(fn=cmd_info)
    p = sub.add_parser("rules"); p.add_argument("code", nargs="?"); p.set_defaults(fn=cmd_rules)
    p = sub.add_parser("state"); p.add_argument("code", nargs="?"); p.add_argument("--summary", action="store_true")
    p.add_argument("--side", choices=["top", "bottom"]); p.set_defaults(fn=cmd_state)
    p = sub.add_parser("probe"); p.add_argument("file"); p.add_argument("--side", choices=["top", "bottom"])
    p.add_argument("--write", action="store_true"); p.set_defaults(fn=cmd_probe)
    p = sub.add_parser("analyze"); p.add_argument("file"); p.add_argument("--side", choices=["top", "bottom"])
    p.add_argument("--strategy", action="append"); p.add_argument("--param", action="append", default=[])
    p.add_argument("--no-map", action="store_true"); p.set_defaults(fn=cmd_analyze)
    p = sub.add_parser("strategies"); p.set_defaults(fn=cmd_strategies)
    p = sub.add_parser("scout", help="trinh sát bản đồ (adaptive dùng): hướng địch tới nhà ta, hông nên đánh")
    p.add_argument("code", nargs="?"); p.add_argument("--file"); p.add_argument("--side", choices=["top", "bottom"])
    p.set_defaults(fn=cmd_scout)
    p = sub.add_parser("role", help="đổi vai xe giữa trận (scripted): 4=defend, *=siege, --reset")
    p.add_argument("code"); p.add_argument("settings", nargs="*"); p.add_argument("--reset", action="store_true")
    p.set_defaults(fn=cmd_role)
    p = sub.add_parser("tune", help="xem / đổi các công tắc tính năng (tune.jsonc)"); p.add_argument("code", nargs="?")
    p.add_argument("settings", nargs="*", help="key=value"); p.set_defaults(fn=cmd_tune)
    p = sub.add_parser("plan"); p.add_argument("code"); p.add_argument("steps", nargs="*"); p.add_argument("--json")
    p.set_defaults(fn=cmd_plan)
    p = sub.add_parser("order"); p.add_argument("code"); p.add_argument("tank", type=int)
    p.add_argument("do", choices=["move", "move_fire", "turn", "fire", "stop"])
    p.add_argument("direction", nargs="?", choices=["up", "right", "down", "left"]); p.add_argument("n", nargs="?", type=int)
    p.set_defaults(fn=cmd_order)
    p = sub.add_parser("stop"); p.add_argument("code"); p.add_argument("tanks", nargs="+"); p.set_defaults(fn=cmd_stop)
    p = sub.add_parser("run"); p.add_argument("code", nargs="?")
    p.add_argument("--strategy", default="adaptive"); p.add_argument("--plan", help="file plan.json → chiến thuật scripted")
    p.add_argument("--param", action="append", default=[]); p.add_argument("--side", choices=["top", "bottom"])
    p.add_argument("--interval", type=float, default=0.5, help="giây/nhịp (server 0,5s); tự giãn khi gặp 429"); p.add_argument("--refresh", type=float, default=4.0)
    p.add_argument("--dry-run", action="store_true"); p.add_argument("--once", action="store_true")
    p.add_argument("--round-offset", type=float, default=0.06, help="(--sync early) ngủ tới sau nhịp server bao nhiêu giây");
    p.add_argument("--sync", choices=["late", "early", "off"], default="late",
                   help="late = lấy state ngay TRƯỚC nhịp lệnh (dữ liệu mới nhất khi lệnh có hiệu lực, mặc định)");
    p.add_argument("--round-margin", type=float, default=0.05, help="(--sync late) chừa thêm bao nhiêu giây ngoài độ trễ đo được");
    p.add_argument("--max-minutes", type=float, default=40, help="tối đa bao nhiêu phút kể từ khi trận bắt đầu")
    p.add_argument("--max-wait-minutes", type=float, default=240, help="chờ trận bắt đầu tối đa bao nhiêu phút"); p.add_argument("--quiet", action="store_true")
    p.add_argument("--separate-stop", action="store_true", help="gọi POST /stop riêng thay vì đặt stop đầu /plan")
    p.add_argument("--detach", action="store_true", help="chạy runner thành tiến trình nền độc lập rồi trả về ngay (khuyên dùng)")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("watch"); p.add_argument("code"); p.add_argument("--seconds", type=float, default=25)
    p.add_argument("--ensure", action="store_true", help="runner chết mà trận chưa xong → tự khởi động lại (tham số cũ)")
    p.set_defaults(fn=cmd_watch)

    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
