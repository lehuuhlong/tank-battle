# Luật, API & chiến thuật — Battle City Online

Nguồn: trang hướng dẫn http://tank.recoff.cloud (mục Luật chơi, Chuẩn bị agent). Con số là cấu hình mặc định
của server; **luật của chính trận (`GET /matches/{code}/rules`) luôn thắng tài liệu này**.
Tên từng trường của `state` và từng sự kiện: trang Hướng dẫn trên web, mục **Tài liệu API** — đọc nó khi điền `state-schema.json`.

## Endpoint (đã xác minh trên server thật)
Base `http://tank.recoff.cloud/api/v1` · mọi request: `Authorization: Bearer $BCO_TOKEN` · mã phòng `{code}` 4 ký tự.
Chỉ những route dưới đây tồn tại; mọi route khác trả `404 {"error":"not found"}`.

| Gọi | Mục đích |
|---|---|
| `GET /matches` | Trận của bạn; `playing: true` là trận cần chơi |
| `GET /matches/{code}` | Bạn ở bên trên/dưới, cấu hình trận. Gửi `X-Agent-Model: <model>`. **Gọi sớm**: nút Sẵn sàng chỉ bấm được khi agent đã gọi API cho phòng |
| `GET /matches/{code}/rules` | Luật trận này (đọc một lần) |
| `GET /matches/{code}/state?map=true` | Trạng thái, sự kiện mới, bản đồ ASCII |
| `POST /matches/{code}/plan` | `{"steps":[{"tank":1,"do":"..."},...]}` nhiều lệnh một lần |
| `POST /matches/{code}/orders` | `{"tank":N,"do":"..."}` một lệnh |
| `POST /matches/{code}/stop` | `{"tank":N}` xoá kế hoạch của xe |

Lệnh `do`: `move` / `move_fire` (`direction`, `cells`) · `turn` (`direction`) · `fire` (`count` 1-3, `direction`) · `stop`.
**`fire` nhận `direction`**: bắn hướng nào cũng được mà **không cần `turn` trước** (không mất nhịp). Lệnh mới nối cuối kế hoạch;
đổi việc thì đặt `{"tank":n,"do":"stop"}` lên đầu. Tối đa 5 bước chờ. **Khoá thừa bị từ chối** (`move does not take foo`).

Phản hồi:
```
/plan   {"ok":true,"accepted":2,"steps":[{"tank":1,"do":"move","ok":true,"steps_waiting":1}, ...]}
/orders {"tank":1,"do":"move","ok":true,"steps_waiting":2,"max_steps":5,"applies_in_round":77}
/stop   {"ok":true,"queued":true,"tank":3,"order":null,"plan":[],"applies_in_s":0.6,"applies_in_round":91}
```
Lỗi: `401 missing token…` / `401 unknown player key…` · `404 room ZZZZ does not exist … (your current room is VEQR)` ·
`409 the match has not started yet…` (chờ) · `409 room VEQR is over (finished)…` (thoát) · `400 unknown step 'up'` (`do` là động từ,
hướng ở `direction`) · `400 tank is required…` · `400 move does not take foo` · `400 count must be between 1 and 3` · `429` (gọi quá nhiều).

**Nhịp lệnh:** state có `round` và `next_round_in_s`; lệnh gửi đi chỉ có hiệu lực ở mốc nhịp sau (`applies_in_round`).
Runner (`--sync late`, mặc định) lấy state **ngay trước** mốc nhịp, chừa đúng độ trễ đo được (lấy state + tính + gửi lệnh) cộng
một khoảng an toàn, nên lệnh có hiệu lực với vị trí mới nhất — như bot "nghĩ" ngay trước mỗi nhịp. Nếu phản hồi cho thấy lệnh bị
lùi sang nhịp sau (`applies_in_round` > `round` + 1) thì tự nới khoảng an toàn. `--sync early` = lấy ngay sau mốc nhịp (cách cũ).
Xe được coi là "đang có lệnh chờ" cho tới `applies_in_round`.

## Cấu hình mặc định
Duel (không NPC) · điều khiển tay · 4 xe/bên · 15 mạng/xe · căn cứ 5 máu, **giáp 3:00 đầu** · tối đa 16 phút thực
(đồng hồ game 8:00, chạy ×0,5 → giáp ≈ 6 phút thực) · nhịp lệnh 0,5s (lệnh hai bên áp dụng cùng lúc ở đầu nhịp sau) ·
mốc 20000 điểm · bản đồ ngẫu nhiên 1/30, 42×42, **đối xứng xoay 180°** · thấy toàn sân. Xe địch đi gần 3 ô/giây.

## Thắng thua
1. Phá hết 5 máu căn cứ địch → thắng ngay. 2. Đạt 20000 điểm trước. 3. Địch mọi xe hết mạng.
4. Hết giờ: nhiều điểm hơn. **Không hoà** — bằng điểm xét: ai đạt điểm đó trước → căn cứ còn nhiều máu →
còn nhiều mạng → xe ở lâu hơn trong nửa sân đối phương → bốc thăm.

