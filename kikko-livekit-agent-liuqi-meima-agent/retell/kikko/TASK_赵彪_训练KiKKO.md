# 赵彪任务：训练 KiKKO Ramen AI Agent

> 负责人：赵彪
> 目标：把 KiKKO agent 从 56% 成功率提升到 90%+，达到商用标准
> 预计周期：1-2 周

---

## 你的角色

你是 KiKKO Ramen AI 电话 agent 的 **训练师**。你的工作不是写代码，而是：
1. 打电话测试，发现问题
2. 听通话记录，找 STT 错误
3. 更新 VOCAB 表（STT 纠错映射）
4. 调整 prompt（AI 的行为规则）
5. 用自动化测试验证改动

---

## 第一天：环境准备

### 1. 安装工具
```bash
# Railway CLI
brew install railwayapp/tap/railway

# 连接到项目
cd ~/Downloads/live-kit-agent-spanishtesting
railway link  # 选择 crazy-seafood-retell-webhook → kikko-sms-server
```

### 2. 设置环境变量
```bash
export RETELL_API_KEY="$RETELL_API_KEY"
```

### 3. 验证环境
```bash
# 跑测试 — 必须 93/94 通过
python retell/kikko/check_agent.py

# 检查服务器
curl https://kikko-sms-server-production.up.railway.app/health
```

### 4. 开启测试模式（非营业时间测试用）
```bash
railway variables --set "TESTING_BYPASS_HOURS=true"
railway up  # 重启生效
```

---

## 每日工作流程

### Step 1：打 5-10 通测试电话
拨打 **(409) 297-5749**，模拟不同场景：

**必测场景清单：**
- [ ] 点一碗 ramen（说编号 "R5"）
- [ ] 点一碗 ramen（说名字 "tonkotsu ramen"）
- [ ] 点 bubble tea + 说要/不要 boba
- [ ] 点 poke bowl，一句话说完所有配料
- [ ] 点 poke bowl，逐步回答问题
- [ ] 混合订单：ramen + poke + boba
- [ ] 用 item code 点单：R1, A6 pan fried, BT9 with boba
- [ ] 说 "that's all" 后确认价格
- [ ] 确认后说 "Yes" 观察延迟
- [ ] 问营业时间
- [ ] 要求转接经理
- [ ] 说 "text" 测试短信点餐
- [ ] 说模糊的词（故意含糊发音）

### Step 2：查看通话记录
```bash
# 列出最近 10 通
curl -s "https://api.retellai.com/v2/list-calls" \
  -H "Authorization: Bearer $RETELL_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"sort_order":"descending","limit":10}'

# 查看具体通话（替换 CALL_ID）
curl -s "https://api.retellai.com/v2/get-call/CALL_ID" \
  -H "Authorization: Bearer $RETELL_API_KEY" | python3 -m json.tool
```

重点看：
- `transcript_object` — 对话文字
- `transcript_with_tool_calls` — AI 调了哪些工具，返回什么
- `call_analysis.call_successful` — Retell 认为通话是否成功
- `call_analysis.user_sentiment` — 客户情绪

### Step 3：发现问题 → 分类

| 问题类型 | 例子 | 修什么 |
|----------|------|--------|
| STT 听错 | "shank" → 应该是 "shrimp" | 改 `kikko_fuzzy_vocab.py` |
| AI 问了不该问的 | ramen 问 "what base?" | 改 Retell prompt |
| 价格算错 | poke bowl 算成 $91 | 改 `kikko_sms_server.py` |
| AI 没听到客户说的 | 客户说了 "no boba" 还问 | 改 Retell prompt |
| 工具返回错误 | validate_order 报 NOT FOUND | 改 `kikko_fuzzy_vocab.py` 或 `kikko_sms_menu.py` |

### Step 4：修改 VOCAB（最常见的修改）

文件：`retell/kikko/kikko_fuzzy_vocab.py`

**加 STT 错误映射：**
```python
# 在 MENU_ITEMS 字典里找到对应的菜名，加入新的别名
"tonkotsu ramen": ["tonkotsu", "tong kotsu", "tonkatsu ramen", "r1", "r one",
                    "新发现的STT错误写在这里"],
```

**加完后验证：**
```bash
# 语法检查
python3 -c "import retell.kikko.kikko_fuzzy_vocab"

# 测试你加的映射
python3 -c "
from retell.kikko.kikko_fuzzy_vocab import resolve_menu_text
r = resolve_menu_text('你加的新词', context='menu')
print(r)
"
```

### Step 5：部署 + 验证
```bash
# 安全部署（会自动跑 94 项测试）
python retell/kikko/deploy_safe.py

# 如果测试通过 → 重新打电话验证
```

---

## 修改 Prompt 的方法

**查看当前 prompt：**
```python
import requests
r = requests.get("https://api.retellai.com/get-retell-llm/llm_0d94d566df9239bf7bb71e55920d",
                 headers={"Authorization": "Bearer $RETELL_API_KEY"})
print(r.json()["general_prompt"])
```

**修改 prompt：**
```python
import requests
requests.patch("https://api.retellai.com/update-retell-llm/llm_0d94d566df9239bf7bb71e55920d",
               headers={"Authorization": "Bearer $RETELL_API_KEY",
                         "Content-Type": "application/json"},
               json={"general_prompt": "新的完整 prompt 内容"})
```

**改完后必须：**
1. 跑 `check_agent.py` — 93/94 是底线
2. 打 3 通电话验证
3. 更新 `kikko_llm_config_live.json` 快照

---

## 成功标准

| 指标 | 当前 | 目标 |
|------|------|------|
| check_agent.py 通过率 | 93/94 | 93/94（不能降） |
| 日报成功率 | 56% | ≥ 85% |
| 日报差评率 | 0% | ≤ 5% |
| STT NO_MATCH 次数 | 3/天 | ≤ 1/天 |
| 概念泄露（ramen问base等） | 2 | 0 |

---

## 铁律

1. **不要直接 `railway up`** — 用 `deploy_safe.py`
2. **不要跑 `setup_kikko_llm_agent.py --create`**
3. **改 prompt 后必须跑 check_agent.py**
4. **VOCAB 只从真实通话记录提取，不要自己编**
5. **不要在营业时间部署（Beaumont CT 时区 11AM-10PM）**
6. **不确定的改动先问 Jade**
