"""题库服务。
功能：初始化平台题库、执行多条件筛选，并为题库模式面试提供可信题目。"""

import json
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.agent.interviewer_profiles import get_interviewer_profile
from app.models.question_bank import QuestionBankItem


@dataclass(frozen=True)
class DefaultQuestion:
    code: str
    profile_code: str
    difficulty: str
    question_type: str
    competency: str
    content: str
    answer_outline: tuple[str, ...]


DEFAULT_QUESTIONS: tuple[DefaultQuestion, ...] = (
    DefaultQuestion(
        "py-junior-fundamentals",
        "python_backend",
        "junior",
        "fundamentals",
        "FastAPI",
        "FastAPI 中 Depends 的主要作用是什么？请说明一个实际使用场景。",
        ("声明和复用依赖", "统一处理数据库会话或鉴权", "测试时可覆盖依赖"),
    ),
    DefaultQuestion(
        "py-middle-project",
        "python_backend",
        "middle",
        "project",
        "数据库",
        "请介绍一次你定位并优化慢 SQL 的经历，你使用了哪些证据判断瓶颈？",
        ("通过监控和慢查询日志定位", "结合执行计划分析索引与扫描行数", "给出优化前后的指标对比"),
    ),
    DefaultQuestion(
        "py-senior-scenario",
        "python_backend",
        "senior",
        "scenario",
        "系统设计",
        "设计一个每秒万级请求的抢购接口时，你会如何处理限流、库存一致性和重复下单？",
        (
            "网关与业务层分级限流",
            "Redis 预扣与数据库最终一致",
            "幂等键和唯一约束防重复",
            "异步削峰及失败补偿",
        ),
    ),
    DefaultQuestion(
        "py-middle-behavioral",
        "python_backend",
        "middle",
        "behavioral",
        "问题分析",
        "线上接口突然大量超时，但没有明显报错，你会按照什么顺序排查？",
        (
            "先确认影响范围和变更记录",
            "检查应用、依赖、数据库和网络指标",
            "通过链路追踪定位耗时段",
            "止损后复盘并补监控",
        ),
    ),
    DefaultQuestion(
        "java-junior-fundamentals",
        "java_backend",
        "junior",
        "fundamentals",
        "Java 基础",
        "HashMap 在 Java 8 中如何处理哈希冲突？为什么容量通常是 2 的幂？",
        ("数组加链表或红黑树", "高冲突时树化", "位运算定位桶并改善分布"),
    ),
    DefaultQuestion(
        "java-middle-project",
        "java_backend",
        "middle",
        "project",
        "Spring",
        "请介绍一次 Spring 事务没有按预期生效的问题，以及你最终如何定位。",
        ("代理调用边界", "自调用或异常被吞导致失效", "传播级别和回滚条件", "通过测试验证修复"),
    ),
    DefaultQuestion(
        "java-senior-scenario",
        "java_backend",
        "senior",
        "scenario",
        "分布式系统",
        "订单、库存和支付跨服务时，你会如何设计最终一致性和补偿机制？",
        ("明确本地事务边界", "事务消息或 Outbox", "消费幂等与重试", "对账和人工补偿"),
    ),
    DefaultQuestion(
        "java-middle-behavioral",
        "java_backend",
        "middle",
        "behavioral",
        "JVM",
        "一次发布后 Full GC 频率快速升高，你会如何止损、定位并验证修复？",
        ("回滚或降流保护", "分析 GC 日志和堆快照", "定位对象增长与引用链", "压测和监控验证"),
    ),
    DefaultQuestion(
        "fe-junior-fundamentals",
        "frontend",
        "junior",
        "fundamentals",
        "JavaScript",
        "请解释事件循环中宏任务和微任务的执行顺序，并举一个 Promise 示例。",
        (
            "同步代码先执行",
            "当前宏任务后清空微任务",
            "再进入下一宏任务",
            "说明 Promise 与定时器顺序",
        ),
    ),
    DefaultQuestion(
        "fe-middle-project",
        "frontend",
        "middle",
        "project",
        "性能优化",
        "请介绍一次真实的前端性能优化，你如何证明优化有效？",
        (
            "使用性能指标建立基线",
            "定位网络、渲染或脚本瓶颈",
            "实施分包、缓存或渲染优化",
            "对比 LCP、INP 等结果",
        ),
    ),
    DefaultQuestion(
        "fe-senior-scenario",
        "frontend",
        "senior",
        "scenario",
        "工程化",
        "大型前端项目多人并行开发时，你会如何设计模块边界、发布流程和质量门禁？",
        ("按业务域拆分模块", "稳定公共契约", "自动化测试与静态检查", "灰度发布和可回滚"),
    ),
    DefaultQuestion(
        "fe-middle-behavioral",
        "frontend",
        "middle",
        "behavioral",
        "浏览器",
        "线上白屏只在部分用户设备出现，你会如何收集信息并定位？",
        (
            "前端异常与资源加载监控",
            "记录环境和发布版本",
            "Source Map 定位",
            "降级、回滚和兼容性验证",
        ),
    ),
    DefaultQuestion(
        "qa-junior-fundamentals",
        "qa_engineer",
        "junior",
        "fundamentals",
        "测试设计",
        "一个登录接口包含账号、密码和验证码，你会如何设计核心测试用例？",
        ("正常与异常等价类", "边界值和空值", "验证码时效与重放", "限流、安全和并发"),
    ),
    DefaultQuestion(
        "qa-middle-project",
        "qa_engineer",
        "middle",
        "project",
        "自动化测试",
        "请介绍你将一批手工回归用例改造成自动化测试的过程和收益。",
        (
            "选择稳定高频场景",
            "设计数据与环境隔离",
            "接入 CI 并处理不稳定用例",
            "用执行时长和缺陷拦截衡量收益",
        ),
    ),
    DefaultQuestion(
        "qa-senior-scenario",
        "qa_engineer",
        "senior",
        "scenario",
        "质量保障",
        "面对秒杀系统上线，你会如何制定功能、性能、稳定性和容灾测试方案？",
        (
            "核心链路和异常状态覆盖",
            "容量模型与阶梯压测",
            "故障注入和降级验证",
            "监控、退出标准和应急预案",
        ),
    ),
    DefaultQuestion(
        "qa-middle-behavioral",
        "qa_engineer",
        "middle",
        "behavioral",
        "项目推进",
        "发布前发现高风险缺陷但业务坚持上线，你会如何推动决策？",
        (
            "用影响范围和复现证据说明风险",
            "给出修复或降级选项",
            "明确风险接受人和回滚条件",
            "记录决策并跟踪",
        ),
    ),
    DefaultQuestion(
        "da-junior-fundamentals",
        "data_analyst",
        "junior",
        "fundamentals",
        "SQL",
        "SQL 窗口函数与 GROUP BY 有什么区别？请举例说明。",
        ("GROUP BY 压缩行", "窗口函数保留明细行", "说明分区与排序", "给出排名或累计值示例"),
    ),
    DefaultQuestion(
        "da-middle-project",
        "data_analyst",
        "middle",
        "project",
        "指标体系",
        "请介绍你搭建或完善业务指标体系的经历，如何避免口径不一致？",
        ("从业务目标拆解指标", "定义口径、粒度和数据源", "建立指标字典和评审机制", "监控数据质量"),
    ),
    DefaultQuestion(
        "da-senior-scenario",
        "data_analyst",
        "senior",
        "scenario",
        "业务洞察",
        "核心转化率连续三天下降，你会如何拆解问题并判断是产品、流量还是数据异常？",
        (
            "先验证数据链路",
            "按渠道、人群、端和漏斗分层",
            "对比同期与变更事件",
            "形成假设并用实验或明细验证",
        ),
    ),
    DefaultQuestion(
        "da-middle-behavioral",
        "data_analyst",
        "middle",
        "behavioral",
        "数据表达",
        "当分析结论与业务负责人的经验判断冲突时，你会如何沟通？",
        ("确认口径和假设", "展示可复核证据", "区分事实与推断", "提出小范围验证方案"),
    ),
    DefaultQuestion(
        "pm-junior-fundamentals",
        "product_manager",
        "junior",
        "fundamentals",
        "需求分析",
        "收到用户提出的功能需求后，你会如何判断它是真实需求还是表面方案？",
        ("追问场景、目标和痛点", "结合定性与定量证据", "识别替代方案", "定义成功指标"),
    ),
    DefaultQuestion(
        "pm-middle-project",
        "product_manager",
        "middle",
        "project",
        "产品设计",
        "请介绍一个你从需求发现推动到上线的项目，重点说明你的关键决策。",
        ("问题背景和用户价值", "方案取舍与优先级", "跨团队推进", "上线指标和复盘"),
    ),
    DefaultQuestion(
        "pm-senior-scenario",
        "product_manager",
        "senior",
        "scenario",
        "数据决策",
        "资源只能支持两个需求中的一个，你会如何建立优先级并说服相关方？",
        (
            "统一目标和评估维度",
            "比较用户价值、收益、成本与风险",
            "明确依赖和机会成本",
            "透明沟通决策与复盘节点",
        ),
    ),
    DefaultQuestion(
        "pm-middle-behavioral",
        "product_manager",
        "middle",
        "behavioral",
        "项目推进",
        "研发认为需求无法按期完成，而业务已经对外承诺，你会如何处理？",
        ("澄清范围和真实阻塞", "拆分最小可交付范围", "同步风险并调整承诺", "建立里程碑和兜底方案"),
    ),
)


