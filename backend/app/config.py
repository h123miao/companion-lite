"""项目配置。所有敏感值通过环境变量覆盖，开发时有默认值。"""

import os
import sys
from pathlib import Path

# 项目根目录：backend/
BASE_DIR = Path(__file__).resolve().parent.parent

# 仓库根目录的 algorithm/：成员 D 的算法包（companion_algo）
# config.py 位于 backend/app/，parents[0]=app, parents[1]=backend, parents[2]=仓库根
ALGORITHM_PATH = Path(__file__).resolve().parents[2] / "algorithm"

# 任何入口（uvicorn / pytest 直接导入服务层）都能找到 companion_algo
if str(ALGORITHM_PATH) not in sys.path:
    sys.path.insert(0, str(ALGORITHM_PATH))

# SQLite 数据库文件路径
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR / 'companionlite.db'}")

# JWT 密钥（开发用默认值，生产必须改）
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-secret-key-change-me-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))  # 24 小时
