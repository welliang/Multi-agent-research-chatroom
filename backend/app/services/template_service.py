from app.extensions import db
from app.models.db_models import TaskTemplate


# Built-in research templates. Each carries a `guide` that powers the one-click
# guided experience in the UI (what it does, what to provide, an editable input
# scaffold, recommended task mode, and a worked example).
DEFAULT_TEMPLATES = [
    {
        "name": "文献阅读",
        "scenario": "快速吃透一篇论文",
        "prompt": "请作为资深审稿人精读这篇论文，提取研究问题、方法、实验设置、主要贡献、不足与可复现风险。",
        "output_format": "用清晰标题分节输出：研究问题 / 方法 / 实验与数据 / 主要贡献 / 不足与风险 / 可复现性，可直接存入科研记录。",
        "allow_file_read": True,
        "guide": {
            "summary": "把一篇论文拆成可检索、可复现评估的结构化笔记。",
            "recommended_task_mode": "report",
            "steps": [
                "定位研究问题与动机",
                "拆解方法与关键设计",
                "梳理实验设置、数据集与对比基线",
                "总结贡献、不足与可复现风险",
            ],
            "inputs": ["论文标题 / DOI / arXiv 链接", "粘贴正文，或在右侧上传 PDF"],
            "input_template": "## 论文\n[标题 / DOI / arXiv 链接]\n\n## 我的关注点\n[例如：方法是否可复现？与某基线相比的增量？]\n\n## 正文或材料\n[粘贴关键段落，或上传 PDF 后留空]",
            "tips": ["上传 PDF 时可只填关注点", "想对比多篇可切到“开放讨论”"],
        },
        "example_input": "## 论文\nAttention Is All You Need\n\n## 我的关注点\n自注意力相比 RNN 的核心优势与训练成本\n\n## 正文或材料\n（已上传 PDF）",
        "example_output": "研究问题：序列建模如何摆脱循环结构…\n方法：多头自注意力 + 位置编码…\n实验与数据：WMT14 En-De/En-Fr…\n主要贡献：纯注意力架构、并行化训练…\n不足与风险：长序列显存随 O(n²) 增长…\n可复现性：超参与数据公开，复现门槛中等。",
    },
    {
        "name": "论文润色",
        "scenario": "把草稿改写成期刊语气",
        "prompt": "请把下面的文字润色为严谨、流畅的学术英文/中文，保持原意，并说明主要修改点与逻辑衔接建议。",
        "output_format": "先给润色后的版本，再用项目符号列出“主要修改 / 逻辑衔接建议 / 可选表达”。",
        "allow_file_read": True,
        "guide": {
            "summary": "在不改变原意的前提下提升表达，并解释为什么这样改。",
            "recommended_task_mode": "chat",
            "steps": ["改写为学术语气", "标注主要修改点", "给出逻辑衔接与替换表达建议"],
            "inputs": ["待润色段落", "目标语言/期刊风格、要避免的表达"],
            "input_template": "## 目标\n[目标期刊或语言风格，例如：Nature 子刊英文、简洁客观]\n\n## 待润色文字\n[粘贴段落]\n\n## 约束\n[例如：保留术语 X、不要夸大、字数控制在 150 词内]",
            "tips": ["一次润色一段效果最好", "需要更深入可切到“详解”回复风格"],
        },
        "example_input": "## 目标\nSCI 英文、客观\n\n## 待润色文字\nOur method is very good and beats others a lot.\n\n## 约束\n保持谦逊、给出量化",
        "example_output": "Polished: Our method achieves consistent improvements over competitive baselines…\n主要修改：去除主观夸大（very good→consistent improvements）…\n逻辑衔接：补充与基线的量化对比…",
    },
    {
        "name": "审稿意见分析",
        "scenario": "把审稿意见变成行动清单",
        "prompt": "请归纳这些审稿意见，按高/中/低优先级整理出需要修改的条目，并起草逐条回复信框架。",
        "output_format": "输出三部分：优先级修改清单（高/中/低）、逐条回复要点、回复信开头与结尾模板。",
        "allow_file_read": True,
        "guide": {
            "summary": "把零散的审稿意见拆成可执行的修改项与回复骨架。",
            "recommended_task_mode": "report",
            "steps": ["归类与去重审稿意见", "按高/中/低优先级排序", "为每条草拟回复与修改动作"],
            "inputs": ["审稿意见全文（可多位审稿人）", "稿件核心主张与可改动空间"],
            "input_template": "## 审稿意见\n[粘贴 Reviewer 1 / 2 / 3 的意见]\n\n## 稿件要点\n[一句话主张 + 哪些能改、哪些不打算改]\n\n## 期望\n[例如：大修回复、需要逐条 point-by-point]",
            "tips": ["可上传 decision letter", "回复信定稿可再切到“收敛迭代”整合多模型版本"],
        },
        "example_input": "## 审稿意见\nR1: 缺少与 X 的对比；R2: 写作不清。\n\n## 稿件要点\n主张 A，能补对比实验。\n\n## 期望\n逐条回复",
        "example_output": "高优先级：补充与 X 的对比实验（R1）…\n中优先级：重写引言第 2 段（R2）…\n回复信框架：We thank the reviewers… 逐条：R1-1 …",
    },
    {
        "name": "实验结果分析",
        "scenario": "解读结果并定下一步",
        "prompt": "请解读这些实验结果：主结果说明了什么、消融揭示了哪些因素、异常点如何解释，并建议下一步实验。",
        "output_format": "分节输出：主结果解读 / 消融发现 / 异常与反例 / 下一步实验建议（含验证指标）。",
        "allow_tools": True,
        "allow_file_read": True,
        "guide": {
            "summary": "从一堆数字里读出结论、风险和下一步该做的实验。",
            "recommended_task_mode": "research",
            "steps": ["解读主结果与显著性", "从消融分离关键因素", "解释异常/反例", "设计下一步可证伪实验"],
            "inputs": ["主结果表/曲线（可粘贴或上传）", "对比基线与消融设置", "你怀疑的因素"],
            "input_template": "## 主结果\n[粘贴表格/数值，或上传截图]\n\n## 设置\n[基线、数据集、指标、消融维度]\n\n## 疑问\n[例如：提升是否来自数据增强而非模型？]",
            "tips": ["“开放讨论”会让多个模型互相质疑，更容易暴露混杂因素", "数据可上传 CSV"],
        },
        "example_input": "## 主结果\nAcc: ours 92.1 vs base 89.4\n\n## 设置\nCIFAR-100，含数据增强\n\n## 疑问\n增益来自哪里",
        "example_output": "主结果解读：+2.7 绝对提升，需配标准差…\n消融发现：去掉增强后差距缩小到 0.6，说明增益主要来自增强…\n异常：类别 X 反而下降…\n下一步：固定增强重测，验证模型本身贡献。",
    },
    {
        "name": "代码解释",
        "scenario": "看懂一份陌生代码",
        "prompt": "请解释这份代码/项目：用途、模块划分、关键函数、数据流、入口，以及潜在问题与改进点。",
        "output_format": "分节输出：用途 / 模块与目录 / 关键函数 / 数据流 / 入口 / 潜在问题与建议。",
        "allow_file_read": True,
        "guide": {
            "summary": "快速建立对一份代码的心智模型，并指出风险点。",
            "recommended_task_mode": "chat",
            "steps": ["概括用途与架构", "梳理关键函数与数据流", "标出入口与可疑实现"],
            "inputs": ["粘贴代码片段，或上传代码文件/压缩包", "你最关心的部分"],
            "input_template": "## 代码\n[粘贴片段，或上传文件后留空]\n\n## 我想搞清楚\n[例如：训练入口在哪？这个 loss 怎么算的？]",
            "tips": ["大项目建议上传压缩包让系统抽取结构", "排错请改用“报错排查”模板"],
        },
        "example_input": "## 代码\n（已上传 train.py）\n\n## 我想搞清楚\n数据加载到反向传播的整条链路",
        "example_output": "用途：图像分类训练脚本…\n关键函数：build_loader / train_one_epoch …\n数据流：Dataset→DataLoader→model→loss→optimizer.step…\n入口：if __name__=='__main__'…\n潜在问题：未设随机种子，结果不可复现。",
    },
    {
        "name": "报错排查",
        "scenario": "定位并修掉一个报错",
        "prompt": "请定位这个报错的根因，给出修复方案、验证命令，以及避免再次发生的建议。",
        "output_format": "输出：最可能根因 / 修复步骤 / 验证命令 / 风险与预防。",
        "allow_file_read": True,
        "guide": {
            "summary": "从报错信息到可执行的修复与验证。",
            "recommended_task_mode": "chat",
            "steps": ["读栈与定位根因", "给出修复步骤", "给验证命令与预防建议"],
            "inputs": ["完整报错/堆栈", "环境（OS/版本/依赖）", "复现步骤"],
            "input_template": "## 报错\n[粘贴完整堆栈]\n\n## 环境\n[OS、语言/框架版本、关键依赖]\n\n## 复现步骤\n[我执行了什么]",
            "tips": ["贴完整堆栈比贴一行更准", "涉及多文件可上传相关代码"],
        },
        "example_input": "## 报错\nCUDA out of memory…\n\n## 环境\nUbuntu, torch 2.3, RTX 4090\n\n## 复现步骤\nbatch_size=64 训练",
        "example_output": "根因：单卡显存不足以容纳 batch=64…\n修复：降 batch / 开启梯度累积 / AMP…\n验证：nvidia-smi 观察显存，跑 1 个 epoch…\n预防：按显存上限设 batch。",
    },
    {
        "name": "图表设计",
        "scenario": "把数据讲成一张图",
        "prompt": "请为这组数据建议合适的图表类型、布局、视觉元素、配色与图注，并给出可直接使用的绘图提示词。",
        "output_format": "输出：推荐图表类型与理由 / 布局与元素 / 配色 / 图注 / 绘图提示词（可复制）。",
        "allow_tools": True,
        "allow_file_read": True,
        "guide": {
            "summary": "从“想表达的结论”反推出最合适的图表方案。",
            "recommended_task_mode": "chat",
            "steps": ["明确结论与受众", "匹配图表类型与布局", "给配色/图注与绘图提示词"],
            "inputs": ["数据维度与字段", "你想强调的结论", "目标期刊/汇报风格"],
            "input_template": "## 想表达的结论\n[一句话]\n\n## 数据\n[字段、维度、量级]\n\n## 场景\n[期刊正文图 / 汇报 / 海报；黑白还是彩色]",
            "tips": ["要直接出图可切到“图像生成”", "强调对比优先考虑分组柱状/斜率图"],
        },
        "example_input": "## 想表达的结论\n方法在小样本下优势更大\n\n## 数据\nx=训练样本量(5档), y=准确率, 两种方法\n\n## 场景\nSCI 正文图、黑白可读",
        "example_output": "推荐：折线图（x 对数轴）…\n布局：双线 + 阴影置信区间…\n配色：黑白用实线/虚线 + 标记区分…\n图注：Accuracy vs. #training samples…\n绘图提示词：line chart, log-x, two series…",
    },
    {
        "name": "汇报提纲",
        "scenario": "搭一次清晰的汇报",
        "prompt": "请围绕这个主题生成汇报提纲：主线、章节安排、每部分要点、演示环节与总结话术。",
        "output_format": "输出：一句话主线 / 章节与时长分配 / 每章要点 / 演示与互动 / 收尾话术。",
        "allow_file_read": True,
        "guide": {
            "summary": "把零散内容编排成有主线、可讲的汇报。",
            "recommended_task_mode": "report",
            "steps": ["提炼一句话主线", "排章节与时长", "给每章要点与收尾话术"],
            "inputs": ["汇报主题与目标", "听众与时长", "已有材料/结论"],
            "input_template": "## 主题\n[汇报主题]\n\n## 听众与时长\n[例如：组会、15 分钟]\n\n## 已有材料\n[要点、结论、可用的图表]",
            "tips": ["先定一句话主线再展开", "需要逐页文案可二次追问"],
        },
        "example_input": "## 主题\n蒸馏方法阶段进展\n\n## 听众与时长\n组会 15 分钟\n\n## 已有材料\n3 张结果图 + 2 个结论",
        "example_output": "主线：用更小模型逼近教师的关键在 X…\n章节：背景(2')→方法(4')→结果(5')→下一步(3')→Q&A(1')…\n每章要点…\n收尾话术：本阶段确认了 X，下一步验证 Y。",
    },
]

