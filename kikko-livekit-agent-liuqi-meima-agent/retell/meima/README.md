# 刘奇今日任务：用 AI 为美马餐厅创建电话 Agent

> 日期：2026-03-28
> 餐厅：美马（Meima）
> 方法：以 KiKKO Ramen 的 English Agent 为模板，让 AI 帮你改
> 预计：今天完成初版，明天测试

---

## 工作方式：你 + AI 配合

你不需要从零写代码。流程是：
1. **你把本文档 + 参考文件给 AI（Claude Code / Cursor）**
2. **AI 按步骤执行，你检查关键输出**
3. **你只需要人工确认的地方我会标 ⚠️ 人工检查**

---

## 第一步：给 AI 读参考文件

把以下 prompt 复制给你的 AI 助手：

```
请读以下文件，理解 KiKKO Ramen AI 电话 Agent 的完整架构：

1. retell/kikko/HANDOFF.md — 架构概述和技术文档
2. retell/kikko/kikko_llm_config_live.json — 线上 prompt 和 tools 配置（source of truth）
3. retell/kikko/kikko_sms_server.py — 主服务器代码
4. retell/kikko/kikko_sms_menu.py — 菜单数据结构
5. retell/kikko/kikko_fuzzy_vocab.py — STT 错误映射表

读完后告诉我你理解了什么，等我给你美马餐厅的信息。
```

---

## 第二步：给 AI 美马餐厅信息

把你收集好的美马信息给 AI，格式如下：

```
现在基于 KiKKO 架构，为以下餐厅创建一个新的 AI 电话 Agent：

餐厅名：[美马 / Meima]
英文名：[Meima Restaurant]
地址：[xxx]
电话：[xxx]
营业时间：[Mon-Sun xx:xx-xx:xx]
时区：[America/xxx]
Tax Rate：[x.xx%]
老板电话：[xxx]

菜单（完整）：
[粘贴菜单信息]

需要选择的菜品：
[比如：哪些菜需要选 spicy level、哪些需要选 rice type、哪些需要选 size]
```

---

## 第三步：让 AI 创建文件

给 AI 以下指令：

```
请按照 KiKKO 的架构，创建以下文件（放在 retell/meima/ 目录下）：

1. meima_menu.py — 菜单数据，参考 retell/kikko/kikko_sms_menu.py 的结构
2. meima_vocab.py — VOCAB 表，参考 retell/kikko/kikko_fuzzy_vocab.py
3. meima_server.py — 主服务器，复制 kikko_sms_server.py 然后替换所有餐厅信息
4. Dockerfile.meima — Docker 构建文件
5. check_meima.py — 自动化测试

每个文件创建完后暂停，等我确认后再做下一个。
```

---

## ⚠️ 你需要人工检查的关键点

### 检查点 1：菜单价格（meima_menu.py）

AI 生成菜单后，**逐项对比原始菜单**：

```
⚠️ 人工检查清单：
□ 每个菜品价格和纸质菜单完全一致（精确到分）
□ 每个菜品 code 唯一且有规律（A1, A2... E1, E2...）
□ spicy 标记准确（辣的标 True，不辣的标 False）
□ CHOICE_REQUIREMENTS 只包含真正需要问的选项
□ 没有遗漏菜品
□ 没有重复菜品
```

**我们在 KiKKO 踩过的坑：**
- ❌ D5 牛丼被标记需要选 rice，但牛丼本身就是盖饭（不需要选）
- ❌ A6 饺子被标记为 spicy，但饺子不辣
- ❌ BT11 Avocado Tea 被漏掉了
- ❌ Bubble tea 价格在不同地方不一致（$4.95 vs $5.95）

**教训：菜单数据错了，后面全部都会错。这一步多花时间是值得的。**

---

### 检查点 2：VOCAB 表（meima_vocab.py）

告诉 AI：

```
VOCAB 表初始版本的规则：
1. 每个菜品加 2-3 个常见的口语变体（不需要 STT 错误，那些后期训练加）
2. 每个菜品加 item code 别名（A1, a1, a one, a 1）
3. 复制 _normalize_spoken_code() 函数（口语编号归一化器）— 这个是通用的
4. 不要自己编 STT 错误映射 — 只有真实通话记录里才知道 STT 会怎么听错
```