Điểm: 1000/máu đại bàng địch · 500/xe hạ · 200/vật phẩm. Bắn trúng lúc đại bàng bất tử, hoặc từ nửa sân nhà: 0 điểm.

## Luật đặc biệt
- **Giáp 3 phút đầu:** tường quanh hai đại bàng là **thép** — chỉ xe **3 sao** bắn vỡ. Lúc này săn xe + nhặt sao.
- **Phải ở nửa sân địch** mới làm căn cứ mất máu: người dưới `y ≤ 19`, người trên `y ≥ 21`. Bắn từ nhà sang chỉ phá tường.
- **Bắn trúng đại bàng → xe bị đưa ngay về điểm xuất phát** (giữ sao, mạng; **mất kế hoạch**). Mỗi máu là một chuyến.
- **Đại bàng bất tử 5 giây sau mỗi phát trúng:** tường quanh nó hoá thép rồi chớp về gạch — nhìn tường là biết lúc bắn được.
  Chủ căn cứ được báo vị trí xe vừa bắn.
- `fire` ≤ 3 viên/lệnh. **Xe không bao giờ tự bắn**, không có lệnh tự giữ nhà.
- Đạn đồng đội không sát thương nhưng **xe đồng đội chặn đạn**. Đạn trúng gì tính nấy, **kể cả căn cứ mình**.
- Xe 2×2 ô, toạ độ `(x, y)` là **ô trên-trái**; x sang phải, y xuống dưới (y=0 hàng trên cùng).
- Bị hạ: hồi sinh sau 3s cạnh căn cứ, khiên 3s, **mất hết sao và mất việc** → agent phải giao lại.

## Địa hình
`.` trống (đi được) · `#` gạch (bắn vỡ) · `@` thép (chỉ 3 sao bắn vỡ) · `~` nước (xe không qua, đạn bay qua) ·
`%` bụi cây (không chặn gì, để nấp) · `-` băng (xe bị trượt).
Bụi chỉ che trên màn hình: state API vẫn liệt kê xe địch đứng trong bụi (log thật: xe địch ở (10,22) trong `%` vẫn có toạ độ), nên runner vẫn ngắm và bắn được.

Bản đồ ASCII còn **vẽ đè các khối 2×2** (nhìn từ phía bạn):
`11` `22` `33` `44` = xe ta (chữ số = số xe) · `OO` = xe địch · `HH` = đại bàng ta (home) · `TT` = đại bàng địch (target) ·
`PP` = vật phẩm. Vật phẩm hay rơi **đè lên gạch**, phải bắn vỡ gạch mới nhặt được: runner nhớ địa hình từng ô qua các nhịp
nên biết dưới `PP` là gạch hay trống; chưa từng thấy thì coi là gạch và đi vào bằng `move_fire` (không có gạch thì nó chỉ đi).
Dưới xe/đại bàng script coi là đất trống, và dùng chúng để lấy vị trí xe/nhà/vật phẩm khi state thiếu trường,
cũng như đoán bên (HH ở nửa dưới → `bottom`).

## Vật phẩm
Mỗi 20s một **cặp** ở hai vị trí đối xứng, tồn tại 15s, chạy đè lên là nhặt.
⭐ sao (1: đạn nhanh · 2: hai viên · 3: bắn thủng thép) · ⛑️ mũ: khiên 10s · ⛏️ xẻng: tường quanh nhà mình thành thép 20s · 🛡️ xe tăng: +1 mạng.

## Bot luyện tập
Dễ: cả đội giữ nhà (nghĩ 4s) · Vừa: nửa công nửa thủ (2s) · Khó: như Vừa + xe công gặp địch là đánh, xe thủ chặn mọi xe vào
nửa sân nhà, nhặt đồ gần đường, nhà còn 2 máu thì rút hết về thủ (0,1s). Thắng đều bot Khó là sẵn sàng đấu người.

## Schema của state (đã xác nhận với server thật)
`GET /matches/{code}/state?map=true` trả về (đã điền sẵn trong `references/state-schema.json`):

