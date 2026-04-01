"""异常检测引擎 - 基于IsolationForest的多变量异常检测"""

import numpy as np
import pandas as pd
from typing import List, Dict, Any, Tuple, Optional
from sklearn.ensemble import IsolationForest
import logging

from .logger import get_logger
logger = get_logger("resource-inefficiency-detector.src.anomaly_engine")


class AnomalyEngine:
    """异常检测引擎"""

    # 矛盾规则配置 - 使用实际存在的数据字段
    # 每条规则包含: name, description, severity, involved_variables, vectorized_condition
    # vectorized_condition 是 (data: pd.DataFrame) -> np.ndarray 的函数，返回布尔数组
    CONTRADICTION_RULES = [
        {
            'name': '低床位占用_高走廊加床',
            'description': '正规床位占用率低但走廊加床率高，存在资源错配',
            'severity': 'high',
            'involved_variables': ['床位占用率', '走廊加床率'],
            'vectorized_condition': lambda df: (df['床位占用率'] < 0.5) & (df['走廊加床率'] > 0.2)
        },
        {
            'name': '高设备使用_低门诊',
            'description': '设备使用率高但门诊量低，设备利用效率低',
            'severity': 'medium',
            'involved_variables': ['设备使用率', '门诊量'],
            'vectorized_condition': lambda df: (df['设备使用率'] > 0.8) & (df['门诊量'] < 100)
        },
        {
            'name': '高满意度_高走廊加床',
            'description': '患者满意度高但走廊加床率高，服务质量数据矛盾',
            'severity': 'high',
            'involved_variables': ['患者满意度', '走廊加床率'],
            'vectorized_condition': lambda df: (df['患者满意度'] > 0.9) & (df['走廊加床率'] > 0.25)
        },
        {
            'name': '低床位占用_低满意度',
            'description': '床位占用率低且患者满意度低，资源与服务双重问题',
            'severity': 'medium',
            'involved_variables': ['床位占用率', '患者满意度'],
            'vectorized_condition': lambda df: (df['床位占用率'] < 0.5) & (df['患者满意度'] < 0.7)
        },
        {
            'name': '高床位占用_低满意度',
            'description': '床位占用率高但患者满意度低，可能存在服务瓶颈',
            'severity': 'high',
            'involved_variables': ['床位占用率', '患者满意度'],
            'vectorized_condition': lambda df: (df['床位占用率'] > 0.85) & (df['患者满意度'] < 0.7)
        },
        {
            'name': '高设备使用_低满意度',
            'description': '设备使用率高但患者满意度低，设备与服务不匹配',
            'severity': 'medium',
            'involved_variables': ['设备使用率', '患者满意度'],
            'vectorized_condition': lambda df: (df['设备使用率'] > 0.85) & (df['患者满意度'] < 0.7)
        }
    ]

    def __init__(self, contamination: float = 0.1, random_state: int = 42):
        """
        Args:
            contamination: 异常比例估计，默认10%
            random_state: 随机种子
        """
        self.contamination = contamination
        self.random_state = random_state
        self.model: Optional[IsolationForest] = None
        self.columns: List[str] = []

    def fit(self, data: pd.DataFrame, columns: List[str]) -> 'AnomalyEngine':
        """训练异常检测模型

        Args:
            data: 输入数据
            columns: 分析指标列名列表

        Returns:
            self
        """
        self.columns = columns

        # 数据验证
        if data is None or len(data) == 0:
            raise ValueError("输入数据为空")

        # 检查必要的列是否存在
        missing_cols = [col for col in columns if col not in data.columns]
        if missing_cols:
            raise ValueError(f"数据中缺少必要的列: {missing_cols}")

        X = data[columns].values

        # 检查数据是否为有效数值
        if not np.all(np.isfinite(X)):
            logger.warning("数据包含非有限值，进行清理")
            X = np.nan_to_num(X, nan=0.0, posinf=1.0, neginf=0.0)

        # 检查样本数是否足够
        if len(X) < 10:
            logger.warning(f"样本数({len(X)})较少，异常检测结果可能不可靠")

        try:
            self.model = IsolationForest(
                contamination=self.contamination,
                random_state=self.random_state,
                n_estimators=100
            )
            self.model.fit(X)
        except Exception as e:
            logger.error(f"IsolationForest训练失败: {e}")
            raise

        return self

    def predict(self, data: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
        """预测异常

        Args:
            data: 输入数据

        Returns:
            (预测标签数组, 异常分数数组)
            标签: -1 表示异常, 1 表示正常
            分数: 越负表示越异常
        """
        if self.model is None:
            raise RuntimeError("模型未训练，请先调用fit()方法")

        X = data[self.columns].values

        # 确保数据是有效的
        if not np.all(np.isfinite(X)):
            logger.warning("输入数据包含非有限值，进行清理")
            X = np.nan_to_num(X, nan=0.0, posinf=1.0, neginf=0.0)

        try:
            labels = self.model.predict(X)
            scores = self.model.decision_function(X)
        except Exception as e:
            logger.error(f"异常预测失败: {e}")
            # 返回全正常的预测
            labels = np.ones(len(X), dtype=int)
            scores = np.zeros(len(X), dtype=float)

        return labels, scores

    def detect_single_anomalies(self, data: pd.DataFrame,
                                 univariate_limits: Dict[str, Dict]) -> Dict[str, List[int]]:
        """单指标异常检测

        Args:
            data: 输入数据
            univariate_limits: 单变量控制限字典

        Returns:
            每指标的异常行索引字典
        """
        anomalies = {}

        for col, limits in univariate_limits.items():
            if col not in data.columns:
                continue

            upper = limits.get('upper', limits.get('ucl', 1.0))
            lower = limits.get('lower', limits.get('lcl', 0.0))

            # 超过上限或低于下限的都是异常
            mask = (data[col] > upper) | (data[col] < lower)
            anomaly_indices = data[mask].index.tolist()

            if anomaly_indices:
                anomalies[col] = anomaly_indices

        return anomalies

    def detect_contradictions(self, data: pd.DataFrame,
                             custom_rules: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
        """检测多指标矛盾模式（向量化实现）

        Args:
            data: 输入数据
            custom_rules: 可选的的自定义规则列表

        Returns:
            矛盾信号列表
        """
        contradictions = []
        rules = custom_rules if custom_rules is not None else self.CONTRADICTION_RULES

        # 过滤出数据中存在的列对应的规则
        available_columns = set(data.columns)
        valid_rules = []
        for rule in rules:
            rule_vars = rule.get('involved_variables', [])
            if all(var in available_columns for var in rule_vars):
                valid_rules.append(rule)

        for rule in valid_rules:
            try:
                # 使用向量化条件函数代替 apply(axis=1)
                condition_func = rule.get('vectorized_condition')
                if condition_func is None:
                    continue

                mask = condition_func(data)
                indices = data[mask].index.tolist()

                if indices:
                    # 计算涉及的变量的具体值
                    involved_data = {}
                    for var in rule.get('involved_variables', []):
                        if var in data.columns:
                            involved_data[var] = data.loc[mask, var].tolist()

                    contradictions.append({
                        'rule_name': rule['name'],
                        'severity': rule['severity'],
                        'description': rule['description'],
                        'affected_rows': indices,
                        'count': len(indices),
                        'involved_variables': rule.get('involved_variables', []),
                        'sample_values': involved_data
                    })
            except Exception as e:
                # 规则评估出错时跳过该规则
                logger.warning(f"规则 {rule.get('name', 'unknown')} 评估失败: {e}")
                continue

        return contradictions

    def run_full_detection(self, data: pd.DataFrame,
                          univariate_limits: Dict[str, Dict]) -> Dict[str, Any]:
        """运行完整异常检测

        Args:
            data: 输入数据
            univariate_limits: 单变量控制限

        Returns:
            完整检测结果
        """
        try:
            labels, scores = self.predict(data)
            anomaly_mask = labels == -1
        except Exception as e:
            logger.error(f"异常预测失败: {e}")
            labels = np.ones(len(data), dtype=int)
            scores = np.zeros(len(data), dtype=float)
            anomaly_mask = labels == -1

        try:
            single_anomalies = self.detect_single_anomalies(data, univariate_limits)
        except Exception as e:
            logger.warning(f"单指标异常检测失败: {e}")
            single_anomalies = {}

        try:
            contradictions = self.detect_contradictions(data)
        except Exception as e:
            logger.warning(f"矛盾检测失败: {e}")
            contradictions = []

        # 确保数据长度一致
        total = len(data) if data is not None else 0
        anomaly_count = int(anomaly_mask.sum())

        result = {
            'total_samples': total,
            'anomaly_count': anomaly_count,
            'anomaly_ratio': float(anomaly_count / total) if total > 0 else 0.0,
            'anomaly_indices': np.where(anomaly_mask)[0].tolist() if total > 0 else [],
            'anomaly_scores': scores.tolist() if isinstance(scores, np.ndarray) else list(scores),
            'single_anomalies': single_anomalies,
            'contradictions': contradictions
        }

        return result

    def get_available_contradiction_rules(self) -> List[Dict[str, Any]]:
        """获取当前可用的矛盾规则列表"""
        return [rule['name'] for rule in self.CONTRADICTION_RULES]
