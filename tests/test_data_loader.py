"""数据加载器测试"""

import pytest
import pandas as pd
import numpy as np
from pathlib import Path
import sys

# 添加项目根目录到路径以支持src包导入
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.data_loader import CSVLoader, ExcelLoader, load_data, get_field_mapping
from src.graceful_degradation import DataFileError, DataValidationError


class TestGetFieldMapping:
    """字段映射测试"""

    def test_get_field_mapping_returns_dict(self):
        """测试返回字典"""
        mapping = get_field_mapping()
        assert isinstance(mapping, dict)

    def test_get_field_mapping_has_required_fields(self):
        """测试包含必需字段"""
        mapping = get_field_mapping()
        required_fields = ['科室代码', '科室名称', '日期', '床位占用率', '走廊加床率', '设备使用率', '门诊量', '患者满意度']
        for field in required_fields:
            assert field in mapping


class TestCSVLoader:
    """CSV加载器测试"""

    @pytest.fixture
    def sample_csv_file(self, tmp_path):
        """创建临时CSV测试文件"""
        csv_path = tmp_path / "test_data.csv"
        data = pd.DataFrame({
            '科室代码': ['D001', 'D001', 'D002'],
            '科室名称': ['心内科', '心内科', '呼吸科'],
            '日期': ['2026-03-01', '2026-03-02', '2026-03-01'],
            '床位占用率': [0.75, 0.68, 0.82],
            '走廊加床率': [0.15, 0.10, 0.05],
            '设备使用率': [0.70, 0.65, 0.90],
            '门诊量': [120, 115, 80],
            '患者满意度': [0.85, 0.78, 0.92]
        })
        data.to_csv(csv_path, index=False)
        return csv_path

    def test_load_csv_success(self, sample_csv_file):
        """测试成功加载CSV"""
        loader = CSVLoader(str(sample_csv_file))
        df = loader.load()
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 3
        assert '科室代码' in df.columns
        assert '床位占用率' in df.columns

    def test_load_csv_with_missing_values(self, tmp_path):
        """测试加载包含缺失值的数据"""
        csv_path = tmp_path / "test_missing.csv"
        data = pd.DataFrame({
            '科室代码': ['D001', 'D002', 'D003'],
            '科室名称': ['心内科', '呼吸科', '消化科'],
            '日期': ['2026-03-01', '2026-03-02', '2026-03-03'],
            '床位占用率': [0.75, None, 0.82],
            '走廊加床率': [0.15, 0.10, None],
            '设备使用率': [0.70, 0.65, 0.90],
            '门诊量': [120, 115, None],
            '患者满意度': [0.85, 0.78, 0.92]
        })
        data.to_csv(csv_path, index=False)

        loader = CSVLoader(str(csv_path))
        df = loader.load()

        # 验证缺失值被处理（数值字段用中位数填充）
        assert df['床位占用率'].isna().sum() == 0
        assert df['门诊量'].isna().sum() == 0

    def test_load_csv_nonexistent_file(self):
        """测试加载不存在的文件"""
        with pytest.raises(DataFileError):
            CSVLoader("nonexistent_file.csv")

    def test_normalize_columns(self, sample_csv_file):
        """测试列名标准化"""
        loader = CSVLoader(str(sample_csv_file))
        df = loader.load()
        assert '科室代码' in df.columns


class TestLoadData:
    """统一加载接口测试"""

    @pytest.fixture
    def csv_file(self, tmp_path):
        """创建临时CSV文件"""
        csv_path = tmp_path / "test.csv"
        data = pd.DataFrame({
            '科室代码': ['D001'],
            '科室名称': ['测试科'],
            '日期': ['2026-03-01'],
            '床位占用率': [0.75],
            '走廊加床率': [0.15],
            '设备使用率': [0.70],
            '门诊量': [120],
            '患者满意度': [0.85]
        })
        data.to_csv(csv_path, index=False)
        return csv_path

    def test_load_data_auto_detect_csv(self, csv_file):
        """测试自动检测CSV类型"""
        df = load_data(str(csv_file))
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 1

    def test_load_data_explicit_csv_type(self, csv_file):
        """测试显式指定CSV类型"""
        df = load_data(str(csv_file), file_type='csv')
        assert isinstance(df, pd.DataFrame)

    def test_load_data_unsupported_type(self, tmp_path):
        """测试不支持的文件类型"""
        txt_path = tmp_path / "test.txt"
        txt_path.write_text("dummy content")
        with pytest.raises(ValueError, match="不支持的文件类型"):
            load_data(str(txt_path))


class TestDataValidation:
    """数据验证测试"""

    def test_validate_data_types_conversion(self, tmp_path):
        """测试数据类型转换"""
        csv_path = tmp_path / "test_types.csv"
        # 字符串形式的数值
        data = pd.DataFrame({
            '科室代码': ['D001'],
            '科室名称': ['测试科'],
            '日期': ['2026-03-01'],
            '床位占用率': ['0.75'],  # 字符串
            '走廊加床率': ['0.15'],
            '设备使用率': ['0.70'],
            '门诊量': ['120'],  # 字符串
            '患者满意度': ['0.85']
        })
        data.to_csv(csv_path, index=False)

        loader = CSVLoader(str(csv_path))
        df = loader.load()

        # 验证数值类型
        assert pd.api.types.is_numeric_dtype(df['床位占用率'])
        assert pd.api.types.is_numeric_dtype(df['门诊量'])

    def test_handle_missing_values(self, tmp_path):
        """测试缺失值处理"""
        csv_path = tmp_path / "test_missing.csv"
        data = pd.DataFrame({
            '科室代码': ['D001', 'D002'],
            '科室名称': ['科1', '科2'],
            '日期': ['2026-03-01', '2026-03-02'],
            '床位占用率': [0.75, np.nan],
            '走廊加床率': [0.15, 0.10],
            '设备使用率': [0.70, 0.65],
            '门诊量': [120, np.nan],
            '患者满意度': [0.85, 0.78]
        })
        data.to_csv(csv_path, index=False)

        loader = CSVLoader(str(csv_path))
        df = loader.load()

        # 验证缺失值被填充
        assert df['床位占用率'].isna().sum() == 0
        assert df['门诊量'].isna().sum() == 0


if __name__ == '__main__':
    pytest.main([__file__, '-v'])