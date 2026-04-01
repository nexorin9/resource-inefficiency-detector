"""数据加载模块 - 支持从HIS导出的科室资源数据"""

import pandas as pd
import numpy as np
from pathlib import Path
from typing import Optional, Dict, Any, List
import logging

from .graceful_degradation import (
    DataFileError, DataValidationError, validate_data_file,
    validate_dataframe_schema, GracefulDegradation
)

from .logger import get_logger
logger = get_logger("resource-inefficiency-detector.src.data_loader")


class BaseLoader:
    """数据加载器基类"""

    def __init__(self, file_path: str):
        self.file_path = Path(file_path)
        self._validate_file()

    def _validate_file(self):
        """验证文件是否有效"""
        is_valid, error_msg = validate_data_file(str(self.file_path))
        if not is_valid:
            raise DataFileError(error_msg, file_path=str(self.file_path))

    def load(self) -> pd.DataFrame:
        """加载数据，子类实现"""
        raise NotImplementedError

    def normalize_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """根据字段映射标准化列名"""
        field_mapping = get_field_mapping()
        rename_dict = {}

        for standard_name, aliases in field_mapping.items():
            for alias in aliases:
                if alias in df.columns and standard_name not in df.columns:
                    rename_dict[alias] = standard_name
                    break

        if rename_dict:
            df = df.rename(columns=rename_dict)

        return df

    def validate_data(self, df: pd.DataFrame) -> bool:
        """验证数据字段"""
        required_fields = [
            '科室代码', '科室名称', '日期',
            '床位占用率', '走廊加床率', '设备使用率',
            '门诊量', '患者满意度'
        ]
        is_valid, missing = validate_dataframe_schema(df, required_fields)
        if not is_valid:
            raise DataValidationError(
                f"缺少必需字段: {missing}",
                missing_fields=missing,
                invalid_records=len(df)
            )
        return True

    def validate_data_types(self, df: pd.DataFrame) -> pd.DataFrame:
        """验证并转换数据类型"""
        # 数值字段
        numeric_fields = ['床位占用率', '走廊加床率', '设备使用率', '患者满意度']
        for field in numeric_fields:
            if field in df.columns:
                df[field] = pd.to_numeric(df[field], errors='coerce')
                # 将超出0-1范围的比率字段限制在合理范围
                if field in ['床位占用率', '走廊加床率', '设备使用率', '患者满意度']:
                    df[field] = df[field].clip(0, 1)

        # 整数字段
        int_fields = ['门诊量']
        for field in int_fields:
            if field in df.columns:
                df[field] = pd.to_numeric(df[field], errors='coerce').fillna(0).astype(int)

        # 字符串字段
        str_fields = ['科室代码', '科室名称', '日期']
        for field in str_fields:
            if field in df.columns:
                df[field] = df[field].astype(str).replace('nan', '')

        return df

    def handle_missing(self, df: pd.DataFrame) -> pd.DataFrame:
        """处理缺失值"""
        # 数值字段用中位数填充
        numeric_fields = ['床位占用率', '走廊加床率', '设备使用率', '门诊量', '患者满意度']
        for field in numeric_fields:
            if field in df.columns:
                median_val = df[field].median()
                if pd.isna(median_val):
                    median_val = 0
                df[field] = df[field].fillna(median_val)

        # 字符串字段用空字符串填充
        str_fields = ['科室代码', '科室名称', '日期']
        for field in str_fields:
            if field in df.columns:
                df[field] = df[field].fillna('')

        return df


