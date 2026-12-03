---
name: battle-city-online
description: Chơi Battle City Online (tank.recoff.cloud) qua HTTP API tới khi trận kết thúc — chỉ huy 4 xe tăng bằng script Python có tìm đường, bắn thẳng hàng, nhiều chiến thuật (adaptive, siege, rush, hunter, fortress, collector, balanced, scripted theo prompt), đổi chiến thuật giữa trận. Dùng khi người dùng nói "chơi tank", "battle city", "BCO", "xe tăng", đưa mã phòng 4 ký tự kèm chiến thuật, hoặc muốn phân tích chiến thuật cho game này.
---

# Battle City Online — chỉ huy đội xe tăng

Bạn chỉ huy 4 xe tăng. Mục tiêu: **thắng trận**, bằng một trong bốn cách: phá 5 máu đại bàng địch, đạt 20000 điểm trước, làm địch hết mạng, hoặc hơn điểm khi hết giờ.
Việc điều khiển từng nhịp do `bco.py run` lo: chạy nền, mỗi 0,5 giây làm một lượt gồm lấy state + bản đồ, tính quyết định (khoảng 40 ms),
rồi gửi một `/plan`. Nhịp tự giãn ra khi gặp `429`. Mỗi nhịp, các xe phản xạ trước khi làm việc của vai: bắn ngay khi địch thẳng hàng,
bắn đón khi địch sắp cắt ngang làn, né khi bị nhắm mà chưa bắn trả được. Việc của bạn:
- chuẩn bị trước trận;
- dịch chiến thuật của người dùng thành kế hoạch;
- **giám sát tới hết trận** và chỉnh khi cần.

Luật, API và chi tiết các vai/chiến thuật: `references/rules.md`.

Lệnh dùng trong file này: `SK=~/.claude/skills/battle-city-online/scripts` (hoặc `.claude/skills/battle-city-online/scripts` trong project).
Gọi bằng `python "$SK/bco.py" <lệnh>`; trên Linux/macOS dùng `python3`. Chỉ cần Python 3.9+, không phải cài thêm gì.
Dữ liệu từng trận nằm trong `./bco-data/<CODE>/`: match.json, rules.json, state-latest.json, plan.json, control.json, log.jsonl.

## 1. Hợp đồng vòng lặp
- **Chơi tới khi trận kết thúc**, tức là khi `bco.py watch` in `TRẬN KẾT THÚC` (mã thoát 3). Không dừng giữa chừng, **không hỏi lại người dùng giữa trận**.
- Mỗi vòng giám sát chỉ nghĩ 1-2 câu và in **một dòng**: thời gian · điểm · máu nhà · chiến thuật · việc đáng chú ý.
- Khi người dùng bấm Esc và gõ chỉ đạo mới: sửa kế hoạch (mục 6), rồi **tiếp tục giám sát** tới hết trận. Trong lúc đó runner vẫn chạy nền nên xe vẫn đánh.
- Chỉ dừng sớm khi: thiếu token hoặc gặp 401 lặp lại, phòng không tồn tại, hoặc người dùng bảo dừng.

## 2. Kết nối
- Token nằm trong `BCO_TOKEN` (gửi qua header `Authorization: Bearer`). **Không bao giờ in token** hay ghi nó ra file.
  Thiếu token thì báo người dùng đặt `$env:BCO_TOKEN="..."` (PowerShell) hoặc `export BCO_TOKEN=...`, rồi mở lại Claude Code.
- Đặt `BCO_AGENT_MODEL` bằng tên model bạn đang chạy; giá trị này được gửi trong header `X-Agent-Model`.
- API mặc định là `http://tank.recoff.cloud/api/v1` (đổi bằng `BCO_BASE_URL`).
- Mã phòng là 4 ký tự trong prompt. Không có mã thì chạy `bco.py matches --playing`.

## 3. Chuẩn bị trước trận
1. `bco.py info CODE` — **gọi ngay**, vì nút Sẵn sàng của người dùng chỉ bật khi agent đã gọi API cho phòng.
   Lệnh này in ra bạn ở bên `top` hay `bottom`. Không đoán được thì đọc `bco-data/CODE/match.json` và dùng `--side` ở các bước sau.
