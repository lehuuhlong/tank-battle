# tank-battle — Agent + skill cho Battle City Online

Agent và skill cho Claude Code để chơi [Battle City Online](http://tank.recoff.cloud) qua HTTP API, chỉ huy 4 xe tăng tới hết trận.
Script viết bằng Python, chỉ dùng thư viện chuẩn. Vòng điều khiển chạy mỗi 0,5 giây: lấy state và bản đồ, rồi gửi một `/plan` cho cả đội.
Có sẵn tìm đường cho xe 2×2, phản xạ (bắn ngay, bắn đón, né đạn), và 8 chiến thuật có thể đổi giữa trận.

```
.claude/agents/bco-commander.md                 subagent chỉ huy trận
.claude/skills/battle-city-online/
  SKILL.md                                      quy trình cho agent
  references/rules.md                           luật, API, vai và chiến thuật
  references/state-schema.json                  ánh xạ các trường của state (điền ở trận đầu)
  scripts/bco.py                                CLI: info, rules, scout, state, probe, analyze, run, watch, plan, order, stop
  scripts/bco_core.py                           HTTP client, bản đồ, tìm đường, đường đạn, chuẩn hoá state
  scripts/bco_brain.py                          tactics, các chiến thuật, runner gửi lệnh
server/                                         server luyện tập tự dựng (xem mục cuối)
  app.py                                        HTTP API giống server thật + web + phòng + bot
  engine.py                                     engine mô phỏng luật game, bản đồ, bot Dễ/Vừa/Khó
  static/index.html                             giao diện web
```

## Cài đặt
Cần **Python 3.9+** và Claude Code.

Có hai cách:
- **Dùng như project:** clone repo rồi mở Claude Code trong thư mục `tank-battle`.
- **Dùng ở mọi thư mục:** chép nội dung `.claude/` vào `~/.claude/` (lệnh thứ hai bên dưới).

```bash
git clone https://github.com/lehuuhlong/tank-battle
```
```powershell
Copy-Item -Recurse -Force .\tank-battle\.claude\* "$HOME\.claude\"
```

Đặt token, rồi mở Claude Code với quyền chạy lệnh được cấp sẵn để agent không phải hỏi giữa trận:
```powershell
$env:BCO_TOKEN = "token-của-bạn"
```
```powershell
claude-launcher-<TeamNo>.exe --allowedTools "Bash(curl:*)" "Bash(python:*)" "Bash(python3:*)" "Bash(py:*)"
```

## Prompt đầu trận
Gõ prompt **trước** khi bấm Sẵn sàng. Agent phải gọi API cho phòng thì nút Sẵn sàng mới bật. Thay `ABCD` bằng mã phòng của bạn.

Token đặt trong biến môi trường `BCO_TOKEN`. Không dán token vào prompt.

### Chọn kiểu prompt
| Bạn viết | Agent chạy | `plan.json` | Đổi vai giữa trận |
|---|---|---|---|
| Chỉ mã phòng | `adaptive`: tự trinh sát bản đồ, tự đổi giai đoạn | không tạo | tự động theo giai đoạn |
| Mã phòng + tên một chiến thuật có sẵn | `--strategy <tên>` | không tạo | đổi chiến thuật qua `control.json` |
| Giao việc từng xe, có điều kiện, hoặc tên chiến thuật kèm yêu cầu riêng | `scripted` | **tạo** | `bco.py role CODE 4=defend` (agent tự làm khi `watch` in `GỢI Ý`) |

### Prompt theo từng chiến thuật
Mỗi prompt dưới đây dùng được ngay; thay `ABCD` bằng mã phòng.

| Chiến thuật | Prompt | Hợp khi |
|---|---|---|
| `adaptive` (mặc định) | `Dùng agent bco-commander chơi phòng ABCD` | không biết đối thủ; tự đổi vai theo giáp, máu nhà, điểm, thời gian |
| `siege` | `Dùng agent bco-commander chơi phòng ABCD, chiến thuật siege` | muốn thắng bằng phá nhà; 3 xe vây đại bàng, bắn lần lượt |
| `rush` | `Dùng agent bco-commander chơi phòng ABCD, chiến thuật rush` | địch thủ yếu; cả đội lao vào bắn đại bàng |
| `hunter` | `Dùng agent bco-commander chơi phòng ABCD, chiến thuật hunter` | muốn thắng bằng điểm hạ xe; mỗi xe săn một xe địch |
| `fortress` | `Dùng agent bco-commander chơi phòng ABCD, chiến thuật fortress` | đang dẫn hoặc địch đánh nhà rất mạnh; giữ chốt quanh nhà |
| `collector` | `Dùng agent bco-commander chơi phòng ABCD, chiến thuật collector` | bản đồ nhiều vật phẩm; nhặt ⭐ trước rồi đánh |
| `balanced` | `Dùng agent bco-commander chơi phòng ABCD, chiến thuật balanced` | chia vai cố định theo số xe |
| `adaptive` + phục kích | `Dùng agent bco-commander chơi phòng ABCD, xe ở nhà phục kích` | đối thủ hay lao vào nhà ta; xe thủ chốt trên đường địch tới (`ambush_home`, đang bật) |
| `scripted` | `Dùng agent bco-commander chơi phòng ABCD: xe 1-2 phá nhà hông phải, xe 3 săn và nhặt đồ, xe 4 giữ nhà; nhà còn 2 máu thì xe 3 về giữ nhà` | bạn muốn tự giao việc từng xe |

Tên chiến thuật kèm yêu cầu riêng cũng được, agent chuyển sang `scripted`:
```
Dùng agent bco-commander chơi phòng ABCD, chiến thuật siege nhưng xe 4 săn xe địch thay vì giữ nhà.
```

### Bật/tắt tính năng ngay trong prompt
Thêm câu vào cuối prompt; agent đặt công tắc cho riêng trận đó (không sửa `tune.jsonc`). Xem công tắc đang bật: `python3 .claude/skills/battle-city-online/scripts/bco.py tune`.

| Câu trong prompt | Công tắc |
|---|---|
| "hit and run" / "đứng bắn, không lùi" | `hit_run=1` (đang bật) / `hit_run=0` |
| "bắn chặn đạn hết" / "chỉ chặn đạn khi bị kẹt" | `block_bullets=2` (đang bật) / `block_bullets=1` |
| "vượt làn theo nhịp nạp đạn" / "cứ đi thẳng, đừng chờ" | `cross_timing=1` (đang bật) / `cross_timing=0` |
| "canh lối ra mọi xe nấp" / "đừng canh lối ra" | `watch=2` / `watch=0` |
| "phá gạch mở đường bắn" / "đừng phá gạch" | `open_lane=3` (đang bật) / `open_lane=1` |
| "2 xe kẹp 1 xe địch" | `crossfire=2` |
| "xe ở nhà phục kích" / "xe ở nhà giữ nhà thường" | `ambush_home=1` (đang bật) / `ambush_home=0` |
| "giữ hông địch hay tới" / "đừng giữ hông" | `scout_guard=1` (đang bật) / `scout_guard=0` |
| "đánh nhà địch qua hông rẻ nhất" / "để xe tự chọn chỗ đánh" | `scout_attack=1` (đang bật) / `scout_attack=0` |
| "đừng tính đua điểm" | `race_close=0` |

Ví dụ:
```
Dùng agent bco-commander chơi phòng ABCD, chiến thuật hunter.
Bắn chặn đạn hết, canh lối ra mọi xe nấp, 2 xe kẹp 1 xe địch.
Chơi tới khi trận kết thúc. Không dừng, không hỏi lại giữa trận.
```

### Prompt mẫu đầy đủ
Mỗi ý trong prompt khớp với một vai hoặc một điều kiện mà skill hiểu, nên agent dịch sang `plan.json` mà không phải đoán.
```
Dùng skill battle-city-online. PHÒNG: ABCD.

Chiến thuật trận này (dịch thành plan.json, chạy scripted):

Đội hình chính (sau khi hết giáp):
- Xe 1: vây đại bàng địch từ hông trái.
- Xe 2: vây đại bàng địch từ hông phải. Xe 1 và Xe 2 bắn lần lượt, cách nhau hơn 5 giây.
- Xe 3: săn xe địch gần nhất, gặp vật phẩm gần đường thì ghé nhặt.
- Xe 4: chốt trước căn cứ mình 3 ô, nòng hướng về phía địch; địch lao về thì ra chặn.

3 phút đầu (đại bàng còn giáp):
- Xe 1, 2, 3 săn xe địch và nhặt vật phẩm, ưu tiên sao. Xe 4 vẫn chốt nhà.
- Xe nào đủ 3 sao thì đi phá căn cứ địch ngay, không chờ hết giáp.

Đổi vai theo tình huống (luật sau ghi đè luật trước):
- Căn cứ mình vừa bị bắn: Xe 4 ra chặn xe đang bắn nhà.
- Căn cứ mình còn 2 máu trở xuống: Xe 3 giữ hông trái, Xe 4 giữ hông phải.
- Xe nào còn 3 mạng trở xuống: về giữ nhà (giữ mạng để thắng khi hoà điểm).
- Đại bàng địch còn 2 máu trở xuống: Xe 3 cũng đi vây, hông nào gần thì đánh hông đó.
- Còn dưới 60 giây đồng hồ game mà đang dẫn điểm: cả 4 xe về giữ nhà.
- Còn dưới 90 giây đồng hồ game mà đang thua điểm: cả 4 xe lao vào bắn căn cứ địch, không cần xếp lượt.

Lưu ý:
- Không bắn vỡ tường quanh căn cứ mình.
- Ưu tiên nhặt sao và xẻng.
- Gặp hàng rào đạn (2 xe địch quay mặt vào nhau) thì không đi xuyên, đánh xe rào từ phía nó không quay nòng.

Chơi tới khi trận kết thúc. Không dừng, không hỏi lại giữa trận. Mỗi vòng in một dòng trạng thái.
```

### Agent dịch thành `plan.json`
Bạn có thể dùng để kiểm tra agent dịch đúng không. File nằm ở `bco-data/<CODE>/plan.json`; sửa giữa trận thì có hiệu lực ngay ở nhịp sau.
```json
{
  "roles": {"1": "siege_left", "2": "siege_right", "3": "hunt+collect", "4": "guard_front:3"},
  "rules": [
    {"when": {"armor": true}, "roles": {"1": "hunt+collect", "2": "hunt+collect", "3": "hunt+collect"}},
    {"when": {"armor": true, "tank_stars_gte": 3}, "roles": {"1": "siege_left", "2": "siege_right", "3": "siege_side"}},
    {"when": {"my_base_hit": true}, "roles": {"4": "defend"}},
    {"when": {"my_base_hp_lte": 2}, "roles": {"3": "guard_left", "4": "guard_right"}},
    {"when": {"tank_lives_lte": 3}, "roles": {"*": "defend"}},
    {"when": {"enemy_base_hp_lte": 2}, "roles": {"3": "siege_side"}},
    {"when": {"time_left_lte": 60, "lead_gte": 1}, "roles": {"*": "defend"}},
    {"when": {"time_left_lte": 90, "lead_lte": -1}, "roles": {"*": "rush"}}
  ]
}
```

### Những phần chạy tự động, không cần ghi vào prompt
Với mọi chiến thuật, runner luôn tự làm:
- **Phản xạ mỗi nhịp 0,5 giây:** bắn ngay khi địch thẳng hàng, bắn đón khi địch sắp cắt ngang làn, né khi bị nhắm mà chưa bắn trả được.
- **Cứu nhà:** xe địch nào có đường đạn tới đại bàng ta thì xe ta gần nhất bắn nó hoặc lao vào chắn làn.
- **Tình huống khó:** tự tránh hàng rào đạn, tự đi vòng khi kẹt đường, phá gạch dưới vật phẩm để nhặt.
- **Hồi sinh của địch:** nhớ điểm hồi sinh từng xe địch, tránh làn bắn ở đó lúc nó sắp hiện ra, bắn canh đúng lúc khiên hồi sinh hết.
- **Hit and run, bắn chặn đạn:** bắn xong dạt ngang khỏi làn địch; đạn bay tới mà không né kịp thì bắn ngược để hai viên triệt tiêu.
- **Vượt làn theo nhịp nạp đạn:** phải băng qua làn xe địch đang chĩa nòng thì dừng sát làn, chờ đạn của nó bay qua / hết đạn rồi mới băng (tên việc `cross_wait`).
- **Trinh sát bản đồ** (`adaptive`): đoán địch tới nhà ta qua hông nào, ta đánh hông nào rẻ nhất; giao vai giữ nhà cho xe gần chốt nhất. Agent báo dòng `trinh sát:` đầu trận.
- **Gợi ý giữa trận:** `watch` in `GỢI Ý: … → <lệnh>` khi nhà mất máu, mất nhiều xe, đua điểm, địch đứng nấp, xe kẹt; agent chạy lệnh đó và báo 1 dòng.

### Chỉnh giữa trận
Bấm **Esc**, gõ chỉ đạo mới, và luôn kết thúc bằng câu "Tiếp tục chơi tới hết trận". Trong lúc bạn gõ, xe vẫn đánh vì vòng điều khiển chạy nền.
```
Địch dồn cả hai hông. Xe 3 giữ hông trái, Xe 4 giữ hông phải, Xe 1 và 2 tiếp tục vây.
Tiếp tục chơi tới hết trận.
```

### Bản ngắn
Khi không muốn tự nghĩ chiến thuật:
```
Dùng skill battle-city-online. PHÒNG: ABCD. Chiến thuật adaptive.
Chơi tới khi trận kết thúc. Không dừng, không hỏi lại giữa trận.
```

## Skill chạy script thế nào
Skill chỉ là file hướng dẫn `SKILL.md`. Khi dùng skill, agent đọc file này rồi chạy các lệnh Python bằng Bash.
Việc đánh (tìm đường, bắn, né) nằm trong `bco.py`; agent chỉ khởi động runner, theo dõi, và đổi chiến thuật khi cần.

Cú pháp chung (trên Linux/macOS dùng `python3`):
```powershell
python .claude/skills/battle-city-online/scripts/bco.py <lệnh> [tham số]
```
Biến môi trường: `BCO_TOKEN` (bắt buộc); `BCO_BASE_URL` (mặc định `http://tank.recoff.cloud/api/v1`) và `BCO_AGENT_MODEL` là tùy chọn.

Các lệnh agent chạy trong một trận, theo thứ tự:
| Bước | Lệnh | Tác dụng |
|---|---|---|
| 1 | `bco.py info ABCD` | Gọi API cho phòng để nút **Sẵn sàng** bật lên; in bạn ở bên `top` hay `bottom` |
| 2 | `bco.py rules ABCD` | Đọc luật trận (một lần) |
| 3 | ghi `bco-data/ABCD/plan.json` | Dịch chiến thuật bằng lời thành vai cho từng xe |
| 4 | `bco.py run ABCD --strategy scripted --detach` | Chạy runner nền: mỗi 0,5 giây lấy state, tính toán, gửi `/plan` |
| 5 | `bco.py watch ABCD --seconds 25 --ensure` (lặp lại) | Theo dõi và tự bật lại runner nếu nó chết; mã thoát 3 = trận kết thúc |

Lệnh phụ:
```powershell
bco.py run ABCD --strategy adaptive --detach        # không có plan.json, để script tự chọn chiến thuật
bco.py run ABCD --plan my_plan.json --detach        # dùng file plan riêng
bco.py plan ABCD 2:stop 2:move:down:4 2:fire:up:3   # ra lệnh tay gấp cho xe 2 (TANK:DO[:DIR[:N]])
bco.py stop ABCD all                                # xoá kế hoạch mọi xe
bco.py analyze bco-data/ABCD/state-latest.json --side bottom   # xem bản đồ và quyết định
bco.py strategies                                   # liệt kê chiến thuật và vai
```
Muốn đổi chiến thuật giữa trận mà không dừng runner, ghi vào `bco-data/ABCD/control.json`, ví dụ `{"strategy":"fortress"}`, `{"pause":true}` hoặc `{"quit":true}`.

Gọi skill trong Claude Code:
```
/battle-city-online ABCD — 2 xe vây hông trái, 1 xe săn, 1 xe giữ nhà
```
Hoặc gọi subagent: `Dùng agent bco-commander chơi phòng ABCD, chiến thuật …`. Agent sẽ tự chạy chuỗi lệnh ở trên.

## Chạy bằng Python, không cần Claude
Tạo phòng trên web (đấu với bot hoặc người), rồi để skill tự đánh bằng một lệnh:
```powershell
python play.py ABCD
```
```powershell
python play.py ABCD --local
```
Lệnh đầu cho server thật, lệnh sau cho server luyện tập ở `localhost:8080`. Khi thấy **"Đã kết nối"** thì bấm **Sẵn sàng** trên web.
Script in diễn biến mỗi 2 giây và kết quả khi hết trận; `Ctrl+C` để dừng.
- Không ghi mã phòng thì tự tìm trận đang `playing`.
- Đổi chiến thuật: `--strategy hunter` (hoặc `siege`, `rush`, `fortress`, `collector`, `balanced`), hoặc `--plan plan.json`.
- Token lấy từ biến môi trường `BCO_TOKEN`; chưa có thì script hỏi một lần và lưu vào `.bco.json` (đã nằm trong `.gitignore`).
- Log trận nằm ở `bco-data/<MÃ PHÒNG>/`.

## Chiến thuật
| Tên | Ý chính |
|---|---|
| `scripted` | Làm theo `plan.json` dịch từ prompt của bạn |
| `adaptive` | Tự đổi vai theo giáp, máu nhà, điểm, thời gian (mặc định) |
| `siege` | Vây đại bàng địch, bắn lần lượt cách nhau hơn 5 giây |
| `rush` | Cả đội lao vào bắn đại bàng |
| `hunter` | Mỗi xe săn một xe địch |
| `fortress` | Giữ chốt quanh nhà |
| `collector` | Ưu tiên nhặt vật phẩm, ⭐ trước |
| `balanced` | Tự xếp vai theo thứ tự xe |

## Định dạng state của server thật
`references/state-schema.json` đã điền theo JSON thật của `GET /state?map=true` (`time_left_s`, `bases_open_in_s`,
`you`/`opponent`, `bases.yours`/`bases.opponent`, `powerups`, `events`…), xem bảng trong `references/rules.md`.
Nếu server đổi định dạng, chạy `bco.py probe <file state>` để xem trường nào không còn khớp.

## Server luyện tập (tự dựng)
Trong giải đấu, phòng luyện tập trên server thật bị đóng. Thư mục `server/` là một bản mô phỏng chạy trên máy bạn: cùng HTTP API
(`/api/v1/matches/...`), cùng luật trong trang hướng dẫn, có bot Dễ/Vừa/Khó, có giao diện web để xem trận. Agent và skill chơi ở đây
không cần sửa gì, chỉ cần đổi địa chỉ API.

**Đây không phải engine chính thức.** Những gì tài liệu không nói rõ (tên trường của state, định dạng phản hồi, tốc độ xe/đạn, 30 bản đồ…)
được làm theo cách hợp lý nhất; xem "Khác biệt có thể có" bên dưới.

### Chạy
Cần Python 3.9+, không cài thêm gì.
```powershell
python server\app.py
```
Mở http://localhost:8080, nhập tên để đăng nhập. Muốn đồng đội trong mạng LAN vào cùng (đấu người với người):
```powershell
python server\app.py --host 0.0.0.0 --port 8080
```
Đồng đội mở `http://<IP máy bạn>:8080`.

### Chơi thử một trận
1. **Tạo phòng**: chọn Bot Dễ/Vừa/Khó, hoặc "Người" rồi đồng đội bấm Join. Muốn test nhanh: chọn **Tua nhanh ×4**, hoặc giảm thời gian trận / giáp.
2. Trong phòng bấm **Cài đặt agent**: copy lệnh đặt biến môi trường (có `BCO_TOKEN` và `BCO_BASE_URL` trỏ về server này) vào terminal sẽ mở Claude Code.
3. Gõ prompt có mã phòng như bình thường. Khi agent gọi API, chấm "agent" sáng xanh → bấm **Sẵn sàng** → trận bắt đầu sau 5 giây.
4. Xem trận trực tiếp; **Nhật ký agent** cho thấy mọi lần agent gọi API. Hết trận có bảng kết quả: số xe hạ, bị hạ, vật phẩm,
   số lần trúng nhà địch, **số lần bắn trúng nhà mình**, và **số giây đứng không việc** của từng xe. Chủ phòng bấm **Đấu lại**.

### Đấu nhanh với bot bằng một lệnh
Không cần Claude, không cần bấm gì trên web. Script tự tạo phòng, chạy runner của skill, bấm Sẵn sàng, in diễn biến và bảng kết quả.
Nếu server luyện tập đang chạy ở cổng 8080 thì dùng luôn (xem được trên web), không thì tự bật một server riêng.
```powershell
python server\quick.py
```
| Muốn | Thêm |
|---|---|
| Bot Dễ / Vừa | `--bot easy` / `--bot medium` (mặc định `hard`) |
| Tốc độ thật / nhanh hơn | `--speed 1` (16 phút) / `--speed 8` (mặc định `4`, khoảng 4 phút) |
| Trận ngắn | `--minutes 3` (giây đồng hồ game) |
| Chiến thuật khác | `--strategy hunter`, hoặc `--plan plan.json` (dùng `scripted`) |
| Nhiều trận + tổng kết | `--games 4 --parallel` |
| Trận dài (phải phá nhà hoặc hết giờ) | `--score 100000` (mặc định mốc 20000: với bot Khó trận thường xong ngay trong giáp) |
| Bản đồ cố định | `--map san-1`, `--map gen-42` |
| Xem trận trên trình duyệt | `--open` (nhập tên bất kỳ để vào) |

Bảng kết quả có số xe hạ / bị hạ, vật phẩm, số lần trúng nhà địch, số lần bắn trúng nhà mình và số giây đứng không việc của từng xe.

### Kiểm tra nhanh: runner tự chơi, không qua Claude
Nếu agent thua bot, chạy thử runner trực tiếp để biết lỗi nằm ở skill hay ở cách agent chạy nó. Tạo phòng với bot,
copy token trong **Cài đặt agent**, rồi trong PowerShell:
```powershell
$env:BCO_TOKEN = "token-của-bạn"; $env:BCO_BASE_URL = "http://localhost:8080/api/v1"
```
```powershell
python .claude\skills\battle-city-online\scripts\bco.py run ABCD --strategy adaptive
```
Bấm **Sẵn sàng** trên web và để runner chơi tới hết trận. Trên máy tôi, runner thắng bot Khó ở cả tốc độ thật lẫn tua nhanh.
Nếu runner tự chơi thì thắng mà chạy qua Claude lại thua, gần như chắc chắn runner không chạy liên tục khi Claude khởi động nó:
lệnh Bash thường của Claude Code bị dừng sau khoảng 2 phút, hoặc Claude tự ra lệnh từng xe thay cho runner. Skill hiện dặn Claude
dùng `bco.py run … --detach` (runner chạy nền độc lập) và `bco.py watch CODE --ensure` (tự khởi động lại nếu runner chết).
Nhớ `git pull` để có bản mới nhất.

### Có gì
- **API:** `GET /matches`, `GET /matches/{code}` (nhận `X-Agent-Model`), `/rules`, `/state?map=true`, `POST /plan` / `/orders` / `/stop`.
  Lệnh sai chỉ từ chối xe đó. Trận chưa bắt đầu trả `409`. Quá 15 lần gọi/giây trả `429`. Sai mã phòng thì báo kèm mã phòng hiện tại.
- **Luật:** xe 2×2; lệnh hai bên áp dụng cùng lúc ở đầu nhịp 0,5 giây; tối đa 5 bước chờ; giáp 3:00 (tường quanh đại bàng là thép, xe 3 sao bắn vỡ);
  chỉ mất máu khi bị bắn từ nửa sân của căn cứ đó; trúng đại bàng địch thì xe bị đưa về nhà; đại bàng bất tử 5 giây; hồi sinh 3 giây có khiên;
  vật phẩm theo cặp đối xứng mỗi 20 giây (⭐ ⛑️ ⛏️ 🛡️, có thể nằm trên gạch); đạn gặp nhau triệt tiêu; đạn trúng gì tính nấy, kể cả nhà mình;
  4 điều kiện thắng và chuỗi xét khi bằng điểm như tài liệu.
- **Bản đồ ASCII** vẽ đè như server thật: `1-4` xe bạn, `O` xe địch, `H` nhà bạn, `T` nhà địch, `P` vật phẩm.
- **Bản đồ:** 2 bản đồ thật (`san-1`, `san-2`) + bản đồ ngẫu nhiên đối xứng 180°.
- **Bot:** Dễ (cả đội giữ nhà, nghĩ 4 giây), Vừa (nửa công nửa thủ, 2 giây), Khó (như Vừa + đánh xe gặp trên đường, chặn mọi xe vào sân nhà,
  nhặt đồ gần đường, nhà còn 2 máu thì rút về thủ, 0,1 giây). Bot ra lệnh qua đúng các lệnh `move` / `move_fire` / `turn` / `fire` / `stop`.
- **Cấu hình phòng** (chủ phòng, trước trận): tua nhanh, thời gian trận, giáp, số xe, số mạng, máu căn cứ, mốc điểm, tốc độ xe/đạn, bản đồ.
  Tài khoản và token lưu ở `server/data/users.json` (đã nằm trong `.gitignore`).

### Đo sức mạnh skill trên server này
Đo bằng runner của skill (`adaptive`) đấu bot, trận đầy đủ 8:00 đồng hồ game (tua nhanh ×4):

| Đối thủ | Thắng | Hạ / bị hạ |
|---|---|---|
| Bot Khó, mốc 20000 điểm | 7/8 | 1,55 |
| Bot Vừa, mốc 20000 điểm | 4/4 | 3,4 |
| Bot Khó, mốc 100000 điểm (phải phá nhà hoặc hết giờ) | 8/8 | 1,33 |

So sánh trên 4 bản đồ cố định (`san-1`, `san-2`, `gen-11`, `gen-22`), mỗi bản đồ 2 trận với bot Khó (mức nhiễu khoảng ±0,2):

| Phiên bản | Thắng | Hạ / bị hạ |
|---|---|---|
| Trước khi có xử lý hồi sinh | 8/8 | 1,73 |
| Có xử lý hồi sinh | 8/8 | 1,79 |
| Như trên, xe ở nhà dùng `ambush` thay `defend` (`--param ambush_home=true`) | 8/8 | 1,58 |
| Có xử lý hồi sinh + giãn nhịp gửi lại kế hoạch (`replan_s`) | 8/8 | 2,05–2,08 |

Cùng 4 bản đồ, mỗi bản đồ 4 trận (16 trận, nhiễu nhỏ hơn):

| Phiên bản | Thắng | Hạ / bị hạ |
|---|---|---|
| Có `replan_s` | 14/16 | 1,63 |
| + giữ chỗ bắn khi còn ở nửa sân ta (`spot_keep_frac`) | 15/16 | 1,64 |
| + chống đấu súng bế tắc từ xa (`duel_shots`) | 15/16 | 1,68 |

Kẹp chéo và đua điểm (16 trận mỗi dòng):

| Chiến thuật | Phiên bản | Thắng | Hạ / bị hạ |
|---|---|---|---|
| `scripted` (1 rush+collect, 2 rush, 3 hunt+collect, 4 hunt) | không kẹp chéo | 16/16 | 1,87 |
| | kẹp chéo xe địch bế tắc (`crossfire=1`, mặc định) | 16/16 | 1,83 |
| | kẹp chéo cả xe địch chỉ đứng yên (`crossfire=2`) | 16/16 | 1,52 |
| `adaptive` | không đua điểm | 16/16 | 1,83 |
| | có đua điểm (`race_close=3000`, mặc định) | 16/16 | 2,01 |

Bắn chặn đạn (16 trận mỗi dòng; mỗi cặp chạy cùng lúc nên so trong cặp):

| Chiến thuật | Không bắn chặn | Chặn khi bị kẹt (`block_bullets=1`, mặc định) | Chặn cả khi né không kịp (`block_bullets=2`) |
|---|---|---|---|
| `scripted` (kế hoạch rush/hunt ở trên) | 1,63 | 1,88 | 1,58–1,68 (so với 1,91–1,94 không chặn) |
| `adaptive` | 1,79 | 1,85 | 1,98 |

Bắn mở làn / canh lối ra (16 trận mỗi ô):

| Chiến thuật | Bản trước | + bắn mở làn (`open_lane=3`, mặc định) | + bắn mở làn + canh lối ra xe đứng yên (`watch=1`) | + canh mọi xe nấp (`watch=2`) |
|---|---|---|---|---|
| `scripted` (kế hoạch rush/hunt) | 1,82 · 1,59 | 1,82 · 1,77 | 1,62 | 1,57 |
| `adaptive` | 1,97 · 1,91 | 1,78 | 1,88 | 1,84 |

Hit-and-run — bắn xong dạt ra khỏi làn trong cùng lệnh (16 trận mỗi ô):

| Chiến thuật | Không hit-and-run | Hit-and-run (`hit_run=1`, mặc định) |
|---|---|---|
| `scripted` (kế hoạch rush/hunt) | 16/16 · 1,55 | 16/16 · **2,01** |
| `adaptive` | 16/16 · 1,87 | 16/16 · **2,10** |
| `hunter` | 16/16 · 1,74 | 16/16 · **2,31** |

Trinh sát bản đồ (`bco.py scout`, `adaptive` tự dùng). Mốc 100000 điểm để trận kéo qua hết giáp (mốc 20000 thì trận xong trong giáp,
lúc chưa có xe giữ nhà); 16 trận mỗi ô:

| Đo | Tắt | Bật |
|---|---|---|
| Xe giữ nhà = xe gần chốt nhất (`scout_assign`), 4 bản đồ trên | 1,82 · nhà mất 1 máu | 1,89 · nhà mất 0 máu |
| Giữ hông địch dồn tới (`home=<hông>` so với `defend`), 4 bản đồ địch dồn một hông (`gen-219`, `gen-251`, `gen-258`, `gen-309`) | 16/16 · 1,60 · nhà mất 5 máu | 15/16 · 1,53 · nhà mất 0 máu |

Hai lượt chạy cùng cấu hình `defend` cho 2,04 và 1,60: giữa các lượt đo, nhiễu tới ±0,4, nên chỉ so trong cùng một cặp chạy cùng lúc.

Runner giữ một kết nối HTTP cho cả trận (keep-alive): mở kết nối TCP + TLS mới cho mỗi lệnh gọi làm một vòng (lấy state + gửi
lệnh) dài hơn nhịp 0,5 s của server thật, log thật cho thấy xe chỉ ra quyết định mỗi ~1 s. `log.jsonl` có thêm `loop.period_ms`
(khoảng cách giữa hai lần ra quyết định, ~500 là bắt kịp mọi nhịp), `loop.state_ms`, `loop.round`. Tắt: `BCO_KEEPALIVE=0`.

Bot Khó ít khi đánh thẳng vào nhà, nên xe phục kích thường đứng không; `ambush` hợp hơn khi đối thủ hay lao vào nhà ta.

Chạy trên server này đã bắt được và sửa các lỗi: tự bắn trúng nhà mình, tự phá tường nhà mình bằng `move_fire`,
lệnh bị từ chối vì hàng chờ bị dồn đôi.

### Khác biệt có thể có so với server thật
API, state, phản hồi `/plan` / `/orders` / `/stop`, thông báo lỗi và trạng thái (`scheduled` / `preparing` / `live` / `finished`)
làm **theo đặc tả và JSON mẫu của server thật**. Các phần còn đoán, chỉnh được trong `server/engine.py` (lớp `Config` và hàm
`state_for`): chi tiết sự kiện `order_failed`, các trường của `bullets[]` ngoài `x`,`y`, tốc độ xe (3 ô/s) và đạn (9 ô/s, 1 sao 13,5 ô/s), cách xe xử lý khi bị xe khác chắn
(chờ 1 giây rồi báo lỗi), hiệu ứng băng, vị trí xuất hiện vật phẩm, giới hạn 15 lần gọi/giây, và 28 bản đồ còn lại.

