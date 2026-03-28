# 秒接AI Agent 防坑手册

> 来源：KiKKO Ramen agent 开发过程中踩过的所有坑
> 适用于：所有新餐厅 agent 开发
> 规则：**每个坑都有真实案例，不是理论推测**

---

## 🔴 致命坑（会导致订单丢失或客户投诉）

### 坑 1：注册了 place_order tool → 客户说 Yes 后静音 3-10 秒

**发生了什么：**
LLM 看到 place_order tool 就会调它。调用期间 `speak_during_execution=False` → 客户听到的是死寂。然后 LLM 还会把 "Order confirmed by customer." 念给客户听。

**怎么避免：**
```
❌ 不要注册 place_order tool
❌ 不要注册 notify_order tool
✅ 订单提交走 post-call webhook（通话结束后服务器自动处理）
✅ 客户说 Yes → AI 说再见 → end_call → 服务器自动提交
```

---

### 坑 2：Prompt 里的价格和 menu 数据不一致

**发生了什么：**
Prompt 写 R9 = $14.95，但 menu 数据是 $13.95。AI 报给客户一个价格，实际收另一个价格。客户看到付款链接金额不对 → 投诉。

**怎么避免：**
```
✅ 价格只在 menu.py 里维护一份
✅ Prompt 里写价格时必须从 menu.py 复制，不要手打
✅ 每次改价格，搜索所有文件确认全部改了
✅ check_agent.py 里写价格验证测试
```

---

### 坑 3：Redis 缓存 TTL 太短 → 长通话订单丢失

**发生了什么：**
validate_order 缓存订单到 Redis，TTL 设了 5 分钟。复杂的 poke bowl 订单通话超过 5 分钟 → 缓存过期 → post-call webhook 找不到订单 → 订单丢了。

**怎么避免：**
```
✅ Redis 缓存 TTL 至少 30 分钟（1800 秒）
✅ post-call webhook 有 transcript fallback（从对话记录恢复订单）
```

---

### 坑 4：validate_order description 还在提 place_order

**发生了什么：**
Tool description 写着 "Fix issues before calling place_order"，但 place_order 已经删了。LLM 读到这句话会困惑 → 不知道验证完干嘛。

**怎么避免：**
```
✅ 删掉 tool 后，搜索所有 description 和 prompt，确认没有残留引用
```

---

## 🟡 高频坑（每家餐厅都会遇到）

### 坑 5：AI 问了不该问的选项（概念泄露）

**发生了什么：**
- Ramen 被问 "which base would you like?" — base 是 poke bowl 的概念，不是 ramen 的
- Bubble tea 被问 "regular or large?" — bubble tea 没有 size
- 不需要选择的菜被问 "pork or chicken?" — 这个菜只有一种

**怎么避免：**
```
✅ Prompt 里加防护规则（CRITICAL 级别，大写）：

CRITICAL — only ask choices listed above. NEVER invent choices.
- [你的菜品类型] does NOT have [不存在的选项]
- If an item is NOT in the REQUIRED CHOICES list, just confirm it and move on.
```

**具体写法：** 把每个品类不需要的选项明确列出来。比如：
```
- Ramen does NOT have "base" — only poke bowls have bases.
- Bubble tea does NOT have sizes — only poke bowls have sizes.
- Fried rice does NOT need protein choice.
```

---

### 坑 6：客户说 item code（R5、A6）听不懂

**发生了什么：**
客户说 "r five"，STT 输出 "r five"（两个词），menu lookup 找 "r five" → 匹配到 "French Fries" 而不是 R5。

**原因：** STT 会把字母和数字分开说，比如 "r five"、"dee two"、"bee tee nine"。

**怎么避免：**
```
✅ 复制 _normalize_spoken_code() 函数（口语编号归一化器）
   自动把 "r five" → "r5"、"dee two" → "d2"、"bee tee nine" → "bt9"

✅ VOCAB 里每个菜品都要加 item code 别名：
   "general tso chicken": ["general tso", "c1"]

✅ 不要靠 fuzzy matching 处理编号 — fuzzy matching 会乱匹配
```

---

### 坑 7：VOCAB fuzzy matching 匹配到错误的菜

