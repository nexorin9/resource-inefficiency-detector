"""主程序入口 - 科室资源低效信号联合挖掘器"""

import argparse
import json
import sys
import logging
from pathlib import Path
from typing import Optional

from .logger import setup_logging, get_logger
from .data_loader import load_data
from .spc_engine import SPCEngine, run_spc_analysis
from .anomaly_engine import AnomalyEngine
from .llm_reporter import LLMReporter
from .config import get_config, AppConfig
from .graceful_degradation import (
    GracefulDegradation, get_degradation_handler,
    DataFileError, DataValidationError, LLMCallError,
    create_fallback_result
)
from .fallback_reporter import FallbackReporter, get_fallback_reporter

# 在模块加载时先获取 logger，正式配置在 main() 中进行
# 确保使用与 setup_logging 一致的根 logger 名称
logger = get_logger("resource-inefficiency-detector.src.main")


def run_analysis(data_file: str,
                 output_file: Optional[str] = None,
                 html_output: Optional[str] = None,
                 api_key: Optional[str] = None,
                 dry_run: bool = False,
                 llm_enabled: bool = True) -> dict:
    """运行完整分析流程

    Args:
        data_file: 数据文件路径
        output_file: JSON输出文件路径
        html_output: HTML报告输出路径
        api_key: OpenAI API Key
        dry_run: 是否为dry-run模式（不调用LLM）
        llm_enabled: 是否启用LLM报告

    Returns:
        分析结果字典
    """
    degradation = get_degradation_handler()
    logger.info(f"开始分析，数据文件: {data_file}")

    # 1. 加载数据
    logger.info("步骤1/5: 加载数据...")
    try:
        data = load_data(data_file)
        logger.info(f"加载了 {len(data)} 条记录")
    except DataFileError as e:
        degradation.record_error(e, {'operation': 'load_data', 'file': data_file})
        logger.error(f"数据加载失败: {e.message}")
        raise
    except DataValidationError as e:
        degradation.record_error(e, {'operation': 'validate_data', 'file': data_file})
        logger.error(f"数据验证失败: {e.message}")
        raise
    except Exception as e:
        degradation.record_error(e, {'operation': 'load_data', 'file': data_file})
        logger.error(f"数据加载异常: {e}")
        raise DataFileError(f"数据加载异常: {e}", file_path=data_file)

    # 检查数据是否为空
    if data is None or len(data) == 0:
        raise DataValidationError("数据为空", invalid_records=0)

    # 2. SPC分析
    logger.info("步骤2/5: 执行SPC多变量分析...")
    spc_columns = ['床位占用率', '走廊加床率', '设备使用率', '门诊量', '患者满意度']

    # 检查SPC列是否存在
    missing_cols = [col for col in spc_columns if col not in data.columns]
    if missing_cols:
        raise DataValidationError(f"SPC分析缺少列: {missing_cols}", missing_fields=missing_cols)

    try:
        spc_result = run_spc_analysis(data, spc_columns)
        logger.info(f"检测到 {spc_result['outlier_count']} 个多变量异常点")
    except Exception as e:
        degradation.record_error(e, {'operation': 'spc_analysis'})
        logger.warning(f"SPC分析失败，使用默认结果: {e}")
        spc_result = {
            'outlier_count': 0,
            'outlier_indices': [],
            'outlier_ratio': 0,
            't2_values': [],
            'control_limits': {},
            'univariate_limits': {}
        }

    # 3. 异常检测
    logger.info("步骤3/5: 执行IsolationForest异常检测...")
    try:
        anomaly_engine = AnomalyEngine(contamination=0.1)
        anomaly_engine.fit(data, spc_columns)
        anomaly_result = anomaly_engine.run_full_detection(data, spc_result['univariate_limits'])
        logger.info(f"检测到 {anomaly_result['anomaly_count']} 个异常样本")
    except Exception as e:
        degradation.record_error(e, {'operation': 'anomaly_detection'})
        logger.warning(f"异常检测失败，使用默认结果: {e}")
        anomaly_result = {
            'total_samples': len(data),
            'anomaly_count': 0,
            'anomaly_ratio': 0,
            'anomaly_indices': [],
            'anomaly_scores': [],
            'single_anomalies': {},
            'contradictions': []
        }

    # 4. 矛盾信号分析
    logger.info("步骤4/5: 分析矛盾信号...")
    try:
        contradictions = anomaly_engine.detect_contradictions(data)
        logger.info(f"发现 {len(contradictions)} 种矛盾模式")
    except Exception as e:
        degradation.record_error(e, {'operation': 'contradiction_detection'})
        logger.warning(f"矛盾信号分析失败: {e}")
        contradictions = []

    # 5. LLM报告生成
    logger.info("步骤5/5: 生成分析报告...")
    llm_reporter = None
    if dry_run or not llm_enabled:
        logger.info("Dry-run模式，跳过LLM调用")
    else:
        try:
            llm_reporter = LLMReporter(api_key=api_key)
        except Exception as e:
            degradation.record_error(e, {'operation': 'init_llm'})
            logger.warning(f"LLM初始化失败: {e}，将使用降级模式")

    # 按科室汇总结果
    departments = data['科室名称'].unique()
    dept_reports = []

    for dept in departments:
        try:
            dept_data = data[data['科室名称'] == dept]
            dept_anomalies = {
                k: v for k, v in anomaly_result['single_anomalies'].items()
                if any(idx in dept_data.index for idx in v)
            }
            dept_contradictions = [
                c for c in contradictions
                if any(idx in dept_data.index for idx in c.get('affected_rows', []))
            ]

            anomaly_indices = anomaly_result.get('anomaly_indices', [])
            dept_anomaly_count = len([x for x in anomaly_indices if x in dept_data.index])

            dept_summary = {
                '科室名称': dept,
                '记录数': len(dept_data),
                '异常比例': dept_anomaly_count / len(dept_data) if len(dept_data) > 0 else 0
            }

            # 构建科室数据字典
            dept_data_dict = {
                'avg_bed_occupancy': float(dept_data['床位占用率'].mean()),
                'avg_corridor_bed': float(dept_data['走廊加床率'].mean()),
                'avg_equipment_usage': float(dept_data['设备使用率'].mean()),
                'avg_outpatient': float(dept_data['门诊量'].mean()),
                'avg_satisfaction': float(dept_data['患者满意度'].mean())
            }

            if llm_reporter and not dry_run:
                try:
                    dept_summary['llm_report'] = llm_reporter.generate_department_report(
                        dept, dept_data_dict, anomaly_result, dept_contradictions
                    )
                    dept_summary['report_mode'] = 'llm'
                except Exception as e:
                    degradation.record_error(e, {'operation': 'llm_report', 'dept': dept})
                    logger.warning(f"科室 {dept} LLM报告生成失败: {e}，使用降级报告")
                    # LLM失败时使用降级报告
                    fallback = get_fallback_reporter()
                    dept_summary['llm_report'] = fallback.generate_department_fallback_report(
                        dept, dept_data_dict, anomaly_result, dept_contradictions
                    )
                    dept_summary['report_mode'] = 'fallback'
                    dept_summary['llm_error'] = str(e)
            else:
                # LLM不可用时使用降级报告
                fallback = get_fallback_reporter()
                dept_summary['llm_report'] = fallback.generate_department_fallback_report(
                    dept, dept_data_dict, anomaly_result, dept_contradictions
                )
                dept_summary['report_mode'] = 'fallback'

            dept_reports.append(dept_summary)
        except Exception as e:
            degradation.record_error(e, {'operation': 'dept_summary', 'dept': dept})
            logger.warning(f"科室 {dept} 处理失败: {e}")
            continue

    # 判断报告模式
    # 检查是否所有科室都使用了fallback模式
    fallback_count = sum(1 for d in dept_reports if d.get('report_mode') == 'fallback')
    report_mode = 'fallback' if fallback_count == len(dept_reports) else 'llm'

    # 构建最终结果
    result = {
        'summary': {
            'total_records': len(data),
            'total_departments': len(departments),
            'spc_outliers': spc_result.get('outlier_count', 0),
            'anomaly_count': anomaly_result.get('anomaly_count', 0),
            'anomaly_ratio': anomaly_result.get('anomaly_ratio', 0),
            'contradiction_types': len(contradictions),
            'report_mode': report_mode
        },
        'spc_analysis': spc_result,
        'anomaly_detection': {
            'anomaly_count': anomaly_result.get('anomaly_count', 0),
            'anomaly_ratio': anomaly_result.get('anomaly_ratio', 0),
            'anomaly_indices': anomaly_result.get('anomaly_indices', [])[:100]
        },
        'contradictions': contradictions,
        'department_reports': dept_reports,
        'errors': degradation.get_error_summary() if degradation.error_history else None
    }

    # 保存JSON结果
    if output_file:
        logger.info(f"保存结果到: {output_file}")
        try:
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存JSON结果失败: {e}")
            degradation.record_error(e, {'operation': 'save_json', 'file': output_file})

    # 生成HTML报告
    if html_output:
        logger.info(f"生成HTML报告: {html_output}")
        try:
            from .html_reporter import generate_html_report
            generate_html_report(result, output_path=html_output)
        except Exception as e:
            logger.error(f"生成HTML报告失败: {e}")
            degradation.record_error(e, {'operation': 'generate_html', 'file': html_output})

    logger.info("分析完成!")
    return result