2. `bco.py rules CODE` — chỉ đọc một lần. Nếu **luật trận khác skill thì tin luật trận**. Số liệu khác mặc định (thời gian, giáp, ranh giới nửa sân) thì sửa trong `references/state-schema.json`.
3. `state-schema.json` **đã điền theo JSON thật** của server. Chỉ khi `bco.py state CODE --summary` in cảnh báo (`!`)
   hoặc server đổi định dạng mới cần dò lại:
   - chạy `bco.py state CODE`, rồi `bco.py probe bco-data/CODE/state-latest.json --side <bên>`;
   - trường nào chưa tìm thấy thì đọc mục Tài liệu API trên trang Hướng dẫn của game và điền vào `state-schema.json` (`--write` tự ghi các trường đã dò được);
   - bản đồ có ký tự lạ thì thêm vào `legend`;
   - ghi lại bảng schema ở `references/rules.md` để lần sau không phải dò nữa.
4. `bco.py scout CODE` — **trinh sát bản đồ** (vài trăm ms, gọi được cả khi trận chưa bắt đầu). Lệnh in bản đồ có vẽ đường địch dự đoán
   (`r`), rồi một dòng: địch sẽ đánh nhà ta qua hông nào (mỗi điểm hồi sinh địch "bầu" cho hông có chỗ bắn nhà ta rẻ nhất),
   ta đánh nhà địch qua hông nào rẻ nhất, xe nào gần chốt thủ nhất, và `adaptive` lúc này giao vai ra sao. Báo dòng `trinh sát:` cho người dùng.
   `adaptive` **tự** dùng kết quả này mỗi trận (tính lại mỗi 20 s vì gạch bị bắn vỡ): xe giữ nhà là xe gần chốt nhất (`scout_assign`, bật).
   `scout_guard` (bật): ≥1/2 điểm hồi sinh địch dồn về một hông (hông khác xa hơn ≥3) → xe giữ nhà dùng `guard_left`/`guard_right` thay `defend`/`ambush`.
   `scout_attack` (bật): xe `siege` đánh đại bàng địch qua hông rẻ nhất (`siege_left`/`siege_right`/`siege_front`) khi hông đó rẻ hơn hẳn.
   Hai công tắc này hiện ra trong tên việc của xe, ví dụ `siege:siege_right|…`, `siege:guard_left|…`. Với bot Khó đo ngang (không thắng hơn rõ); bật để vai theo bản đồ.
   Ép vai xe giữ nhà: `--param home=left|right|front|ambush|defend` lúc chạy, hoặc giữa trận ghi control.json
   `{"strategy": "adaptive", "params": {"home": "left"}}`.
5. Chọn cách chạy theo đúng bảng này (không tự chọn khác), và nói cho người dùng biết đã chọn cách nào:

   | Người dùng nói | Cách chạy | plan.json |
   |---|---|---|
   | Không nêu chiến thuật | `--strategy adaptive` (đã tự dùng trinh sát bản đồ) | không tạo |
   | Chỉ nêu tên một chiến thuật có sẵn (`adaptive`, `siege`, `rush`, `hunter`, `fortress`, `collector`, `balanced`; `ambush` là vai, không phải chiến thuật: dùng `ambush_home=1` hoặc plan.json) | `--strategy <tên>` | không tạo |
   | Giao việc cho từng xe, hoặc có điều kiện đổi vai ("xe 1-2 phá nhà, xe 3 săn", "khi nhà còn 2 máu thì…") | `--strategy scripted` | **tạo** (mục 5) |
   | Tên chiến thuật có sẵn kèm thêm yêu cầu riêng | `--strategy scripted` | **tạo**: chép vai của chiến thuật đó rồi thêm yêu cầu |
6. Kiểm tra: `bco.py analyze bco-data/CODE/state-latest.json --side <bên> --strategy scripted --param plan=bco-data/CODE/plan.json`
   (không có plan.json: `--strategy <tên>`).
7. Khởi động runner **tách nền**: `bco.py run CODE --strategy <scripted hoặc tên chiến thuật> --detach`.
   Lệnh trả về ngay; runner chạy thành tiến trình riêng, ghi log ở `bco-data/CODE/runner.log`.
   **Không bao giờ chạy `bco.py run` không có `--detach`**: lệnh Bash thường của Claude Code bị dừng sau ~2 phút, runner chết
   theo và xe đứng yên → thua. **Không tự ra lệnh từng xe bằng tay thay cho runner** (mỗi lần mất vài giây, bot phản ứng mỗi 0,1 giây).
   Nếu trận chưa `live`, runner tự chờ (hỏi state mỗi 1 giây, mỗi 0,3 giây khi đang đếm ngược `preparing`; không ra lệnh)
   và vào đánh ngay nhịp đầu. Nhắc người dùng bấm **Sẵn sàng**. Runner chờ tối đa 4 giờ (`--max-wait-minutes`);
   giới hạn `--max-minutes 40` chỉ tính từ lúc trận bắt đầu, nên vào phòng sớm bao lâu cũng không sao.