def seed_default_questions(db: Session) -> None:
    """只补齐缺失的预置题目，不修改已经存在的题库内容。"""

    existing_codes = set(db.scalars(select(QuestionBankItem.code)))
    for item in DEFAULT_QUESTIONS:
        if item.code in existing_codes:
            continue
        profile = get_interviewer_profile(item.profile_code)
        db.add(
            QuestionBankItem(
                code=item.code,
                interviewer_profile_code=item.profile_code,
                target_role=profile.name,
                difficulty=item.difficulty,
                question_type=item.question_type,
                competency=item.competency,
                content=item.content,
                answer_outline=json.dumps(item.answer_outline, ensure_ascii=False),
            )
        )
    db.commit()


def list_questions(
    db: Session,
    *,
    limit: int,
    offset: int,
    keyword: str | None,
    profile_code: str | None,
    difficulty: str | None,
    question_type: str | None,
) -> tuple[list[QuestionBankItem], int]:
    conditions = [
        QuestionBankItem.is_active.is_(True),
        QuestionBankItem.review_status == "approved",
    ]
    if keyword:
        pattern = f"%{keyword}%"
        conditions.append(
            or_(
                QuestionBankItem.content.ilike(pattern),
                QuestionBankItem.competency.ilike(pattern),
                QuestionBankItem.target_role.ilike(pattern),
            )
        )
    if profile_code:
        conditions.append(QuestionBankItem.interviewer_profile_code == profile_code)
    if difficulty:
        conditions.append(QuestionBankItem.difficulty == difficulty)
    if question_type:
        conditions.append(QuestionBankItem.question_type == question_type)
    total = db.scalar(select(func.count(QuestionBankItem.id)).where(*conditions)) or 0
    statement = (
        select(QuestionBankItem)
        .where(*conditions)
        .order_by(QuestionBankItem.id)
        .offset(offset)
        .limit(limit)
    )
    return list(db.scalars(statement)), total


def get_active_question(db: Session, question_id: int) -> QuestionBankItem:
    question = db.scalar(
        select(QuestionBankItem).where(
            QuestionBankItem.id == question_id,
            QuestionBankItem.is_active.is_(True),
            QuestionBankItem.review_status == "approved",
        )
    )
    if question is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="题库题目不存在")
    return question
