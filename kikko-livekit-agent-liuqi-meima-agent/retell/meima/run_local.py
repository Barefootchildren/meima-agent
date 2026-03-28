#!/usr/bin/env python3
"""
美马餐厅本地运行脚本

用法:
    python run_local.py
"""
import os
import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# 加载 .env 文件
try:
    from dotenv import load_dotenv
    env_file = project_root / ".env"
    if env_file.exists():
        load_dotenv(env_file)
        print(f"✅ 已加载环境变量: {env_file}")
    else:
        print(f"⚠️  未找到 .env 文件: {env_file}")
        print("   请先创建 .env 文件，参考 CLOUDFLARE_DEPLOY.md")
except ImportError:
    print("⚠️  未安装 python-dotenv，跳过 .env 加载")
    print("   安装: pip install python-dotenv")

# 检查必需的环境变量
required_vars = [
    "API_BASE_URL",
    "API_EMAIL",
    "API_PASSWORD",
    "STORE_ID",
    "RETELL_API_KEY",
    "ANTHROPIC_API_KEY",
    "REDIS_URL",
]

missing = [var for var in required_vars if not os.getenv(var)]
if missing:
    print(f"❌ 缺少必需的环境变量: {', '.join(missing)}")
    print("   请在 .env 文件中设置这些变量")
    sys.exit(1)

print("✅ 所有必需的环境变量已设置")

# 启动服务器
print("\n🚀 启动美马餐厅服务器...")
print("📍 本地地址: http://localhost:8000")
print("📍 Health Check: http://localhost:8000/health")
print("=" * 60)

import uvicorn
uvicorn.run(
    "retell.meima.meima_server:app",
    host="0.0.0.0",
    port=8000,
    reload=True,
)
