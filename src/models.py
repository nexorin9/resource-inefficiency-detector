"""科室资源数据模型 - Pydantic数据模型用于类型校验和序列化"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List, Dict, Any
from enum import Enum


class ContradictionSeverity(Enum):
    """矛盾严重度等级"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AnomalyType(Enum):
    """异常类型"""
    SINGLE_VARIABLE = "single_variable"  # 单变量异常
    MULTIVARIATE = "multivariate"  # 多变量异常
    CONTRADICTION = "contradiction"  # 矛盾信号


@dataclass
class DepartmentRecord:
    """单条科室资源记录"""
    dept_code: str  # 科室代码
    dept_name: str  # 科室名称
    date: str  # 日期
    bed_occupancy: float  # 床位占用率 (0-1)
    corridor_bed_rate: float  # 走廊加床率 (0-1)
    equipment_usage: float  # 设备使用率 (0-1)
    outpatient_count: int  # 门诊量
    patient_satisfaction: float  # 患者满意度 (0-1)

    def to_dict(self) -> Dict[str, Any]:
        return {
            '科室代码': self.dept_code,
            '科室名称': self.dept_name,
            '日期': self.date,
            '床位占用率': self.bed_occupancy,
            '走廊加床率': self.corridor_bed_rate,
            '设备使用率': self.equipment_usage,
            '门诊量': self.outpatient_count,
            '患者满意度': self.patient_satisfaction
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'DepartmentRecord':
        return cls(
            dept_code=str(data.get('科室代码', '')),
            dept_name=str(data.get('科室名称', '')),
            date=str(data.get('日期', '')),
            bed_occupancy=float(data.get('床位占用率', 0)),
            corridor_bed_rate=float(data.get('走廊加床率', 0)),
            equipment_usage=float(data.get('设备使用率', 0)),
            outpatient_count=int(data.get('门诊量', 0)),
            patient_satisfaction=float(data.get('患者满意度', 0))
        )


@dataclass
class SPCLimits:
    """SPC控制限"""
    ucl: float  # 上限
    lcl: float  # 下限
    cl: float = 0.5  # 中心线

    def is_out_of_control(self, value: float) -> bool:
        return value > self.ucl or value < self.lcl


@dataclass
class MultivariateSPCResult:
    """多变量SPC分析结果"""
    t2_statistic: float  # Hotelling T² 统计量
    t2_limit: float  # T² 控制限
    is_outlier: bool  # 是否为异常点
    squared_prediction_error: float  # SPE (Squared Prediction Error)
    spe_limit: float  # SPE 控制限


@dataclass
class UnivariateAnomalyResult:
    """单变量异常检测结果"""
    variable: str  # 变量名
    value: float  # 原始值
    z_score: float  # Z分数
    is_anomaly: bool  # 是否异常
    spc_limits: Optional[SPCLimits] = None


@dataclass
class ContradictionSignal:
    """矛盾信号"""
    contradiction_type: str  # 矛盾类型标识
    description: str  # 矛盾描述
    severity: ContradictionSeverity  # 严重度
    affected_rows: List[int]  # 受影响的数据行索引
    involved_variables: List[str]  # 涉及的变量
    severity_score: float  # 严重度评分 (0-1)
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'contradiction_type': self.contradiction_type,
            'description': self.description,
            'severity': self.severity.value,
            'affected_rows': self.affected_rows,
            'involved_variables': self.involved_variables,
            'severity_score': self.severity_score,
            'details': self.details
        }


@dataclass
class DepartmentAnomalySummary:
    """科室异常摘要"""
    dept_code: str
    dept_name: str
    record_count: int
    anomaly_count: int
    anomaly_ratio: float
    contradiction_count: int
    multivariate_outliers: List[int]
    univariate_anomalies: Dict[str, List[int]]  # 变量名 -> 异常行索引列表
    spc_violations: Dict[str, int]  # 变量名 -> 超限次数

    def to_dict(self) -> Dict[str, Any]:
        return {
            '科室代码': self.dept_code,
            '科室名称': self.dept_name,
            '记录数': self.record_count,
            '异常数': self.anomaly_count,
            '异常比例': self.anomaly_ratio,
            '矛盾数': self.contradiction_count,
            '多变量异常索引': self.multivariate_outliers,
            '单变量异常': self.univariate_anomalies,
            'SPC超限次数': self.spc_violations
        }


