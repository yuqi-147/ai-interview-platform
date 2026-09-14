# 部署说明

## 开发环境

`docker-compose.dev.yml` 提供 API、PostgreSQL、Redis、MinIO、Celery Worker/Beat 与一次性 Alembic 迁移服务。开发编排默认将私有简历保存到 MinIO 的 `ai-interview-private` Bucket；API 与 Worker 使用同一对象存储。`api` 会等待迁移成功后再启动，开发镜像也包含 pytest 与 Ruff，可直接在容器内执行回归测试：

当前开发电脑没有 Docker 时无需执行本节；可直接用 Python/Node 完成本地开发。此编排会随项目一起
打包，在具备 Docker 的服务器上进行最终容器验收。

```powershell
Set-Location E:\workspace\ai-interview-platform\deploy
docker compose -f docker-compose.dev.yml up --build
```

开发版会挂载后端代码并启用热重载；模型密钥从 `backend/.env` 读取。启动完成后可执行：

```powershell
docker compose -f docker-compose.dev.yml exec api pytest
docker compose -f docker-compose.dev.yml exec api ruff check app tests
```

同一编排还会启动 Prometheus 与 Grafana。Prometheus 抓取 API 的 `/metrics` 和 Worker 的
`9809/metrics`；Grafana 会自动装载概览看板。本地地址分别为 `http://127.0.0.1:9090` 和
`http://127.0.0.1:3000`，Grafana 开发账号密码均为 `admin`。Worker 当前按单进程运行，
与现有 `concurrency=1` 一致，确保自定义 LLM/任务指标由同一 Prometheus Registry 暴露；
将来扩容时优先增加 Worker 容器副本，并让 Prometheus 分别抓取每个副本。

## 生产环境

生产版将 Alembic 迁移作为一次性 `migrate` 服务执行；只有迁移成功后，API、Worker、Beat 和前端才会启动。数据库与 Redis 不暴露宿主机端口，前端 Nginx 是唯一的对外入口。生产配置已包含 Outbox 对账 Beat：支付状态与 `order.paid` 事件同事务提交，Worker 异步发放权益；失败按指数退避重试，达到上限后可由管理员通过 `POST /api/v1/admin/outbox/{event_id}/retry` 补偿重投。面试首题、回答评分及最终报告同样由 Worker 异步处理，浏览器通过鉴权 SSE 接收任务状态；Nginx 已关闭 API 响应缓冲并把长连接超时提高到 360 秒。

生产编排已预留 Prometheus、Grafana、Sentry 和 JSON 日志配置，但不会自动连接或更新当前服务器。
Prometheus/Grafana 默认只绑定服务器 `127.0.0.1`，避免监控面板直接暴露公网。升级旧版本前应先备份
PostgreSQL 和简历卷，确认 Alembic 从旧版本可连续升级，并使用新的 `.env.production` 设置 Grafana
管理员密码。Sentry 只有配置 `SENTRY_DSN` 后才启用。

评分链路会在异常高低分时调用独立复核角色，并保存初评与复核审计字段；最终分用于下一题难度单级升降。低于阈值的历史回答可创建错题专项重练，接口使用 `Idempotency-Key` 防止重复扣减权益。相关阈值和复核模型通过 `EVALUATION_REVIEW_*`、`ADAPTIVE_DIFFICULTY_*`、`WRONG_ANSWER_*` 与 `QWEN_REVIEW_MODEL` 配置。

简历存储支持三种后端，通过 `OBJECT_STORAGE_BACKEND` 切换：

- `local`：使用 Docker 命名卷 `resume_uploads`，适合单机或兼容历史部署。
- `minio`：通过 S3 协议访问私有 Bucket，开发编排已提供完整示例。
- `aliyun_oss`：通过阿里云 OSS SDK 访问私有 Bucket，配置 OSS Endpoint、Bucket 与 RAM AccessKey。

