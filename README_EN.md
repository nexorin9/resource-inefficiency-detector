# Department Resource Inefficiency Signal Joint Mining Tool

Uses multivariate anomaly detection algorithms to jointly analyze bed occupancy rate, corridor bed expansion rate, equipment utilization rate, patient satisfaction and other indicators, identifying "data self-contradiction" inefficiency signals, and generating "Why the data is lying" analysis reports via LLM.

## Core Features

- **Data Loading**: Supports department resource data exported from HIS (CSV/Excel)
- **Multivariate SPC Engine**: Hotelling T² statistic for multi-indicator joint anomaly detection
- **Anomaly Detection Engine**: IsolationForest for single-indicator and multi-indicator joint anomaly detection
- **Contradiction Signal Rule Engine**: Detects "data self-contradiction" patterns (e.g., low bed occupancy but high corridor bed expansion rate)
- **LLM Attribution Report**: Calls large language model to generate "Why the data is lying" analysis reports
- **CLI Interactive Interface**: TypeScript/Node.js CLI with easy operation

## Tech Stack

- **Python**: Data processing, SPC engine, anomaly detection, LLM integration
- **TypeScript/Node.js**: CLI interactive interface
- **Plotly.js**: HTML visualization reports

## Quick Start

### Environment Requirements

- Python 3.9+
- Node.js 18+
- npm or yarn (Node.js package manager)
- OpenAI API Key (or compatible Anthropic API)

### Environment Installation

#### Python Environment Configuration

```bash
# 1. Create virtual environment (recommended)
python -m venv venv

# 2. Activate virtual environment
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# 3. Install Python dependencies
pip install -r requirements.txt
```

#### Node.js Environment Configuration

```bash
# 1. Enter CLI directory
cd resource-inefficiency-detector/cli

# 2. Install CLI dependencies
npm install

# Or use yarn
# yarn install
```

### Configuration

#### Configure API Key

1. Copy `.env.example` to `.env` (one in project root and one in cli directory)

```bash
# Python backend configuration
cd resource-inefficiency-detector
cp .env.example .env

# Edit .env and fill in your API Key
# OPENAI_API_KEY=sk-your-key-here
```

2. CLI configuration (if using CLI separately)

```bash
cd resource-inefficiency-detector/cli
cp .env.example .env
# Edit cli/.env and fill in OPENAI_API_KEY=sk-your-key-here
```

#### Configuration File Description

The project supports YAML configuration files to customize SPC thresholds and contradiction rules:

- `spc_config.yaml`: SPC control chart threshold configuration
- `contradiction_rules.yaml`: Contradiction signal rule definitions

See `src/config.py` for configuration loading logic.

### Command Line Usage

#### Python Backend Direct Invocation

```bash
# Analyze data (dry-run mode, no LLM call, local analysis only)
python -m src.main --data data/sample_data.csv --output result.json --dry-run

# Full analysis (calls LLM to generate report, requires API Key)
python -m src.main --data data/sample_data.csv --output result.json

# Generate HTML visualization report
python -m src.main --data data/sample_data.csv --html-output report.html

# Specify configuration file
python -m src.main --data data/sample_data.csv --config spc_config.yaml --output result.json

# View all available options
python -m src.main --help
```

#### TypeScript CLI Usage

```bash
# 1. Compile TypeScript
cd resource-inefficiency-detector/cli
npm run build

# 2. Analyze data (dry-run mode)
npm run analyze -- --data ../data/sample_data.csv --dry-run

# 3. Generate full report (requires API Key)
npm run analyze -- --data ../data/sample_data.csv --output ../analysis_report.json

# 4. Export HTML report
npm run analyze -- --data ../data/sample_data.csv --html --output ../report.html

# 5. View help
npm run analyze -- --help
```

#### CLI Interactive Mode

```bash
# Start interactive CLI (requires API Key)
npm run analyze

# In interactive mode:
# - Enter data file path
# - Select departments to analyze
# - View analysis results
# - Export reports (JSON/HTML/Markdown)
```

### HTML Report Viewing

1. **Generate HTML Report**

```bash
python -m src.main --data data/sample_data.csv --html-output report.html
```

2. **View Report**

Open the generated HTML file directly in a browser:

```bash
# Windows
start report.html

# Linux
xdg-open report.html

# macOS
open report.html
```

