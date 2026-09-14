"""本地开发启动脚本。
功能：用 Uvicorn 启动 FastAPI，并开启 reload 以支持开发期自动重载。"""

import uvicorn

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
