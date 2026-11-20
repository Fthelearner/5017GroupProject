# 设计文档：区块链锚定的多策略组合回测与执行框架

> **课程**：MSBD5017 — Course Project
> **轨道**：Trade
> **题目**：Blockchain-Anchored Multi-Strategy Portfolio Back-testing & Execution Framework
> **小组成员**：CHEN, Yongfan; LI, Linglang; WU, Biyang
> **文档版本**：v1.0
> **日期**：2026-11-20

---

## 目录

1. [概述](#1-概述)
2. [设计目标与范围](#2-设计目标与范围)
3. [总体架构](#3-总体架构)
4. [技术选型](#4-技术选型)
5. [仓库结构](#5-仓库结构)
6. [回测引擎设计](#6-回测引擎设计)
7. [策略与组合设计](#7-策略与组合设计)
8. [数据层设计](#8-数据层设计)
9. [运行清单与哈希方案](#9-运行清单与哈希方案)
10. [Solidity 注册合约设计](#10-solidity-注册合约设计)
11. [验证器（CLI）设计](#11-验证器cli设计)
12. [确定性（Determinism）保证](#12-确定性determinism保证)
13. [执行组件（Paper Trading）设计](#13-执行组件paper-trading设计)
14. [安全考量](#14-安全考量)
15. [测试与评估计划](#15-测试与评估计划)
16. [里程碑与分工建议](#16-里程碑与分工建议)
17. [风险与限制](#17-风险与限制)
18. [附录：接口定义草案](#18-附录接口定义草案)

---

## 1. 概述

本项目旨在解决传统金融回测系统的两大痛点：**可复现性低**与**结果可信度不可验证**。我们构建一个多策略组合回测引擎，并将每次回测运行的完整上下文（数据、代码、参数、输出）通过密码学哈希（SHA-256）提交为一份**标准化的运行清单（Run Manifest）**，再将该清单的哈希锚定到以太坊兼容链（本地测试网）上的 Solidity 注册合约中。一个命令行验证器（CLI Verifier）可对任意一次运行包进行**独立复现与篡改检测**。

核心研究问题（来自 Proposal）：

> 确定性多策略回测 + 区块链哈希锚定，能否支持对报告结果的独立复现与变更检测？该方案引入了怎样的验证成本与交易（gas）成本？

---

## 2. 设计目标与范围

### 2.1 设计目标

| 编号 | 目标 | 衡量方式 |
|------|------|----------|
| G1 | 确定性回测：同输入 → 字节级相同的输出 | 重复运行哈希完全一致 |
| G2 | 完整锚定：数据/代码/配置/输出均可追溯到链上 | 链上 manifest 哈希与离线包一致 |
| G3 | 篡改检测：对数据、参数、日志的改动可被定位 | 验证器指出具体被改组件 |
| G4 | 独立复现：第三方可离线重跑并复现结果 | 干净环境重跑输出一致 |
| G5 | 成本可评估：量化验证耗时与 gas 消耗 | 基准测试报告 |

### 2.2 范围内（In Scope）

- 2~3 个代表性策略（动量、均值回归等）及其组合。
- 版本化历史数据集、固定策略参数、锁定的软件依赖、显式交易成本假设。
- 回测引擎产出：模拟订单（orders）、成交（fills）、交易日志（trade log）、绩效指标（Sharpe、最大回撤等）。
- 标准化运行清单 + 密码学哈希提交。
- Solidity 注册合约，将 manifest 哈希锚定到本地测试网（Hardhat/Anvil）。
- 命令行验证器：对比离线包与链上记录，并重跑回测。
- 执行组件：模拟/纸面交易（paper trading）。

### 2.3 范围外（Out of Scope，来自 Proposal）

- 实盘交易（live trading）。
- 跨链部署。
- 完整零知识证明（full ZKP）。
- 策略盈利能力与过拟合研究（与验证机制正交，仅作为独立研究议题）。

---

## 3. 总体架构

系统分为三层：**离线计算层**（回测 + 清单生成）、**链上层**（哈希锚定）、**验证层**（复现与检测）。

```mermaid
flowchart LR
    subgraph Offline["离线计算层 (Python)"]
        D[版本化数据集] --> E[回测引擎]
        C[策略 + 组合配置] --> E
        E --> O[订单/成交/日志/指标]
        D --> M[清单生成器]
        C --> M
        E --> M
        O --> M
        M --> MAN[manifest.json]
        MAN --> H[manifest_hash = SHA-256]
        O --> PKG[运行包 Run Package]
        MAN --> PKG
    end

    subgraph Chain["链上层 (本地测试网)"]
        H --> TX[anchor 交易]
        TX --> SC[ManifestRegistry 合约]
        SC --> EV[event ManifestAnchored]
    end

    subgraph Verify["验证层 (CLI)"]
        PKG --> V[验证器]
        V --> H2[重算 manifest_hash]
        SC --> V
        H2 --> CMP{哈希一致?}
        V --> RERUN[干净环境重跑]
        RERUN --> CMP2{输出一致?}
        CMP --> R[报告 PASS/FAIL]
        CMP2 --> R
    end
```

**数据流**：一次回测运行产生 (1) 输出产物、(2) manifest.json、(3) 运行包；manifest 的哈希被发到链上；验证器从运行包重算哈希、查链上记录、并重跑回测做三重校验。

---

## 4. 技术选型

| 组件 | 选型 | 理由 |
|------|------|------|
| 回测引擎 / 验证器 | Python 3.12 + pandas + numpy | 量化计算生态成熟，确定性好，便于复现 |
| 依赖锁定 | `pyproject.toml` + 锁文件（pip freeze 或 poetry.lock），精确版本 | 保证跨环境可复现 |
| 哈希 | hashlib（SHA-256） | Python 原生、标准、便宜 |
| 链上交互 | web3.py | 与 Python 一体化，本地节点提供解锁账户 |
| 智能合约 | Solidity ^0.8.x | 课程要求、生态成熟 |
| 本地链 | Foundry（anvil）或 Hardhat（本地节点） | 免费、秒级出块、可精确计量 gas、无需 faucet |
| CLI | argparse / click | 标准、可脚本化 |
| 测试 | pytest（引擎）、forge test 或 Hardhat test（合约） | 分层测试 |

> **说明**：本地节点优先推荐 Foundry 的 `anvil`（单二进制、无 Node 依赖、gas 计量精确）；若团队更熟悉 Hardhat 亦可，接口设计与之无关。

---

## 5. 仓库结构

```
backtest-anchor/
├── engine/                 # 回测引擎
│   ├── backtester.py       # 事件循环 / 组合执行
│   ├── portfolio.py        # 组合构建、仓位、再平衡
│   ├── metrics.py          # Sharpe、最大回撤等
│   └── cost.py             # 交易成本模型
├── strategies/             # 策略
│   ├── base.py             # 抽象基类 Strategy
│   ├── momentum.py         # 动量策略
│   └── mean_reversion.py   # 均值回归策略
├── data/                   # 版本化数据（只读）
│   ├── prices_v1.parquet   # 历史价格
│   └── data_manifest.json  # 数据版本 + 文件哈希
├── manifest/               # 清单与哈希
│   ├── canonical.py        # 规范化序列化
│   ├── hashing.py          # 文件/树哈希
│   └── manifest.py         # 清单生成与校验
├── contracts/              # Solidity
│   ├── src/ManifestRegistry.sol
│   ├── test/
│   └── script/             # 部署脚本
├── cli/                    # 验证器
│   ├── anchor.py           # 生成清单并上链
│   ├── verify.py           # 复现 + 链上校验
│   └── detect.py           # 篡改检测
├── paper/                  # 纸面交易执行
│   └── executor.py
├── tests/                  # 引擎单测
├── runs/                   # 运行包输出目录
├── requirements.lock       # 锁定依赖
├── pyproject.toml
└── README.md
```

---

## 6. 回测引擎设计

### 6.1 执行流程

回测引擎采用**确定性的事件驱动循环**（按交易日迭代）：

```mermaid
flowchart TB
    S[加载版本化数据] --> G[各策略生成信号]
    G --> P[组合聚合为组合仓位]
    P --> R[按日程再平衡]
    R --> F[模拟订单 → 成交（含成本）]
    F --> L[记录交易日志/权益曲线]
    L --> M[计算绩效指标]
    M --> W[写出确定性产物]
```

### 6.2 核心模块

**`backtester.py`**
- 输入：数据、策略列表、组合权重、成本模型、再平衡日程、随机种子（如策略需要）。
- 输出：`orders`、`fills`、`trade_log`、`equity_curve`、`metrics`。
- 关键约束：所有迭代顺序固定（按日期升序、资产按字典序），不依赖字典无序遍历。

**`cost.py` — 显式交易成本假设**（全部写入 config，可复现）
- 佣金：每笔成交额的比例（bps）。
- 滑点：每笔订单的比例或固定基点的确定性模型。
- 买卖价差：按资产配置的固定比例。
- 所有成本用定点/四舍五入到固定精度，避免浮点漂移。

**`metrics.py` — 绩效指标**
- 年化收益率、年化波动率、Sharpe 比率、最大回撤（max drawdown）、Calmar、换手率、胜率等。
- 指标序列化时固定小数位（如 12 位），保证字节级一致。

### 6.3 输出产物（确定性序列化）

| 产物 | 格式 | 序列化要求 |
|------|------|-----------|
| orders | CSV / Parquet | 固定列顺序、固定浮点格式 |
| fills | CSV / Parquet | 同上 |
| trade_log | JSON Lines | 逐行、字段有序、时间戳 UTC |
| equity_curve | CSV | 同上 |
| metrics | JSON | 键排序、固定精度 |

> 产物文件本身即哈希对象；复现成功 = 重跑产物字节完全相同（或数值在容差内，见 §12）。

---

## 7. 策略与组合设计

### 7.1 策略抽象基类

```python
class Strategy(ABC):
    name: str
    params: dict  # 固定参数，参与 config_hash

    @abstractmethod
    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """输入价格数据，输出每期目标信号/权重，纯函数、确定性。"""
```

### 7.2 代表性策略

| 策略 | 信号定义（示例） | 关键参数 |
|------|------------------|----------|
| Momentum | N 日动量：`r_t = P_t / P_{t-N} - 1`，超过阈值则做多 | 回看窗口 N、阈值 θ |
| Mean Reversion | 价格对滚动均值的 z-score 偏离，反向建仓 | 滚动窗口 M、进出场 z 阈值 |

> 参数一旦确定即冻结，写入 config，任何改动都会改变 `config_hash` 从而被检测到。

### 7.3 组合构建（`portfolio.py`）

- 多策略信号按固定权重（如等权）合成为组合目标仓位。
- 再平衡日程：日频或周频，固定且可配置。
- 仓位为纯多头或允许做空由 config 决定；本原型建议先实现**纯多头等权组合**以降低复杂度。

---

## 8. 数据层设计

- 历史数据集在项目启动时**一次性冻结**，内容寻址（按 SHA-256 标识），此后不可变。
- `data/data_manifest.json` 记录：数据集 ID、版本号、每个数据文件的 SHA-256、数据来源与时间范围。
- 数据文件（如 `prices_v1.parquet`）以只读方式存放；`data_hash` 由 `hashing.py` 对 `data_manifest` 中的所有文件按路径排序后计算。
- 若需引入新数据，必须新增版本（`v2`），旧版本保留，保证历史运行可复现。

**数据文件哈希（简单方案）**：
```
data_hash = SHA256( join("\n", [ f"{relpath}:{sha256(file)}" for relpath in sorted(files) ]) )
```

---

## 9. 运行清单与哈希方案

### 9.1 规范化序列化（canonical.py）

所有参与哈希的 JSON 必须**规范化**，规则如下：

1. 键按字典序排序（`sort_keys=True`）。
2. 紧凑分隔符（`separators=(",", ":")`）。
3. UTF-8 编码，统一换行为 `\n`，无尾随空白。
4. 浮点数在序列化前四舍五入到固定精度（如 12 位）并转为字符串或定点。
5. 列表保持原有顺序（顺序即语义）。

```python
def canonical_json(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")
```

### 9.2 运行清单结构（manifest.json）

```json
{
  "schema_version": "1.0",
  "run_id": "9f0c3d2a-...",
  "created_at_utc": "2026-11-20T08:00:00Z",
  "environment": {
    "python_version": "3.12.7",
    "platform": "win32",
    "architecture": "AMD64",
    "dependencies_hash": "<sha256 of requirements.lock>"
  },
  "data": { "dataset_id": "prices", "version": "v1", "hash": "<sha256>" },
  "code": { "hash": "<sha256 of source tree>", "vcs_commit": "<optional>" },
  "config": { "strategies": [ ... ], "portfolio_weights": { ... },
              "cost_model": { ... }, "hash": "<sha256>" },
  "outputs": {
    "orders_hash": "<sha256>", "fills_hash": "<sha256>",
    "trade_log_hash": "<sha256>", "metrics_hash": "<sha256>",
    "metrics": { "sharpe": 1.234, "max_drawdown": -0.12, ... }
  },
  "manifest_hash": "<sha256 of all fields above except this one>"
}
```

### 9.3 哈希计算规则

- **文件哈希**：流式读取文件，分块计算 SHA-256。
- **代码哈希** `code.hash`：对源码目录下所有文件（按相对路径排序，排除 `__pycache__`、`.pyc`、构建产物、数据与输出）的 `path:sha256` 列表求 SHA-256。
- **配置哈希** `config.hash`：`SHA256(canonical_json(config))`。
- **输出哈希**：对每个产物文件字节求 SHA-256。
- **manifest_hash**：`SHA256(canonical_json(manifest 中除 manifest_hash 外的所有字段))`，避免自引用。

> 链上只存 `manifest_hash`（32 字节）；完整运行包留在链下（本地目录，可选扩展到 IPFS）。这符合 Proposal 中"链下保存、链上锚定"的定位。

---

## 10. Solidity 注册合约设计

### 10.1 接口

```solidity
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

interface IManifestRegistry {
    event ManifestAnchored(
        bytes32 indexed manifestHash,
        address indexed anchorer,
        uint256 timestamp,
        string runId,
        string storageRef
    );

    function anchor(
        bytes32 manifestHash,
        string calldata runId,
        string calldata storageRef   // 链下运行包定位符（路径/IPFS CID）
    ) external;

    function getAnchor(bytes32 manifestHash)
        external view returns (address anchorer, uint256 timestamp, string memory runId, string memory storageRef);

    function isAnchored(bytes32 manifestHash) external view returns (bool);
}
```

### 10.2 实现要点

```solidity
contract ManifestRegistry is IManifestRegistry {
    struct Anchor { address anchorer; uint256 timestamp; string runId; string storageRef; }
    mapping(bytes32 => Anchor) public anchors;

    function anchor(bytes32 h, string calldata runId, string calldata storageRef) external {
        anchors[h] = Anchor(msg.sender, block.timestamp, runId, storageRef);
        emit ManifestAnchored(h, msg.sender, block.timestamp, runId, storageRef);
    }

    function getAnchor(bytes32 h) external view returns (...) { ... }
    function isAnchored(bytes32 h) external view returns (bool) {
        return anchors[h].anchorer != address(0);
    }
}
```

### 10.3 设计决策与 gas 考量

| 决策 | 说明 |
|------|------|
| 只存哈希 + 最小元数据 | 不把完整清单上链（gas 不可承受），符合最小化设计 |
| 用 `bytes32` 存 SHA-256 | 32 字节对齐，单次 `sstore` + 事件 |
| `storageRef` | 指向链下运行包（本地路径或 IPFS CID），可复现时定位 |
| 无支付/无外部调用 | 合约无 value 转移、无外部调用，re-entrancy 面极小 |
| 访问控制 | 原型阶段公开可 `anchor`；如需可加 `owner` 白名单，二者对比写入报告 |
| 期望 gas | 单次 `anchor` 约 40k–60k gas（一次写入 + 事件），§15 会实测 |

---

## 11. 验证器（CLI）设计

### 11.1 命令

```bash
python -m cli.anchor   --run-dir runs/<run_id> --rpc http://127.0.0.1:8545
python -m cli.verify   --run-dir runs/<run_id> --rpc http://127.0.0.1:8545
python -m cli.detect   --run-dir runs/<run_id> --rpc http://127.0.0.1:8545
```

### 11.2 `anchor` 流程

1. 运行回测，产出所有产物。
2. 计算各组件哈希，生成 `manifest.json` 与 `manifest_hash`。
3. 组装运行包目录（manifest + 产物 + 数据引用 + 代码快照）。
4. 通过 web3.py 向 `ManifestRegistry.anchor(manifestHash, runId, storageRef)` 发交易。
5. 保存交易回执与合约地址，打印 `manifest_hash`。

### 11.3 `verify` 流程（三重校验）

```mermaid
flowchart TB
    A[加载运行包] --> B[重算各组件哈希]
    B --> C{组件哈希与 manifest 一致?}
    C -- 否 --> F[FAIL: 指出被改组件]
    C -- 是 --> D[重算 manifest_hash]
    D --> E{与链上锚定值一致?}
    E -- 否 --> G[FAIL: 链上记录不匹配/缺失]
    E -- 是 --> H[干净环境重跑回测]
    H --> I{输出字节级一致/容差内?}
    I -- 否 --> J[FAIL: 复现失败]
    I -- 是 --> K[PASS]
```

### 11.4 `detect` 篡改检测

针对三类注入的"故意改动"给出**精确定位**：

| 篡改类型 | 检测信号 |
|----------|----------|
| 改数据 | `data_hash` 与 manifest 不符 |
| 改参数/配置 | `config.hash` 与 manifest 不符 |
| 改日志/指标 | 对应 `outputs.*_hash` 不符 |
| 改代码 | `code.hash` 不符 |
| 只改链上记录/删除锚定 | `isAnchored` 为 false 或链上值 ≠ 重算值 |

---

## 12. 确定性（Determinism）保证

这是整个框架成立的前提，需逐条落实：

1. **固定随机种子**：任何随机性（如策略涉及随机）显式设置 `numpy.random.seed` 并写入 config。
2. **锁死依赖**：`requirements.lock` 精确到版本；`dependencies_hash` 参与清单。
3. **确定性迭代顺序**：日期升序、资产/文件按字典序；禁止遍历未排序的 `dict`/`set`。
4. **规范化序列化**：所有哈希前先走 `canonical_json`（§9.1）。
5. **固定浮点精度**：指标/序列化前统一舍入；记录 Python 版本、平台、架构于 `environment`。
6. **UTC 时间**：所有时间戳用 UTC 字符串，避免时区差异。
7. **字节级 vs 容差**：首选字节级一致；若跨平台浮点出现最小差异，验证器提供 `--tolerance` 做数值级比较，并在报告中注明。

---

## 13. 执行组件（Paper Trading）设计

- **目标**：把回测信号接入"模拟/纸面"账户，记录假设成交与 PnL，不涉及真实资金。
- **`paper/executor.py`**：输入策略信号 + 模拟行情（或回放数据），输出纸面订单、成交与净值账本。
- **锚定（可选扩展）**：纸面交易日志可复用同一清单/锚定流程，做到"执行轨迹可审计"。
- **范围边界**：不做实盘下单、不做行情源对接（可回放历史数据模拟实时流）。

---

## 14. 安全考量

| 项 | 措施 |
|----|------|
| 私钥 | 使用 anvil/Hardhat 解锁的开发账户，不引入真实私钥；如需自定义账户，经环境变量注入，绝不硬编码 |
| 合约安全 | 无外部调用、无 value 转移、无 `delegatecall`，re-entrancy 风险极低 |
| 哈希抗碰撞 | SHA-256 满足完整性需求；明确 ZKP 不在范围内 |
| 链下包完整性 | 链上哈希是唯一信任根，任何链下改动都改变哈希 |
| 数据真实性 | 数据来源可信度/前向造假超出本框架（仅保证"锚定后不可篡改"，不保证"数据本身真实"） |

---

## 15. 测试与评估计划

### 15.1 分层测试

| 层 | 工具 | 覆盖 |
|----|------|------|
| 引擎单测 | pytest | 策略信号、组合权重、成本模型、指标计算 |
| 哈希/清单 | pytest | canonical 序列化、组件哈希、manifest_hash 自洽 |
| 合约 | forge test / hardhat test | anchor/getAnchor/isAnchored、事件、gas |
| 集成 | pytest + 本地节点 | anchor → verify → detect 端到端 |

### 15.2 评估指标（对应 Proposal）

| 指标 | 定义 | 目标 |
|------|------|------|
| 复现性 | 重复运行 manifest_hash 与产物字节一致率 | 100%（同环境） |
| 篡改检出率 | 注入的数据/参数/日志改动被正确定位 | 100% |
| 验证耗时 | 单次 `verify` 从加载到结论的时间 | 报告基线 |
| gas 消耗 | 单次 `anchor` 交易 gas | 实测并给出最优区间 |

---

## 16. 里程碑与分工建议

| 阶段 | 交付物 | 建议负责 |
|------|--------|----------|
| M1 | 数据层 + 回测引擎 + 策略 + 指标 | 成员 A |
| M2 | canonical/hashing + 清单生成 | 成员 B |
| M3 | Solidity 合约 + 本地节点部署 + anchor | 成员 C |
| M4 | CLI verify/detect + 篡改检测 | 成员 A/B |
| M5 | 纸面交易 + 端到端演示 + 研究报告 | 全体 |

> 分工可按个人偏好调整；M1/M2 与 M3 可并行，M4 依赖前三者。

---

## 17. 风险与限制

| 风险 | 影响 | 缓解 |
|------|------|------|
| 跨平台浮点差异 | 字节级不一致 | 锁依赖、记平台、容差比较（§12） |
| 数据体积过大 | 哈希/复现变慢 | 流式哈希、可扩展 Merkle 树做部分验证 |
| gas 成本 | 锚定成本 | 只上链 32 字节哈希，最小元数据 |
| 代码哈希不稳定 | 误报篡改 | 排除 `.pyc`/缓存，规范化路径分隔符 |
| 数据真实性 | 无法验证来源真伪 | 明确边界，作为独立研究议题 |

---

## 18. 附录：接口定义草案

### 18.1 Python 侧关键签名

```python
# engine/backtester.py
def run_backtest(data: pd.DataFrame, strategies: list[Strategy],
                 portfolio_weights: dict, cost_model: dict,
                 rebalance: str, seed: int | None = None) -> BacktestResult

# manifest/manifest.py
def build_manifest(run_dir: Path, data_manifest: dict,
                   config: dict, env: dict) -> dict
def compute_manifest_hash(manifest_without_hash: dict) -> bytes

# cli/verify.py
def verify(run_dir: Path, rpc_url: str, contract: str,
           tolerance: float | None = None) -> VerifyReport
```

### 18.2 合约 ABI 摘要

- `anchor(bytes32,string,string)` → 无返回值，发事件 `ManifestAnchored`。
- `getAnchor(bytes32)` → `(address,uint256,string,string)`。
- `isAnchored(bytes32)` → `bool`。

---

*本文档与 `proposal.docx` 保持一致，仅将提案中的方向细化为可实现的工程规格。*
