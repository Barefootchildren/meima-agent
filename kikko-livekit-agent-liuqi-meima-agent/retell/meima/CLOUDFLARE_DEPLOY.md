# Cloudflare 快速部署指南

## 方案 1：本地运行 + Cloudflare Tunnel（推荐，最快）

### 前置准备

1. 安装 Python 3.12+
2. 安装 Cloudflare CLI (`cloudflared`)

---

### 第一步：设置本地环境变量

在项目根目录创建 `.env` 文件：

```bash
# .env 文件内容
API_BASE_URL=https://www.miaojieai.com
API_EMAIL=你的美马餐厅后台邮箱
API_PASSWORD=你的美马餐厅后台密码
STORE_ID=你的美马餐厅StoreID
SERVER_PUBLIC_URL=https://你的-tunnel-url.trycloudflare.com

# Retell
RETELL_API_KEY=你的RetellAPIKey

# Claude
ANTHROPIC_API_KEY=你的ClaudeAPIKey

# 其他（可选）
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
BOSS_PHONE=
PRINT_MODE=local
```

---

### 第二步：安装依赖

```bash
cd c:\Users\Administrator\Desktop\kikko-livekit-agent-liuqi-meima-agent\kikko-livekit-agent-liuqi-meima-agent

# 使用 uv 或 pip 安装依赖
uv pip install fastapi uvicorn python-multipart aiohttp pytz redis anthropic
# 或者
pip install fastapi uvicorn python-multipart aiohttp pytz redis anthropic
```

---

### 第三步：本地运行 Redis（需要！）

#### 选项 A：Docker 运行 Redis（推荐）
```bash
docker run -d -p 6379:6379 --name meima-redis redis:alpine
```

#### 选项 B：安装 Redis for Windows
下载并安装：https://github.com/microsoftarchive/redis/releases

#### 选项 C：使用 Redis Cloud（免费）
1. 访问 https://redis.com/try-free/
2. 创建免费账户
3. 获取 Redis URL，格式：`redis://default:密码@host:port`

---

### 第四步：更新 .env 中的 REDIS_URL

```bash
# 如果用本地 Docker
REDIS_URL=redis://localhost:6379

# 如果用 Redis Cloud
REDIS_URL=redis://default:你的密码@你的host:你的port
```

---

### 第五步：本地运行服务器

```bash
# 设置环境变量并运行
$env:PYTHONPATH="c:\Users\Administrator\Desktop\kikko-livekit-agent-liuqi-meima-agent\kikko-livekit-agent-liuqi-meima-agent"
cd retell\meima
uvicorn meima_server:app --reload --host 0.0.0.0 --port 8000
```

或者创建一个简单的启动脚本：

```python
# run_local.py
import os
import sys
from dotenv import load_dotenv

load_dotenv()

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uvicorn
uvicorn.run("retell.meima.meima_server:app", host="0.0.0.0", port=8000, reload=True)
```

---

### 第六步：启动 Cloudflare Tunnel

#### 安装 cloudflared
```bash
# Windows (用 scoop)
scoop install cloudflared

# 或者下载
# https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/
```

#### 运行 tunnel
```bash
cloudflared tunnel --url http://localhost:8000
```

运行后会显示一个公网 URL，类似：
```
https://odd-dry-poem-marketing.trycloudflare.com
```

---

### 第七步：更新 SERVER_PUBLIC_URL

把 `.env` 中的 `SERVER_PUBLIC_URL` 改成刚才的 tunnel URL，然后重启服务器。

---

### 第八步：Health Check

访问你的 tunnel URL + `/health`：
```
https://你的-tunnel-url.trycloudflare.com/health
```

应该返回：
```json
{
  "status": "ok",
  "store": "Meima Restaurant",
  "redis": true,
  "claude": true
}
```

---

## 方案 2：Cloudflare Workers（更正式）

待补充...

---

## 快速检查清单

- [ ] Python 依赖已安装
- [ ] Redis 正在运行
- [ ] .env 文件已配置
- [ ] 本地服务器在 8000 端口运行
- [ ] Cloudflare Tunnel 已启动
- [ ] Health check 通过
- [ ] SERVER_PUBLIC_URL 已更新为 tunnel URL