| Thông tin | Trường |
|---|---|
| Trạng thái trận | `status`: `scheduled` / `preparing` / `live` / `finished` · kết quả: `result.outcome` (`you_won`/`you_lost`), `result.reason` (vd `forfeit`) |
| Thời gian còn lại / giáp còn lại | `time_left_s` / `bases_open_in_s` (giây đồng hồ game) · `score_limit` · `map_size.width/height` |
| Xe ta | `you.side`, `you.score`, `you.tanks[]`: `tank` (số xe), `x`, `y` (số thực, có thể lẻ như `31.5` vì chuyển động liên tục — làm tròn khi tính ô; ô trên-trái), `facing`, `lives`, `stars`, `alive`, `shielded`, `order` (bước đang làm, vd `{"type":"move","direction":"up","cells":1,"status":"active"}`, hoặc `null`), `next` (các bước chờ, vd `["move(up, 1)","fire"]`). Xe chết: `{"tank","alive":false,"lives","respawns_in_s"}` |
| Xe địch | `opponent.side`, `opponent.score`, `opponent.tanks[]`: như trên nhưng không có `order`/`next` |
| Căn cứ | `bases.yours` / `bases.opponent`: `x`, `y`, `alive`, `hp`, `invulnerable` (5 giây sau khi trúng), `steel_walls_s` (tường thép còn bao lâu: giáp, sau khi trúng, xẻng) |
| Vật phẩm | `powerups[]`: `id`, `type` (`tank`, …), `x`, `y`, `expires_in_s` |
| Nhịp lệnh | `round`, `next_round_in_s` |
| Đạn đang bay | `bullets[]`: `x`, `y`, `direction`, `from` (`"opponent"` …), ví dụ `{"x":11.0,"y":35.5,"direction":"up","from":"opponent"}` (state thật, trận BNLP). Bản server cũ chỉ có `x`, `y`: khi thiếu hướng, runner tự suy (so với vị trí ở nhịp trước, hoặc đạn mới nằm ngay trước nòng xe nào thì bay theo hướng nòng xe đó) |
| Khác | `npcs[]`, `note` |
| Bản đồ | `map` (mảng 42 chuỗi) + `map_legend` |
| Sự kiện mới | `events[]`: `seq`, `type`, `time_left_s`, … — đã thấy `order_completed` (`tank`, `order`, `reason`, `steps_left`), `powerup_spawned` (`id`, `powerup`, `x`, `y`), `match_finished` (`outcome`, `reason`, `your_score`, `opponent_score`) |

Ký hiệu bản đồ theo `map_legend`: `1 2` xe bạn (theo số) · `O` xe đối thủ · `N` xe NPC · `H` nhà bạn · `T` nhà đối thủ ·
`x` nhà đã bị phá · `P` vật phẩm · `*` viên đạn.
Sự kiện `order_failed`: lý do **và ô bị chặn** nằm trong chuỗi `reason` (vd `"blocked by steel at (12, 7)"`). Runner đọc ô đó
(`(x, y)`, `[x, y]`, `x=.. y=..`, `at x,y`), phạt nó 8 giây khi tìm đường và đi vòng.

## Toán của trận (cấu hình mặc định)
- Phá nhà: 5 máu × 1000 điểm; 5 phát trúng hợp lệ là **thắng ngay**. Mỗi phát trúng → xe bắn bị đưa về nhà, đại bàng bất tử 5s.
  ⇒ cần nhiều xe đứng sẵn ở các vị trí bắn khác nhau, bắn lần lượt (siege). 4 xe × 1 phát/lượt, mỗi lượt ≥5s.
- Hạ xe: 500 điểm; địch 4 × 15 = 60 mạng → hạ hết là thắng nhưng rất lâu. 20000 điểm = 40 xe.
- Vật phẩm: 200 điểm; ⭐3 bắn thủng thép → mở đường bắn đại bàng xuyên thép.
- Giáp 3:00 game đầu (≈6 phút thực): tường quanh đại bàng là thép → chỉ xe ⭐3 phá được. Xe thường: nhặt sao, chiếm vị trí, săn xe.
- Sau mỗi phát trúng tường quanh đại bàng hoá thép vài giây (bất tử 5s) — trace của script coi thép là chắn nên tự chờ.
- Hết giờ: hơn điểm thắng, không hoà.

## Vai (role) — trong `scripts/bco_brain.py`
| Vai | Hành vi |
|---|---|
| `siege` | Tìm vị trí bắn đại bàng (thẳng hàng, ≤2 lớp gạch, không thép, ở nửa sân địch), mỗi xe một vị trí cách nhau ≥4 ô. Tới nơi thì quay nòng chờ; chỉ bắn khi đại bàng không bất tử **và** đồng đội chưa bắn trong 5,6s. Đang giáp → như `stage`. |
| `rush` | Như siege nhưng không xếp lượt; cũng bắn đại bàng khi tình cờ thẳng hàng. |
| `stage` | Chiếm vị trí bắn đại bàng nhưng không bắn (dùng khi giáp). |
| `hunt` | Tìm ô thẳng hàng với xe địch gần nhất (≤1 lớp gạch, cách ≥2 ô), đi tới rồi bắn. Bỏ qua xe có khiên, trừ xe sắp hết khiên hồi sinh (≤4 s) và xe sắp hồi sinh (xem "Hồi sinh của địch"): với các xe này thì đứng cách ≥5 ô, quay nòng chờ, khiên vừa hết là bắn. |
| `ambush` | Phục kích: tìm các đường địch hay đi từ điểm hồi sinh sang nửa sân ta tới chỗ bắn được nhà ta, chọn chốt có che chắn nhìn dọc con đường đó (không đứng chắn giữa đường, không nhắm vào nhà ta), quay nòng chờ; địch vào làn là phản xạ bắn. Địch đã sát nhà thì ra chặn như `defend`. Chốt tính lại mỗi 10 s vì gạch bị bắn vỡ. |
| `defend` | Chặn xe địch vào gần nhà (bán kính 14) trước; không có thì giữ chốt — các ô quanh nhà có tầm bắn rộng nhất, không nhắm vào nhà ta — quay nòng về phía địch gần nhất. |
| `collect` | Đi nhặt vật phẩm gần nhất theo ưu tiên ⭐ > ⛏️/🛡️ > ⛑️, mỗi món một xe. |
| `siege_left` / `siege_right` / `siege_side` / `siege_front` | Như `siege` nhưng chọn vị trí bắn ở hông trái / hông phải / hông gần nhất / chính diện (theo cột). Không có chỗ phù hợp thì lấy chỗ bất kỳ. |
| `guard_front:N` | Chốt ô cách căn cứ ta N ô về phía địch, nòng hướng về phía địch; địch vào gần thì ra chặn. |
| `<vai>+collect` | Có vật phẩm trong tầm (chi phí đường ≤ 15) thì ghé nhặt, xong làm `<vai>`. |
| `hold` | Đứng yên (vẫn bắn cơ hội). |

