# KiKKO Ramen AI Agent — 同事交接文档

> 最后更新：2026-03-28
> 测试通过率：93/94（唯一未通过：Agent 未 publish）

---

## 一、项目概述

KiKKO Ramen & Poke 的 AI 电话接单系统。客户打电话 → AI 接听 → 点单 → 确认 → 挂断 → 服务器自动提交订单 + 发短信 + 打印小票。

**餐厅信息：**
- 地址：3050 Dowlen Rd Suite N, Beaumont TX 77706
- 电话：(409) 554-8015
- AI 电话：+1 (409) 297-5749（Twilio → SIP → Retell）
- 营业时间：Mon-Thu 11AM-9:30PM, Fri-Sat 11AM-10PM, Sun 11AM-9:30PM (CT)

---

## 二、技术架构

```
客户拨打 (409) 297-5749
        ↓
    Twilio (时间判断)
     ↙        ↘
 营业中      关门
   ↓          ↓
 SIP → Retell AI    播放语音留言
   ↓
 gpt-4.1 LLM (prompt + 7 tools)
   ↓
 FastAPI Server (Railway)
   ↓
 validate_order → Redis 缓存
   ↓
 通话结束 → post-call webhook
   ↓
 提交订单到 miaojieai.com → SMS 通知 → Telegram 通知 → FeiE 打印
```

**关键服务：**
| 服务 | 位置 |
|------|------|
| 电话路由 | Twilio |
| AI 语音 | Retell AI (STT → LLM → TTS) |
| Webhook Server | Railway (`kikko-sms-server`) |
| 订单/支付 | miaojieai.com (Stripe) |
| 缓存 | Railway Redis |
| 通知 | Telegram Bot + Twilio SMS |
| 打印 | FeiE 云打印 (中国API，30s超时) |

---

## 三、代码结构

```
retell/kikko/
├── kikko_sms_server.py        # 主服务器（~3800行）— 所有 tool 端点、订单处理、监控
├── kikko_fuzzy_vocab.py       # STT 错误映射表（200+ 映射）+ 口语编号归一化器
├── kikko_sms_menu.py          # 菜单数据（114 items）+ 选项要求
├── setup_kikko_llm_agent.py   # Retell LLM 配置（prompt + tools）— 更新现有，不创建新的
├── check_agent.py             # 自动化测试（94 项）
├── deploy_safe.py             # 安全部署脚本（语法检查 → 测试 → 部署 → 验证）
├── kikko_llm_config_live.json # 线上配置快照（prompt + tools 的 source of truth）
├── run_kikko_tests.py         # Retell 仿真测试（41 cases）
├── create_test_cases.py       # 测试用例定义
├── Dockerfile.kikko_sms       # Docker 构建文件
└── HANDOFF.md                 # 本文档
```

---

## 四、核心 ID 和凭证

| 项目 | 值 | 位置 |
|------|-----|------|
| Retell API Key | `$RETELL_API_KEY` | Railway env: `RETELL_API_KEY` |
| LLM ID | `llm_0d94d566df9239bf7bb71e55920d` | Retell 后台 |
| Agent ID | `agent_a1e926f6742c48b30dfbbf8eca` | Retell 后台 |
| Store ID | `a42b92cc-1096-4990-b06d-96bf0bc73e72` | miaojieai.com |
| Twilio 号码 | `+14092975749` | Twilio Console |
| Railway Project | `crazy-seafood-retell-webhook` | Railway |
| Railway Service | `kikko-sms-server` | Railway |

**环境变量（Railway）：** 20+ 个，包括 Twilio/Redis/Telegram/FeiE/API 凭证。不要在代码里硬编码。

---

## 五、日常操作 SOP

### 部署代码变更
```bash
# 安全部署（推荐）— 自动测试 → 部署 → 验证
python retell/kikko/deploy_safe.py

# 紧急 hotfix（跳过部署前测试）
python retell/kikko/deploy_safe.py --skip-pre

# 只跑测试不部署
python retell/kikko/deploy_safe.py --dry-run
```
**绝对不要直接用 `railway up`！** 必须用 `deploy_safe.py`。

### 修改 Prompt / Tools
1. 直接调 Retell API 修改（不要跑 setup_kikko_llm_agent.py --create）
2. 修改后保存快照：
```python
# 在 Python 里调 API patch
requests.patch(f"https://api.retellai.com/update-retell-llm/{LLM_ID}",
               headers={"Authorization": f"Bearer {API_KEY}"},
               json={"general_prompt": new_prompt})
```
3. 跑测试验证：`RETELL_API_KEY=xxx python retell/kikko/check_agent.py`

### 查看通话记录
```bash
# 最近 5 通
curl -s "https://api.retellai.com/v2/list-calls" \
  -H "Authorization: Bearer $RETELL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"sort_order":"descending","limit":5}'

# 单通详情（含 transcript + tool calls）
curl -s "https://api.retellai.com/v2/get-call/CALL_ID" \
  -H "Authorization: Bearer $RETELL_API_KEY"
```

### 查看日报
```bash
curl -s https://kikko-sms-server-production.up.railway.app/metrics/daily
```
自动每天 9AM CT 发 Telegram 日报。

### 查看 Railway 日志
```bash
railway logs -n 50
```

### 临时开放测试（营业时间外）
```bash
railway variables --set "TESTING_BYPASS_HOURS=true"
railway up  # 重启生效
# 测试完记得关：
railway variables --set "TESTING_BYPASS_HOURS=false"
railway up
```

---

## 六、7 个注册的 Tool（LLM 可调用）

| Tool | 用途 | 关键行为 |
|------|------|----------|
| `resolve_menu_item` | 解析客户说的不清楚的菜名 | 返回 CONFIRMED / CONFIRM_WITH_CUSTOMER / NO_MATCH |
| `parse_full_order` | 解析长句子（主要是 poke bowl） | 返回结构化解析结果，自动推断 size |
| `validate_order` | 验证订单 + 算价格 | 缓存到 Redis，post-call webhook 取出提交 |
| `make_reservation` | 订座 | 直接调 miaojieai.com API |
| `transfer_call` | 转接经理 | 通过 Twilio 外呼 |
| `init_sms_order` | 发起短信点餐 | 发第一条 SMS |
| `end_call` | 挂电话 | 挂断后 post-call webhook 处理订单 |

**已删除的 Tool：** `place_order`, `notify_order` — 服务器 post-call webhook 自动处理。

---

## 七、订单流程（必须理解！）

```
1. 客户点菜 → LLM 逐项收集
2. "That's all" → LLM 调 validate_order（传 item codes）
3. validate_order 返回 ORDER VALID + 价格 → 缓存到 Redis (TTL=30min)
4. LLM 读回订单 + 总价 → "Does that sound right?"
5. 客户说 "Yes" → LLM 说 farewell → 调 end_call
6. 通话结束 → Retell 发 post-call webhook
7. post-call webhook 从 Redis 取缓存的订单
8. 提交到 miaojieai.com → 生成 Stripe 支付链接
9. 发 SMS 给客户（含支付链接）+ 发 SMS 给老板 + 发 Telegram
10. FeiE 云打印小票
```

**关键：LLM 不负责提交订单！** 只负责对话 + 调 validate_order 缓存。实际提交在 post-call webhook 里。

---

## 八、已知的限制和 TODO

### 上线前必须做
- [ ] **Publish Agent** — 当前 `is_published=False`，Retell 后台点 Publish
- [ ] **关 TESTING_BYPASS_HOURS** — 当前为 true（测试中）
- [ ] **真实电话测试** — 用非开发号码打完整流程

### 已知限制（非 bug）
| 限制 | 原因 | 影响 |
|------|------|------|
| begin_message 期间 LLM 听不到客户 | Retell 平台限制 | 客户在 greeting 期间说的话可能被忽略 |
| "Yes" 后 2-3 秒延迟 | gpt-4.1 推理延迟 | 正常范围，已优化 prompt 减少 token |
| FeiE 打印偶尔超时 | 中国 API + 美国服务器 | 已加 30s 超时 + 重试，异步不阻塞 |
| 单区域 Railway | 无冗余 | Twilio fallback 兜底（转人工） |

### 长期优化方向
| 优先级 | 项目 | 说明 |
|--------|------|------|
| P1 | Retell 仿真测试定期跑 | `run_kikko_tests.py` 目前手动跑，应该 cron |
| P1 | STT VOCAB 自动发现 | 目前手动从通话记录提取，应该自动化 |
| P2 | A/B 测试框架 | 目前无法对比不同 prompt/model |
| P2 | 指标 Dashboard | 目前只有 Telegram，应该有 Grafana |
| P3 | Redis HA | 目前单实例，应该有 sentinel |
| P3 | 多区域部署 | 目前只有一个 Railway region |

---

## 九、常见问题排查

### 客户打电话没反应
1. `curl https://kikko-sms-server-production.up.railway.app/health` — server 是否正常
2. `railway logs -n 50` — 看有没有错误
3. 检查 `TESTING_BYPASS_HOURS` — 非营业时间是否被拦截
4. Twilio Console → 检查 SIP trunk 状态

### 订单没提交
1. `railway logs -n 50 | grep "post-call"` — post-call webhook 是否触发
2. 检查 Redis — validate_order 是否缓存了订单
3. 检查 miaojieai.com — API 是否返回 200
4. Telegram 应该有报警 — 检查 bot 消息

### 打印不出来
1. `railway logs | grep FeiE` — 看超时还是数据错误
2. FeiE 凭证：`FEIE_USER`, `FEIE_UKEY`, `FEIE_SN` 在 Railway env
3. 打印机 SN：`922385008`

### STT 听不懂某个词
1. 检查 `kikko_fuzzy_vocab.py` 里有没有这个词的映射
2. 没有 → 加到 VOCAB → deploy
3. 口语编号（"r five", "dee two"）有自动归一化器，不需要逐个加

---

## 十、铁律（绝对不能违反）

1. **不要直接 `railway up`** — 用 `deploy_safe.py`
2. **不要跑 `setup_kikko_llm_agent.py --create`** — 会创建新 ID，旧的变孤儿
3. **不要在代码里硬编码 API Key** — 全部用环境变量
4. **改 prompt 后必须跑 check_agent.py** — 93/94 是底线
5. **不要在营业时间部署** — Beaumont CT 时区
6. **改完 Retell 配置后更新 kikko_llm_config_live.json** — 这是 source of truth
7. **TESTING_BYPASS_HOURS 上线前必须 false**
