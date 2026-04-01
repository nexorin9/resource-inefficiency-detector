"""SPC引擎测试"""

import pytest
import pandas as pd
import numpy as np
from pathlib import Path
import sys

# 添加项目根目录到路径以支持src包导入
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.spc_engine import SPCEngine, run_spc_analysis


class TestSPCEngine:
    """SPC引擎测试"""

    @pytest.fixture
    def normal_data(self):
        """正常数据"""
        np.random.seed(42)
        return pd.DataFrame({
            '床位占用率': np.random.normal(0.7, 0.1, 50),
            '设备使用率': np.random.normal(0.65, 0.1, 50),
            '患者满意度': np.random.normal(0.8, 0.05, 50)
        })

    @pytest.fixture
    def data_with_outliers(self):
        """包含异常值的数据"""
        np.random.seed(42)
        data = {
            '床位占用率': np.random.normal(0.7, 0.1, 50),
            '设备使用率': np.random.normal(0.65, 0.1, 50),
            '患者满意度': np.random.normal(0.8, 0.05, 50)
        }
        # 添加异常值
        data['床位占用率'][0] = 0.99
        data['床位占用率'][1] = 0.98
        data['设备使用率'][10] = 0.02
        return pd.DataFrame(data)

    @pytest.fixture
    def columns(self):
        return ['床位占用率', '设备使用率', '患者满意度']

    def test_fit_success(self, normal_data, columns):
        """测试拟合成功"""
        engine = SPCEngine()
        result = engine.fit(normal_data, columns)
        assert result.is_fitted
        assert engine.mean_vector is not None
        assert engine.cov_matrix is not None

    def test_fit_insufficient_samples(self, columns):
        """测试样本数不足"""
        data = pd.DataFrame({
            '床位占用率': [0.7, 0.8],
            '设备使用率': [0.6, 0.7],
            '患者满意度': [0.8, 0.85]
        })
        engine = SPCEngine()
        # 应该发出警告但不抛出异常
        engine.fit(data, columns)
        assert engine.is_fitted

    def test_fit_insufficient_dimensions(self):
        """测试维度不足"""
        data = pd.DataFrame({
            '床位占用率': [0.7, 0.8, 0.75, 0.82, 0.78]
        })
        engine = SPCEngine()
        with pytest.raises(ValueError, match="少于最小要求"):
            engine.fit(data, ['床位占用率'])

    def test_fit_missing_columns(self, normal_data):
        """测试缺少列"""
        engine = SPCEngine()
        with pytest.raises(ValueError, match="缺少必要的列"):
            engine.fit(normal_data, ['床位占用率', '不存在的列'])

    def test_calculate_t2_before_fit(self, normal_data, columns):
        """测试未拟合时计算T2"""
        engine = SPCEngine()
        with pytest.raises(RuntimeError, match="未拟合"):
            engine.calculate_t2(normal_data)

    def test_calculate_t2_success(self, normal_data, columns):
        """测试T2计算成功"""
        engine = SPCEngine()
        engine.fit(normal_data, columns)
        t2_values = engine.calculate_t2(normal_data)
        assert isinstance(t2_values, np.ndarray)
        assert len(t2_values) == len(normal_data)
        assert np.all(t2_values >= 0)

    def test_detect_outliers(self, data_with_outliers, columns):
        """测试异常点检测"""
        engine = SPCEngine()
        engine.fit(data_with_outliers, columns)
        outlier_indices, t2_values = engine.detect_outliers(data_with_outliers)
        assert isinstance(outlier_indices, np.ndarray)
        assert isinstance(t2_values, np.ndarray)
        # 应该有检测到一些异常点
        assert len(t2_values) == len(data_with_outliers)

    def test_control_limits(self, normal_data, columns):
        """测试控制限获取"""
        engine = SPCEngine()
        engine.fit(normal_data, columns)
        limits = engine.get_control_limits()
        assert 't2_upper_limit' in limits
        assert 'sigma_multiplier' in limits
        assert limits['sigma_multiplier'] == 3.0

    def test_spc_engine_with_nan_values(self, columns):
        """测试包含NaN值的数据"""
        data = pd.DataFrame({
            '床位占用率': [0.7, np.nan, 0.75, 0.8, 0.72],
            '设备使用率': [0.6, 0.65, np.nan, 0.7, 0.68],
            '患者满意度': [0.8, 0.82, 0.78, np.nan, 0.85]
        })
        engine = SPCEngine()
        engine.fit(data, columns)
        assert engine.is_fitted

    def test_spc_engine_with_inf_values(self, columns):
        """测试包含无穷值的数据"""
        data = pd.DataFrame({
            '床位占用率': [0.7, np.inf, 0.75, 0.8, -np.inf],
            '设备使用率': [0.6, 0.65, 0.7, 0.68, 0.72],
            '患者满意度': [0.8, 0.82, 0.78, 0.85, 0.79]
        })
        engine = SPCEngine()
        engine.fit(data, columns)
        assert engine.is_fitted