**发生了什么：**
- "eel sauce"（鳗鱼酱，poke 配料）→ 被匹配成 "Unagi Don"（鳗鱼饭，$21.95）
- "sushi rice" → 被匹配成 "white rice"
- "chicken" → 被匹配成 "Cheese Cake"（最短匹配 bug）
- "two scoops of shrimp" → 被匹配成 "regular"

**怎么避免：**
```
✅ VOCAB 初始版本只写 exact alias，不写 fuzzy
✅ fuzzy matching 的 confidence threshold 设高一点（≥ 0.80）
✅ 不要用 fuzzy matching 来区分 poke 配料和正式菜品
✅ 从真实通话记录里提取 STT 错误，不要自己猜
```

---

### 坑 8：同名菜品跨品类导致价格错误

**发生了什么：**
- "Chicken Katsu" 既是 appetizer（A13, $7.95）又是 dinner（D6, $15.95）
- "Teriyaki Chicken" 既是 lunch bento（L1, $11.95）又是 dinner（D1, $17.95）
- AI 默认选了贵的 → 客户付多了

**怎么避免：**
```
✅ Prompt 里列出所有歧义菜品，要求 AI 主动问：
   "Chicken Katsu — did you mean the appetizer for $7.95 or the dinner for $15.95?"

✅ Lunch vs Dinner 要根据时间自动判断：
   午餐时段 → 默认问是 lunch 还是 dinner
   晚餐时段 → 直接用 dinner 价格
```

---

### 坑 9：Poke bowl 组件被当成独立菜品

**发生了什么：**
客户说 "large poke bowl, sushi rice, 3 scoops shrimp, tofu, edamame, eel sauce"
validate_order 把每个词分开匹配：
- "tofu" → Agedashi Tofu ($6.95)
- "edamame" → Edamame appetizer ($4.95)
- "eel sauce" → Unagi Don ($21.95)
- 总价 $91.65（应该是 $15.95）

**怎么避免：**
```
✅ 如果你的餐厅有 poke bowl 或类似的 build-your-own 菜品：
   - validate_order 的 parser 必须先检测 "poke bowl" 关键词
   - 检测到后，后面的配料词不要当独立菜品处理
   - 参考 KiKKO 的 poke segment merger 逻辑

❌ 如果你的餐厅没有 build-your-own 菜品 → 不需要这个逻辑，直接删掉
```

---

### 坑 10：客户说 "without boba" 但 AI 反复问 boba

**发生了什么：**
validate_order 检查 boba 选项时，"without boba" 被标记为 MISSING REQUIRED CHOICE → AI 反复问。

**原因：** 代码把 "no boba" 当成"没选" 而不是"选了不要"。

**怎么避免：**
```
✅ 可选项的默认值应该是"不选"（不是"必选"）
✅ "without X" / "no X" = 客户明确选了不要，不是没选
✅ 对于 add-on 类选项（boba、extra cheese 等）：
   - 客户说 "with X" → 加
   - 客户说 "without X" / "no X" → 不加
   - 客户没提 → 不加（默认不加，不要问）
```

---

## 🟢 小坑（容易避免但容易忘）

### 坑 11：setup 脚本每次创建新 ID

**发生了什么：**
`setup_xxx.py` 每次运行都调 `create-retell-llm` + `create-agent` → 生成新的 LLM ID 和 Agent ID → 旧的变孤儿 → Twilio 还指向旧 ID → 电话打不通。

**怎么避免：**
```
✅ setup 脚本应该用 PATCH（更新现有）而不是 POST（创建新的）
✅ 把线上 LLM_ID 和 AGENT_ID 写死在脚本里
✅ 加 --create 参数才允许创建新的（第一次用）
```

---

### 坑 12：菜品标记 spicy 但实际不辣

**发生了什么：**
Gyoza（饺子）被标记 `"spicy": True` → AI 说 "That's spicy, is that OK?" → 客户困惑。

**怎么避免：**
```
✅ spicy 标记只给真正辣的菜
✅ 如果菜可以选辣不辣（比如 Miso Ramen），不要标 spicy，而是加到 REQUIRED CHOICES
```

---

### 坑 13：盖饭类菜品被问 rice choice