```
⚠️ 人工检查清单：
□ 每个菜品至少有 name + 1-2 个别名 + item code
□ _normalize_spoken_code 函数已复制
□ 没有把 poke bowl 的配料写进 MENU_ITEMS（如果不是 poke 餐厅的话）
□ resolve_menu_text 函数可以正常运行
```

**我们在 KiKKO 踩过的坑：**
- ❌ 50 个 item code 没有加到 VOCAB → 客户说 "R5" 或 "r five" 完全听不懂
- ❌ VOCAB 用 fuzzy matching 会把 "eel sauce" 匹配成 "Unagi Don"（鳗鱼饭）
- ❌ "sushi rice" 在 menu context 里被 fuzzy 匹配到 "white rice"
- ❌ parse_full_order 把 poke bowl 的配料当成独立菜品（$91 而不是 $16）

**教训：VOCAB 的 fuzzy matching 会乱匹配。初始版本宁可少写，后期从真实通话加。**

---

### 检查点 3：System Prompt

告诉 AI：

```
写 System Prompt 时必须遵守的规则：

1. REQUIRED CHOICES 列表必须和 meima_menu.py 的 CHOICE_REQUIREMENTS 完全一致
2. 加这条防护规则："CRITICAL — only ask choices listed above. NEVER invent choices."
3. 如果餐厅没有 poke bowl → 删掉所有 poke 相关内容
4. 如果餐厅没有 lunch special → 删掉 lunch bento 时间限制
5. ITEM CODES 部分要列出所有编号和对应菜名+价格（至少列主要品类）
6. 不要在 prompt 里放 place_order 或 notify_order — 订单提交是 post-call webhook 自动做的
7. ORDER FLOW 最后一步是：客户说 Yes → 说 farewell → end_call。就这样，不需要调任何提交工具。
```

```
⚠️ 人工检查清单：
□ Prompt 里的价格和 meima_menu.py 完全一致
□ Prompt 里的营业时间和实际营业时间一致
□ REQUIRED CHOICES 和 CHOICE_REQUIREMENTS 一致
□ 没有提到 place_order 或 notify_order
□ 有 "NEVER invent choices" 防护规则
□ 有 "LISTEN CAREFULLY — Don't re-ask info the customer already gave"
□ 有 "NEVER say: absolutely, certainly, of course, no problem..."
□ 有 banned narration: "Let me try", "I'm not finding that"
```

**我们在 KiKKO 踩过的坑：**
- ❌ Prompt 说 R9 是 $14.95 但 menu 数据是 $13.95 → 报价不一致
- ❌ Prompt 说 "Don't call place_order" 但 place_order tool 还在 → LLM 还是调了 → 静音
- ❌ Prompt 说 "Never ask name" 但 reservation 需要 name → 互相矛盾
- ❌ 取餐时间 prompt 说 10-30 min，setup 文件说 20-50 min → 不统一
- ❌ Bubble tea 被问 "regular or large?" — 因为 prompt 没写 "bubble tea 没有 size"
- ❌ Ramen 被问 "which base?" — 因为 poke bowl 的 base 概念泄露到了 ramen

**教训：Prompt 里每条规则都要和实际数据对齐。AI 很聪明但也很容易"发明"不存在的选项。必须用 CRITICAL 规则明确禁止。**

---

### 检查点 4：Tool 配置

告诉 AI：

```
Retell Agent 需要注册 7 个 tools（和 KiKKO 完全一样的结构）：
1. resolve_menu_item — URL 改成新服务器
2. parse_full_order — URL 改成新服务器（如果没有 poke bowl 可以简化或去掉）
3. validate_order — URL 改成新服务器
4. make_reservation — URL 不变（miaojieai.com/api/reservations）
5. transfer_call — URL 改成新服务器
6. init_sms_order — URL 改成新服务器
7. end_call — 类型是 end_call，没有 URL

不要注册 place_order 或 notify_order！

validate_order 的 speak_during_execution 必须是 True，execution_message 是 "One moment."
end_call 的 speak_after_execution 必须是 False。
```

```
⚠️ 人工检查清单：
□ 只有 7 个 tools（不是 8 个或 9 个）
□ 没有 place_order
□ 没有 notify_order
□ 所有 URL 指向新服务器（不是 KiKKO 的服务器！）
□ validate_order 的 description 没有提到 "place_order"
□ end_call 的 description 不要求 "order is placed" 作为前提条件
```