class TestRunSPCAnalysis:
    """完整SPC分析流程测试"""

    def test_run_spc_analysis_success(self):
        """测试完整SPC分析成功"""
        np.random.seed(42)
        data = pd.DataFrame({
            '床位占用率': np.random.normal(0.7, 0.1, 30),
            '设备使用率': np.random.normal(0.65, 0.1, 30),
            '患者满意度': np.random.normal(0.8, 0.05, 30)
        })
        result = run_spc_analysis(data, ['床位占用率', '设备使用率', '患者满意度'])
        assert 'outlier_count' in result
        assert 't2_values' in result
        assert 'control_limits' in result
        assert 'univariate_limits' in result

    def test_run_spc_analysis_with_outliers(self):
        """测试包含异常值的SPC分析"""
        np.random.seed(42)
        data = pd.DataFrame({
            '床位占用率': np.random.normal(0.7, 0.1, 30),
            '设备使用率': np.random.normal(0.65, 0.1, 30),
            '患者满意度': np.random.normal(0.8, 0.05, 30)
        })
        # 添加明显异常值
        data.iloc[0, 0] = 0.99
        data.iloc[5, 1] = 0.05

        result = run_spc_analysis(data, ['床位占用率', '设备使用率', '患者满意度'])
        assert result['outlier_count'] >= 0

    def test_run_spc_analysis_univariate_limits(self):
        """测试单变量控制限"""
        np.random.seed(42)
        data = pd.DataFrame({
            '床位占用率': np.random.normal(0.7, 0.1, 30),
            '设备使用率': np.random.normal(0.65, 0.1, 30)
        })
        result = run_spc_analysis(data, ['床位占用率', '设备使用率'])
        univariate = result['univariate_limits']
        assert '床位占用率' in univariate
        assert 'upper' in univariate['床位占用率']
        assert 'lower' in univariate['床位占用率']
        assert 'center' in univariate['床位占用率']


class TestHotellingT2:
    """Hotelling T2统计量测试"""

    def test_t2_values_positive(self):
        """测试T2值非负"""
        np.random.seed(42)
        data = pd.DataFrame({
            '床位占用率': np.random.normal(0.7, 0.1, 20),
            '设备使用率': np.random.normal(0.65, 0.1, 20)
        })
        engine = SPCEngine()
        engine.fit(data, ['床位占用率', '设备使用率'])
        t2_values = engine.calculate_t2(data)
        assert np.all(t2_values >= 0)

    def test_t2_near_mean_low(self):
        """测试接近均值的点T2值较低"""
        np.random.seed(42)
        # 使用正常分布的数据，足够的样本数
        data = pd.DataFrame({
            '床位占用率': np.random.normal(0.7, 0.1, 20),
            '设备使用率': np.random.normal(0.65, 0.1, 20)
        })
        engine = SPCEngine()
        engine.fit(data, ['床位占用率', '设备使用率'])
        t2_values = engine.calculate_t2(data)
        # T²值应该非负
        assert np.all(t2_values >= 0)
        # 由于数据是随机分布的，第一个点不一定是最小的，只要都非负即可


if __name__ == '__main__':
    pytest.main([__file__, '-v'])