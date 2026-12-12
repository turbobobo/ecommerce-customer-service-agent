# 电商智能客服 Agent

基于 Python、FastAPI、LangChain、DeepSeek、Streamlit 和 SQLAlchemy 的电商客服学习项目。覆盖知识问答、本人订单查询、按商品明细申请售后，以及人工接单和多轮沟通。

**定位：本地业务演示与求职作品。订单与签收数据为模拟数据，审核不会执行真实退款；尚未连接电商、物流或支付平台。**

## 目录

- [快速启动](#快速启动)
- [配置](#配置)
- [演示账号与数据](#演示账号与数据)
- [功能与操作](#功能与操作)
- [架构与目录](#架构与目录)
- [RAG与无依据处理](#rag与无依据处理)
- [接口](#接口)
- [数据库与迁移](#数据库与迁移)
- [Docker与MySQL](#docker与mysql)
- [测试与评估](#测试与评估)
- [常见问题](#常见问题)
- [安全与已知限制](#安全与已知限制)

## 快速启动

需要 Python 3.11～3.13。以下命令在项目根目录的 PowerShell 中执行，默认SQLite无需安装额外数据库。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

打开 `.env` 填写自己的 `DEEPSEEK_API_KEY`。保留已有配置，不要用模板覆盖现有密钥或数据库连接。创建或升级数据库：

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

新环境可选择初始化下文的演示账号和明细，再启动：

```powershell
.\.venv\Scripts\python.exe start.py
```

访问 [聊天界面](http://127.0.0.1:8501)、[API文档](http://127.0.0.1:8000/docs)、[健康检查](http://127.0.0.1:8000/health)。保持终端运行，按 `Ctrl+C` 关闭前后端。PyCharm请选择项目 `.venv` 解释器运行 `start.py`。

分别调试时，在两个终端执行，避免与统一启动同时运行：

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

```powershell
.\.venv\Scripts\python.exe -m streamlit run ui.py
```

## 配置

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| DEEPSEEK_API_KEY | 空 | 仅本地填写，不提交Git |
| DEEPSEEK_BASE_URL | https://api.deepseek.com | 模型兼容接口 |
| DEEPSEEK_MODEL | deepseek-chat | 需账号支持的模型名称 |
| DATABASE_URL | sqlite:///./demo.db | 本地实际文件名以.env为准 |
| BACKEND_URL | http://127.0.0.1:8000 | Streamlit进程环境变量，容器中指向API服务 |

后端由 `app/config.py` 读取配置，同名环境变量优先于.env；BACKEND_URL由前端直接读取进程环境。SQLite相对路径基于工作目录，请从项目根目录运行。修改后端配置后重启。没有密钥可以登录和办理本地工单，但/chat会返回503，包括无依据降级问答。

## 演示账号与数据

新数据库执行以下命令初始化；已有账号时第一条命令会拒绝覆盖：

```powershell
.\.venv\Scripts\python.exe seed_demo.py
.\.venv\Scripts\python.exe seed_order_lines.py
```

| 角色 | 用户名 | 公开演示密码 | 所属订单 |
| --- | --- | --- | --- |
| 人工客服 | staff | StaffDemo123! | 无个人订单，可接单审核 |
| 买家 | buyer01 | BuyerDemo123! | ORDER1001、ORDER1002 |
| 买家 | buyer02 | BuyerDemo123! | ORDER2001、ORDER2002 |
| 买家 | buyer03 | BuyerDemo123! | ORDER3001、ORDER3002 |

这些账号只在运行初始化脚本后存在，不会随启动自动创建。也可自行注册：用户名3～40位字母、数字或下划线，密码8～128位；注册生成该账号独立的DEMO订单。注册后若需要演示商品明细，再执行seed_order_lines.py。

明细初始化仅补缺失数据，每个订单两种商品、各两件，金额为整数分。签收时间为首次初始化时刻，不反映订单文字状态或真实签收；七天后将不满足当前演示无理由规则。

已有账号需要重置时，停止应用后显式运行 `python seed_demo.py --reset`：仅支持SQLite，会先备份再清空应用账号、令牌和关联业务数据；旧版无归属表不清理。不要将它当作普通升级步骤。

对自行注册的客服账号，管理员可在本机授权：

```powershell
.\.venv\Scripts\python.exe manage_staff.py your_staff_username
```

没有网页自助提权功能。公开演示账号不应用于生产。

## 功能与操作

### 买家咨询与历史会话

- 登录后直接输入问题；新建会话只进入空白页，首次发送才创建服务端会话。
- 成功问答后进入左侧历史，最多显示最近100个有消息的会话；失败请求可能留下隐藏空会话。
- 消息按100条分页，支持加载较早记录；模型上下文仅取最近12条消息。
- 点击历史会话恢复记录。删除前需要确认，删除会话、消息、关联工单及负责人记录，保留独立售后申请和删除审计。
- 买家只能查询自己的订单和会话，知道其他人的订单号不代表有访问权。

### 按明细申请售后

侧栏“申请售后 / 查看进度”或明确的聊天申请意图可打开表单，首页默认隐藏。选择商品、数量、原因并确认后提交。

当前规则：已签收七天内、商品允许无理由退货且可申请数量充足。这里只模拟无理由退货；质量问题、保修及其他售后权利应人工核实，不能由此一概否定。

申请状态为 pending → approved/rejected。待审核和通过的数量占用可申请额度，驳回释放额度。同订单不同明细可以分别申请；驳回后使用新请求键重提。审核仅更新状态和说明，不执行付款、退货物流或退款。

前端在申请内容变化时生成新request_key，网络失败重试保留原键。服务端按用户与键做唯一约束：相同键同内容返回原申请，相同键不同内容返回409。数量预占与申请写入在同一事务中完成。旧版/after-sales记录保留展示与兼容，其一订单一申请限制不适用于新/returns接口。

### 人工接单与多轮沟通

1. 买家在侧栏填写说明提交工单，当前会话暂停机器人。
2. 客服工作台点击接单，仅负责人可以发送人工回复。
3. 默认回复后等待用户；买家可在“我的工单”发送补充。
4. 客服可勾选关闭，用户仍可重开后重新接单。

```text
pending → processing → waiting_user → processing
                   ↘ closed → pending（用户重开）
```

客服可查看初始快照和最新会话消息。工单关闭后机器人仍保持暂停，可新建会话继续咨询。未实现外部坐席平台、自动分配、转派和通知；人工工单由用户明确提交，模型不能声称已自动转接。

## 架构与目录

```mermaid
flowchart TD
    A[Streamlit界面] --> B[FastAPI认证与归属检查]
    B --> C[RAG检索及依据校验]
    C --> D[DeepSeek工具调用]
    D --> E[本人订单查询]
    B --> F[售后规则与幂等事务]
    B --> G[人工工单状态流转]
    E --> H[(SQLite / MySQL)]
    F --> H
    G --> H
    D --> A
```

| 路径 | 作用 |
| --- | --- |
| start.py / ui.py | 统一启动与聊天、买家、坐席界面 |
| app/main.py | 认证、会话、工单创建、聊天协调 |
| app/security.py | 密码哈希与服务端令牌认证 |
| app/agent.py | 模型、订单工具及引用输出校验 |
| app/rag.py / knowledge/ | 本地检索与六类场景资料 |
| app/operations.py | 客服角色、工单处理及旧售后兼容 |
| app/returns.py | 明细查询、新售后与数量控制 |
| app/database.py | SQLAlchemy模型 |
| migrations/ | 冻结基线与0002增量迁移 |
| seed_demo.py / seed_order_lines.py | 账号与明细演示数据初始化 |
| manage_staff.py / backup_db.py | 本机授权与SQLite备份 |
| tests/ / evaluation/ | 业务回归、依据校验及检索评估 |
| Dockerfile / compose.yaml / .github/ | 镜像、MySQL编排与CI配置 |

## RAG与无依据处理

知识库使用Embedding语义向量检索，已移除TF-IDF与字符匹配过滤。回答模型继续使用DeepSeek；Embedding独立配置，可连接兼容OpenAI embeddings协议的服务。默认示例为阿里云text-embedding-v3，服务地址需与账号地域和业务空间一致，参考[官方文档](https://help.aliyun.com/en/model-studio/text-embedding-synchronous-api)。聊天密钥不能自动视为Embedding密钥。

在本地.env增加以下配置（不要覆盖已有聊天密钥）：

```ini
EMBEDDING_API_KEY=
EMBEDDING_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
EMBEDDING_MODEL=text-embedding-v3
RAG_MIN_SCORE=0.55
```

### 可选：硅基流动 BGE-M3

如果使用硅基流动，在本地.env将上面的Embedding配置整组替换为：

```ini
EMBEDDING_API_KEY=你的硅基流动API密钥
EMBEDDING_BASE_URL=https://api.siliconflow.cn/v1
EMBEDDING_MODEL=BAAI/bge-m3
RAG_MIN_SCORE=0.55
```

硅基流动[价格页面](https://siliconflow.cn/pricing)列有免费模型选项，实际价格、免费资格、限流和可用性以账号控制台为准，不保证永久免费。注意区分BAAI/bge-m3与Pro/BAAI/bge-m3，不能假定费用相同。[Embedding接口说明](https://siliconflow.readme.io/reference/createembedding)。

| 配置项 | 作用 |
| --- | --- |
| EMBEDDING_BASE_URL | 服务商兼容API基础地址，不是网页或模型下载地址 |
| EMBEDDING_MODEL | 该服务商提供的模型标识 |
| EMBEDDING_API_KEY | 对应服务商的访问凭据，不要使用其他平台密钥 |

`https://dashscope.aliyuncs.com/compatible-mode/v1` 是阿里云百炼兼容接口，示例搭配text-embedding-v3和阿里云密钥；`https://api.siliconflow.cn/v1` 是硅基流动接口，示例搭配BAAI/bge-m3和硅基流动密钥。客户端会在基础地址后访问embeddings端点，不要重复添加/embeddings。项目默认值与.env.example仍为阿里云，采用硅基流动时需显式覆盖；本节不修改现有.env。

切换模型/地址后重新建立索引并运行检索评估，再重启后端：

```powershell
.\.venv\Scripts\python.exe build_index.py --force
.\.venv\Scripts\python.exe evaluate_rag.py
.\.venv\Scripts\python.exe start.py
```

重建会把知识文本发送给新服务商。不同模型的余弦分数分布不同，0.55只作初始设置，应结合无答案问题重新校准。Embedding免费不表示DeepSeek聊天免费，两者单独计费。Ollama等本地服务可避免云端Embedding调用费用，但需要自行安装模型并验证协议与硬件，当前没有自动安装流程。

### 建立索引

填写有效Embedding密钥并确认模型可用后执行：

```powershell
.\.venv\Scripts\python.exe build_index.py
```

文档会发送给配置的Embedding服务；首次建库及每次查询可能产生该服务费用。项目不自动读取聊天密钥，也不回退TF-IDF。没有Embedding配置时可以启动应用和办理工单，但知识问答返回检索服务不可用。订单号查询绕过文本检索，仍需聊天模型及权限工具。

流程：Markdown按空行分段、过滤纯标题，长段按800字符/100字符重叠切分 → 生成稳定内容编号 → 文档Embedding → L2归一化向量 → 查询Embedding → 精确余弦Top3 → 依据门槛 → DeepSeek回答与原文引用校验。

索引采用NumPy精确向量检索，适合当前小型库，不是FAISS或独立向量数据库。缓存放在.rag_cache，按文本、模型与端点指纹区分，排除Git和镜像。索引缓存仍应按知识资料权限保护。知识变化自动重建，服务同名模型升级时执行 `python build_index.py --force`，并重启后端。跨进程可能重复建库，暂未提供分布式索引构建锁。

RAG_MIN_SCORE默认0.55，是未校准的演示余弦阈值，不沿用TF-IDF门槛，也不是正确率。无召回或低分时返回补充资料/人工工单提示；模型输出需带真实段落编号及至少6字符逐字引用，非法格式或引用被拦截。引用校验不能严格证明结论语义支持。仅明显短追问拼接历史，未实现模型问题改写。没有LoRA。

## 接口

[Swagger文档](http://127.0.0.1:8000/docs)可查看请求字段。注册登录返回token，在Authorize中填写；除健康检查、注册和登录外均要求 `Authorization: Bearer <token>`。

| 方法 | 路径 | 功能 |
| --- | --- | --- |
| GET | /health | 存活检查与密钥是否配置，不验证模型连通性 |
| POST | /auth/register、/auth/login、/auth/logout | 注册、登录、退出 |
| GET | /me、/orders、/order-lines | 身份角色、本人订单与明细 |
| POST / GET | /sessions | 创建或列出会话 |
| GET | /sessions/{sid}/messages | 消息分页，可传before |
| DELETE | /sessions/{sid} | 删除会话及关联工单 |
| POST | /chat | 发送问题，保存成功问答 |
| POST | /sessions/{sid}/tickets | 创建人工工单并暂停机器人 |
| GET | /tickets | 本人工单 |
| POST | /tickets/{tid}/message、/tickets/{tid}/reopen | 用户补充、重开 |
| GET | /staff/work | 客服待处理工单及旧售后 |
| POST | /staff/tickets/{tid}/claim、/staff/tickets/{tid}/reply | 接单、回复，close默认false |
| POST / GET | /returns | 新售后提交、本人记录 |
| GET | /staff/returns | 客服待审核申请 |
| POST | /staff/returns/{rid}/review | 审核新售后 |
| POST / GET | /after-sales | 旧售后兼容 |
| POST | /staff/after-sales/{aid}/review | 旧申请审核 |

新售后请求示例：

```json
{
  "line_id": "ORDER1001-L1",
  "quantity": 1,
  "reason": "商品不合适，申请退货",
  "confirmed": true,
  "request_key": "a-unique-request-key-001"
}
```

401：认证失败；403：缺少客服或负责人权限；404：资源不可访问；409：状态、数量或幂等冲突；422：参数错误；429：限流；502：模型/工具异常；503：未配置模型密钥。

## 数据库与迁移

| 表组 | 内容 |
| --- | --- |
| app_users、app_tokens、app_staff | 用户、令牌摘要、客服授权 |
| app_orders、app_order_lines | 归属、商品、数量、金额及演示签收 |
| app_conversations、app_messages | 会话、消息和资料来源 |
| app_tickets、app_ticket_owners | 工单快照、状态、负责人 |
| app_return_requests | 请求键、内容摘要、商品数量、新售后状态 |
| app_after_sales | 旧版申请兼容 |
| app_audit | 业务操作记录 |

旧版messages/orders无归属表不自动认领。0001基线已冻结，0002显式新增明细、新申请和负责人表，不删除旧字段和旧申请。当前仅验证新增表升级，不支持任意结构差异的自动修复。后续修改表结构需要新迁移，不能修改已执行版本；禁止自动降级删除业务数据。

已有数据库升级前停止应用并备份：

```powershell
.\.venv\Scripts\python.exe backup_db.py
.\.venv\Scripts\python.exe -m alembic upgrade head
```

SQLite备份通过数据库backup API写入backups，先检查源库完整性。恢复时保留原文件，在副本上验证并将DATABASE_URL指向恢复副本。MySQL应使用快照或备份工具，SQLite不会自动迁移到MySQL。

应用create_all仍支持本地演示；生产部署应以版本迁移为准，不依赖自动建表修改字段。

## Docker与MySQL

需要安装并运行Docker。配置.env后：

```powershell
docker compose up --build
```

Compose启动MySQL8.4、API和UI。API等待数据库健康，执行迁移后启动；UI使用BACKEND_URL访问API。8000、8501、3306仅绑定本机，MySQL使用命名卷保留数据。示例口令用于本地开发，镜像构建排除.env、数据库和备份。

容器空库需要演示数据时，在另一个终端执行：

```powershell
docker compose exec api python seed_demo.py
docker compose exec api python seed_order_lines.py
```

单独使用本机MySQL时，将DATABASE_URL设置为对应SQLAlchemy连接串。更换数据库不会自动搬迁数据；不要同时使用start.py和完整Compose抢占端口。

## 测试与评估

```powershell
.\.venv\Scripts\python.exe -m pip install httpx
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe evaluate_rag.py
```

默认使用临时SQLite，模型回答模拟，不消耗真实API。TEST_DATABASE_URL可指向专用空测试库，绝不能指向业务数据库，测试会写入账号和订单。

Embedding版本本地验证：11项测试通过，覆盖权限、会话、工单、并发申请与审核、幂等冲突、数量释放、人工多轮沟通、无召回、低分和伪造引用拦截，以及模拟向量排序、缓存和异常向量检查；SQLite基线升级和重复升级通过。未验证完整浏览器流程和真实模型输出兼容性。

检索评估分别读取cases.json（15题回归）和challenges.json（5题挑战），生成 [报告](evaluation/REPORT.md) 与机器可读report.json。TF-IDF时期结果不再适用于向量版本。配置Embedding后重新运行评估，报告使用当前向量门槛并保留失败案例；回归失败影响退出码，挑战集仅报告。评估不测生成质量，不代表生产准确率。

CI配置包含SQLite测试、模拟向量检索测试、迁移、镜像构建（真实Embedding评估需人工配置密钥后运行），以及独立MySQL服务中的基线、升级和并发测试。**配置存在不代表CI已成功运行；需推送后查看GitHub Actions。当前尚无本机Docker/MySQL实际验收结果。**

建议手动验收：普通窗口登录buyer01、无痕窗口登录staff，依次测试政策问答、越权查ORDER2001、部分退货审核、接单补充关闭重开及删除。质量规则、网络异常和边界条件需进一步扩充。

## 常见问题

| 现象 | 处理 |
| --- | --- |
| 缺少uvicorn/alembic | 用运行程序的同一个.venv解释器重新安装requirements |
| 控制台INFO红色 | 可能是stderr日志，按ERROR堆栈判断，不按颜色判断 |
| 页面连接被拒绝 | 确认前后端仍运行，使用127.0.0.1:8501，排查端口冲突 |
| /health正常但聊天失败 | 检查密钥、网络、模型和余额，健康检查不实际调用模型 |
| 历史列表为空 | 需成功问答，核对当前账号及数据库；旧数据不自动归属 |
| 没有可选商品 | 运行seed_order_lines.py；真实系统应从订单接口同步 |
| 售后提示不符合条件 | 核对演示签收时间、商品属性和数量，其他售后诉求转人工 |
| 已转人工不能与机器人聊天 | 该会话持续暂停机器人，新建会话可继续咨询 |
| .db显示乱码 | 数据库是二进制，使用SQLite工具查看，不用文本编辑器保存 |
| database disk image is malformed | 停止服务、保留损坏原件，从健康备份副本恢复 |
| 429请求频繁 | 等待限流窗口结束；登录注册按IP共同计数 |

## 安全与已知限制

- 密码采用随机盐PBKDF2，令牌摘要入库，12小时过期；退出仅撤销当前令牌。没有密码找回和全设备注销。
- 会话、订单和售后按用户隔离；客服角色可以查看全店工作，没有多租户或细分客服组。
- 限流为单进程内存：聊天每账号每分钟10次、建会话20次，登录注册每IP合计10次。没有分布式限流。
- 售后并发保护不等于完整系统幂等：聊天请求尚无幂等键与串行化；模型调用长事务、删除与回复竞态仍需完善。
- 不具备真实商品库存、订单物流、支付退款、通知、HTTPS生产入口和完整监控告警；业务规则为模拟范围。
- .gitignore排除.env、数据库、备份、IDE配置和发布包，模板密钥为空。真实客户资料、训练数据和截图需脱敏；忽略规则不会清除已提交历史。
- 公开演示凭据仅供本机测试，不要直接公网部署。发布前应明确许可证并审查依赖授权。

后续优先完成真实MySQL与容器验收、聊天并发与事务改造、失败检索优化和独立业务评估，再接入授权的真实系统。