## Dự đoán vị trí địch
Lệnh chỉ có hiệu lực ở mốc nhịp kế tiếp, lúc đó xe địch đã đi thêm 1–1,5 ô. Mỗi nhịp, runner ước lượng vận tốc từng xe địch
(so vị trí giữa các nhịp) và **dời xe địch tới vị trí dự đoán** tại thời điểm lệnh có hiệu lực cộng thêm `pred_extra` (0,25 s),
dừng khi gặp tường/gạch. Mọi tính toán (bắn, bắn đón, chọn chỗ săn, làn nguy hiểm, né) dùng vị trí dự đoán này.

## Phân việc cho cả đội
Trước khi từng xe làm việc của vai, runner chia việc **tối ưu cho cả đội** (thử mọi tổ hợp, đội ≤ 4 xe):
- các xe vai `hunt` chia nhau xe địch sao cho **tổng quãng đường** tới chỗ bắn nhỏ nhất (không còn 2 xe đuổi 1 xe khi có xe khác rẻ hơn);
- các xe vây / chiếm chỗ (`siege*`, `rush`, `stage`) nhận các vị trí bắn đại bàng **khác nhau, cách nhau ≥ 4 ô**, tổng quãng đường
  nhỏ nhất, ưu tiên giữ chỗ cũ (không nhảy qua lại).

## Hồi sinh của địch
- Runner nhớ **điểm hồi sinh** của từng xe địch: chỗ nó đứng khi trận bắt đầu, và chỗ nó hiện ra mỗi lần hồi sinh.
  Đã thấy trên server thật: xe hồi sinh đúng chỗ xuất phát của nó (cùng số xe), và có `"shielded": true` trong lúc có khiên.
  State thật cho xe chết `{"tank", "alive": false, "lives", "respawns_in_s"}` → biết lúc nào nó quay lại.
- Xe địch còn ≤ `ghost_s` (2,5 s) nữa là hồi sinh → coi như đã có một xe có khiên đứng ở điểm hồi sinh:
  đường đi của ta tránh các làn nó sẽ bắn ngay khi hiện ra; xe `hunt` có thể ra đón sẵn (`ghost_hunt`).
- Khiên hồi sinh: runner đo độ dài thật (mặc định 3 s, `spawn_shield_s` trong state-schema.json) và **bắn sao cho đạn tới đúng lúc khiên hết**
  (`shield_fire`), thay vì chờ thấy hết khiên rồi mới bắn (trễ một nhịp). Khiên từ mũ ⛑️ thì không biết lúc hết → không bắn.

## Phản xạ (mọi vai, mỗi nhịp 0,5s, trước việc của vai)
Mọi phát bắn vào xe địch đều **bỏ qua làn mà phía sau mục tiêu là đại bàng ta** (bắn trượt thì đạn bay tiếp vào nhà mình), và
bắn **ít nhất 2 viên** (đạn hai bên gặp nhau thì triệt tiêu, viên sau mới quyết định).
1. **Bắn ngay**: xe địch thẳng làn, không gạch, ≤18 ô (`fire_range`), không có khiên (hoặc khiên hồi sinh hết đúng lúc đạn tới) → huỷ việc, bắn.
   **Hit-and-run** (`hit_run`): cùng lệnh đó nối thêm bước dạt ngang 1–2 ô ra khỏi làn của mục tiêu (địch bắn được mọi hướng
   không cần quay), tránh làn các xe địch khác; trong lúc lùi runner không gửi kế hoạch mới đè lên (trừ cứu nhà, bắn chặn đạn).
   `hunt` cũng vậy khi bắn tại chỗ bắn; vòng sau nó ló lại vào chỗ bắn và bắn tiếp. Không có ô để dạt thì đứng bắn như cũ.
