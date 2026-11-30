#!/usr/bin/env python3
"""Vào một phòng đã tạo trên web và để skill tự đánh (không cần Claude).

  python play.py ABCD                    # phòng ABCD trên server thật (tank.recoff.cloud)
  python play.py ABCD --local            # phòng ABCD trên server luyện tập http://localhost:8080
  python play.py                         # tự tìm trận đang playing
  python play.py ABCD --strategy hunter  # chiến thuật khác (adaptive, siege, rush, hunter, fortress, collector, balanced)
  python play.py ABCD --plan plan.json   # chiến thuật theo plan.json (scripted)

Token: biến môi trường BCO_TOKEN; nếu chưa có thì hỏi một lần và lưu vào .bco.json (không đưa lên git).
Tạo phòng trên web → chạy lệnh này → khi thấy "Đã kết nối" thì bấm Sẵn sàng trên web. Ctrl+C để dừng.
"""
import argparse
import getpass
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
BCO = os.path.join(ROOT, ".claude", "skills", "battle-city-online", "scripts", "bco.py")
CONF = os.path.join(ROOT, ".bco.json")
REAL = "http://tank.recoff.cloud/api/v1"
LOCAL = "http://localhost:8080/api/v1"

for _s in (sys.stdout, sys.stderr):  # Windows console: print Vietnamese
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def load_conf():
    try:
        with open(CONF, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def get_token(base, conf):
    if os.environ.get("BCO_TOKEN"):
        return os.environ["BCO_TOKEN"]
    saved = conf.get("tokens", {}).get(base)
    if saved:
        return saved
    tok = getpass.getpass(f"Token cho {base} (lấy ở nút Cài đặt agent; gõ sẽ không hiện): ").strip()
    if not tok:
        sys.exit("Chưa có token.")
    if input("Lưu token vào .bco.json để lần sau khỏi hỏi? [Y/n] ").strip().lower() in ("", "y", "yes", "c", "co", "có"):
        conf.setdefault("tokens", {})[base] = tok
        with open(CONF, "w", encoding="utf-8") as f:
            json.dump(conf, f, indent=2)
    return tok


def last_record(path):
    """Last JSON line of the runner's log.jsonl (cheap: read the tail only)."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 8192))
            lines = f.read().decode("utf-8", "replace").strip().splitlines()
        return json.loads(lines[-1]) if lines else None
    except (OSError, json.JSONDecodeError, IndexError):
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("code", nargs="?", help="mã phòng 4 ký tự (bỏ trống = trận đang playing)")
    ap.add_argument("--local", action="store_true", help="server luyện tập http://localhost:8080")
    ap.add_argument("--url", help="địa chỉ API khác, vd http://192.168.1.5:8080/api/v1")
    ap.add_argument("--strategy", default="adaptive")
    ap.add_argument("--plan", help="file plan.json (chiến thuật scripted)")
    ap.add_argument("--param", action="append", default=[], help="tham số chiến thuật k=v")
    a = ap.parse_args()

    base = (a.url or (LOCAL if a.local else REAL)).rstrip("/")
    conf = load_conf()
    token = get_token(base, conf)
    data = os.path.join(os.getcwd(), "bco-data")
    env = dict(os.environ, BCO_TOKEN=token, BCO_BASE_URL=base, BCO_DATA_DIR=data,
               BCO_AGENT_MODEL=os.environ.get("BCO_AGENT_MODEL", "play.py"))

    code = (a.code or "").upper()
    if not code:
        out = subprocess.run([sys.executable, BCO, "matches", "--playing"], env=env, capture_output=True, text=True, encoding="utf-8")
        codes = [line.strip() for line in out.stdout.splitlines() if line.strip()]
        if out.returncode or not codes:
            sys.exit("Không thấy trận nào đang playing. Tạo/vào phòng trên web rồi chạy: python play.py <MÃ PHÒNG>"
                     + (f"\n{out.stderr.strip()}" if out.stderr.strip() else ""))
        code = codes[0]

    cmd = [sys.executable, BCO, "run", code, "--strategy", "scripted" if a.plan else a.strategy, "--quiet"]
    if a.plan:
        cmd += ["--plan", os.path.abspath(a.plan)]
    for p in a.param:
        cmd += ["--param", p]
    mdir = os.path.join(data, code)
    os.makedirs(mdir, exist_ok=True)
    logf = open(os.path.join(mdir, "play.log"), "a", encoding="utf-8")
    runner = subprocess.Popen(cmd, env=env, stdout=logf, stderr=subprocess.STDOUT)
    print(f"Đang kết nối phòng {code} ({base}) · chiến thuật {'scripted' if a.plan else a.strategy} ...", flush=True)

    side_shown = waiting_shown = False
    last_print, t_start = 0.0, time.time()
    try:
        while runner.poll() is None:
            time.sleep(0.5)
            side_file = os.path.join(mdir, "side.txt")
            if not side_shown and os.path.exists(side_file):
                side = open(side_file, encoding="utf-8").read().strip()
                print(f"Đã kết nối: bạn ở bên {'DƯỚI (vàng)' if side == 'bottom' else 'TRÊN (xanh)'}. "
                      f"Bấm Sẵn sàng trên web nếu chưa bấm.", flush=True)
                side_shown = True
            log_path = os.path.join(mdir, "log.jsonl")
            fresh = os.path.exists(log_path) and os.path.getmtime(log_path) >= t_start   # ignore a previous match (Đấu lại keeps the code)
            r = last_record(log_path) if fresh else None
            if not r:
                if side_shown and not waiting_shown:
                    print("Chờ trận bắt đầu...", flush=True)
                    waiting_shown = True
                continue
            if time.time() - last_print >= 2:
                last_print = time.time()
                t = r.get("time_left")
                clock = f"{int(t) // 60:02d}:{int(t) % 60:02d}" if isinstance(t, (int, float)) else "--:--"
                jobs = " ".join(f"T{k}:{v.get('job', '').split('|')[-1].split(':')[0][:10]}"
                                for k, v in sorted(r.get("decisions", {}).items()))
                print(f"  {clock}  điểm {r['score'][0]}-{r['score'][1]}  nhà {r['base_hp'][0]}-{r['base_hp'][1]}"
                      f"{'  GIÁP' if r.get('armor') else ''}  {jobs}", flush=True)
    except KeyboardInterrupt:
        print("\nDừng theo yêu cầu (Ctrl+C).")
        with open(os.path.join(mdir, "control.json"), "w", encoding="utf-8") as f:
            json.dump({"quit": True}, f)
        try:
            runner.wait(timeout=5)
        except subprocess.TimeoutExpired:
            runner.terminate()
        return

    try:
        st = json.load(open(os.path.join(mdir, "state-latest.json"), encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        st = {}
    res = st.get("result") or {}
    if res:
        won = res.get("outcome") == "you_won"
        print(f"\n=== {'THẮNG' if won else 'THUA'} · {res.get('reason')} · điểm {res.get('your_score')}-{res.get('opponent_score')}")
    else:
        tail = open(os.path.join(mdir, "play.log"), encoding="utf-8").read().strip().splitlines()[-3:]
        print("\nRunner đã dừng:", *tail, sep="\n  ")
    print(f"Log: {mdir}")


if __name__ == "__main__":
    main()
