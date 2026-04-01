"""模板化降级报告生成器 - 当API Key不可用或LLM调用失败时自动生成分析报告"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime

from .logger import get_logger

logger = get_logger("resource-inefficiency-detector.src.fallback_reporter")


class FallbackReporter:
    """基于规则的降级报告生成器

    当LLM不可用时，使用预定义规则和模板生成分析报告。
    报告内容基于数据特征和矛盾模式匹配。
    """

    # 矛盾类型的归因模板
    CONTRADICTION_NARRATIVES = {
        '低床位占用_高走廊加床': {
            'causes': [
                '正规床位分区管理问题，部分科室床位被其他科室借用但统计口径未调整',
                '走廊加床为临时性应急措施，数据采集时间点不同步',
                '床位分配系统与实际使用存在时间差'
            ],
            'checklist': [
                '核查床位调配记录和借用流程',
                '核实加床审批的时间和原因',
                '对比数据统计时间节点是否一致'
            ]
        },
        '高设备使用_低门诊': {
            'causes': [
                '设备用于住院患者检查而非门诊（如大型检验设备、影像设备）',
                '设备闲置时段未被正确记录，或使用被分散到其他科室',
                '门诊量统计口径与设备使用统计口径存在时间范围差异'
            ],
            'checklist': [
                '核查设备使用台账和住院患者检查分配',
                '核实设备使用率原始记录',
                '对比门诊和住院患者检查量比例'
            ]
        },
        '高满意度_高投诉': {
            'causes': [
                '满意度调查样本偏差，高满意度患者更倾向于填写问卷',
                '投诉渠道畅通导致投诉量上升，这是良性信号',
                '满意度评分项目与投诉问题类别不重叠'
            ],
            'checklist': [
                '核查满意度调查问卷设计和回收率',
                '分析投诉分类和来源渠道',
                '核实满意度调查时间窗口'
            ]
        },
        '高床位周转_低手术量': {
            'causes': [
                '以内科治疗为主科室，床位周转快但无需手术',
                '日间手术占比较高，患者当天出院',
                '床位周转率统计包含出入院人次而非实际住院天数'
            ],
            'checklist': [
                '核查科室病种结构和治疗方式',
                '核实日间手术开展情况',
                '对比床位周转率和实际住院天数统计口径'
            ]
        },
        '低满意度_高设备': {
            'causes': [
                '设备现代化但服务流程未优化，患者体验未提升',
                '设备检查等待时间长，导致满意度下降',
                '高端设备使用未能有效缩短总体诊疗时间'
            ],
            'checklist': [
                '核查设备预约和等待时间',
                '分析服务流程瓶颈',
                '核实患者就诊动线'
            ]
        },
        '高床位占用_低门诊': {
            'causes': [
                '住院收治比例高，门诊效率相对较低',
                '慢性病或康复期患者占比较高',
                '床位使用以住院为主，门诊资源投入不足'
            ],
            'checklist': [
                '核查科室收治患者病种结构',
                '核实门诊出诊医师安排',
                '分析床位使用效率'
            ]
        },
        '高走廊加床_低满意度': {
            'causes': [
                '走廊加床影响患者休息和隐私',
                '加床区域基础设施不完善',
                '护理人员配比不足以支持加床区域'
            ],
            'checklist': [
                '核查加床区域环境和设施配置',
                '核实护理人员配比',
                '分析患者投诉中与加床相关的问题'
            ]
        },
        '设备使用率波动大': {
            'causes': [
                '设备使用登记不规范，存在漏报或集中上报',
                '季节性疾病导致使用率异常波动',
                '设备维护保养计划影响正常使用'
            ],
            'checklist': [
                '核查设备使用登记台账',
                '核实设备维护保养记录',
                '对比历史同期数据'
            ]
        }
    }

    # 默认归因模板
    DEFAULT_NARRATIVE = {
        'causes': [
            '数据采集口径不一致导致指标之间出现差异',
            '统计时间节点不同步',
            '可能存在系统性填报误差'
        ],
        'checklist': [
            '核实各指标的数据来源和统计口径',
            '确认数据采集时间是否一致',
            '与科室确认是否存在特殊情况'
        ]
    }

    def __init__(self):
        """初始化降级报告生成器"""
        self.report_version = "1.0"
        logger.info("FallbackReporter初始化完成")

    def generate_department_fallback_report(
        self,
        dept_name: str,
        dept_data: Dict[str, Any],
        anomaly_result: Dict[str, Any],
        contradictions: List[Dict[str, Any]]
    ) -> str:
        """生成科室降级报告

        Args:
            dept_name: 科室名称
            dept_data: 科室数据摘要
            anomaly_result: 异常检测结果
            contradictions: 矛盾信号列表

        Returns:
            科室分析报告文本
        """
        lines = []

        # 报告头部
        lines.append(f"# {dept_name} 数据分析报告（离线模式）\n")
        lines.append(f"**生成时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        lines.append(f"**报告模式**：模板化分析（API不可用）\n")
        lines.append("---\n\n")

        # 整体评价
        overall_status = self._evaluate_overall_status(anomaly_result, contradictions)
        lines.append(f"## 整体评价\n")
        lines.append(f"**状态**：{overall_status['status']}\n")
        lines.append(f"**说明**：{overall_status['description']}\n\n")

        # 数据摘要
        lines.append("## 数据摘要\n")
        for key, value in dept_data.items():
            if isinstance(value, float):
                lines.append(f"- {key}：{value:.2f}\n")
            else:
                lines.append(f"- {key}：{value}\n")
        lines.append("\n")

        # 异常检测结果
        lines.append("## 异常检测结果\n")
        anomaly_count = anomaly_result.get('anomaly_count', 0)
        anomaly_ratio = anomaly_result.get('anomaly_ratio', 0)
        lines.append(f"- 多变量异常点：**{anomaly_count}** 个\n")
        lines.append(f"- 异常比例：{anomaly_ratio:.1%}\n")

        # 单指标异常
        single_anomalies = anomaly_result.get('single_anomalies', {})
        if single_anomalies:
            lines.append("- 单指标异常：\n")
            for col, indices in single_anomalies.items():
                if indices:
                    lines.append(f"  - {col}：{len(indices)} 条记录\n")
        lines.append("\n")

        # 矛盾信号分析
        if contradictions:
            lines.append("## 矛盾信号分析\n")
            lines.append(f"检测到 **{len(contradictions)}** 种矛盾模式：\n\n")

            for idx, c in enumerate(contradictions, 1):
                rule_name = c.get('name', '未知矛盾')
                severity = c.get('severity', '未知')
                description = c.get('description', '')
                affected_rows = c.get('affected_rows', [])

                lines.append(f"### {idx}. {rule_name}\n")
                lines.append(f"- **严重程度**：{severity}\n")
                lines.append(f"- **描述**：{description}\n")
                lines.append(f"- **影响记录数**：{len(affected_rows)} 条\n")

                # 归因分析
                narrative = self.CONTRADICTION_NARRATIVES.get(rule_name, self.DEFAULT_NARRATIVE)
                lines.append(f"- **可能原因**：\n")
                for cause in narrative['causes']:
                    lines.append(f"  - {cause}\n")

                lines.append(f"- **建议核查**：\n")
                for check in narrative['checklist']:
                    lines.append(f"  - {check}\n")

                lines.append("\n")

        # 风险提示
        lines.append("## 风险提示\n")
        risk_level = self._evaluate_risk_level(anomaly_result, contradictions)
        if risk_level['level'] == 'high':
            lines.append("⚠️ **高风险**：多项指标异常，建议优先核查。\n\n")
        elif risk_level['level'] == 'medium':
            lines.append("⚡ **中风险**：部分指标异常，建议关注。\n\n")
        else:
            lines.append("✓ **低风险**：数据基本正常，继续观察。\n\n")

        # 建议行动
        lines.append("## 建议行动\n")
        actions = self._generate_action_items(anomaly_result, contradictions, risk_level)
        for i, action in enumerate(actions, 1):
            lines.append(f"{i}. {action}\n")

        lines.append("\n---\n")
        lines.append("*本报告由模板化分析生成，建议在API可用时重新生成以获得更精确的分析。*\n")

        return ''.join(lines)

    def generate_summary_fallback_report(
        self,
        summary: Dict[str, Any],
        spc_result: Dict[str, Any],
        anomaly_result: Dict[str, Any],
        contradictions: List[Dict[str, Any]]
    ) -> str:
        """生成汇总降级报告

        Args:
            summary: 分析摘要
            spc_result: SPC分析结果
            anomaly_result: 异常检测结果
            contradictions: 矛盾信号列表

        Returns:
            汇总分析报告文本
        """
        lines = []

        lines.append("# 科室资源分析汇总报告（离线模式）\n")
        lines.append(f"**生成时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        lines.append(f"**报告模式**：模板化分析（API不可用）\n")
        lines.append("---\n\n")

        # 总体概况
        lines.append("## 总体概况\n")
        lines.append(f"- 分析科室数：{summary.get('total_departments', 0)} 个\n")
        lines.append(f"- 数据记录数：{summary.get('total_records', 0)} 条\n")
        lines.append(f"- SPC异常点：{summary.get('spc_outliers', 0)} 个\n")
        lines.append(f"- 异常样本：{anomaly_result.get('anomaly_count', 0)} 个（{anomaly_result.get('anomaly_ratio', 0):.1%}）\n")
        lines.append(f"- 矛盾模式：{len(contradictions)} 种\n\n")

        # 矛盾类型分布
        if contradictions:
            lines.append("## 矛盾类型分布\n")
            contradiction_counts: Dict[str, int] = {}
            for c in contradictions:
                name = c.get('name', '未知')
                contradiction_counts[name] = contradiction_counts.get(name, 0) + 1

            for name, count in sorted(contradiction_counts.items(), key=lambda x: -x[1]):
                lines.append(f"- {name}：{count} 例\n")
            lines.append("\n")

        # 高风险科室
        lines.append("## 高风险科室提示\n")
        high_risk_depts = self._identify_high_risk_departments(anomaly_result, contradictions)
        if high_risk_depts:
            for dept_info in high_risk_depts:
                lines.append(f"- **{dept_info['name']}**：{dept_info['reason']}\n")
        else:
            lines.append("未发现高风险科室\n")
        lines.append("\n")

        # 系统性建议
        lines.append("## 系统性建议\n")
        systemic_suggestions = self._generate_systemic_suggestions(contradictions)
        for i, suggestion in enumerate(systemic_suggestions, 1):
            lines.append(f"{i}. {suggestion}\n")

        lines.append("\n---\n")
        lines.append("*本报告由模板化分析生成，建议在API可用时重新生成以获得更精确的分析。*\n")

        return ''.join(lines)

    def generate_contradiction_fallback_narrative(
        self,
        contradiction: Dict[str, Any],
        dept_data: Dict[str, Any]
    ) -> str:
        """生成矛盾归因叙述（降级模式）

        Args:
            contradiction: 矛盾信息
            dept_data: 科室数据

        Returns:
            归因叙述文本
        """
        rule_name = contradiction.get('name', '未知矛盾')
        narrative = self.CONTRADICTION_NARRATIVES.get(rule_name, self.DEFAULT_NARRATIVE)

        lines = [f"## {rule_name} 矛盾分析\n\n"]
        lines.append(f"**严重程度**：{contradiction.get('severity', '未知')}\n")
        lines.append(f"**影响记录数**：{len(contradiction.get('affected_rows', []))} 条\n\n")

        lines.append("### 可能原因\n")
        for cause in narrative['causes']:
            lines.append(f"- {cause}\n")
        lines.append("\n")

        lines.append("### 建议核查方向\n")
        for check in narrative['checklist']:
            lines.append(f"- {check}\n")

        return ''.join(lines)

    def _evaluate_overall_status(
        self,
        anomaly_result: Dict[str, Any],
        contradictions: List[Dict[str, Any]]
    ) -> Dict[str, str]:
        """评估整体状态"""
        anomaly_ratio = anomaly_result.get('anomaly_ratio', 0)
        contradiction_count = len(contradictions)

        if anomaly_ratio > 0.3 or contradiction_count >= 3:
            return {
                'status': '🔴 异常',
                'description': '多项指标显示显著异常，存在数据矛盾需重点关注'
            }
        elif anomaly_ratio > 0.15 or contradiction_count >= 1:
            return {
                'status': '🟡 注意',
                'description': '部分指标异常，建议关注和核查'
            }
        else:
            return {
                'status': '🟢 正常',
                'description': '数据总体正常，未检测到显著矛盾'
            }

    def _evaluate_risk_level(
        self,
        anomaly_result: Dict[str, Any],
        contradictions: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """评估风险等级"""
        anomaly_ratio = anomaly_result.get('anomaly_ratio', 0)

        high_severity_count = sum(
            1 for c in contradictions
            if c.get('severity') in ['high', '高']
        )

        if anomaly_ratio > 0.3 or high_severity_count >= 2:
            return {'level': 'high', 'score': 3}
        elif anomaly_ratio > 0.15 or high_severity_count >= 1:
            return {'level': 'medium', 'score': 2}
        else:
            return {'level': 'low', 'score': 1}

    def _generate_action_items(
        self,
        anomaly_result: Dict[str, Any],
        contradictions: List[Dict[str, Any]],
        risk_level: Dict[str, Any]
    ) -> List[str]:
        """生成建议行动项目"""
        actions = []

        # 基于风险等级的建议
        if risk_level['level'] == 'high':
            actions.append("优先核查高异常比例科室，追溯异常数据来源")
            actions.append("检查数据采集设备和系统是否存在故障")
        elif risk_level['level'] == 'medium':
            actions.append("关注异常指标波动较大的科室")
            actions.append("核对数据统计口径是否一致")

        # 基于矛盾类型的建议
        contradiction_types = set(c.get('name', '') for c in contradictions)
        if '低床位占用_高走廊加床' in contradiction_types:
            actions.append("核查床位调配流程和加床审批制度")
        if '高设备使用_低门诊' in contradiction_types:
            actions.append("核实设备使用台账和门诊统计口径")
        if '高满意度_高投诉' in contradiction_types:
            actions.append("分析投诉与满意度调查的来源差异")

        # 通用建议
        actions.append("建议在API恢复后重新生成详细LLM分析报告")
        actions.append("定期监控指标变化趋势")

        return actions

    def _identify_high_risk_departments(
        self,
        anomaly_result: Dict[str, Any],
        contradictions: List[Dict[str, Any]]
    ) -> List[Dict[str, str]]:
        """识别高风险科室"""
        high_risk = []

        # 基于异常比例
        # (这里简化处理，实际应按科室汇总)
        anomaly_ratio = anomaly_result.get('anomaly_ratio', 0)
        if anomaly_ratio > 0.3:
            high_risk.append({
                'name': '多科室汇总',
                'reason': f'整体异常比例偏高({anomaly_ratio:.1%})'
            })

        # 基于矛盾严重程度
        high_severity_types = [
            c for c in contradictions
            if c.get('severity') in ['high', '高']
        ]
        if high_severity_types:
            type_names = [c.get('name', '未知') for c in high_severity_types]
            high_risk.append({
                'name': '多科室汇总',
                'reason': f'存在高严重程度矛盾: {", ".join(type_names)}'
            })

        return high_risk

    def _generate_systemic_suggestions(self, contradictions: List[Dict[str, Any]]) -> List[str]:
        """生成系统性建议"""
        suggestions = []

        contradiction_types = set(c.get('name', '') for c in contradictions)

        if '低床位占用_高走廊加床' in contradiction_types:
            suggestions.append("建议统一床位管理系统和统计口径，确保数据一致性")

        if '高设备使用_低门诊' in contradiction_types:
            suggestions.append("建议建立设备使用与门诊量的联动分析机制")

        if '高满意度_高投诉' in contradiction_types:
            suggestions.append("建议优化投诉反馈渠道，确保满意度调查样本代表性")

        if '高床位周转_低手术量' in contradiction_types:
            suggestions.append("建议明确床位周转率的计算口径，区分出入院人次和实际住院天数")

        if len(contradiction_types) >= 3:
            suggestions.append("建议开展全院数据质量核查，建立数据溯源机制")

        if not suggestions:
            suggestions.append("继续监控各项指标，及时发现异常波动")
            suggestions.append("建议定期进行数据质量评估")

        return suggestions


def get_fallback_reporter() -> FallbackReporter:
    """获取降级报告生成器单例"""
    global _fallback_reporter
    if _fallback_reporter is None:
        _fallback_reporter = FallbackReporter()
    return _fallback_reporter


# 全局单例
_fallback_reporter: Optional[FallbackReporter] = None