3. **Report Content Description**

HTML report contains the following visualizations:

- **Multi-indicator Trend Charts**: Shows time-series changes of indicators like bed occupancy rate and equipment utilization rate for each department
- **Department Comparison Charts**: Horizontal comparison of indicators across departments
- **Contradiction Signal Heatmap**: Visualizes the distribution and severity of contradiction signals
- **Anomaly Detection Results**: IsolationForest detected anomaly points marked

The report supports interactive operations: hover for detailed data, zoom, export images, etc.

## Data Format

### Input Data Requirements

Input CSV/Excel files must contain the following fields:

| Field Name | Description | Data Type | Value Range |
|------------|-------------|-----------|-------------|
| dept_code | Department Code | string | e.g., "D001" |
| dept_name | Department Name | string | e.g., "Internal Medicine" |
| date | Date | string/date | YYYY-MM-DD format |
| bed_occupancy | Bed Occupancy Rate (%) | float | 0-100 |
| corridor_bed_rate | Corridor Bed Expansion Rate (%) | float | 0-100 |
| equipment_usage | Equipment Utilization Rate (%) | float | 0-100 |
| outpatient_volume | Outpatient Volume | int | >= 0 |
| patient_satisfaction | Patient Satisfaction (%) | float | 0-100 |

### Data Example (CSV)

```csv
dept_code,dept_name,date,bed_occupancy,corridor_bed_rate,equipment_usage,outpatient_volume,patient_satisfaction
D001,Internal Medicine,2024-01-01,85.5,5.2,78.3,1200,92.5
D002,Surgery,2024-01-01,92.1,8.7,88.5,980,88.3
D001,Internal Medicine,2024-01-02,87.2,4.8,79.1,1250,91.8
```

### Data Preparation Notes

1. **Date Format**: Supports `YYYY-MM-DD`, `YYYY/MM/DD`, `YYYYMMDD` formats
2. **Missing Value Handling**:
   - Numeric fields with missing values will be filled using forward/backward average
   - Fields with severe missing data will be marked as "unknown"
3. **Data Validation**: Automatic validation of field types and value ranges during loading
4. **HIS Export**: When exporting from HIS system, pay attention to selecting correct field mappings

### Using Sample Data

The project provides pre-generated sample data for direct testing:

```bash
# Sample data location
ls resource-inefficiency-detector/data/

# Analyze using sample data
python -m src.main --data data/sample_data.csv --output result.json --dry-run
```

Sample data includes:
- 20 departments
- 30 days of data (2024-01-01 to 2024-01-30)
- 10 types of contradiction scenarios covered

## Project Structure

```
resource-inefficiency-detector/
├── src/                    # Python source code
│   ├── __init__.py
│   ├── main.py            # Main program entry
│   ├── data_loader.py     # Data loader
│   ├── spc_engine.py      # SPC engine
│   ├── anomaly_engine.py  # Anomaly detection
│   ├── contradiction_rules.py  # Contradiction rules
│   ├── llm_reporter.py    # LLM report generation
│   └── models.py          # Data models
├── cli/                    # TypeScript CLI
│   ├── src/
│   │   └── index.ts
│   └── package.json
├── templates/             # HTML report templates
│   └── report.html
├── data/                  # Sample data
│   └── sample_data.csv
├── requirements.txt
└── README.md
```

## Contradiction Signal Examples

| Contradiction Type | Indicator Combination | Possible Causes |
|--------------------|----------------------|-----------------|
| Falsely High Beds | Bed occupancy <50% but corridor bed expansion >20% | Statistical data distortion or unreasonable bed allocation |
| Idle Equipment | High equipment utilization but low outpatient volume | Equipment usage data does not match business volume |
| Satisfaction Paradox | High satisfaction but high complaint rate | Satisfaction survey sample bias |

## Output Example

```json
{
  "department": "Internal Medicine",
  "signals": [
    {
      "type": "Falsely High Beds",
      "severity": "high",
      "indicators": {
        "bed_occupancy": 45.2,
        "corridor_bed_rate": 28.5
      },
      "narrative": "The department's bed occupancy rate is below the hospital average, but the corridor bed expansion rate is abnormally high, suggesting possible statistical data inconsistency or bed resource scheduling issues."
    }
  ]
}
```

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
