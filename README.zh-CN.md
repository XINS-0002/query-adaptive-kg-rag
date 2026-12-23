# 面向航空事件分析的查询自适应 KG-RAG

[English](README.md) · **简体中文**

### 从问题出发，让答案能够回溯到图谱证据

这是一个用于航空事件分析的研究查询管道，核心组件来自我的原始 KG-RAG 代码。它将**混合检索、事件关联图证据和带来源引用的答案**串成一条可检查的流程。

**先看结果：**[答案与证据示例](examples/expected_report.md) · [完整运行输出](examples/expected_run.json) · [代码来源](docs/provenance.md)

## 先看它输出什么

**问题**

> 什么因素促成了这次错误转弯？机组随后如何应对？

**答案示意**

> 一条含糊的滑行路线指令促成了错误转弯 **[E1]**。机组随后停止滑行，并请求澄清 **[E2]**。

每个引用都能沿证据映射回到图中的关系及来源位置：

| 引用 | 图谱证据 | 稳定证据 ID | 来源 |
|---|---|---|---|
| E1 | 含糊指令 → 促成 → 错误转弯 | `DEMO-001#T001` | 虚构笔记 01，第 1 句 |
| E2 | 错误转弯 → 随后发生 → 停止并请求澄清 | `DEMO-001#T002` | 虚构笔记 01，第 2 句 |

[完整输出](examples/expected_run.json)保留了事件排序、检索到的图边、证据映射、原始答案、扩展后的引用 ID 和检查结果。命令行和示例文件默认使用英语。

> **示例说明：**事件、小型向量和模型响应均为人工编写的测试夹具。真实研究代码中的排序、图查询接口、证据格式化和引用修复逻辑会实际执行。

![DEMO-001 离线示例，展示问题、答案以及 E1 和 E2 对应的知识图谱三元组与来源句](docs/demo-001-evidence.png)

## 各组件如何串联

```mermaid
flowchart TB
    Q[问题] --> V[向量相似度检索]
    Q --> B[BM25 关键词检索]
    D[事件文档] --> V
    D --> B
    V --> R[倒数排名融合 RRF]
    B --> R
    R --> G[读取入选事件关联的图边]
    S[预先抽取的图谱快照] --> G
    G --> E[构建含来源位置的证据包]
    E --> A[获取带 E 编号引用的答案]
    A --> C[将引用扩展为稳定证据 ID]
    C --> O[答案、证据映射与可追溯性检查]
```

管道以事件文档和已抽取的图谱快照作为输入。

| 阶段 | 执行内容 | 可以查看的产出 |
|---|---|---|
| 输入校验 | 检查实体／关系类型、唯一三元组 ID 和来源字段 | `examples/case.json` 中的虚构 schema 与图数据 |
| 事件检索 | 用 RRF 融合向量相似度与 BM25 | 事件 ID 排序及分数 |
| 图证据检索 | 读取入选事件关联的关系 | 源／目标实体、关系、事件 ID 和三元组 ID |
| 证据打包 | 分配 E 编号，保留稳定 ID 和来源位置 | 证据行与完整证据映射 |
| 答案与引用 | 获取答案，将 E 编号扩展为证据 ID | 原始答案、修复后的答案与引用编号 |
| 结果检查 | 检查引用是否可解析、证据是否具有来源 | 引用解析和证据来源覆盖情况 |

## 一条入口运行完整示例

需要 Python 3.10 或更新版本。在仓库根目录执行：

```sh
python -m venv .venv
```

激活环境：

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

```sh
# macOS / Linux
source .venv/bin/activate
```

安装并运行：

```sh
python -m pip install -e .
python run_demo.py
```

默认运行**不需要 API key、模型下载或数据库**，会生成两个文件：

| 文件 | 用途 |
|---|---|
| `outputs/demo/report.md` | 可读的问题 → 答案 → 证据说明 |
| `outputs/demo/run.json` | 完整中间数据与检查结果 |

无需安装，也可以直接查看仓库中的[示例报告](examples/expected_report.md)与[示例 JSON](examples/expected_run.json)。

## 哪些代码来自原研究

当前仓库保留了以下研究代码：

- **检索：**BM25 排序、向量排序和 RRF 融合。
- **图访问：**参数化的事件图边 Cypher 查询，并通过注入驱动接入后端。
- **证据表示：**`EvidenceFormatter`、稳定证据标识与来源字段。
- **答案处理：**LLM 调用方法与确定性的引用 ID 扩展。

单入口编排、显式测试夹具客户端、输入校验和输出打包是为公开版本补充的代码。详见[代码来源与调整](docs/provenance.md)。

## 离线与真实服务模式

| 模式 | 向量与答案 | 图后端 |
|---|---|---|
| **离线（默认）** | 固定示例问题的人工测试夹具 | JSON 图快照 |
| **Live** | OpenAI API | JSON 图快照 |
| **Live + Neo4j** | OpenAI API | 通过研究查询访问现有 Neo4j 图 |

离线模式使用示例自带的问题。自定义问题时，请使用 Live 模式和 `--question`。

<details>
<summary><strong>配置可选的真实服务模式</strong></summary>

安装可选客户端：

```sh
python -m pip install -e ".[live]"
```

在终端环境中设置 `OPENAI_API_KEY`，然后运行：

```sh
python run_demo.py --mode live
```

API 调用可能产生费用。默认模型为 `text-embedding-3-large` 和 `gpt-5-mini`，可通过 `EMBEDDING_MODEL` 与 `ANSWER_MODEL` 覆盖。

若已有符合预期 schema 的 Neo4j 图，还需设置 `NEO4J_URI`、`NEO4J_USER` 与 `NEO4J_PASSWORD`：

```sh
python run_demo.py --mode live --graph-backend neo4j
```

入口不会向 Neo4j 导入记录，也不会自动读取 `.env`。凭据应保留在仓库外；`.env.example` 只提供变量名和空凭据字段。

</details>

## 仓库结构

```text
run_demo.py                    单入口
src/evidencekg/
  core.py                      原研究代码组件
  pipeline.py                  编排与后端适配器
examples/
  case.json                    虚构输入和离线测试夹具
  expected_run.json            完整预期中间输出
  expected_report.md           可读的示例结果
tests/                         核心与管道检查
docs/provenance.md             原代码映射与调整说明
```

## 验证

```sh
python -m unittest discover -s tests -v
```

测试覆盖检索、引用解析、图谱结构校验和图访问。GitHub Actions 工作流配置了测试和离线示例。

[许可文件](LICENSE)
