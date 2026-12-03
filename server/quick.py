#!/usr/bin/env python3
"""Đấu nhanh với bot: một lệnh, không cần Claude, không cần bấm gì trên web.

  python server/quick.py                          # 1 trận với bot Khó, tua nhanh x4, chiến thuật adaptive
  python server/quick.py --bot medium --speed 1   # bot Vừa, tốc độ thật
  python server/quick.py --games 4 --parallel     # 4 trận cùng lúc, in tổng kết
  python server/quick.py --strategy scripted --plan my_plan.json
  python server/quick.py --open                   # mở trình duyệt để xem trận (nhập tên bất kỳ để vào)

Dùng server luyện tập đang chạy ở --url (mặc định http://127.0.0.1:8080) nếu có; không có thì tự bật một server riêng.
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BCO = os.path.join(ROOT, ".claude", "skills", "battle-city-online", "scripts", "bco.py")
SIDE = {"bottom": "agent (vàng)", "top": "bot (xanh)"}

for _s in (sys.stdout, sys.stderr):  # Windows console: print Vietnamese
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def req(base, path, token=None, body=None, timeout=10):
    r = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None,
                               method="POST" if body is not None else "GET",
                               headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + token} if token else {})})
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return json.load(resp)


def server_up(base):
    try:
        urllib.request.urlopen(base + "/web/me", timeout=1.5)
    except urllib.error.HTTPError:
        return True          # 401 = a practice server is answering
    except OSError:
        return False
    return True


def start_embedded_server():
    """Run the practice server inside this process on a free port."""
    sys.path.insert(0, HERE)
    import app  # noqa: E402  (server/app.py)
    app.USERS = app.Users(os.path.join(HERE, "data", "users.json"))
    threading.Thread(target=app.tick_loop, daemon=True).start()
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    srv = app.ThreadingHTTPServer(("127.0.0.1", port), app.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{port}"


def play(a, base, idx, quiet):
    name = f"quick{idx}" if a.games > 1 else "quick"
    tok = req(base, "/web/login", body={"name": name})["token"]
    cfg = {"time_scale": a.speed, "map": a.map}
    if a.score:
        cfg["score_target"] = a.score
    if a.minutes:
        cfg["game_seconds"] = int(a.minutes * 60)
        cfg["armor_game_seconds"] = int(min(180, a.minutes * 60 * 0.375))
    room = req(base, "/web/rooms", tok, {"name": f"Đấu nhanh {idx}", "bot": a.bot, "config": cfg})
    code = room["code"]
    data = a.data or tempfile.mkdtemp(prefix="bco-quick-")
    os.makedirs(data, exist_ok=True)
    env = dict(os.environ, BCO_TOKEN=tok, BCO_BASE_URL=base + "/api/v1", BCO_DATA_DIR=data, BCO_AGENT_MODEL="quick.py")
    cmd = [sys.executable, BCO, "run", code, "--strategy", a.strategy, "--quiet"]
    if a.plan:
        cmd += ["--plan", os.path.abspath(a.plan)]
    for p in a.param:
        cmd += ["--param", p]
    log = open(os.path.join(data, f"runner-{code}.log"), "w", encoding="utf-8")
    runner = subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT)
    if a.open and idx == 1:
        webbrowser.open(f"{base}/#/room/{code}")
    time.sleep(1.5)                                     # runner calls the API first (unlocks "Sẵn sàng")
    req(base, f"/web/rooms/{code}/ready", tok, {"ready": True})
    if not quiet:
        print(f"Phòng {code} · bản đồ {room['map']} · bot {a.bot} · tua ×{a.speed} · chiến thuật {a.strategy}"
              f"\nXem trực tiếp: {base}/#/room/{code}  (nhập tên bất kỳ để vào)\n", flush=True)
    last = 0
    while True:
        v = req(base, f"/web/rooms/{code}/view", tok)
        g = v["game"]
        if g["status"] == "finished":
            break
        if runner.poll() is not None and g["status"] == "live":
            print(f"! [{code}] runner dừng bất ngờ — xem {log.name}", flush=True)
            break
        if not quiet and time.time() - last >= 2 and g["status"] == "live":
            last = time.time()
            k = {s: sum(t["kills"] for t in g["tanks"] if t["side"] == s) for s in ("bottom", "top")}
            t = int(g["time_left"])
            print(f"  {t // 60:02d}:{t % 60:02d}  điểm {g['score']['bottom']:>5}-{g['score']['top']:<5}  "
                  f"nhà {g['base_hp']['bottom']}-{g['base_hp']['top']}  hạ xe {k['bottom']}-{k['top']}"
                  f"{'  GIÁP' if g['armor_left'] > 0 else ''}", flush=True)
        time.sleep(0.5)
    try:
        runner.wait(timeout=10)
    except subprocess.TimeoutExpired:
        runner.kill()
    g = req(base, f"/web/rooms/{code}/view", tok)["game"]
    return code, g


def result_table(code, g):
    won = g["winner"] == "bottom"
    lines = [f"\n=== {code}: {'AGENT THẮNG' if won else 'BOT THẮNG'} — {g['reason']} · điểm {g['score']['bottom']}-{g['score']['top']}"
             f" · nhà {g['base_hp']['bottom']}-{g['base_hp']['top']} · bản đồ {g['map_name']}",
             f"{'Xe':<19}{'Hạ':>4}{'Bị hạ':>7}{'Đồ':>4}{'Trúng nhà địch':>16}{'Bắn nhà mình':>14}{'Đứng không':>12}"]
    for t in sorted(g["tanks"], key=lambda t: (t["side"] != "bottom", t["id"])):
        lines.append(f"{'Xe ' + str(t['id']) + ' ' + SIDE[t['side']]:<19}{t['kills']:>4}{t['deaths']:>7}{t['items']:>4}"
                     f"{t['eagle_hits']:>16}{t['own_eagle_hits']:>14}{t['idle_s']:>11.0f}s")
    return won, "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bot", default="hard", choices=["easy", "medium", "hard"])
    ap.add_argument("--speed", type=float, default=4, help="tua nhanh (1 = như thật, 16 phút/trận; 4 = 4 phút)")
    ap.add_argument("--minutes", type=float, help="độ dài trận theo đồng hồ game (mặc định 8:00)")
    ap.add_argument("--score", type=int, help="mốc điểm thắng (mặc định 20000; 100000 = phải phá nhà hoặc hết giờ)")
    ap.add_argument("--strategy", default="adaptive")
    ap.add_argument("--plan", help="file plan.json (dùng với --strategy scripted)")
    ap.add_argument("--param", action="append", default=[], help="tham số chiến thuật k=v")
    ap.add_argument("--map", default="random", help="random, san-1, san-2, gen, gen-<số>")
    ap.add_argument("--games", type=int, default=1)
    ap.add_argument("--parallel", action="store_true", help="chạy các trận cùng lúc")
    ap.add_argument("--url", default="http://127.0.0.1:8080", help="server luyện tập đang chạy (không có thì tự bật)")
    ap.add_argument("--open", action="store_true", help="mở trình duyệt để xem trận đầu tiên")
    ap.add_argument("--data", help="thư mục lưu log của runner (mặc định thư mục tạm)")
    a = ap.parse_args()
    if a.plan and a.strategy == "adaptive":
        a.strategy = "scripted"

    base = a.url.rstrip("/")
    if server_up(base):
        print(f"Dùng server luyện tập đang chạy: {base}")
    else:
        base = start_embedded_server()
        print(f"Tự bật server luyện tập: {base} (tắt khi script kết thúc)")

    quiet = a.games > 1 and a.parallel
    t0 = time.time()
    if a.games > 1 and a.parallel:
        with ThreadPoolExecutor(a.games) as ex:
            results = list(ex.map(lambda i: play(a, base, i, True), range(1, a.games + 1)))
    else:
        results = [play(a, base, i, quiet) for i in range(1, a.games + 1)]
    wins = 0
    for code, g in results:
        won, table = result_table(code, g)
        wins += won
        print(table)
    if len(results) > 1:
        k = sum(t["kills"] for _, g in results for t in g["tanks"] if t["side"] == "bottom")
        d = sum(t["deaths"] for _, g in results for t in g["tanks"] if t["side"] == "bottom")
        print(f"\n### Tổng: agent thắng {wins}/{len(results)} · hạ/bị hạ {k}/{d} = {k / max(1, d):.2f} · {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
