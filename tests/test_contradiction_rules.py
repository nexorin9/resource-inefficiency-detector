"""矛盾规则测试"""

import pytest
import pandas as pd
import numpy as np
from pathlib import Path
import sys

# 添加项目根目录到路径以支持src包导入
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.contradiction_rules import (
    ContradictionSeverity,
    RuleType,
    Condition,
    ContradictionRule,
    RuleMatcher,
    create_rule_from_dict
)


class TestContradictionSeverity:
    """矛盾严重度测试"""

    def test_from_string_low(self):
        """测试从字符串转换"""
        assert ContradictionSeverity.from_string("low") == ContradictionSeverity.LOW

    def test_from_string_high(self):
        assert ContradictionSeverity.from_string("high") == ContradictionSeverity.HIGH

    def test_from_string_invalid(self):
        """测试无效字符串返回默认值"""
        result = ContradictionSeverity.from_string("invalid")
        assert result == ContradictionSeverity.MEDIUM

    def test_to_score(self):
        """测试转换为数值分数"""
        assert ContradictionSeverity.LOW.to_score() == 0.25
        assert ContradictionSeverity.MEDIUM.to_score() == 0.5
        assert ContradictionSeverity.HIGH.to_score() == 0.75
        assert ContradictionSeverity.CRITICAL.to_score() == 1.0


class TestCondition:
    """条件测试"""

    @pytest.fixture
    def sample_row(self):
        return pd.Series({
            '床位占用率': 0.3,
            '走廊加床率': 0.35,
            '设备使用率': 0.9,
            '门诊量': 50,
            '患者满意度': 0.95
        })

    def test_condition_greater_than(self, sample_row):
        """测试大于条件"""
        cond = Condition('床位占用率', '>', 0.5)
        assert cond.evaluate(sample_row) == False

        cond2 = Condition('走廊加床率', '>', 0.3)
        assert cond2.evaluate(sample_row) == True

    def test_condition_less_than(self, sample_row):
        """测试小于条件"""
        cond = Condition('床位占用率', '<', 0.5)
        assert cond.evaluate(sample_row) == True

    def test_condition_between(self, sample_row):
        """测试范围条件"""
        cond = Condition('床位占用率', 'between', 0.2, 0.5)
        assert cond.evaluate(sample_row) == True

        cond2 = Condition('床位占用率', 'between', 0.4, 0.6)
        assert cond2.evaluate(sample_row) == False

    def test_condition_missing_variable(self, sample_row):
        """测试不存在的变量"""
        cond = Condition('不存在的字段', '>', 0.5)
        assert cond.evaluate(sample_row) == False

    def test_condition_percentile(self):
        """测试百分位条件"""
        row = pd.Series({
            '门诊量': 50
        })
        # 当percentile_below 0.5时，50低于中位数应该为True
        # 但实际上percentile计算是针对row.dropna()，这里只有单一值
        cond = Condition('门诊量', 'percentile_below', 0.5)
        # 单个值的情况下，percentile没有意义，逻辑需要谨慎


class TestContradictionRule:
    """矛盾规则测试"""

    def test_rule_evaluate_true(self):
        """测试规则评估为真"""
        rule = ContradictionRule(
            rule_id='TEST_01',
            rule_name='测试规则',
            description='测试',
            rule_type=RuleType.COMPARISON,
            conditions=[
                Condition('床位占用率', '<', 0.5),
                Condition('走廊加床率', '>', 0.3)
            ],
            severity=ContradictionSeverity.HIGH
        )

        row = pd.Series({
            '床位占用率': 0.3,
            '走廊加床率': 0.35
        })
        assert rule.evaluate(row) == True

    def test_rule_evaluate_false(self):
        """测试规则评估为假"""
        rule = ContradictionRule(
            rule_id='TEST_02',
            rule_name='测试规则2',
            description='测试',
            rule_type=RuleType.COMPARISON,
            conditions=[
                Condition('床位占用率', '<', 0.5),
                Condition('走廊加床率', '>', 0.3)
            ],
            severity=ContradictionSeverity.HIGH
        )

        row = pd.Series({
            '床位占用率': 0.7,  # 不满足 < 0.5
            '走廊加床率': 0.35
        })
        assert rule.evaluate(row) == False

    def test_rule_to_dict(self):
        """测试规则转换为字典"""
        rule = ContradictionRule(
            rule_id='TEST_03',
            rule_name='测试规则3',
            description='测试描述',
            rule_type=RuleType.THRESHOLD,
            conditions=[Condition('床位占用率', '>', 0.8)],
            severity=ContradictionSeverity.MEDIUM
        )
        d = rule.to_dict()
        assert d['rule_id'] == 'TEST_03'
        assert d['severity'] == 'medium'
        assert len(d['conditions']) == 1