**发生了什么：**
Beef Gyudon（牛肉盖饭）和 Unagi Don（鳗鱼饭）是"盖饭" — 米饭是菜的一部分，不是配菜。但 CHOICE_REQUIREMENTS 把它们标了需要选 White/Fried Rice → AI 问了一个不合理的问题。

**怎么避免：**
```
✅ 盖饭/盖浇饭/拌饭类菜品不需要问 rice choice
✅ CHOICE_REQUIREMENTS 只写真正可以选择的
```

---

### 坑 14：Prompt 说 "不要问名字" 但订座需要名字

**发生了什么：**
Prompt 全局规则："Never ask for customer name or phone number."
但 make_reservation tool 要求 customerName（必填）→ AI 不知道该不该问 → 行为不稳定。

**怎么避免：**
```
✅ 全局规则加例外：
   "Never ask for name or phone — EXCEPT for reservations (name required)."
```

---

### 坑 15：FeiE 云打印超时

**发生了什么：**
FeiE API 在中国，Railway 在美国。15 秒超时 → 经常 timeout → 打印失败。
`TimeoutError()` 的 str() 是空的 → 日志只显示 "FeiE print error: "（看不到错误原因）。

**怎么避免：**
```
✅ FeiE 超时设 30 秒以上
✅ 加重试（失败后等 2 秒再试一次）
✅ 异步执行（asyncio.create_task），不阻塞主流程
✅ 错误日志加 traceback.format_exc()
```

---

### 坑 16：begin_message 期间客户说话 AI 听不到

**发生了什么：**
Retell 的 begin_message 是预录的 greeting，播放期间 LLM 还没初始化 → 客户在 greeting 期间说的话 AI 完全听不到。

**怎么避免：**
```
✅ Prompt 里加 BUFFERED MESSAGES 规则：
   "When you see multiple customer messages at once, focus on the LAST meaningful message."
✅ begin_message 不要太长（让客户少等）
```

---

### 坑 17：取餐时间在不同地方写了不同的值

**发生了什么：**
Prompt 说 10-30 min，setup 文件说 20-50 min，SMS 模板说 10-30 min → 不同渠道告诉客户不同的时间。

**怎么避免：**
```
✅ 取餐时间只在一个地方定义，其他地方引用
✅ 搜索所有文件确认一致
```

---

### 坑 18：混合订单（ramen + poke）丢菜品

**发生了什么：**
客户说 "I want a tonkotsu ramen and a poke bowl with..."
parse_full_order 检测到 poke → 整个句子送 poke parser → ramen 丢了。

**怎么避免：**
```
✅ 混合订单要先分段（按 "and" / 逗号切）
✅ 每段独立判断：是 item code？是已知菜名？还是 poke 组件？
✅ 非 poke 段提取为 "ALSO ORDERED: xxx"
```

---

## 📋 新餐厅上线前检查清单

把这个清单过一遍，全部 ✅ 才能上线：

```
价格
□ Prompt 里的价格和 menu.py 完全一致
□ 没有价格写在两个地方不一样的情况
□ Tax rate 正确

选项
□ REQUIRED CHOICES 只包含真正需要选的
□ Prompt 有 "NEVER invent choices" 防护规则
□ 盖饭类不问 rice choice
□ 不辣的菜没标 spicy

Tools
□ 只有 7 个 tool（没有 place_order / notify_order）
□ 所有 URL 指向正确的服务器
□ validate_order description 没有提 place_order
□ end_call description 不要求 "order placed" 前提

编号
□ 所有 item code 在 VOCAB 里有别名
□ _normalize_spoken_code 函数已复制
□ "r five" / "dee two" 等口语编号可以正确解析

Prompt
□ 有 BUFFERED MESSAGES 规则
□ 有 LISTEN CAREFULLY 规则
□ 有 ORDER MEMORY 规则
□ 营业时间正确
□ 取餐时间全局一致
□ "Never ask name" 有预约例外

服务器
□ 没有 KiKKO / 旧餐厅的残留信息
□ Redis TTL ≥ 1800 秒
□ FeiE 超时 ≥ 30 秒 + 重试
□ post-call webhook 有 transcript fallback

测试
□ 每个菜品都打 Web Call 测过
□ 价格全部正确
□ 编号点单可用
□ "Yes" 后无长时间静音
□ 非营业时间正确拒绝
```