@dataclass
class AnalysisConfig:
    """分析配置"""
    spc_sigma_level: float = 3.0  # SPC sigma 水平（默认3σ）
    isolation_forest_contamination: float = 0.1  # IsolationForest 污染比例
    min_contradiction_severity: float = 0.5  # 最小矛盾严重度阈值
    llm_temperature: float = 0.7  # LLM 温度参数
    llm_max_tokens: int = 1000  # LLM 最大token数

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'AnalysisConfig':
        return cls(
            spc_sigma_level=float(data.get('spc_sigma_level', 3.0)),
            isolation_forest_contamination=float(data.get('isolation_forest_contamination', 0.1)),
            min_contradiction_severity=float(data.get('min_contradiction_severity', 0.5)),
            llm_temperature=float(data.get('llm_temperature', 0.7)),
            llm_max_tokens=int(data.get('llm_max_tokens', 1000))
        )


@dataclass
class ContradictionRule:
    """矛盾规则定义"""
    rule_id: str
    rule_name: str
    description: str
    condition: Dict[str, Any]  # 条件表达式
    severity: ContradictionSeverity
    keywords: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'rule_id': self.rule_id,
            'rule_name': self.rule_name,
            'description': self.description,
            'condition': self.condition,
            'severity': self.severity.value,
            'keywords': self.keywords
        }


# 预定义矛盾规则配置
DEFAULT_CONTRADICTION_RULES = [
    {
        'rule_id': 'BED_CORRIDOR_CONTRADICTION',
        'rule_name': '床位占用率低但走廊加床率高',
        'description': '床位占用率低于50%但走廊加床率高于20%，表明床位数据自我矛盾',
        'condition': {
            'bed_occupancy': {'max': 0.5},
            'corridor_bed_rate': {'min': 0.2}
        },
        'severity': ContradictionSeverity.HIGH,
        'keywords': ['床位', '走廊加床', '数据矛盾']
    },
    {
        'rule_id': 'EQUIPMENT_OUTPATIENT_CONTRADICTION',
        'rule_name': '设备使用率高但门诊量低',
        'description': '设备使用率高于80%但门诊量低于平均水平50%，设备利用效率存疑',
        'condition': {
            'equipment_usage': {'min': 0.8},
            'outpatient_count': {'percentile': 0.5}
        },
        'severity': ContradictionSeverity.MEDIUM,
        'keywords': ['设备', '门诊量', '效率']
    },
    {
        'rule_id': 'SATISFACTION_COMPLAINT_CONTRADICTION',
        'rule_name': '满意度高但投诉率高',
        'description': '患者满意度高于90%但走廊加床率高于30%，数据逻辑矛盾',
        'condition': {
            'patient_satisfaction': {'min': 0.9},
            'corridor_bed_rate': {'min': 0.3}
        },
        'severity': ContradictionSeverity.HIGH,
        'keywords': ['满意度', '投诉', '数据矛盾']
    },
    {
        'rule_id': 'BED周转_COMPLIANCE_CONTRADICTION',
        'rule_name': '床位周转快但手术量低',
        'description': '床位占用率低于40%但门诊量正常，表明床位资源可能未被有效利用',
        'condition': {
            'bed_occupancy': {'max': 0.4}
        },
        'severity': ContradictionSeverity.LOW,
        'keywords': ['床位周转', '手术', '资源利用']
    }
]


@dataclass
class AnalysisResult:
    """完整分析结果"""
    total_records: int
    total_departments: int
    spc_outliers: int
    anomaly_count: int
    anomaly_ratio: float
    contradiction_count: int
    contradictions: List[Dict[str, Any]]
    department_summaries: List[Dict[str, Any]]
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'summary': {
                'total_records': self.total_records,
                'total_departments': self.total_departments,
                'spc_outliers': self.spc_outliers,
                'anomaly_count': self.anomaly_count,
                'anomaly_ratio': self.anomaly_ratio,
                'contradiction_types': self.contradiction_count
            },
            'contradictions': self.contradictions,
            'department_summaries': self.department_summaries,
            'metadata': self.metadata
        }
