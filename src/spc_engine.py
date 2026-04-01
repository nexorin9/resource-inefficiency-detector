"""多变量SPC引擎 - Hotelling T²统计量计算"""

import numpy as np
import pandas as pd
from typing import Tuple, Dict, Any
import logging

from .logger import get_logger
logger = get_logger("resource-inefficiency-detector.src.spc_engine")


class SPCEngine:
    """统计过程控制引擎 - 多变量异常检测"""

    # 最少样本数要求
    MIN_SAMPLES = 5
    # 最少维度数要求
    MIN_DIMENSIONS = 2

    def __init__(self, sigma_multiplier: float = 3.0):
        """
        Args:
            sigma_multiplier: 控制限倍数，默认3σ
        """
        self.sigma_multiplier = sigma_multiplier
        self.mean_vector: np.ndarray = None
        self.cov_matrix: np.ndarray = None
        self.t2_upper_limit: float = None
        self.is_fitted = False
        self.columns: list = []

    def fit(self, data: pd.DataFrame, columns: list) -> 'SPCEngine':
        """拟合SPC模型

        Args:
            data: 输入数据
            columns: 用于分析的指标列名列表

        Returns:
            self
        """
        # 数据验证
        n = len(data)
        p = len(columns)

        if n < self.MIN_SAMPLES:
            logger.warning(f"样本数({n})少于最小要求({self.MIN_SAMPLES})，SPC结果可能不可靠")

        if p < self.MIN_DIMENSIONS:
            raise ValueError(f"分析维度({p})少于最小要求({self.MIN_DIMENSIONS})")

        # 检查必要的列是否存在
        missing_cols = [col for col in columns if col not in data.columns]
        if missing_cols:
            raise ValueError(f"数据中缺少必要的列: {missing_cols}")

        X = data[columns].values

        # 检查数据是否为有效数值
        if not np.all(np.isfinite(X)):
            logger.warning("数据包含非有限值，将进行清理")
            X = np.nan_to_num(X, nan=0.0, posinf=1.0, neginf=0.0)

        # 计算均值向量
        self.mean_vector = np.mean(X, axis=0)

        # 计算协方差矩阵
        try:
            self.cov_matrix = np.cov(X, rowvar=False)
        except Exception as e:
            logger.warning(f"协方差矩阵计算失败: {e}，使用对角矩阵")
            var = np.var(X, axis=0)
            self.cov_matrix = np.diag(var)

        # 检查协方差矩阵是否有效
        if not np.all(np.isfinite(self.cov_matrix)):
            logger.warning("协方差矩阵包含无效值，使用对角矩阵")
            var = np.var(X, axis=0)
            self.cov_matrix = np.diag(var)

        # 计算Hotelling T²上限
        try:
            # T²分布近似为卡方分布（当样本量足够大时）
            # 精确上限: (p(n-1)(n+1)) / (n(n-p)) * F_{p,n-p}
            from scipy import stats
            if n > p:
                f_critical = stats.f.ppf(0.99, p, n - p)
                self.t2_upper_limit = (p * (n - 1) * (n + 1)) / (n * (n - p)) * f_critical
            else:
                # 样本数不足，使用卡方近似
                chi2_critical = stats.chi2.ppf(0.99, p)
                self.t2_upper_limit = chi2_critical
                logger.warning(f"样本数({n})<=维度数({p})，使用卡方近似计算T²上限")
        except Exception as e:
            logger.warning(f"T²上限计算失败，使用默认上限: {e}")
            self.t2_upper_limit = float(p * (n - 1) / (n - p)) if n > p else float(p * 2)

        self.is_fitted = True
        self.columns = columns

        return self

    def calculate_t2(self, data: pd.DataFrame) -> np.ndarray:
        """计算每个样本的Hotelling T²统计量

        Args:
            data: 输入数据

        Returns:
            T²统计量数组
        """
        if not self.is_fitted:
            raise RuntimeError("模型未拟合，请先调用fit()方法")

        X = data[self.columns].values
        n = X.shape[0]

        # 确保数据是有效的
        if not np.all(np.isfinite(X)):
            logger.warning("输入数据包含非有限值，进行清理")
            X = np.nan_to_num(X, nan=0.0, posinf=1.0, neginf=0.0)

        # T² = (x - mean) * cov^(-1) * (x - mean)'
        diff = X - self.mean_vector

        try:
            cov_inv = np.linalg.inv(self.cov_matrix)
        except np.linalg.LinAlgError:
            # 协方差矩阵奇异，添加正则化
            logger.warning("协方差矩阵奇异，添加正则化")
            cov_inv = np.linalg.inv(self.cov_matrix + 1e-6 * np.eye(self.cov_matrix.shape[0]))

        # 向量化T²计算: 使用矩阵乘法代替Python循环
        # t2[i] = diff[i] @ cov_inv @ diff[i] = (diff @ cov_inv @ diff.T)[i,i]
        try:
            # 批量计算: diff @ cov_inv 得到 (n, p) 矩阵，再与 diff.T (p, n) 相乘得到 (n, n)
            # 取对角线元素即为每个样本的T²值
            t2_values = np.einsum('ij,jk,ik->i', diff, cov_inv, diff)
        except Exception as e:
            logger.warning(f"向量化T²计算失败，使用备选方案: {e}")
            # 备选方案：分步矩阵乘法
            diff_cov = diff @ cov_inv  # (n, p)
            t2_values = np.sum(diff_cov * diff, axis=1)  # (n,)

        return t2_values

    def detect_outliers(self, data: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
        """检测超过控制限的异常点

        Args:
            data: 输入数据

        Returns:
            (异常点索引数组, T²统计量数组)
        """
        t2_values = self.calculate_t2(data)
        outlier_mask = t2_values > self.t2_upper_limit
        outlier_indices = np.where(outlier_mask)[0]

        return outlier_indices, t2_values

    def get_control_limits(self) -> Dict[str, float]:
        """获取控制限信息"""
        return {
            't2_upper_limit': self.t2_upper_limit,
            'sigma_multiplier': self.sigma_multiplier,
            'mean_vector': self.mean_vector.tolist() if self.mean_vector is not None else None
        }


def run_spc_analysis(data: pd.DataFrame, columns: list,
                     sigma_multiplier: float = 3.0) -> Dict[str, Any]:
    """运行完整的SPC分析

    Args:
        data: 输入数据
        columns: 分析指标列表
        sigma_multiplier: 控制限倍数

    Returns:
        包含分析结果的字典
    """
    try:
        engine = SPCEngine(sigma_multiplier=sigma_multiplier)
        engine.fit(data, columns)

        outlier_indices, t2_values = engine.detect_outliers(data)

        # 计算单变量控制限
        univariate_limits = {}
        for col in columns:
            mean = data[col].mean()
            std = data[col].std()
            # 处理标准差为0的情况
            if std < 1e-10:
                std = 0.0
                upper = mean + 1.0  # 默认上限
                lower = mean - 1.0  # 默认下限
            else:
                upper = mean + sigma_multiplier * std
                lower = mean - sigma_multiplier * std
            univariate_limits[col] = {
                'upper': float(upper),
                'lower': float(lower),
                'center': float(mean)
            }

        result = {
            'outlier_count': len(outlier_indices),
            'outlier_indices': outlier_indices.tolist(),
            'outlier_ratio': len(outlier_indices) / len(data) if len(data) > 0 else 0,
            't2_values': t2_values.tolist() if isinstance(t2_values, np.ndarray) else list(t2_values),
            'control_limits': engine.get_control_limits(),
            'univariate_limits': univariate_limits
        }

    except Exception as e:
        logger.warning(f"SPC分析执行异常: {e}")
        # 返回默认结果
        result = {
            'outlier_count': 0,
            'outlier_indices': [],
            'outlier_ratio': 0,
            't2_values': [],
            'control_limits': {},
            'univariate_limits': {},
            'error': str(e)
        }

    return result