2. **Bắn đón**: xe địch đang chạy cắt ngang một làn của ta, ≤14 ô → bắn vào chỗ nó sẽ tới
   (vận tốc ước lượng từ các nhịp trước; `bullet_cells_per_s`, `reaction_latency_s` trong state-schema.json).
3. **Né**: bị xe địch nhắm (thẳng làn, không vật chắn, nòng hướng vào ta hoặc ở gần ≤6 ô) hoặc có **đạn đang bay tới**
   (≤12 ô, không vật chắn, không phải đạn ta) mà chưa bắn được (vừa bắn, giãn cách 0,6s) → `stop` rồi dạt ngang ra ô trống
   gần nhất không nằm trong làn địch nào.
4. **Bắn chặn đạn** (`block_bullets`): đạn đang bay tới mà không có ô nào để né → bắn ngược theo làn viên đạn
   (`fire` nhận `direction`, không cần quay), hai viên gặp nhau thì triệt tiêu. Không bắn nếu sau lưng làn đó là đại bàng ta.
   Bị kẹp hai bên mà chỉ có xe địch nhắm → bắn trả ngay.
5. **Vượt làn theo nhịp nạp đạn** (`cross_timing`): kế hoạch đi băng qua làn nòng của một xe địch (xe địch chĩa nòng dọc làn,
   không vật chắn) → tính lúc xe ta nằm trong làn (trễ lệnh + số ô / 3 ô/s) và lúc đạn địch tới: đạn đang bay dọc làn, rồi viên
   kế tiếp nó bắn được (còn đạn: sau ~0,2 s phản xạ; hết đạn — mỗi xe 1 viên bay cùng lúc, 2 viên từ ⭐2 — : khi viên cũ chạm tường).
   Trúng → cắt kế hoạch, dừng ngay trước làn (`cross_wait:<xe địch>@x,y`), chờ tới khi qua được; chờ quá `cross_wait_s` (4 s) thì đi.
   Đi vào làn để đứng bắn (chỗ bắn nằm trong làn) không tính là vượt.
Đang giáp, vai vây (`siege*`, `rush`) tự chuyển sang `stage`, trừ xe ⭐3.
Tìm đường né các làn bắn hiện tại của xe địch (`danger_penalty` trong schema, mặc định 8, 0 để tắt) và **không phá tường quanh
đại bàng ta** bằng `move_fire` (+80 chi phí; chỉ đi qua khi không còn đường khác).
`hunt` chọn mục tiêu theo **đường đi thực tế** tới chỗ bắn được (xét 3 xe địch gần nhất), không theo khoảng cách chim bay.

## Hàng rào đạn (2 xe địch quay mặt vào nhau bắn liên tục)
Đạn đồng đội không gây sát thương, nên địch có thể đặt 2 xe ở hai đầu một hàng (hoặc cột), quay nòng vào nhau và bắn liên tục.
Xe nào đi vào làn giữa chúng sẽ bị hạ. Runner tự **nhận ra rào** mỗi nhịp: hai xe địch thẳng hàng, cách nhau ≥4 ô, giữa không có
gạch/thép, quay mặt vào nhau. Nếu state không có hướng xe (chỉ có bản đồ) thì nhận theo dấu hiệu cả hai đứng yên thẳng hàng ~2 giây.
Cách giải tự động:
1. **Không đi xuyên rào:** mỗi ô trong làn rào bị cộng +60 chi phí khi tìm đường → xe đi vòng ra ngoài hai đầu rào; chỉ vượt khi
   không còn đường nào khác. Xe đang có **khiên** (vừa hồi sinh, nhặt ⛑️) thì được đi xuyên.
2. **Phá rào từ điểm mù:** xe rào đang quay nòng dọc theo làn của nó → xe ta đến **cùng cột** với nó (rào theo hàng) và bắn;
   nó phải mất ≥1 nhịp quay nòng mới bắn trả được. Mọi lần săn một xe rào đều tự chọn hướng này.
3. `adaptive` tự đổi 1 xe vây/săn thành `breaker` cho mỗi rào (tối đa 2); trong `plan.json` dùng vai `breaker`.
Rào dùng 2/4 xe địch đứng một chỗ → bên công của địch còn 2 xe: giữ 1 xe `defend` là đủ chặn.

## Bị đánh từ hai hông
Địch muốn phá nhà thì phải đứng ở nửa sân ta, thẳng hàng với đại bàng ta, và bắn qua lớp tường (đánh hông = đứng cùng hàng với
đại bàng rồi bắn ngang). Runner xử lý 5 lớp:
1. **Cứu nhà (mọi chiến thuật, ưu tiên cao nhất):** mỗi nhịp tìm xe địch đang có đường đạn tới đại bàng ta (≤2 lớp gạch, đứng ở
   nửa sân ta). Với mỗi xe như vậy, xe ta gần nhất (chi phí đường ≤25, xe đang ở xa thì cứ tiếp tục đánh) sẽ:
   bắn nó ngay nếu thẳng hàng, hoặc tới ô bắn / **ô chắn trong làn đạn**, chọn chỗ rẻ hơn. Xe đứng chắn quay nòng về phía kẻ địch;
   đạn trúng xe thay vì trúng đại bàng (mất 1 mạng xe, còn hơn mất 1 máu nhà).