**我们在 KiKKO 踩过的坑：**
- ❌ place_order tool 存在 → LLM 在客户说 Yes 后调 place_order → 3-10 秒静音
- ❌ place_order 的 speak_during_execution=False → 完全无声
- ❌ LLM 说出 "Order confirmed by customer."（execution_message 参数被念出来）
- ❌ validate_order description 说 "fix before calling place_order" 但 place_order 已删 → LLM 困惑

**教训：不需要的 tool 就不要注册。LLM 看到 tool 就会想用。**

---

### 检查点 5：服务器代码（meima_server.py）

```
⚠️ 人工检查清单：
□ 所有硬编码的 KiKKO 信息已替换（搜索 "KiKKO", "kikko", "Beaumont", "3050"）
□ import 指向新的 menu 和 vocab 文件
□ Store ID 已替换
□ Tax rate 已替换
□ 营业时间已替换
□ 打印模板 header 已替换
□ SMS 模板文字已替换
□ Telegram 通知模板已替换
□ 如果没有 poke bowl → parse_full_order 的 poke 逻辑已删除/简化
□ Dockerfile 里 sed 命令的文件名已更新
```

---

## 第四步：部署和测试

告诉 AI：

```
帮我在 Railway 上部署美马 Agent：
1. 创建新 Service（在 crazy-seafood-retell-webhook project 下）
2. 设置所有环境变量
3. 部署
4. Health check
5. 创建 Retell LLM + Agent
6. 不需要配 Twilio 号码，先用 Web Call 测试
```

---

## 第五步：用 Web Call 逐项测试

**不要打真实电话！用 Retell 后台的 Web Call 测试。**

1. 登录 https://app.retellai.com
2. 找到美马 agent
3. 点 **"Test"** → **Web Call**

**测试原则：一个一个测，出错立刻挂，立刻修！**

```
⚠️ 重要：
- 每次只测一个场景
- agent 回答错了 → 立刻挂断 → 记录问题 → 修改 → 重测这个场景
- 这个场景没问题了 → 才测下一个
- 不要跳过任何 bug！
```

**测试清单（按顺序）：**

**第 1 轮：AI 能说话吗？**
- [ ] 1.1 Web Call 拨入 → 听到 greeting → AI 问你要什么
  - 出错？→ 检查 begin_message 和 prompt

**第 2 轮：基础点单**
- [ ] 2.1 说一个菜名 → AI 正确识别
- [ ] 2.2 如果有选项（size/spicy 等）→ AI 正确询问
- [ ] 2.3 说 "That's all" → AI 报回价格
  - ⚠️ **价格和菜单完全一致？** 差一分就是 bug！
- [ ] 2.4 说 "Yes" → AI 说再见
  - ⚠️ **说完 Yes 后有没有长时间静音？** 有的话 = bug

**第 3 轮：编号点单**
- [ ] 3.1 说 item code（比如 "A1", "C5"）→ AI 正确识别
  - ⚠️ 如果说 "A one" 或 "C five" 听不懂 → VOCAB 缺编号映射

**第 4 轮：多菜品**
- [ ] 4.1 点两个菜 → 价格加总正确
- [ ] 4.2 点三个菜 → 价格正确

**第 5 轮：边界**
- [ ] 5.1 问营业时间 → 正确
- [ ] 5.2 说不存在的菜 → 不应该接受
- [ ] 5.3 要转经理 → 正确处理

---

## 总结：今天要完成的

- [ ] 给 AI 读 KiKKO 参考文件
- [ ] 给 AI 美马餐厅信息
- [ ] AI 生成 meima_menu.py → **你检查价格**
- [ ] AI 生成 meima_vocab.py → **你检查别名**
- [ ] AI 生成 System Prompt → **你检查规则和价格**
- [ ] AI 生成 meima_server.py → **你搜索 KiKKO 残留**
- [ ] AI 部署到 Railway
- [ ] AI 创建 Retell Agent
- [ ] 打 3 通测试电话

**核心原则：AI 做 80% 的重复工作，你做 20% 的人工检查。检查重点是价格、规则、ID 是否正确。**