class CSVLoader(BaseLoader):
    """CSV数据加载器"""

    # 支持的编码格式列表
    ENCODINGS = ['utf-8', 'gbk', 'gb2312', 'gb18030', 'latin1']

    def __init__(self, file_path: str, encoding: str = 'utf-8'):
        super().__init__(file_path)
        self.encoding = encoding

    def load(self) -> pd.DataFrame:
        """加载CSV数据，自动尝试多种编码"""
        df = None
        last_error = None

        # 首先尝试用户指定的编码
        encodings_to_try = [self.encoding] + [e for e in self.ENCODINGS if e != self.encoding]

        for enc in encodings_to_try:
            try:
                df = pd.read_csv(self.file_path, encoding=enc)
                logger.info(f"成功使用编码 {enc} 读取文件")
                break
            except UnicodeDecodeError as e:
                last_error = e
                logger.warning(f"编码 {enc} 读取失败，尝试其他编码: {e}")
                continue
            except Exception as e:
                last_error = e
                logger.error(f"读取CSV文件失败: {e}")
                raise DataFileError(f"读取CSV文件失败: {e}", file_path=str(self.file_path))

        if df is None:
            raise DataFileError(
                f"无法使用支持的编码读取文件: {last_error}",
                file_path=str(self.file_path)
            )

        try:
            df = self.normalize_columns(df)
            df = self.validate_data_types(df)
            df = self.handle_missing(df)
            self.validate_data(df)
        except DataValidationError:
            raise
        except Exception as e:
            raise DataValidationError(f"数据处理失败: {e}")

        return df


class ExcelLoader(BaseLoader):
    """Excel数据加载器"""

    def load(self, sheet_name: Optional[str] = 0) -> pd.DataFrame:
        try:
            df = pd.read_excel(self.file_path, sheet_name=sheet_name)
        except Exception as e:
            logger.error(f"读取Excel文件失败: {e}")
            raise DataFileError(f"读取Excel文件失败: {e}", file_path=str(self.file_path))

        try:
            df = self.normalize_columns(df)
            df = self.validate_data_types(df)
            df = self.handle_missing(df)
            self.validate_data(df)
        except DataValidationError:
            raise
        except Exception as e:
            raise DataValidationError(f"数据处理失败: {e}")

        return df


def load_data(file_path: str, file_type: Optional[str] = None, **kwargs) -> pd.DataFrame:
    """统一数据加载接口

    Args:
        file_path: 数据文件路径
        file_type: 文件类型，可选 'csv' 或 'excel'，若不指定则根据扩展名推断
        **kwargs: 传递给具体加载器的额外参数（如 encoding for CSV）

    Returns:
        DataFrame: 加载的数据
    """
    path = Path(file_path)

    if file_type is None:
        suffix = path.suffix.lower()
        if suffix == '.csv':
            file_type = 'csv'
        elif suffix in ['.xlsx', '.xls']:
            file_type = 'excel'
        else:
            raise ValueError(f"不支持的文件类型: {suffix}")

    if file_type == 'csv':
        loader = CSVLoader(file_path, **kwargs)
    elif file_type == 'excel':
        loader = ExcelLoader(file_path)
    else:
        raise ValueError(f"不支持的文件类型: {file_type}")

    df = loader.load()
    return df


def get_field_mapping() -> Dict[str, List[str]]:
    """获取字段映射配置（支持HIS系统导出的不同字段名）

    Returns:
        Dict[str, List[str]]: 标准字段名到可能别名的映射
    """
    return {
        '科室代码': ['科室代码', 'dept_code', 'deptId', 'department_code'],
        '科室名称': ['科室名称', 'dept_name', 'deptName', 'department_name'],
        '日期': ['日期', 'date', 'report_date', 'record_date'],
        '床位占用率': ['床位占用率', 'bed_occupancy', 'bedOccupancy', 'bed_occ_rate'],
        '走廊加床率': ['走廊加床率', 'corridor_bed_rate', 'corridorBedRate', 'corridor_add_bed_rate'],
        '设备使用率': ['设备使用率', 'equipment_usage', 'equipmentUsage', 'equip_usage_rate'],
        '门诊量': ['门诊量', 'outpatient_count', 'outpatientCount', 'outpatient_volume'],
        '患者满意度': ['患者满意度', 'patient_satisfaction', 'patientSatisfaction', 'satisfaction_rate']
    }
