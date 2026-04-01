# 科室资源低效信号联合挖掘器

用多变量异常检测算法联合分析床位占用率、走廊加床率、设备使用率、患者满意度等多指标，识别"数据自我矛盾"的低效信号，用 LLM 生成"为什么数据在说谎"的分析报告。

## 核心功能

- **数据加载**：支持从 HIS 导出的科室资源数据（CSV/Excel）
- **多变量 SPC 引擎**：Hotelling T² 统计量检测多指标联合异常
- **异常检测引擎**：IsolationForest 单指标和多指标联合异常检测
- **矛盾信号规则引擎**：检测"数据自我矛盾"模式（如：床位占用率低但走廊加床率高）
- **LLM 归因报告**：调用大语言模型生成"为什么数据在说谎"的分析报告
- **CLI 交互界面**：TypeScript/Node.js CLI，操作简便

## 技术栈

- **Python**：数据处理、SPC 引擎、异常检测、LLM 集成
- **TypeScript/Node.js**：CLI 交互界面
- **Plotly.js**：HTML 可视化报告

## 快速开始

### 环境要求

- Python 3.9+
- Node.js 18+
- npm 或 yarn（Node.js 包管理器）
- OpenAI API Key（或兼容的 Anthropic API）

### 环境安装

#### Python 环境配置

```bash
# 1. 创建虚拟环境（推荐）
python -m venv venv

# 2. 激活虚拟环境
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# 3. 安装 Python 依赖
pip install -r requirements.txt
```

#### Node.js 环境配置

```bash
# 1. 进入 CLI 目录
cd resource-inefficiency-detector/cli

# 2. 安装 CLI 依赖
npm install

# 或使用 yarn
# yarn install
```

### 配置

#### 配置 API Key

1. 复制 `.env.example` 为 `.env`（在项目根目录和 cli 目录各有一份）

```bash
# Python 后端配置
cd resource-inefficiency-detector
cp .env.example .env

# 编辑 .env 填入您的 API Key
# OPENAI_API_KEY=sk-your-key-here
```

2. CLI 端配置（如需单独使用 CLI）

```bash
cd resource-inefficiency-detector/cli
cp .env.example .env
# 编辑 cli/.env 填入 OPENAI_API_KEY=sk-your-key-here
```

#### 配置文件说明

项目支持 YAML 配置文件来自定义 SPC 阈值和矛盾规则：

- `spc_config.yaml`：SPC 控制图阈值配置
- `contradiction_rules.yaml`：矛盾信号规则定义

可在 `src/config.py` 中查看配置加载逻辑。

### 命令行用法

#### Python 后端直接调用

```bash
# 分析数据（dry-run 模式，不调用 LLM，仅做本地分析）
python -m src.main --data data/sample_data.csv --output result.json --dry-run

# 完整分析（调用 LLM 生成报告，需配置 API Key）
python -m src.main --data data/sample_data.csv --output result.json

# 生成 HTML 可视化报告
python -m src.main --data data/sample_data.csv --html-output report.html

# 指定配置文件
python -m src.main --data data/sample_data.csv --config spc_config.yaml --output result.json

# 查看所有可用选项
python -m src.main --help
```

#### TypeScript CLI 使用

```bash
# 1. 编译 TypeScript
cd resource-inefficiency-detector/cli
npm run build

# 2. 分析数据（dry-run 模式）
npm run analyze -- --data ../data/sample_data.csv --dry-run

# 3. 生成完整报告（需 API Key）
npm run analyze -- --data ../data/sample_data.csv --output ../analysis_report.json

# 4. 导出 HTML 报告
npm run analyze -- --data ../data/sample_data.csv --html --output ../report.html

# 5. 查看帮助
npm run analyze -- --help
```

#### CLI 交互模式

```bash
# 启动交互式 CLI（需 API Key）
npm run analyze

# 在交互模式下：
# - 输入数据文件路径
# - 选择要分析的科室
# - 查看分析结果
# - 导出报告（JSON/HTML/Markdown）
```

### HTML 报告查看方法

1. **生成 HTML 报告**

```bash
python -m src.main --data data/sample_data.csv --html-output report.html
```

2. **查看报告**

直接在浏览器中打开生成的 HTML 文件：