## 3b. Công tắc tính năng (`tune.jsonc`)
`tune.jsonc` (cạnh SKILL.md) liệt kê các tính năng của runner, mỗi công tắc là một dòng `"tên": giá trị`, ghi chú (là gì, giá trị, kết quả thử) là các dòng `//` ngay trên nó.
Runner đọc file này khi khởi động. **Xem nhanh: `bco.py tune`.** Đang bật: hit-and-run, bắn chặn đạn khi bị kẹt, canh lối ra
(xe địch đứng yên), bắn mở làn, kẹp chéo khi bế tắc, phá bế tắc đấu súng, đua điểm, giãn nhịp gửi lại kế hoạch.

Người dùng dặn bật/tắt tính năng trong prompt → chỉnh trong lúc chạy trận này, **không sửa `tune.jsonc`** (file dùng chung):
- trước khi chạy runner: thêm vào đầu lệnh, ví dụ `BCO_TUNE='{"watch": 2, "block_bullets": 2}' python3 scripts/bco.py run CODE ... --detach`;
- giữa trận: `bco.py tune CODE watch=2 hit_run=0` (ghi `control.json`, runner áp dụng ở nhịp sau).
Chỉ sửa `tune.jsonc` khi người dùng muốn đổi mặc định cho mọi trận.

| Người dùng nói | Tham số |
|---|---|
| "bắn xong chạy", "hit and run" / "đứng bắn, không lùi" | `hit_run=1` / `hit_run=0` |
| "bắn chặn đạn hết", "chặn đạn kể cả lúc né được" | `block_bullets=2` |
| "vượt làn theo nhịp nạp đạn" / "cứ đi thẳng, đừng chờ" | `cross_timing=1` / `cross_timing=0` |
| "canh lối ra mọi xe nấp" / "đừng canh lối ra" | `watch=2` / `watch=0` |
| "phá gạch mở đường bắn" / "đừng phá gạch" | `open_lane=3` / `open_lane=1` |
| "2 xe kẹp 1 xe địch", "kẹp chéo" | `crossfire=2` |
| "xe ở nhà phục kích" | `ambush_home=1` |
| "đừng giữ hông, thủ thường" / "giao xe thủ theo số xe" | `scout_guard=0` / `scout_assign=0` |
| "để xe tự chọn chỗ đánh nhà" | `scout_attack=0` |
| "đừng tính đua điểm" | `race_close=0` |

## 4. Bản đồ và toạ độ
- Lưới 42×42; `x` tăng sang phải, `y` tăng xuống dưới, `y=0` là hàng trên cùng. Xe và đại bàng đều là khối 2×2, toạ độ là ô trên-trái.
- Ký hiệu:
  - `.` trống;
  - `#` gạch (đi qua bằng `move_fire`);
  - `@` thép (tránh; xe 3 sao bắn vỡ được);
  - `~` nước (xe không qua, đạn bay qua);
  - `%` bụi cây (đi được, dùng để nấp);
  - `-` băng.
- Bản đồ vẽ đè các khối 2×2: `11`-`44` là xe ta (chữ số là số xe), `OO` xe địch, `HH` nhà ta, `TT` nhà địch, `PP` vật phẩm.
  Script tự đọc các ký hiệu này khi state thiếu trường, và đoán bên của ta từ vị trí `HH`.
  Vật phẩm hay rơi đè lên gạch. Runner nhớ địa hình dưới `PP` từ các nhịp trước, chưa biết thì coi là gạch, và tự đi vào bằng `move_fire` để nhặt.
- Thẳng hàng để bắn: cùng cột khi `|Δx| ≤ 1`, cùng hàng khi `|Δy| ≤ 1`. Giữa hai bên không được có thép, xe ta, hay **đại bàng ta**.
- Muốn phá nhà phải đứng ở nửa sân địch (bên dưới: `y ≤ 19`; bên trên: `y ≥ 21`). Đánh vào hông thường dễ hơn đánh chính diện.

## 5. Dịch chiến thuật của người dùng → plan.json
```json
{"roles": {"1": "siege_left", "2": "siege_left", "3": "hunt+collect", "4": "guard_front:3"},
 "rules": [
   {"when": {"armor": true}, "roles": {"1": "hunt+collect", "2": "hunt+collect", "3": "hunt+collect"}},
   {"when": {"my_base_hp_lte": 2}, "roles": {"3": "defend"}},
   {"when": {"my_base_hit": true}, "roles": {"4": "defend"}},
   {"when": {"time_left_lte": 60, "lead_gte": 1}, "roles": {"*": "defend"}}]}
```
Vai dùng được:
- `siege`: vây đại bàng, các xe bắn lần lượt cách nhau hơn 5 giây.
- `siege_left`, `siege_right`, `siege_side`, `siege_front`: như `siege` nhưng chọn hông để đánh.
- `rush`: lao vào bắn, không xếp lượt.
- `stage`: chiếm sẵn vị trí bắn nhưng chưa bắn.
- `hunt`: săn xe địch.
- `breaker`: phá hàng rào đạn (2 xe địch quay mặt vào nhau bắn chặn một hàng/cột): đánh xe rào từ phía nó không quay nòng. Không có rào thì như `hunt`.
- `defend`: chặn địch gần nhà hoặc giữ chốt.
- `guard_front:N`: chốt trước nhà N ô.
- `guard_left`, `guard_right`: giữ hông trái / phải của đại bàng ta (chặn xe địch đến từ phía đó, không có thì chốt trong làn hông).
- `ambush`: phục kích trên con đường địch hay đi sang nhà ta (chốt có che chắn, nòng nhìn dọc đường), địch sát nhà thì ra chặn.
- `collect`: nhặt vật phẩm.
- `hold`: đứng yên.
- Hậu tố `+collect`: ghé nhặt đồ gần đường rồi làm vai chính.

Ngoài vai, runner luôn ưu tiên **cứu nhà**: xe địch nào có đường đạn tới đại bàng ta thì xe ta gần nhất bắn nó hoặc lao vào chắn làn đạn.
Mọi vai đều tự bắn xe địch khi thẳng hàng. Khi còn giáp, các vai vây tự chuyển sang `stage`, trừ xe ⭐3.

Điều kiện trong `when`:
- chung: `armor`, `my_base_hp_lte/gte`, `enemy_base_hp_lte/gte`, `time_left_lte/gte` (**giây đồng hồ game**), `lead_gte/lte`, `invaders_gte`, `my_base_hit`, `enemy_alive_lte`,
  `my_score_gte/lte`, `enemy_score_gte/lte`, `my_need_lte` / `enemy_need_lte` (số điểm ta / địch còn thiếu để chạm `score_limit`,
  ví dụ `{"when": {"enemy_need_lte": 3000, "lead_lte": -1500}, "roles": {"*": "siege"}}` = địch sắp thắng điểm → dồn phá nhà);
- theo từng xe: `tank_lives_lte/gte`, `tank_stars_gte`.

Các luật được xét theo thứ tự, luật sau ghi đè luật trước. Ý nào của người dùng không diễn đạt được bằng vai/điều kiện thì chọn vai gần nhất và nói rõ trong một dòng.

## 6. Vòng giám sát
Lặp: `bco.py watch CODE --seconds 25 --ensure` → in 1 dòng → xử lý nếu cần → lặp lại.
`watch` in cả dòng `trinh sát:` mới nhất (runner ghi `bco-data/CODE/scout.json` mỗi khi kết luận đổi, ví dụ gạch vỡ mở đường mới).

**`watch` in dòng `GỢI Ý: <lý do> → <lệnh>` thì chạy đúng lệnh đó ngay** (trừ khi trái với điều người dùng dặn),
rồi báo người dùng 1 dòng: đã đổi gì, vì sao. Mỗi loại gợi ý chỉ in tối đa 1 lần / 60 s. Các loại:
| Tình huống (trong ~25 s vừa qua) | Lệnh gợi ý |
|---|---|
| Nhà ta mất máu mà không xe nào giữ nhà | `bco.py role CODE <xe gần nhà>=defend` (scripted) / `control.json {"strategy":"adaptive"}` |
| Ta mất ≥3 xe, nhiều hơn số hạ được ≥2 | `bco.py role CODE <xe rush>=hunt+collect` hoặc `bco.py tune CODE block_bullets=2` |
| Địch còn thiếu ≤3000 điểm tới mốc, ta kém ≥1500 (scripted) | `bco.py role CODE *=siege` |
| Ta còn thiếu ≤3000 điểm, dẫn ≥1500 (scripted) | `bco.py role CODE <2 xe>=defend` |
| Một xe địch đứng yên cả lượt, ta có ≥2 xe săn | `bco.py tune CODE crossfire=2` (hết xe đứng yên → gợi ý trả `crossfire=1`) |
| Xe ta đứng yên ≥15 s dù đang đi | `bco.py plan CODE <xe>:stop` |
Ngoài gợi ý, tự đổi khi người dùng dặn điều kiện mà plan.json chưa có luật cho nó.