2. **Mỗi xe thủ một mục tiêu:** `defend`, `guard_left`, `guard_right` không cùng đuổi một xe địch → hai hông có hai người chặn.
3. **Vai `guard_left` / `guard_right`:** chặn xe địch đến từ hông đó; không có địch thì đứng chốt trong làn hông, ngay ngoài tường
   quanh đại bàng, nòng hướng ra ngoài.
4. **`adaptive` tự tách hai hông:** thấy xe địch ở nửa sân ta đến từ **cả trái lẫn phải** → phase `two_flanks`: 1 xe giữ mỗi hông
   (xe gần hông đó nhất), các xe còn lại **vẫn vây đại bàng địch** (địch dồn quân đánh hông thì nhà chúng mỏng — phản công).
   Nhà ta ≤2 máu thì thêm 1 xe `defend`.
5. Mẹo dặn trong prompt: ưu tiên nhặt **xẻng ⛏️** (tường quanh nhà thành thép 20 giây); **đừng tự bắn vỡ** tường hai bên đại bàng.

## Kẹt đường
Lệnh `move` thất bại (`order_failed` / bị từ chối) → runner đọc **ô bị chặn** trong phản hồi (trường `cell`/`blocked`/`at` hoặc
chuỗi "(x, y)"), phạt ô đó +40 trong 8 giây và tính lại đường từ vị trí hiện tại ở nhịp sau → xe tự đi vòng.
Bị từ chối 3 lần liền → **lùi 1-2 ô theo hướng ngược ô bị chặn**, tránh làn bắn của địch, rồi tính lại đường.

## Chiến thuật
- **scripted**: làm đúng chiến thuật người dùng viết — file `plan.json` gồm vai từng xe + luật đổi vai (xem SKILL.md mục 5). Sửa file giữa trận là có hiệu lực ở nhịp sau.
- **adaptive**: trong giáp → `[hunt+collect, collect, hunt+collect, hunt+collect]` (đại bàng đang bọc thép nên kiếm điểm bằng hạ xe
  và vật phẩm; có xe địch ⭐3 thì xe 4 về `defend`), ~25 giây cuối giáp → 2 xe chiếm sẵn vị trí bắn đại bàng (`stage_before_s`);
  bị đánh hai hông → `[siege×2, guard_left, guard_right]` (nhà ≤2 máu: `[siege, guard_left, guard_right, defend]`);
  có hàng rào → thêm `breaker`; xe ⭐3 trong giáp → `siege` (phá được thép); hết giáp → `[siege×3, defend]`;
  đại bàng địch ≤2 máu → tất cả `siege`; nhà ta ≤2 máu hoặc ≥2 xe địch sang sân ta → `[siege×2, defend×2]`;
  cuối trận (≤90s game) dẫn ≥1500 → `[defend×3, hunt]`; cuối trận đang thua → tất cả `siege`.
  **Trinh sát bản đồ** (`bco.py scout CODE`; runner tự tính, lưu `scout.json`, tính lại mỗi 20 s): mỗi điểm hồi sinh địch tìm đường
  rẻ nhất (đi + 3 mỗi lớp gạch phải bắn) tới một ô bắn được đại bàng ta và "bầu" cho hông của ô đó (trái / phải / chính diện);
  in thêm hông rẻ nhất để ta đánh đại bàng địch (từ chỗ các xe ta đang đứng). `adaptive` dùng nó: vai giữ nhà (`defend`, `ambush`,
  `guard_*`) giao cho xe gần chốt nhất (`scout_assign`); `scout_guard=1` (bật): ≥1/2 điểm hồi sinh địch dồn về một hông → `guard_left`/`guard_right` thay `defend`/`ambush`;
  `scout_attack=1` (bật): xe `siege` đánh đại bàng địch qua hông rẻ nhất (`siege_left`/`siege_right`/`siege_front`) khi hông đó rẻ hơn hẳn.
  Param `home=left|right|front|ambush|defend` ép vai xe giữ nhà ở các phase yên (`siege`, `armor`, `armor_end`).
  Với bot Khó, gạch quanh nhà bị bắn vỡ ngay trong giáp nên "dồn một hông" thường chỉ đúng ở 20 s đầu.
- **siege** (`defenders=1`), **rush**, **hunter** (`pair=true` để 2 xe một mục tiêu), **fortress** (`hunters=1`, `fire_bricks=1`),
  **collector** (`item_max_cost`, `fallback`), **balanced** (`roles=`).

