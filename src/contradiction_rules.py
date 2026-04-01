"""矛盾信号规则引擎 - 定义和管理多指标矛盾规则"""

from typing import List, Dict, Any, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
import pandas as pd
import numpy as np


class ContradictionSeverity(Enum):
    """矛盾严重度等级"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @classmethod
    def from_string(cls, value: str) -> 'ContradictionSeverity':
        """从字符串转换为严重度枚举"""
        value_lower = value.lower()
        for severity in cls:
            if severity.value == value_lower:
                return severity
        return cls.MEDIUM

    def to_score(self) -> float:
        """转换为数值分数 (0-1)"""
        mapping = {
            ContradictionSeverity.LOW: 0.25,
            ContradictionSeverity.MEDIUM: 0.5,
            ContradictionSeverity.HIGH: 0.75,
            ContradictionSeverity.CRITICAL: 1.0
        }
        return mapping.get(self, 0.5)


class RuleType(Enum):
    """规则类型"""
    THRESHOLD = "threshold"  # 阈值规则
    COMPARISON = "comparison"  # 比较规则
    RANGE = "range"  # 范围规则
    CUSTOM = "custom"  # 自定义规则


@dataclass
class Condition:
    """规则条件定义"""
    variable: str  # 变量名
    operator: str  # 操作符: >, <, >=, <=, ==, !=, between
    value: Any  # 阈值或范围
    second_value: Optional[Any] = None  # 范围规则的第二个值

    def evaluate(self, row: pd.Series) -> bool:
        """评估单行数据是否满足条件"""
        if self.variable not in row.index:
            return False

        val = row[self.variable]

        if self.operator == ">":
            return val > self.value
        elif self.operator == "<":
            return val < self.value
        elif self.operator == ">=":
            return val >= self.value
        elif self.operator == "<=":
            return val <= self.value
        elif self.operator == "==":
            return val == self.value
        elif self.operator == "!=":
            return val != self.value
        elif self.operator == "between":
            return self.value <= val <= self.second_value
        elif self.operator == "percentile_below":
            return val < np.percentile(row.dropna(), self.value * 100)
        elif self.operator == "percentile_above":
            return val > np.percentile(row.dropna(), self.value * 100)
        return False

    def to_dict(self) -> Dict[str, Any]:
        result = {
            'variable': self.variable,
            'operator': self.operator,
            'value': self.value
        }
        if self.second_value is not None:
            result['second_value'] = self.second_value
        return result


@dataclass
class ContradictionRule:
    """矛盾规则定义"""
    rule_id: str
    rule_name: str
    description: str
    rule_type: RuleType
    conditions: List[Condition]  # 所有条件必须同时满足 (AND)
    severity: ContradictionSeverity
    keywords: List[str] = field(default_factory=list)
    category: str = "general"  # 规则分类

    def evaluate(self, row: pd.Series) -> bool:
        """评估单行数据是否满足所有条件"""
        return all(cond.evaluate(row) for cond in self.conditions)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'rule_id': self.rule_id,
            'rule_name': self.rule_name,
            'description': self.description,
            'rule_type': self.rule_type.value,
            'conditions': [c.to_dict() for c in self.conditions],
            'severity': self.severity.value,
            'keywords': self.keywords,
            'category': self.category
        }


class RuleMatcher:
    """矛盾规则匹配器"""

    def __init__(self, rules: Optional[List[ContradictionRule]] = None):
        """
        Args:
            rules: 矛盾规则列表，默认使用预定义规则
        """
        self.rules = rules if rules is not None else self._get_default_rules()
        self._build_rule_index()

    def _build_rule_index(self):
        """构建规则索引以加速查询"""
        self._rules_by_category: Dict[str, List[ContradictionRule]] = {}
        self._rules_by_severity: Dict[ContradictionSeverity, List[ContradictionRule]] = {}

        for rule in self.rules:
            # 按分类索引
            if rule.category not in self._rules_by_category:
                self._rules_by_category[rule.category] = []
            self._rules_by_category[rule.category].append(rule)

            # 按严重度索引
            if rule.severity not in self._rules_by_severity:
                self._rules_by_severity[rule.severity] = []
            self._rules_by_severity[rule.severity].append(rule)

    def _get_default_rules(self) -> List[ContradictionRule]:
        """获取预定义矛盾规则"""
        rules = [
            # 床位相关矛盾
            ContradictionRule(
                rule_id='BED_CORRIDOR_01',
                rule_name='正规床位空置但走廊加床严重',
                description='正规床位占用率低于50%但走廊加床率高于20%，存在资源错配',
                rule_type=RuleType.COMPARISON,
                conditions=[
                    Condition('床位占用率', '<', 0.5),
                    Condition('走廊加床率', '>', 0.2)
                ],
                severity=ContradictionSeverity.HIGH,
                keywords=['床位', '走廊加床', '资源错配'],
                category='bed'
            ),
            ContradictionRule(
                rule_id='BED_UTIL_01',
                rule_name='床位占用率与门诊量不匹配',
                description='床位占用率低于40%但门诊量高于平均水平，床位资源未有效利用',
                rule_type=RuleType.COMPARISON,
                conditions=[
                    Condition('床位占用率', '<', 0.4)
                ],
                severity=ContradictionSeverity.MEDIUM,
                keywords=['床位', '门诊量', '资源利用'],
                category='bed'
            ),
            # 设备相关矛盾
            ContradictionRule(
                rule_id='EQUIP_OUTPATIENT_01',
                rule_name='设备高使用率低门诊量',
                description='设备使用率高于80%但门诊量低于平均水平50%，设备利用效率存疑',
                rule_type=RuleType.COMPARISON,
                conditions=[
                    Condition('设备使用率', '>', 0.8),
                    Condition('门诊量', 'percentile_below', 0.5)
                ],
                severity=ContradictionSeverity.MEDIUM,
                keywords=['设备', '门诊量', '效率'],
                category='equipment'
            ),
            # 满意度相关矛盾
            ContradictionRule(
                rule_id='SATISFACTION_CORRIDOR_01',
                rule_name='高满意度与高走廊加床矛盾',
                description='患者满意度高于90%但走廊加床率高于30%，数据逻辑矛盾',
                rule_type=RuleType.COMPARISON,
                conditions=[
                    Condition('患者满意度', '>', 0.9),
                    Condition('走廊加床率', '>', 0.3)
                ],
                severity=ContradictionSeverity.HIGH,
                keywords=['满意度', '走廊加床', '数据矛盾'],
                category='satisfaction'
            ),
            ContradictionRule(
                rule_id='SATISFACTION_BED_01',
                rule_name='低床位占用低满意度',
                description='床位占用率低且患者满意度低，资源与服务双重问题',
                rule_type=RuleType.COMPARISON,
                conditions=[
                    Condition('床位占用率', '<', 0.5),
                    Condition('患者满意度', '<', 0.7)
                ],
                severity=ContradictionSeverity.MEDIUM,
                keywords=['床位', '满意度', '双重问题'],
                category='satisfaction'
            ),
            ContradictionRule(
                rule_id='SATISFACTION_BED_02',
                rule_name='高床位占用低满意度',
                description='床位占用率高(>85%)但患者满意度低(<70%)，可能存在服务瓶颈',
                rule_type=RuleType.COMPARISON,
                conditions=[
                    Condition('床位占用率', '>', 0.85),
                    Condition('患者满意度', '<', 0.7)
                ],
                severity=ContradictionSeverity.HIGH,
                keywords=['床位', '满意度', '服务瓶颈'],
                category='satisfaction'
            ),
            # 设备与满意度矛盾
            ContradictionRule(
                rule_id='EQUIP_SATISFACTION_01',
                rule_name='设备高使用率低满意度',
                description='设备使用率高但患者满意度低，设备与服务不匹配',
                rule_type=RuleType.COMPARISON,
                conditions=[
                    Condition('设备使用率', '>', 0.85),
                    Condition('患者满意度', '<', 0.7)
                ],
                severity=ContradictionSeverity.MEDIUM,
                keywords=['设备', '满意度', '不匹配'],
                category='equipment'
            ),
            # 综合矛盾
            ContradictionRule(
                rule_id='COMPREHENSIVE_01',
                rule_name='多指标综合异常',
                description='同时满足多个单指标异常条件，可能存在系统性低效',
                rule_type=RuleType.CUSTOM,
                conditions=[
                    Condition('床位占用率', 'percentile_below', 0.25),
                    Condition('设备使用率', 'percentile_below', 0.25)
                ],
                severity=ContradictionSeverity.CRITICAL,
                keywords=['综合', '系统性', '多指标'],
                category='comprehensive'
            )
        ]
        return rules

    def match_rules(self, row: pd.Series) -> List[ContradictionRule]:
        """匹配单行数据满足的规则"""
        matched = []
        for rule in self.rules:
            if rule.evaluate(row):
                matched.append(rule)
        return matched

    def detect_contradictions(self, data: pd.DataFrame) -> List[Dict[str, Any]]:
        """检测数据中的矛盾信号

        Args:
            data: 输入数据 DataFrame

        Returns:
            矛盾信号列表
        """
        contradictions = []

        for rule in self.rules:
            try:
                # 检查规则涉及的变量是否都在数据中
                rule_vars = set()
                for cond in rule.conditions:
                    if cond.variable in data.columns:
                        rule_vars.add(cond.variable)

                if len(rule_vars) != len(rule.conditions):
                    continue

                # 应用规则
                mask = data.apply(rule.evaluate, axis=1)
                matched_indices = data[mask].index.tolist()

                if matched_indices:
                    # 获取涉及变量的样本值
                    sample_values = {}
                    for var in rule_vars:
                        if var in data.columns:
                            sample_values[var] = data.loc[mask, var].tolist()[:5]  # 最多取5个样本

                    contradictions.append({
                        'rule_id': rule.rule_id,
                        'rule_name': rule.rule_name,
                        'description': rule.description,
                        'severity': rule.severity.value,
                        'severity_score': rule.severity.to_score(),
                        'affected_rows': matched_indices,
                        'count': len(matched_indices),
                        'involved_variables': list(rule_vars),
                        'sample_values': sample_values,
                        'category': rule.category
                    })
            except Exception as e:
                # 规则评估出错时跳过
                continue

        return contradictions

    def evaluate_department(self, dept_data: pd.DataFrame) -> Dict[str, Any]:
        """评估单个科室的矛盾信号

        Args:
            dept_data: 单个科室的数据 (多行)

        Returns:
            科室矛盾评估结果
        """
        contradictions = self.detect_contradictions(dept_data)

        # 按严重度分类统计
        severity_counts = {
            'low': 0,
            'medium': 0,
            'high': 0,
            'critical': 0
        }

        all_affected_rows = set()
        category_counts = {}

        for c in contradictions:
            severity_counts[c['severity']] += c['count']
            all_affected_rows.update(c['affected_rows'])

            cat = c.get('category', 'unknown')
            category_counts[cat] = category_counts.get(cat, 0) + c['count']

        total_records = len(dept_data)
        affected_ratio = len(all_affected_rows) / total_records if total_records > 0 else 0

        # 计算综合风险评分
        risk_score = (
            severity_counts['low'] * 0.1 +
            severity_counts['medium'] * 0.3 +
            severity_counts['high'] * 0.6 +
            severity_counts['critical'] * 1.0
        ) / total_records if total_records > 0 else 0

        return {
            'total_records': total_records,
            'contradiction_count': len(contradictions),
            'affected_records': len(all_affected_rows),
            'affected_ratio': affected_ratio,
            'risk_score': min(risk_score, 1.0),  # 限制在0-1范围
            'severity_breakdown': severity_counts,
            'category_breakdown': category_counts,
            'contradictions': contradictions
        }

    def get_rules_by_category(self, category: str) -> List[ContradictionRule]:
        """获取指定分类的规则"""
        return self._rules_by_category.get(category, [])

    def get_rules_by_severity(self, severity: ContradictionSeverity) -> List[ContradictionRule]:
        """获取指定严重度的规则"""
        return self._rules_by_severity.get(severity, [])

    def get_all_rules(self) -> List[ContradictionRule]:
        """获取所有规则"""
        return self.rules

    def add_rule(self, rule: ContradictionRule):
        """添加新规则"""
        self.rules.append(rule)
        self._build_rule_index()

    def to_config_dict(self) -> Dict[str, Any]:
        """导出规则配置为字典（可用于YAML/JSON序列化）"""
        return {
            'rules': [rule.to_dict() for rule in self.rules]
        }


def create_rule_from_dict(config: Dict[str, Any]) -> ContradictionRule:
    """从字典配置创建规则"""
    conditions = []
    for cond_config in config.get('conditions', []):
        conditions.append(Condition(
            variable=cond_config['variable'],
            operator=cond_config['operator'],
            value=cond_config['value'],
            second_value=cond_config.get('second_value')
        ))

    return ContradictionRule(
        rule_id=config['rule_id'],
        rule_name=config['rule_name'],
        description=config.get('description', ''),
        rule_type=RuleType(config.get('rule_type', 'threshold')),
        conditions=conditions,
        severity=ContradictionSeverity.from_string(config.get('severity', 'medium')),
        keywords=config.get('keywords', []),
        category=config.get('category', 'general')
    )


def load_rules_from_config(config: Dict[str, Any]) -> List[ContradictionRule]:
    """从配置文件加载规则"""
    return [create_rule_from_dict(rule_config) for rule_config in config.get('rules', [])]


if __name__ == '__main__':
    # 简单测试
    matcher = RuleMatcher()

    print("可用规则列表:")
    for rule in matcher.get_all_rules():
        print(f"  [{rule.rule_id}] {rule.rule_name} (严重度: {rule.severity.value})")
        print(f"    描述: {rule.description}")
        print(f"    条件数: {len(rule.conditions)}")
        print()