`bco.py role CODE 4=defend` (hoặc `*=siege`, nhiều xe một lần) ép vai trong plan.json bằng một luật cuối cùng luôn đúng,
thắng các luật khác; `bco.py role CODE --reset` trả về kế hoạch gốc. Chỉ dùng với trận `scripted`.
`--ensure`: nếu runner đã chết mà trận chưa xong, watch **tự khởi động lại** runner với tham số cũ (và báo lại).
- Mã thoát 3 hoặc thấy `TRẬN KẾT THÚC`: sang mục 8.
- Mã thoát 4 (runner đã chết, không có `--ensure` hoặc chưa từng `--detach`): chạy `bco.py run CODE … --detach`, xem lý do trong `runner.log`.
- Đổi chiến thuật **mà không dừng runner**:
  - sửa `bco-data/CODE/plan.json` (runner đọc lại ngay ở nhịp sau), hoặc
  - ghi `bco-data/CODE/control.json`, ví dụ `{"strategy":"fortress","params":{"hunters":"1"}}`, `{"pause":true}` hay `{"quit":true}`, hoặc
  - bật/tắt tính năng: `bco.py tune CODE watch=2 hit_run=0` (mục 3b).
- Lệnh tay gấp: `bco.py plan CODE 2:stop 2:move:down:4 2:fire:up:3` (đặt `stop` đầu tiên để thay việc). Runner có thể ghi đè lệnh này ở nhịp sau, nên muốn giữ lâu thì sửa vai trong plan.json.

## 7. Xử lý sự kiện (runner tự làm; bạn theo dõi)
| Sự kiện | Runner tự làm | Bạn làm |
|---|---|---|
| Lệnh bị từ chối / `order_failed` (ô bị chặn nằm trong `reason`) | Đọc ô bị chặn từ `reason`, phạt ô đó 8 giây và tính đường vòng; 3 lần liền thì lùi 1-2 ô ngược hướng ô bị chặn | Nếu lặp lại nhiều: đọc lý do trong `log.jsonl`, sửa schema hoặc legend |
| Địch dựng hàng rào đạn (2 xe quay mặt vào nhau bắn chặn một hàng) | Không đi xuyên làn rào (trừ khi có khiên); `adaptive` cử xe `breaker` đánh xe rào từ phía nó không quay nòng | Muốn phá nhanh: cho 2 xe vai `breaker` trong plan.json |
| Xe bị hạ rồi hồi sinh, hoặc xe bị đưa về nhà sau khi bắn trúng đại bàng | Giao lại việc | — |
| Xe địch có đường đạn tới đại bàng ta | Xe ta gần nhất bắn nó hoặc lao vào chắn làn (mọi chiến thuật) | — |
| Địch đánh từ hai hông | Mỗi xe thủ nhận một kẻ địch khác nhau; `adaptive` đặt `guard_left` + `guard_right`, các xe còn lại vẫn công | Dùng `scripted`: cho 2 xe `guard_left`/`guard_right`; dặn ưu tiên nhặt xẻng ⛏️ |
| Nhà ta bị bắn | Vai `defend` mở rộng vùng chặn trong 8 giây | `watch` báo "NHÀ TA MẤT MÁU": cân nhắc thêm vai `defend` hoặc `guard_front` |
| `429` (gọi API quá nhiều) | Client tự chờ rồi gửi lại | Vẫn bị: tăng `--interval` |
| `404 room … (your current room is XXXX)` | Runner dừng và in thông báo | Chạy lại `bco.py run` với mã phòng hiện tại `XXXX` |
| `409 the match has not started yet` / trạng thái `scheduled`, `preparing` | Runner tự chờ, không ra lệnh, vào đánh ngay khi `live` | Nhắc người dùng bấm Sẵn sàng; trong lúc chờ dùng `watch CODE --seconds 90 --ensure` cho đỡ tốn lượt |
| `409 room … is over (finished)` | Runner thấy `finished` và dừng | Sang mục 8 |

## 8. Khi trận kết thúc
Báo cho người dùng: thắng hay thua, điểm, máu nhà hai bên, các chiến thuật đã dùng và đã đổi, lỗi hoặc chỗ xe kẹt đáng chú ý.
Đề xuất 1-3 điều chỉnh cho trận Đấu lại. Nếu người dùng muốn đấu tiếp thì làm lại từ mục 3 (bước 1, 4, 5, 7).