## Tham số chỉnh được
Các con số dưới đây nằm trong `TUNE` ở đầu `scripts/bco_brain.py` (giá trị mặc định đã dò trên server luyện tập). Các công tắc
tính năng còn nằm trong `tune.jsonc` (ghi chú dạng comment `//`, đọc khi runner khởi động; `bco.py tune` in bảng). Thứ tự ưu tiên:
`TUNE` < `tune.jsonc` < biến môi trường `BCO_TUNE` (ví dụ `BCO_TUNE='{"danger_w": 6, "fire_min": 3}'`) < `bco.py tune CODE k=v` giữa trận.

| Tham số | Ý nghĩa |
|---|---|
| `danger_w` | Chi phí cộng thêm khi đi qua mỗi làn bắn của địch |
| `fire_range` | Tầm tối đa để bắn ngay xe địch thẳng hàng |
| `fire_min` | Số viên tối thiểu mỗi lần bắn xe |
| `pred_extra` | Dự đoán xa thêm bao nhiêu giây sau lúc lệnh có hiệu lực |
| `stage_before_s` | Còn bao nhiêu giây giáp thì đi chiếm chỗ bắn đại bàng |
| `intercept_r` | Xe thủ chặn xe địch trong bán kính bao nhiêu ô quanh nhà |
| `lead_range` | Tầm tối đa của bắn đón |
| `ghost_s` | Xe địch còn bao nhiêu giây nữa hồi sinh thì coi như đã đứng ở điểm hồi sinh (âm = tắt) |
| `ghost_hunt` | 1 = xe săn được ra đón sẵn ở điểm hồi sinh |
| `shield_fire` | 1 = bắn canh lúc khiên hồi sinh hết |
| `ambush_home` | 1 = `adaptive` cho xe ở nhà dùng vai `ambush` thay `defend` (mặc định 0: với bot Khó, hạ/bị hạ 1,58 so với 1,79; dùng khi địch hay lao vào nhà ta) |
| `replan_s` | Xe đang chạy mà việc vẫn cùng loại (chỉ đổi mục tiêu/chỗ đứng) thì chờ ít nhất bấy nhiêu giây mới dừng và gửi kế hoạch mới (mặc định 2,0; 0 = tắt). Sửa lỗi log thật: xe gửi stop + kế hoạch mới gần như mỗi vòng nên đứng yên ~75 s |
| `spot_keep` | Điểm thưởng giữ chỗ bắn đại bàng của vòng trước (chống đổi qua đổi lại giữa các chỗ xa nhau); chỗ cũ còn dùng được thì luôn được xét lại |
| `spot_keep_frac` | Khi xe còn ở nửa sân ta: chỉ đổi chỗ bắn đại bàng nếu chỗ mới rẻ hơn ít nhất tỉ lệ này (mặc định 0,25). Sang nửa sân địch thì đổi tự do. Sửa lỗi log thật: xe rush chạy qua chạy lại 40 s giữa (2,39), (21,32), (30,39) |
| `crossfire` | Kẹp chéo: xe địch đang bế tắc đấu súng (xem dòng dưới) và có ≥ 2 xe săn → xe thứ hai cùng săn nó nhưng bắn từ hướng khác (địch chỉ quay nòng được một hướng). 1 = mặc định, 2 = kẹp cả xe địch chỉ đứng yên ≥ `camp_s` (3 s) — với bot Khó cách này mất nhiều xe hơn (hạ/bị hạ 1,52 so với 1,92), 0 = tắt |
| `hit_run` | 1 = bắn xe địch xong dạt ngang 1–2 ô ra khỏi làn của nó ngay trong cùng lệnh (mặc định). Với bot Khó: kế hoạch rush/hunt 2,01 so với 1,55, `adaptive` 2,10 so với 1,87, `hunter` 2,31 so với 1,74. 0 = tắt |
| `open_lane`, `open_lane_w` | Bắn mở làn: `hunt` được chọn chỗ bắn sau tối đa `open_lane` (3) lớp gạch khi xe địch đứng yên nấp (≥ `camp_s`) hoặc không còn làn sẵn tới xe địch nào; mỗi lớp từ lớp thứ 2 cộng `open_lane_w` (3) vào chi phí. Tới nơi bắn phá dần (`hunt_open`), không bao giờ bắn qua tường quanh nhà ta. 1 = tắt |
| `watch`, `watch_depth`, `watch_range`, `watch_suppress` | Canh lối ra (mặc định 0 = tắt): không làn nào tới được xe địch đang nấp → tìm các ô nó bước ra được trong `watch_depth` (3) bước, tới chỗ có làn thông (≤ `watch_range` = 14 ô) nhìn dọc lối ra đó, ngắm chờ; xe địch đứng yên sát lối ra → bắn 1 viên dọc lối ra mỗi lần nạp đạn xong (chống ló ra bắn rồi lùi). 1 = chỉ xe địch đứng yên, 2 = mọi xe địch nấp. Với bot Khó không thấy lợi (1,62–1,88 so với 1,59–1,91) nên để tắt; thử bật `{"watch": 1}` khi đối thủ hay nấp rồi ló ra bắn |
| `block_bullets` | 1 = bắn chặn đạn khi bị kẹt không né được (mặc định). 2 = bắn chặn cả khi còn né được nhưng né không kịp (xe 3 ô/s, đạn ~9 ô/s, trễ lệnh ~0,6 s: né chỉ kịp khi đạn còn ≥ 8 ô) — với `adaptive` tốt hơn (1,91–1,98 so với 1,77–1,79), với kế hoạch rush/hunt tệ hơn (1,58–1,68 so với 1,91–1,94). 0 = tắt |
| `cross_timing`, `cross_wait_s`, `cross_react_s` | 1 = vượt làn theo nhịp nạp đạn (xem phản xạ 5); chờ tối đa `cross_wait_s` (4 s); giả định địch còn đạn phản xạ sau `cross_react_s` (0,2 s). 0 = tắt  Mốc 100000 điểm: ngang (2,13 so với 1,98) |
| `scout_assign` | 1 = `adaptive` giao vai giữ nhà cho xe gần chốt nhất theo đường đi (mặc định); 0 = theo số xe (xe 4). Mốc 100000 điểm: 1,89 so với 1,82 (ngang) |
| `scout_guard`, `scout_focus`, `scout_margin` | 1 (bật) = trinh sát thấy ≥ `scout_focus` (0,5) điểm hồi sinh địch dồn về một hông nhà ta (hông khác đắt hơn ≥ `scout_margin` = 3) → xe giữ nhà `guard_left`/`guard_right` thay `defend`/`ambush`. Mốc 100000 điểm (cùng `scout_attack`): ngang, 1,98 so với 2,10. Ở mốc 20000 trận kết thúc trước khi hết giáp nên không đo được (các số 2,3–2,5 đo trước đó là dao động) |
| `scout_attack` | 1 (bật) = xe `siege` của `adaptive` đánh đại bàng địch qua hông trinh sát thấy rẻ nhất, khi hông đó rẻ hơn các hông khác ≥ `scout_margin`. Đo cùng `scout_guard`: ngang |
| `race_close` | `adaptive`: một bên còn thiếu ≤ bấy nhiêu điểm để chạm `score_limit` (mặc định 3000) → `race_safe` (ta sắp thắng, dẫn ≥ `lead_margin`: 2 săn + 2 thủ, bớt mất xe) hoặc `race_lost` (địch sắp thắng, ta kém ≥ `lead_margin`: dồn hết vào vây). Với bot Khó: hạ/bị hạ 2,01 so với 1,83. 0 = tắt |
| `duel_shots`, `duel_window_s`, `duel_avoid_s`, `duel_min_dist` | Chống đấu súng bế tắc: bắn một xe địch từ xa (≥ `duel_min_dist` = 8 ô) dọc một trục `duel_shots` (6) lần trong `duel_window_s` (8) giây mà nó vẫn sống (đạn đối đầu triệt tiêu) → `duel_avoid_s` (10) giây không bắn nó từ xa theo trục đó nữa, xe săn vòng sang trục vuông góc. Địch rời chỗ cũ hoặc lại gần thì bắn lại bình thường. Sửa lỗi log thật: xe săn đứng ở điểm hồi sinh bắn xuống cột dài 22 ô suốt 60 s. `duel_shots` = 0 để tắt |
| `duel_close_shots` | Như trên cho phát bắn gần (< `duel_min_dist`): `duel_close_shots` (12) lần mà địch vẫn sống → bế tắc. Sửa lỗi log thật: bắn một xe cách 7 ô suốt 16 lượt. Thử: 12: 2,39 · 8: 2,41 · 0 (tắt): 2,10. 0 để tắt |

