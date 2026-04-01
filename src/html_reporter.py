"""HTML可视化报告生成器 - 将分析结果渲染为交互式HTML报告"""

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional


class HTMLReporter:
    """HTML报告生成器"""

    def __init__(self, template_path: str = None):
        """
        Args:
            template_path: HTML模板文件路径
        """
        if template_path is None:
            template_path = Path(__file__).parent.parent / "templates" / "report.html"
        self.template_path = Path(template_path)
        self.template = self._load_template()

    def _load_template(self) -> str:
        """加载HTML模板"""
        if not self.template_path.exists():
            raise FileNotFoundError(f"模板文件不存在: {self.template_path}")
        with open(self.template_path, 'r', encoding='utf-8') as f:
            return f.read()

    def _escape_json(self, data: Any) -> str:
        """安全地序列化数据为JSON字符串"""
        return json.dumps(data, ensure_ascii=False)

    def _get_severity_class(self, severity: str) -> str:
        """获取严重度对应的CSS类"""
        mapping = {
            'critical': 'severity-critical',
            'high': 'severity-high',
            'medium': 'severity-medium',
            'low': 'severity-low'
        }
        return mapping.get(severity.lower(), 'severity-low')

    def _generate_trend_chart_data(self, data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """生成趋势图数据"""
        return data

    def _generate_dept_comparison_data(self, dept_summaries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """生成科室对比图数据"""
        result = []
        for dept in dept_summaries:
            result.append({
                'dept_code': dept.get('科室代码', ''),
                'dept_name': dept.get('科室名称', ''),
                'anomaly_ratio': dept.get('异常比例', 0),
                'anomaly_count': dept.get('异常数', 0),
                'contradiction_count': dept.get('矛盾数', 0)
            })
        # 按异常比例降序排列
        result.sort(key=lambda x: x['anomaly_ratio'], reverse=True)
        return result

    def _generate_contradiction_bar_data(self, contradictions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """生成矛盾信号柱状图数据"""
        # 按类型聚合
        type_map = {}
        for c in contradictions:
            rule_name = c.get('rule_name', c.get('contradiction_type', '未知'))
            severity = c.get('severity', 'low')
            count = c.get('count', 1)

            if rule_name in type_map:
                type_map[rule_name]['count'] += count
            else:
                type_map[rule_name] = {
                    'rule_name': rule_name,
                    'severity': severity,
                    'count': count
                }

        result = list(type_map.values())
        # 按计数降序排列
        result.sort(key=lambda x: x['count'], reverse=True)
        return result

    def _generate_heatmap_data(self, dept_summaries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """生成热力图数据 (科室 x 指标异常次数)"""
        if not dept_summaries:
            return []

        # 定义指标列表
        indicators = ['床位占用率', '走廊加床率', '设备使用率', '患者满意度', '门诊量']
        departments = [d.get('科室名称', '') for d in dept_summaries]

        # 构建热力图矩阵
        z_values = []
        for dept in dept_summaries:
            univariate = dept.get('单变量异常', {})
            row = []
            for ind in indicators:
                count = len(univariate.get(ind, []))
                row.append(count)
            z_values.append(row)

        heatmap_trace = [{
            'z': z_values,
            'x': indicators,
            'y': departments,
            'type': 'heatmap',
            'colorscale': [
                [0, '#34a853'],
                [0.5, '#fbbc04'],
                [1, '#ea4335']
            ],
            'showscale': True,
            'hoverongaps': False
        }]

        return heatmap_trace

    def _generate_dept_table_rows(self, dept_summaries: List[Dict[str, Any]]) -> str:
        """生成科室表格HTML行"""
        rows = []
        for dept in dept_summaries:
            anomaly_ratio = dept.get('异常比例', 0)
            # 计算风险等级
            if anomaly_ratio > 0.3:
                risk = '高'
                risk_class = 'severity-high'
            elif anomaly_ratio > 0.15:
                risk = '中'
                risk_class = 'severity-medium'
            else:
                risk = '低'
                risk_class = 'severity-low'

            spc_violations = sum(dept.get('SPC超限次数', {}).values()) if isinstance(dept.get('SPC超限次数'), dict) else 0

            row = f"""<tr>
                <td>{dept.get('科室代码', '')}</td>
                <td>{dept.get('科室名称', '')}</td>
                <td>{dept.get('记录数', 0)}</td>
                <td>{dept.get('异常数', 0)}</td>
                <td>{anomaly_ratio:.1%}</td>
                <td>{dept.get('矛盾数', 0)}</td>
                <td>{spc_violations}</td>
                <td><span class="severity-badge {risk_class}">{risk}</span></td>
            </tr>"""
            rows.append(row)
        return ''.join(rows)

    def _generate_contradiction_list_html(self, contradictions: List[Dict[str, Any]]) -> str:
        """生成矛盾信号列表HTML"""
        if not contradictions:
            return '<li class="contradiction-item"><div class="desc">未检测到矛盾信号</div></li>'

        items = []
        for c in contradictions:
            severity_class = self._get_severity_class(c.get('severity', 'low'))
            severity_text = {
                'critical': '严重',
                'high': '高',
                'medium': '中',
                'low': '低'
            }.get(c.get('severity', 'low'), '低')

            rule_name = c.get('rule_name', c.get('contradiction_type', '未知矛盾'))
            description = c.get('description', '')
            count = c.get('count', 1)

            item = f"""<li class="contradiction-item">
                <div class="type">
                    <span class="severity-badge {severity_class}">{severity_text}</span>
                    {rule_name} (出现 {count} 次)
                </div>
                <div class="desc">{description}</div>
            </li>"""
            items.append(item)
        return ''.join(items)

    def generate_report(self, analysis_result: Dict[str, Any],
                       raw_data: List[Dict[str, Any]] = None,
                       output_path: str = None) -> str:
        """生成完整的HTML报告

        Args:
            analysis_result: 分析结果字典（来自AnomalyEngine和SPCEngine）
            raw_data: 原始数据列表（用于生成趋势图）
            output_path: 输出文件路径（可选）

        Returns:
            生成的HTML字符串
        """
        # 提取数据
        summary = analysis_result.get('summary', {})
        dept_summaries = analysis_result.get('department_summaries', [])
        contradictions = analysis_result.get('contradictions', [])

        # 计算统计数据
        total_records = summary.get('total_records', 0)
        total_depts = summary.get('total_departments', len(dept_summaries))
        spc_outliers = summary.get('spc_outliers', 0)
        anomaly_count = summary.get('anomaly_count', 0)
        anomaly_ratio = summary.get('anomaly_ratio', 0)
        contradiction_count = summary.get('contradiction_types', len(contradictions))

        # 生成各图表数据
        trend_chart_data = self._escape_json(raw_data[:30] if raw_data else [])
        dept_comparison_data = self._escape_json(self._generate_dept_comparison_data(dept_summaries))
        contradiction_bar_data = self._escape_json(self._generate_contradiction_bar_data(contradictions))
        heatmap_data = self._escape_json(self._generate_heatmap_data(dept_summaries))
        dept_table_rows = self._generate_dept_table_rows(dept_summaries)
        contradiction_list_html = self._generate_contradiction_list_html(contradictions)

        # 获取数据范围
        if raw_data:
            dates = [d.get('日期', '') for d in raw_data if d.get('日期')]
            data_range = f"{min(dates)} ~ {max(dates)}" if dates else "未知"
        else:
            data_range = "未知"

        # 替换模板变量
        html = self.template
        replacements = {
            '{{GENERATION_TIME}}': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            '{{DATA_RANGE}}': data_range,
            '{{TOTAL_RECORDS}}': str(total_records),
            '{{TOTAL_DEPTS}}': str(total_depts),
            '{{SPC_OUTLIERS}}': str(spc_outliers),
            '{{ANOMALY_COUNT}}': str(anomaly_count),
            '{{CONTRADICTION_COUNT}}': str(contradiction_count),
            '{{ANOMALY_RATIO}}': f"{anomaly_ratio * 100:.1f}",
            '{{TREND_CHART_DATA}}': trend_chart_data,
            '{{DEPT_COMPARISON_DATA}}': dept_comparison_data,
            '{{CONTRADICTION_BAR_DATA}}': contradiction_bar_data,
            '{{HEATMAP_DATA}}': heatmap_data,
            '{{DEPT_TABLE_ROWS}}': dept_table_rows,
            '{{CONTRADICTION_LIST}}': contradiction_list_html,
        }

        for key, value in replacements.items():
            html = html.replace(key, str(value))

        # 输出到文件
        if output_path:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(html)

        return html


def generate_html_report(analysis_result: Dict[str, Any],
                         raw_data: List[Dict[str, Any]] = None,
                         output_path: str = None,
                         template_path: str = None) -> str:
    """便捷函数：生成HTML报告

    Args:
        analysis_result: 分析结果字典
        raw_data: 原始数据列表
        output_path: 输出文件路径
        template_path: 模板文件路径

    Returns:
        生成的HTML字符串
    """
    reporter = HTMLReporter(template_path=template_path)
    return reporter.generate_report(analysis_result, raw_data, output_path)