def main():
    """命令行入口"""
    # 初始化日志系统
    setup_logging(log_to_console=True, log_to_file=True)

    parser = argparse.ArgumentParser(
        description='科室资源低效信号联合挖掘器 - 多变量异常检测与矛盾信号分析'
    )
    parser.add_argument('--data', '-d',
                       required=True,
                       help='数据文件路径 (CSV或Excel)')
    parser.add_argument('--output', '-o',
                       help='JSON输出文件路径')
    parser.add_argument('--html-output',
                       help='HTML可视化报告输出路径')
    parser.add_argument('--api-key',
                       help='OpenAI API Key（也可通过.env文件配置）')
    parser.add_argument('--dry-run',
                       action='store_true',
                       help='Dry-run模式：不调用LLM，仅做本地分析')
    parser.add_argument('--no-llm',
                       action='store_true',
                       help='禁用LLM报告生成')
    # 配置文件参数
    parser.add_argument('--config', '-c',
                       help='主配置文件路径 (YAML/JSON)')
    parser.add_argument('--spc-config',
                       help='SPC配置文件路径 (YAML)')
    parser.add_argument('--rules-config',
                       help='矛盾规则配置文件路径 (YAML)')

    args = parser.parse_args()

    # 加载配置
    config = get_config(
        config_file=args.config,
        spc_config_file=args.spc_config,
        rules_config_file=args.rules_config
    )

    # 如果命令行指定了 API Key，覆盖配置
    if args.api_key:
        config.llm.api_key = args.api_key

    # 检查数据文件是否存在
    if not Path(args.data).exists():
        print(f"错误: 数据文件不存在: {args.data}")
        sys.exit(1)

    try:
        result = run_analysis(
            data_file=args.data,
            output_file=args.output,
            html_output=args.html_output,
            api_key=config.llm.api_key,
            dry_run=args.dry_run,
            llm_enabled=not args.no_llm
        )

        # 打印摘要
        print("\n" + "="*60)
        print("分析摘要")
        print("="*60)
        summary = result['summary']
        print(f"总记录数: {summary['total_records']}")
        print(f"科室数: {summary['total_departments']}")
        print(f"SPC异常点: {summary['spc_outliers']}")
        print(f"IsolationForest异常: {summary['anomaly_count']} ({summary['anomaly_ratio']:.1%})")
        print(f"矛盾模式: {summary['contradiction_types']} 种")
        print("="*60)

        if args.output:
            print(f"\n详细结果已保存到: {args.output}")

    except Exception as e:
        logger.error(f"分析失败: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    main()