_BUILTIN_FIELDS = ("scenario", "prompt", "output_format", "example_input", "example_output", "guide")


class TemplateService:
    @staticmethod
    def seed_defaults():
        existing = {row.name: row for row in TaskTemplate.query.all()}
        changed = False
        for spec in DEFAULT_TEMPLATES:
            row = existing.get(spec["name"])
            if row is None:
                row = TaskTemplate(
                    name=spec["name"],
                    scenario=spec.get("scenario", spec["name"]),
                    prompt=spec["prompt"],
                    output_format=spec.get("output_format", ""),
                    allow_tools=bool(spec.get("allow_tools", False)),
                    allow_file_read=bool(spec.get("allow_file_read", True)),
                    allow_file_write=bool(spec.get("allow_file_write", False)),
                    example_input=spec.get("example_input", ""),
                    example_output=spec.get("example_output", ""),
                    guide=spec.get("guide", {}),
                )
                db.session.add(row)
                changed = True
                continue
            # Refresh built-in content (incl. newly added guide) on existing rows.
            for field in _BUILTIN_FIELDS:
                if field in spec and getattr(row, field) != spec[field]:
                    setattr(row, field, spec[field])
                    changed = True
        if changed:
            db.session.commit()

    @staticmethod
    def list_templates():
        return [row.public_dict() for row in TaskTemplate.query.order_by(TaskTemplate.name.asc()).all()]

    @staticmethod
    def get_template(template_id):
        return TaskTemplate.query.get(template_id) if template_id else None
