# 防撞曲调度、冷却期、生命周期与并发锁

> 账号规范化、多键过滤与 `os.link` 排他锁由 `scripts/bgm_kit.py` 执行。

## 一、4 项禁令与多键去重

1. 禁硬编码曲名或兜底曲，一律走目录过滤与台账预约；`committed`/`published` 永不自动过期。
2. 默认严守跨号 **`336h`（14 天）**冷却；越界（`<0` 或超曲长）硬抛 `OFFSET_OUT_OF_RANGE`，禁回退 `0.0s` 或循环。
3. **多键并集去重**：独立匹配 `track_id`（含历史 `bgm_id`/文件名）、`sha256`、`reuse_family_id` 任一即判重；账号剥前导 `#` 去零大写（`##007 == 7`）。
4. **7 步硬过滤**：① `status=="active"` ② 剔 `is_holiday==true` ③ Tier 1 验 `now - collected_at <= 168h`
   ④ `spark_ads`/`paid_ads` 仅放 `commercial_cleared` + `spark_ads_eligible==true` ⑤ 偏移合法 ⑥ 同号永久排除 ⑦ 跨号冷却排除。

## 二、自然流周策略、抽样与并发锁

- **`max_organic_accounts_per_week`（`1|2|3`，默认 `1`）**：`2/3` 仅在双方均为 `organic_direct_mix` + `commercial_cleared` 时走 `<168h` 周窗；
  TK↔IG 同片豁免须互认 **`pair_proof`** + 绑定 `video_sha256`（禁传递配对）；冷却异常 Fail-Closed；重放参数冲突报 `REQUEST_ID_CONFLICT`。
- **抽样与生命周期**：Tier 权重（`1.5 > 1.2 > 1.0`）+ 可复现 `random.Random(seed)`；`reserved → committed → published`（仅弃片 `released`），
  进 `committed`/`published` 必传实时 `--catalog` 复核 `permitted==true`。
- **并发与 WAL**：写入与 `scaffold` 共用排他锁；Windows 权限受限 Fail-Closed 禁删锁；恢复遇第三版本停机保现场；`allocate-batch` 全有或全无。
