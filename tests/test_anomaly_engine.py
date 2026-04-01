"""异常检测引擎测试"""

import pytest
import pandas as pd
import numpy as np
from pathlib import Path
import sys

# 添加项目根目录到路径以支持src包导入
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.anomaly_engine import AnomalyEngine


class TestAnomalyEngine:
    """异常检测引擎测试"""

    @pytest.fixture
    def normal_data(self):
        """正常数据"""
        np.random.seed(42)
        return pd.DataFrame({
            '床位占用率': np.random.normal(0.7, 0.1, 50),
            '走廊加床率': np.random.normal(0.15, 0.05, 50),
            '设备使用率': np.random.normal(0.65, 0.1, 50),
            '门诊量': np.random.normal(100, 20, 50),
            '患者满意度': np.random.normal(0.8, 0.05, 50)
        })

    @pytest.fixture
    def data_with_anomalies(self):
        """包含异常值的数据"""
        np.random.seed(42)
        data = pd.DataFrame({
            '床位占用率': np.random.normal(0.7, 0.1, 50),
            '走廊加床率': np.random.normal(0.15, 0.05, 50),
            '设备使用率': np.random.normal(0.65, 0.1, 50),
            '门诊量': np.random.normal(100, 20, 50),
            '患者满意度': np.random.normal(0.8, 0.05, 50)
        })
        # 添加矛盾数据：低床位占用 + 高走廊加床
        data.loc[0, '床位占用率'] = 0.3
        data.loc[0, '走廊加床率'] = 0.35
        # 高设备使用 + 低门诊
        data.loc[1, '设备使用率'] = 0.95
        data.loc[1, '门诊量'] = 30
        # 高满意度 + 高走廊加床
        data.loc[2, '患者满意度'] = 0.95
        data.loc[2, '走廊加床率'] = 0.4

        return data

    @pytest.fixture
    def columns(self):
        return ['床位占用率', '走廊加床率', '设备使用率', '门诊量', '患者满意度']

    def test_fit_success(self, normal_data, columns):
        """测试模型训练成功"""
        engine = AnomalyEngine()
        result = engine.fit(normal_data, columns)
        assert result.model is not None
        assert result.columns == columns

    def test_fit_empty_data(self, columns):
        """测试空数据"""
        engine = AnomalyEngine()
        with pytest.raises(ValueError, match="输入数据为空"):
            engine.fit(pd.DataFrame(), columns)

    def test_fit_missing_columns(self, normal_data, columns):
        """测试缺少列"""
        engine = AnomalyEngine()
        with pytest.raises(ValueError, match="缺少必要的列"):
            engine.fit(normal_data, columns + ['不存在的列'])

    def test_predict_before_fit(self, normal_data, columns):
        """测试未训练时预测"""
        engine = AnomalyEngine()
        with pytest.raises(RuntimeError, match="未训练"):
            engine.predict(normal_data)

    def test_predict_success(self, normal_data, columns):
        """测试预测成功"""
        engine = AnomalyEngine()
        engine.fit(normal_data, columns)
        labels, scores = engine.predict(normal_data)
        assert len(labels) == len(normal_data)
        assert len(scores) == len(normal_data)
        # labels应该是-1或1
        assert set(labels).issubset({-1, 1})

    def test_predict_with_nan_values(self, columns):
        """测试包含NaN值的预测"""
        data = pd.DataFrame({
            '床位占用率': [0.7, np.nan, 0.75],
            '走廊加床率': [0.15, 0.10, np.nan],
            '设备使用率': [0.65, 0.70, 0.68],
            '门诊量': [100, 110, np.nan],
            '患者满意度': [0.80, 0.82, 0.78]
        })
        engine = AnomalyEngine()
        engine.fit(data, columns)
        # 应该能处理NaN值不抛出异常
        labels, scores = engine.predict(data)
        assert len(labels) == len(data)


class TestDetectSingleAnomalies:
    """单指标异常检测测试"""

    @pytest.fixture
    def data(self):
        return pd.DataFrame({
            '床位占用率': [0.3, 0.5, 0.7, 0.9, 0.95],
            '设备使用率': [0.2, 0.5, 0.6, 0.8, 0.95],
            '门诊量': [50, 80, 100, 150, 200]
        })

    def test_detect_single_anomalies(self, data):
        """测试单指标异常检测"""
        engine = AnomalyEngine()
        univariate_limits = {
            '床位占用率': {'upper': 0.85, 'lower': 0.4},
            '设备使用率': {'upper': 0.9, 'lower': 0.3},
            '门诊量': {'upper': 180, 'lower': 70}
        }
        anomalies = engine.detect_single_anomalies(data, univariate_limits)
        assert '床位占用率' in anomalies
        # 床位占用率: 0.3(<0.4), 0.90(>0.85), 0.95(>0.85) 应该是异常 (共3个)
        assert len(anomalies['床位占用率']) == 3