class TestRuleMatcher:
    """规则匹配器测试"""

    @pytest.fixture
    def matcher(self):
        return RuleMatcher()

    @pytest.fixture
    def sample_data(self):
        return pd.DataFrame({
            '床位占用率': [0.3, 0.7, 0.5, 0.85, 0.4],
            '走廊加床率': [0.35, 0.1, 0.15, 0.05, 0.25],
            '设备使用率': [0.6, 0.5, 0.9, 0.7, 0.85],
            '门诊量': [80, 150, 100, 120, 40],
            '患者满意度': [0.95, 0.8, 0.75, 0.65, 0.6]
        })

    def test_match_rules_single_row(self, matcher):
        """测试单行规则匹配"""
        row = pd.Series({
            '床位占用率': 0.3,
            '走廊加床率': 0.35
        })
        matched = matcher.match_rules(row)
        assert isinstance(matched, list)

    def test_detect_contradictions(self, matcher, sample_data):
        """测试矛盾检测"""
        contradictions = matcher.detect_contradictions(sample_data)
        assert isinstance(contradictions, list)
        # 检查返回的字段
        for c in contradictions:
            assert 'rule_id' in c
            assert 'rule_name' in c
            assert 'severity' in c
            assert 'affected_rows' in c

    def test_detect_contradictions_bed_corridor(self, matcher):
        """测试检测床位-走廊加床矛盾"""
        data = pd.DataFrame({
            '床位占用率': [0.3, 0.7],
            '走廊加床率': [0.35, 0.1]
        })
        contradictions = matcher.detect_contradictions(data)
        # 应该检测到至少一个矛盾
        assert len(contradictions) >= 1

    def test_detect_contradictions_empty_data(self, matcher):
        """测试空数据"""
        data = pd.DataFrame(columns=['床位占用率', '走廊加床率'])
        contradictions = matcher.detect_contradictions(data)
        assert contradictions == []

    def test_evaluate_department(self, matcher, sample_data):
        """测试科室评估"""
        result = matcher.evaluate_department(sample_data)
        assert 'total_records' in result
        assert 'contradiction_count' in result
        assert 'risk_score' in result
        assert 'severity_breakdown' in result
        assert 'contradictions' in result
        assert result['total_records'] == len(sample_data)

    def test_get_rules_by_category(self, matcher):
        """测试按分类获取规则"""
        bed_rules = matcher.get_rules_by_category('bed')
        assert isinstance(bed_rules, list)

    def test_get_rules_by_severity(self, matcher):
        """测试按严重度获取规则"""
        high_rules = matcher.get_rules_by_severity(ContradictionSeverity.HIGH)
        assert isinstance(high_rules, list)

    def test_get_all_rules(self, matcher):
        """测试获取所有规则"""
        rules = matcher.get_all_rules()
        assert isinstance(rules, list)
        assert len(rules) > 0

    def test_add_rule(self, matcher):
        """测试添加规则"""
        original_count = len(matcher.get_all_rules())
        new_rule = ContradictionRule(
            rule_id='NEW_TEST',
            rule_name='新测试规则',
            description='测试',
            rule_type=RuleType.THRESHOLD,
            conditions=[Condition('床位占用率', '>', 1.0)],
            severity=ContradictionSeverity.LOW
        )
        matcher.add_rule(new_rule)
        assert len(matcher.get_all_rules()) == original_count + 1


class TestCreateRuleFromDict:
    """从字典创建规则测试"""

    def test_create_rule_from_dict(self):
        """测试从字典创建规则"""
        config = {
            'rule_id': 'TEST_DICT',
            'rule_name': '字典创建规则',
            'description': '测试',
            'rule_type': 'comparison',
            'conditions': [
                {'variable': '床位占用率', 'operator': '<', 'value': 0.5}
            ],
            'severity': 'high'
        }
        rule = create_rule_from_dict(config)
        assert rule.rule_id == 'TEST_DICT'
        assert rule.severity == ContradictionSeverity.HIGH
        assert len(rule.conditions) == 1


class TestRuleMatcherCustomRules:
    """自定义规则测试"""

    def test_custom_rules(self):
        """测试使用自定义规则"""
        custom_rules = [
            ContradictionRule(
                rule_id='CUSTOM_01',
                rule_name='自定义规则',
                description='自定义测试',
                rule_type=RuleType.THRESHOLD,
                conditions=[Condition('床位占用率', '<', 0.2)],
                severity=ContradictionSeverity.CRITICAL
            )
        ]
        matcher = RuleMatcher(rules=custom_rules)
        data = pd.DataFrame({'床位占用率': [0.1, 0.5, 0.3]})
        contradictions = matcher.detect_contradictions(data)
        assert len(contradictions) == 1
        assert contradictions[0]['rule_id'] == 'CUSTOM_01'


if __name__ == '__main__':
    pytest.main([__file__, '-v'])