每条简历记录都会保存实际使用的后端，因此以后切换配置不会误读历史文件。MinIO/OSS 会生成短期签名下载 URL；所有模式也都支持经过用户鉴权的 API 代理下载。

扫描 PDF、PNG/JPG/WEBP 图片简历，以及没有正文但包含图片的 DOCX，会在 Celery Worker 内使用 RapidOCR 离线识别。图片不会发送给外部大模型。可通过 `OCR_TRIGGER_MIN_CHARS`、`OCR_MAX_PAGES` 和 `OCR_RENDER_DPI` 控制降级阈值、页数与清晰度。

1. 复制后端变量模板并设置生产 `SECRET_KEY`、`QWEN_API_KEY`、数据库密码、对象存储和允许的前端地址：

```powershell
Copy-Item ..\backend\.env.example ..\backend\.env
# 编辑 ..\backend\.env，替换所有 replace-with-* 占位值和 YOUR_ECS_PUBLIC_IP
```

如需启用用户“找回密码”，还需要在 `backend/.env` 中配置 SMTP 邮箱服务：`SMTP_HOST`、`SMTP_PORT`、`SMTP_USERNAME`、`SMTP_PASSWORD`、`SMTP_FROM_EMAIL`，并将 `PASSWORD_RESET_URL` 设置为网站的 `/reset-password` 地址。生产环境不会在接口中返回明文重置令牌；未配置 SMTP 时不会发送邮件。开发和测试环境会返回一次性调试令牌，便于本地联调。

2. 在本目录复制部署变量示例并修改强密码；该密码必须与 `backend/.env` 中 `DATABASE_URL` 的密码一致：

```powershell
Copy-Item .env.production.example .env.production
# 编辑 .env.production，设置 POSTGRES_PASSWORD
```

3. 启动服务：

```powershell
docker compose --env-file .env.production -f docker-compose.prod.yml up --build -d
```

如果这是全新部署，执行同一条启动命令即可自动创建共享卷。

如果服务器已经运行过旧版本并保存了简历，首次启用共享卷前应先迁移旧 API 容器内的文件。下面的命令不会删除旧容器数据，并将备份保留在 `/opt/ai-interview-platform/resume-uploads-backup`：

```bash
mkdir -p /opt/ai-interview-platform/resume-uploads-backup
docker cp deploy-api-1:/app/data/uploads/. /opt/ai-interview-platform/resume-uploads-backup/
docker volume create ai_interview_resume_uploads
docker run --rm -v ai_interview_resume_uploads:/target -v /opt/ai-interview-platform/resume-uploads-backup:/source:ro postgres:16-alpine sh -c 'cp -a /source/. /target/'
```

如果旧环境从未上传过有效简历，可以跳过这组迁移命令。完成迁移后再重新构建服务：

```bash
docker compose --env-file .env.production -f docker-compose.prod.yml up --build -d
```

可用下面的命令确认两个容器看到的是同一个上传目录：

```powershell
docker compose --env-file .env.production -f docker-compose.prod.yml exec api python -c "from app.core.config import get_settings; print(get_settings().upload_dir)"
docker compose --env-file .env.production -f docker-compose.prod.yml exec worker python -c "from app.core.config import get_settings; print(get_settings().upload_dir)"
docker volume inspect ai_interview_resume_uploads
```

前两条命令都应输出 `/app/data/uploads`。日常执行 `docker compose down` 不会删除该卷；不要执行 `docker compose down -v`，后者会同时删除 PostgreSQL、Redis 和简历文件卷。

使用 MinIO 或阿里云 OSS 时无需迁移或挂载 `resume_uploads`，但启用对象存储前上传的 `local` 历史简历仍依赖该卷。生产环境建议使用 RAM 子账号，仅授予目标 Bucket 的读、写、删除和签名访问权限，Bucket 保持私有。

默认访问地址为 `http://服务器公网 IP`。`.env.production` 与 `backend/.env` 均包含敏感信息，不应提交到 Git。