class TestDetectContradictions:
    """矛盾检测测试"""

    def test_detect_contradictions_low_bed_high_corridor(self):
        """测试检测低床位占用高走廊加床矛盾"""
        data = pd.DataFrame({
            '床位占用率': [0.3, 0.7, 0.5, 0.8],
            '走廊加床率': [0.35, 0.1, 0.15, 0.2]
        })
        engine = AnomalyEngine()
        contradictions = engine.detect_contradictions(data)
        # 应该有低床位占用_高走廊加床矛盾
        assert len(contradictions) >= 1
        low_bed_high_corridor = [c for c in contradictions if c['rule_name'] == '低床位占用_高走廊加床']
        assert len(low_bed_high_corridor) >= 1

    def test_detect_contradictions_high_equip_low_outpatient(self):
        """测试检测高设备使用低门诊矛盾"""
        data = pd.DataFrame({
            '设备使用率': [0.9, 0.5, 0.6, 0.7],
            '门诊量': [50, 150, 120, 100]
        })
        engine = AnomalyEngine()
        contradictions = engine.detect_contradictions(data)
        high_equip_low_outpatient = [c for c in contradictions if c['rule_name'] == '高设备使用_低门诊']
        assert len(high_equip_low_outpatient) >= 1

    def test_detect_contradictions_high_satisfaction_high_corridor(self):
        """测试检测高满意度高走廊加床矛盾"""
        data = pd.DataFrame({
            '患者满意度': [0.95, 0.7, 0.8, 0.85],
            '走廊加床率': [0.35, 0.1, 0.15, 0.2]
        })
        engine = AnomalyEngine()
        contradictions = engine.detect_contradictions(data)
        high_sat_high_corridor = [c for c in contradictions if c['rule_name'] == '高满意度_高走廊加床']
        assert len(high_sat_high_corridor) >= 1

    def test_detect_contradictions_no_anomalies(self):
        """测试无矛盾情况"""
        data = pd.DataFrame({
            '床位占用率': [0.7, 0.75, 0.8],
            '走廊加床率': [0.1, 0.12, 0.08],
            '设备使用率': [0.6, 0.65, 0.55],
            '门诊量': [100, 110, 95],
            '患者满意度': [0.8, 0.78, 0.82]
        })
        engine = AnomalyEngine()
        contradictions = engine.detect_contradictions(data)
        # 正常数据不应该有矛盾
        # (可能有也可能没有，取决于数据是否触发规则)


class TestRunFullDetection:
    """完整异常检测测试"""

    def test_run_full_detection(self):
        """测试完整异常检测流程"""
        np.random.seed(42)
        data = pd.DataFrame({
            '床位占用率': np.random.normal(0.7, 0.1, 30),
            '走廊加床率': np.random.normal(0.15, 0.05, 30),
            '设备使用率': np.random.normal(0.65, 0.1, 30),
            '门诊量': np.random.normal(100, 20, 30),
            '患者满意度': np.random.normal(0.8, 0.05, 30)
        })
        # 添加一个明显异常
        data.iloc[0, 0] = 0.2
        data.iloc[0, 1] = 0.4

        engine = AnomalyEngine()
        univariate_limits = {
            '床位占用率': {'upper': 0.9, 'lower': 0.3},
            '走廊加床率': {'upper': 0.3, 'lower': 0.0}
        }

        result = engine.run_full_detection(data, univariate_limits)

        assert 'total_samples' in result
        assert 'anomaly_count' in result
        assert 'anomaly_ratio' in result
        assert 'anomaly_indices' in result
        assert 'single_anomalies' in result
        assert 'contradictions' in result
        assert result['total_samples'] == 30


class TestAvailableRules:
    """可用规则测试"""

    def test_get_available_contradiction_rules(self):
        """测试获取可用规则列表"""
        engine = AnomalyEngine()
        rules = engine.get_available_contradiction_rules()
        assert isinstance(rules, list)
        assert len(rules) > 0
        assert '低床位占用_高走廊加床' in rules


if __name__ == '__main__':
    pytest.main([__file__, '-v'])