## Gợi ý điều chỉnh giữa trận (sửa plan.json hoặc control.json)
- Địch dồn quân vây nhà ta → `fortress` hoặc `balanced` với `roles=siege,defend,defend,hunt`.
- Địch thủ chặt nhà, ta mất nhiều xe khi tiếp cận → `hunter` một lúc để kiếm điểm, rồi quay lại `siege`.
- Nhiều ⭐ xuất hiện trong lúc giáp → `collector` (⭐3 bắn thủng thép mở thêm vị trí bắn).
- Bị từ chối lệnh liên tục → xem `rejected` trong log (lý do + ô bị chặn); runner tự phạt ô đó, đi vòng, 3 lần thì lùi ra.
- Gặp hàng rào đạn → runner tự xử lý (mục Hàng rào đạn); muốn dồn lực phá nhanh: `plan.json` cho 2 xe vai `breaker`.

## Thêm chiến thuật mới
Thêm một lớp vào `scripts/bco_brain.py`:
```python
@register
class Ambush(Strategy):
    name = "ambush"
    summary = "2 xe phục giữa sân săn xe, 2 xe vây hông trái."
    def roles(self, game, memory):
        return ["hunt", "hunt", "siege_left", "siege_left"]
```
Xem quyết định của nó: `bco.py analyze bco-data/CODE/state-latest.json --side bottom --strategy ambush`.