```bash
# Windows
start report.html

# Linux
xdg-open report.html

# macOS
open report.html
```

3. **报告内容说明**

HTML 报告包含以下可视化内容：

- **多指标趋势图**：展示各科室床位占用率、设备使用率等指标的时间变化
- **科室对比图**：各科室指标横向对比
- **矛盾信号热力图**：可视化矛盾信号分布和严重程度
- **异常检测结果**：IsolationForest 检测出的异常点标注

报告支持交互操作：鼠标悬停查看详细数据、缩放、导出图片等。

## 数据格式

### 输入数据要求

输入 CSV/Excel 文件需包含以下字段：

| 字段名 | 说明 | 数据类型 | 取值范围 |
|--------|------|----------|----------|
| dept_code | 科室代码 | string | 如 "D001" |
| dept_name | 科室名称 | string | 如 "内科" |
| date | 日期 | string/date | YYYY-MM-DD 格式 |
| bed_occupancy | 床位占用率（%） | float | 0-100 |
| corridor_bed_rate | 走廊加床率（%） | float | 0-100 |
| equipment_usage | 设备使用率（%） | float | 0-100 |
| outpatient_volume | 门诊量 | int | >= 0 |
| patient_satisfaction | 患者满意度（%） | float | 0-100 |

### 数据示例（CSV）

```csv
dept_code,dept_name,date,bed_occupancy,corridor_bed_rate,equipment_usage,outpatient_volume,patient_satisfaction
D001,内科,2024-01-01,85.5,5.2,78.3,1200,92.5
D002,外科,2024-01-01,92.1,8.7,88.5,980,88.3
D001,内科,2024-01-02,87.2,4.8,79.1,1250,91.8
```

### 数据准备注意事项

1. **日期格式**：支持 `YYYY-MM-DD`、`YYYY/MM/DD`、`YYYYMMDD` 格式
2. **缺失值处理**：
   - 数值字段缺失将使用前后平均值填充
   - 严重缺失的字段将标记为 "unknown"
3. **数据验证**：加载时自动验证字段类型和取值范围
4. **HIS 导出**：从 HIS 系统导出时，注意选择正确的字段映射

### 使用示例数据

项目提供了预生成的示例数据，可直接用于测试：

```bash
# 示例数据位置
ls resource-inefficiency-detector/data/

# 使用示例数据分析
python -m src.main --data data/sample_data.csv --output result.json --dry-run
```

示例数据包含：
- 20 个科室
- 30 天数据（2024-01-01 至 2024-01-30）
- 10 种矛盾场景覆盖

## 项目结构

```
resource-inefficiency-detector/
├── src/                    # Python 源码
│   ├── __init__.py
│   ├── main.py            # 主程序入口
│   ├── data_loader.py     # 数据加载器
│   ├── spc_engine.py      # SPC 引擎
│   ├── anomaly_engine.py  # 异常检测
│   ├── contradiction_rules.py  # 矛盾规则
│   ├── llm_reporter.py    # LLM 报告生成
│   └── models.py          # 数据模型
├── cli/                    # TypeScript CLI
│   ├── src/
│   │   └── index.ts
│   └── package.json
├── templates/             # HTML 报告模板
│   └── report.html
├── data/                  # 示例数据
│   └── sample_data.csv
├── requirements.txt
└── README.md
```

## 矛盾信号示例

| 矛盾类型 | 指标组合 | 可能原因 |
|----------|----------|----------|
| 床位虚高 | 床位占用率<50% 但走廊加床率>20% | 统计数据失真或床位分配不合理 |
| 设备闲置 | 设备使用率高但门诊量低 | 设备使用数据与业务量不匹配 |
| 满意度悖论 | 高满意度但高投诉率 | 满意度调查样本偏差 |

## 输出示例

```json
{
  "department": "内科",
  "signals": [
    {
      "type": "床位虚高",
      "severity": "high",
      "indicators": {
        "bed_occupancy": 45.2,
        "corridor_bed_rate": 28.5
      },
      "narrative": "该科室床位占用率低于全院平均水平，但走廊加床率异常偏高，提示可能存在统计数据不一致或床位资源调度问题。"
    }
  ]
}
```

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |