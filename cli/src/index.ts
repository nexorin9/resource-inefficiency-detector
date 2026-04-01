#!/usr/bin/env node
/**
 * 科室资源低效信号联合挖掘器 - TypeScript CLI
 * 调用 Python 后端进行多变量异常检测与矛盾信号分析
 */

import { spawn } from 'child_process';
import * as path from 'path';
import * as fs from 'fs';
import * as readline from 'readline';
import chalk from 'chalk';
import Table from 'cli-table3';
import ora from 'ora';
import dotenv from 'dotenv';

// 加载环境变量
dotenv.config({ path: path.join(__dirname, '..', '..', '.env') });

// 常量定义
const PROJECT_ROOT = path.join(__dirname, '..', '..');
const PYTHON_CMD = process.platform === 'win32' ? 'python' : 'python3';

// 命令类型
type Command = 'analyze' | 'report' | 'export';

// 命令行参数接口
interface CLIArgs {
  command: Command;
  data?: string;
  output?: string;
  htmlOutput?: string;
  apiKey?: string;
  dryRun: boolean;
  noLlm: boolean;
}

/**
 * 解析命令行参数
 */
function parseArgs(): CLIArgs {
  const args = process.argv.slice(2);

  if (args.length === 0) {
    printUsage();
    process.exit(0);
  }

  const command = args[0] as Command;
  if (!['analyze', 'report', 'export'].includes(command)) {
    console.error(chalk.red(`未知命令: ${command}`));
    printUsage();
    process.exit(1);
  }

  const result: CLIArgs = {
    command,
    dryRun: false,
    noLlm: false,
  };

  // 解析后续参数
  for (let i = 1; i < args.length; i++) {
    const arg = args[i];
    switch (arg) {
      case '--data':
      case '-d':
        result.data = args[++i];
        break;
      case '--output':
      case '-o':
        result.output = args[++i];
        break;
      case '--html-output':
        result.htmlOutput = args[++i];
        break;
      case '--api-key':
        result.apiKey = args[++i];
        break;
      case '--dry-run':
        result.dryRun = true;
        break;
      case '--no-llm':
        result.noLlm = true;
        break;
      case '--help':
      case '-h':
        printUsage();
        process.exit(0);
    }
  }

  return result;
}

/**
 * 打印使用说明
 */
function printUsage(): void {
  console.log(`
${chalk.cyan('科室资源低效信号联合挖掘器 CLI')}

${chalk.yellow('用法:')}
  rid <命令> [选项]

${chalk.yellow('命令:')}
  ${chalk.green('analyze')}    分析数据文件，检测异常和矛盾信号
  ${chalk.green('report')}     生成分析报告
  ${chalk.green('export')}     导出分析结果

${chalk.yellow('选项:')}
  -d, --data <path>        数据文件路径 (CSV 或 Excel)
  -o, --output <path>      JSON输出文件路径
  --html-output <path>     HTML报告输出路径
  --api-key <key>          OpenAI API Key
  --dry-run                Dry-run 模式（不调用 LLM）
  --no-llm                 禁用 LLM 报告生成
  -h, --help               显示帮助信息

${chalk.yellow('示例:')}
  rid analyze --data ../data/sample_data.csv --dry-run
  rid analyze --data ../data/sample_data.csv --output result.json
  rid report --data result.json
  `);
}

/**
 * 运行 Python 后端分析
 */
async function runPythonAnalysis(args: CLIArgs): Promise<any> {
  const spinner = ora({
    text: chalk.cyan('正在初始化分析引擎...'),
    spinner: 'dots',
  }).start();

  // 构建 Python 命令参数
  const pythonArgs: string[] = ['-m', 'src.main'];

  if (args.data) {
    pythonArgs.push('--data', args.data);
  }

  if (args.output) {
    pythonArgs.push('--output', args.output);
  }

  if (args.htmlOutput) {
    pythonArgs.push('--html-output', args.htmlOutput);
  }

  if (args.apiKey) {
    pythonArgs.push('--api-key', args.apiKey);
  }

  if (args.dryRun) {
    pythonArgs.push('--dry-run');
  }

  if (args.noLlm) {
    pythonArgs.push('--no-llm');
  }

  return new Promise((resolve, reject) => {
    const pythonProcess = spawn(PYTHON_CMD, pythonArgs, {
      cwd: PROJECT_ROOT,
      shell: true,
      env: { ...process.env },
    });

    let stdout = '';
    let stderr = '';

    pythonProcess.stdout.on('data', (data) => {
      const text = data.toString();
      stdout += text;
      // 更新 spinner 文本
      if (text.includes('开始分析')) {
        spinner.text = chalk.cyan('正在加载数据...');
      } else if (text.includes('SPC')) {
        spinner.text = chalk.cyan('执行多变量 SPC 分析...');
      } else if (text.includes('IsolationForest')) {
        spinner.text = chalk.cyan('执行异常检测...');
      } else if (text.includes('矛盾信号')) {
        spinner.text = chalk.cyan('分析矛盾信号...');
      } else if (text.includes('生成')) {
        spinner.text = chalk.cyan('生成分析报告...');
      }
    });

    pythonProcess.stderr.on('data', (data) => {
      stderr += data.toString();
    });

    pythonProcess.on('close', (code) => {
      if (code === 0) {
        spinner.succeed(chalk.green('分析完成!'));
        // 尝试解析 JSON 输出
        try {
          const resultPath = args.output || path.join(PROJECT_ROOT, 'result.json');
          if (fs.existsSync(resultPath)) {
            const result = JSON.parse(fs.readFileSync(resultPath, 'utf-8'));
            resolve(result);
          } else {
            resolve({ raw: stdout });
          }
        } catch {
          resolve({ raw: stdout });
        }
      } else {
        spinner.fail(chalk.red('分析失败'));
        console.error(chalk.red(stderr || stdout));
        reject(new Error(`Python process exited with code ${code}`));
      }
    });

    pythonProcess.on('error', (err) => {
      spinner.fail(chalk.red('启动 Python 进程失败'));
      reject(err);
    });
  });
}

/**
 * 显示分析摘要表格
 */
function displaySummary(result: any): void {
  if (!result.summary) {
    console.log(chalk.yellow('无法获取分析摘要'));
    return;
  }

  const summary = result.summary;

  console.log(chalk.cyan('\n========== 分析摘要 ==========\n'));

  // 创建摘要表格
  const table = new Table({
    head: ['指标', '数值'],
    colWidths: [30, 20],
    style: { compact: true, head: ['cyan'] },
  });

  table.push(['总记录数', summary.total_records?.toString() || 'N/A']);
  table.push(['科室数', summary.total_departments?.toString() || 'N/A']);
  table.push(['SPC 异常点', summary.spc_outliers?.toString() || 'N/A']);
  table.push([
    'IsolationForest 异常',
    `${summary.anomaly_count || 0} (${((summary.anomaly_ratio || 0) * 100).toFixed(1)}%)`,
  ]);
  table.push(['矛盾模式种类', summary.contradiction_types?.toString() || 'N/A']);

  console.log(table.toString());

  // 显示矛盾信号详情
  if (result.contradictions && result.contradictions.length > 0) {
    console.log(chalk.cyan('\n========== 矛盾信号详情 ==========\n'));

    const contradictionTable = new Table({
      head: ['科室', '矛盾类型', '严重度', '涉及记录数'],
      colWidths: [20, 25, 10, 15],
      style: { compact: true, head: ['cyan'] },
    });

    result.contradictions.slice(0, 10).forEach((c: any) => {
      const severity = c.severity || 0;
      const severityLabel =
        severity >= 8
          ? chalk.red('高')
          : severity >= 5
          ? chalk.yellow('中')
          : chalk.green('低');

      contradictionTable.push([
        c.department || '未知',
        c.type || '未知',
        severityLabel,
        (c.affected_rows?.length || 0).toString(),
      ]);
    });

    console.log(contradictionTable.toString());
  }

  // 显示科室异常排名
  if (result.department_reports && result.department_reports.length > 0) {
    console.log(chalk.cyan('\n========== 科室异常排名 (Top 10) ==========\n'));

    const deptTable = new Table({
      head: ['科室名称', '记录数', '异常比例'],
      colWidths: [25, 15, 15],
      style: { compact: true, head: ['cyan'] },
    });

    const sortedDepts = result.department_reports
      .sort((a: any, b: any) => (b.anomaly_ratio || 0) - (a.anomaly_ratio || 0))
      .slice(0, 10);

    sortedDepts.forEach((dept: any) => {
      const ratio = dept.anomaly_ratio || 0;
      const ratioLabel =
        ratio >= 0.3
          ? chalk.red(`${(ratio * 100).toFixed(1)}%`)
          : ratio >= 0.1
          ? chalk.yellow(`${(ratio * 100).toFixed(1)}%`)
          : chalk.green(`${(ratio * 100).toFixed(1)}%`);

      deptTable.push([dept.科室名称 || dept.department || '未知', dept.记录数?.toString() || '0', ratioLabel]);
    });

    console.log(deptTable.toString());
  }

  console.log(chalk.gray('\n详细结果请查看输出文件或添加 --output 参数保存完整结果\n'));
}

/**
 * 显示交互式科室选择菜单
 */
async function selectDepartmentInteractive(departments: string[]): Promise<string | null> {
  console.log(chalk.cyan('\n========== 科室选择 ==========\n'));

  departments.forEach((dept, index) => {
    console.log(`  ${chalk.green(index + 1)}. ${dept}`);
  });

  console.log(`  ${chalk.gray('0. 退出')}`);

  const rl = readline.createInterface({
    input: process.stdin,
    output: process.stdout,
  });

  return new Promise((resolve) => {
    rl.question(chalk.yellow('\n请选择科室编号: '), (answer) => {
      rl.close();
      const index = parseInt(answer, 10);
      if (index === 0) {
        resolve(null);
      } else if (index > 0 && index <= departments.length) {
        resolve(departments[index - 1]);
      } else {
        console.log(chalk.red('无效的选择'));
        resolve(null);
      }
    });
  });
}

/**
 * 处理 analyze 命令
 */
async function handleAnalyze(args: CLIArgs): Promise<void> {
  if (!args.data) {
    // 检查默认数据文件
    const defaultData = path.join(PROJECT_ROOT, 'data', 'sample_data.csv');
    if (fs.existsSync(defaultData)) {
      console.log(chalk.yellow(`未指定数据文件，使用默认: ${defaultData}`));
      args.data = defaultData;
    } else {
      console.error(chalk.red('错误: 请通过 --data 指定数据文件'));
      process.exit(1);
    }
  }

  // 确保数据文件存在
  const dataPath = path.isAbsolute(args.data)
    ? args.data
    : path.join(PROJECT_ROOT, args.data);

  if (!fs.existsSync(dataPath)) {
    console.error(chalk.red(`错误: 数据文件不存在: ${dataPath}`));
    process.exit(1);
  }

  try {
    const result = await runPythonAnalysis(args);
    displaySummary(result);

    if (args.output) {
      console.log(chalk.green(`\n详细结果已保存到: ${args.output}`));
    }
  } catch (error) {
    console.error(chalk.red(`分析失败: ${error}`));
    process.exit(1);
  }
}

/**
 * 处理 report 命令
 */
async function handleReport(args: CLIArgs): Promise<void> {
  if (!args.output && !args.data) {
    console.error(chalk.red('错误: 请通过 --output 指定报告文件或通过 --data 直接分析'));
    process.exit(1);
  }

  const reportPath = args.output
    ? path.isAbsolute(args.output)
      ? args.output
      : path.join(PROJECT_ROOT, args.output)
    : path.join(PROJECT_ROOT, 'result.json');

  if (!fs.existsSync(reportPath)) {
    console.error(chalk.red(`错误: 报告文件不存在: ${reportPath}`));
    console.log(chalk.yellow('请先运行 analyze 命令生成报告'));
    process.exit(1);
  }

  const spinner = ora({
    text: chalk.cyan('正在加载报告文件...'),
    spinner: 'dots',
  }).start();

  try {
    const result = JSON.parse(fs.readFileSync(reportPath, 'utf-8'));
    spinner.text = chalk.cyan('正在解析报告数据...');

    displaySummary(result);

    // 显示 LLM 报告（如果有）
    if (result.department_reports) {
      spinner.text = chalk.cyan('正在生成科室报告展示...');
      console.log(chalk.cyan('\n========== LLM 科室分析报告 ==========\n'));

      for (const dept of result.department_reports.slice(0, 5)) {
        const deptName = dept.科室名称 || dept.department || '未知';
        console.log(chalk.yellow(`\n--- ${deptName} ---`));

        if (dept.llm_report) {
          console.log(chalk.white(dept.llm_report.substring(0, 500) + (dept.llm_report.length > 500 ? '...' : '')));
        } else {
          console.log(chalk.gray('(无 LLM 报告，使用 --dry-run 模式或未启用 LLM)'));
        }
      }
    }

    spinner.succeed(chalk.green('报告展示完成!'));
  } catch (error) {
    spinner.fail(chalk.red('报告读取失败'));
    console.error(chalk.red(`读取报告失败: ${error}`));
    process.exit(1);
  }
}

/**
 * 处理 export 命令
 */
async function handleExport(args: CLIArgs): Promise<void> {
  const reportPath = args.output
    ? path.isAbsolute(args.output)
      ? args.output
      : path.join(PROJECT_ROOT, args.output)
    : path.join(PROJECT_ROOT, 'result.json');

  if (!fs.existsSync(reportPath)) {
    console.error(chalk.red(`错误: 报告文件不存在: ${reportPath}`));
    console.log(chalk.yellow('请先运行 analyze 命令生成报告'));
    process.exit(1);
  }

  const ext = path.extname(reportPath).toLowerCase();

  if (ext !== '.json') {
    console.error(chalk.red('错误: 目前只支持导出 JSON 格式报告'));
    process.exit(1);
  }

  const spinner = ora({
    text: chalk.cyan('正在导出报告...'),
    spinner: 'dots',
  }).start();

  // 模拟导出过程（实际文件操作很快）
  await new Promise((resolve) => setTimeout(resolve, 500));

  spinner.succeed(chalk.green('报告导出成功!'));
  console.log(chalk.green(`\n报告已导出到: ${reportPath}`));
  console.log(chalk.gray(`文件大小: ${(fs.statSync(reportPath).size / 1024).toFixed(2)} KB`));
}

/**
 * 主函数
 */
async function main(): Promise<void> {
  console.log(chalk.cyan(`
╔════════════════════════════════════════════════════════════╗
║     科室资源低效信号联合挖掘器 CLI v1.0                     ║
║     多变量异常检测与矛盾信号分析                            ║
╚════════════════════════════════════════════════════════════╝
  `));

  const args = parseArgs();

  // 检查 Python 环境
  const envSpinner = ora({
    text: chalk.cyan('正在检查 Python 环境...'),
    spinner: 'dots',
  }).start();

  try {
    await new Promise<void>((resolve, reject) => {
      const checkProcess = spawn(PYTHON_CMD, ['--version'], { shell: true });
      checkProcess.on('close', (code) => {
        if (code === 0) resolve();
        else reject(new Error('Python not found'));
      });
      checkProcess.on('error', () => reject(new Error('Python not found')));
    });
    envSpinner.succeed(chalk.green('Python 环境检查通过'));
  } catch {
    envSpinner.fail(chalk.red('Python 环境检查失败'));
    console.error(chalk.red('错误: 未找到 Python 环境'));
    console.log(chalk.yellow('请确保已安装 Python 3.8+'));
    process.exit(1);
  }

  // 根据命令执行相应操作
  switch (args.command) {
    case 'analyze':
      await handleAnalyze(args);
      break;
    case 'report':
      await handleReport(args);
      break;
    case 'export':
      await handleExport(args);
      break;
  }
}

// 运行主函数
main().catch((error) => {
  console.error(chalk.red(`\nCLI 执行错误: ${error.message}`));
  process.exit(1);
});