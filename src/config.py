"""配置管理模块 - 统一管理API Key、SPC阈值、矛盾规则配置"""

import os
import json
from pathlib import Path
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field

import yaml
from dotenv import load_dotenv

from .contradiction_rules import (
    RuleMatcher, ContradictionRule, Condition, RuleType,
    ContradictionSeverity, load_rules_from_config
)


# 全局配置实例
_config: Optional['AppConfig'] = None


@dataclass
class SPCConfig:
    """SPC引擎配置"""
    # 控制图倍数（默认3σ）
    control_limit_multiplier: float = 3.0
    # 单变量异常阈值
    univariate_threshold: float = 0.05
    # 多变量T²阈值
    t2_threshold: float = 0.1
    # 最小样本数
    min_samples: int = 10
    # 分析列（按顺序）
    analysis_columns: List[str] = field(default_factory=lambda: [
        '床位占用率', '走廊加床率', '设备使用率', '门诊量', '患者满意度'
    ])
    # 每列的合理范围 [min, max]
    valid_ranges: Dict[str, List[float]] = field(default_factory=lambda: {
        '床位占用率': [0.0, 1.0],
        '走廊加床率': [0.0, 0.5],
        '设备使用率': [0.0, 1.0],
        '门诊量': [0.0, 10000.0],
        '患者满意度': [0.0, 1.0]
    })

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SPCConfig':
        """从字典创建配置"""
        return cls(
            control_limit_multiplier=data.get('control_limit_multiplier', 3.0),
            univariate_threshold=data.get('univariate_threshold', 0.05),
            t2_threshold=data.get('t2_threshold', 0.1),
            min_samples=data.get('min_samples', 10),
            analysis_columns=data.get('analysis_columns', cls().analysis_columns),
            valid_ranges=data.get('valid_ranges', cls().valid_ranges)
        )

    def to_dict(self) -> Dict[str, Any]:
        """导出为字典"""
        return {
            'control_limit_multiplier': self.control_limit_multiplier,
            'univariate_threshold': self.univariate_threshold,
            't2_threshold': self.t2_threshold,
            'min_samples': self.min_samples,
            'analysis_columns': self.analysis_columns,
            'valid_ranges': self.valid_ranges
        }


@dataclass
class LLMConfig:
    """LLM配置"""
    # API Provider: openai 或 anthropic
    provider: str = "openai"
    # API Key
    api_key: Optional[str] = None
    # API Base URL（代理或企业部署）
    api_base: Optional[str] = None
    # 模型名称
    model: str = "gpt-4"
    # Temperature参数
    temperature: float = 0.3
    # 最大Token数
    max_tokens: int = 2000
    # 启用LLM
    enabled: bool = True

    def to_dict(self) -> Dict[str, Any]:
        """导出为字典"""
        return {
            'provider': self.provider,
            'api_key': '***' if self.api_key else None,
            'api_base': self.api_base,
            'model': self.model,
            'temperature': self.temperature,
            'max_tokens': self.max_tokens,
            'enabled': self.enabled
        }


@dataclass
class OutputConfig:
    """输出配置"""
    # 默认输出目录
    output_dir: str = "output"
    # 默认JSON输出
    default_json_output: str = "analysis_result.json"
    # 默认HTML输出
    default_html_output: str = "report.html"
    # 日志目录
    log_dir: str = "logs"
    # 日志级别
    log_level: str = "INFO"

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'OutputConfig':
        return cls(
            output_dir=data.get('output_dir', 'output'),
            default_json_output=data.get('default_json_output', 'analysis_result.json'),
            default_html_output=data.get('default_html_output', 'report.html'),
            log_dir=data.get('log_dir', 'logs'),
            log_level=data.get('log_level', 'INFO')
        )


@dataclass
class AppConfig:
    """应用全局配置"""
    spc: SPCConfig = field(default_factory=SPCConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    # 矛盾规则匹配器
    rule_matcher: Optional[RuleMatcher] = None
    # 规则配置文件路径
    rules_config_path: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'AppConfig':
        """从字典创建配置"""
        return cls(
            spc=SPCConfig.from_dict(data.get('spc', {})),
            llm=LLMConfig.from_dict(data.get('llm', {})),
            output=OutputConfig.from_dict(data.get('output', {}))
        )

    def to_dict(self) -> Dict[str, Any]:
        """导出为字典"""
        return {
            'spc': self.spc.to_dict(),
            'llm': self.llm.to_dict(),
            'output': self.output.to_dict()
        }


def load_env_config() -> Dict[str, Optional[str]]:
    """从 .env 文件加载环境变量

    Returns:
        包含 API Key 等配置的字典
    """
    # 查找 .env 文件
    env_paths = [
        Path.cwd() / '.env',
        Path(__file__).parent.parent / '.env',
        Path.cwd() / 'resource-inefficiency-detector' / '.env'
    ]

    for env_path in env_paths:
        if env_path.exists():
            load_dotenv(env_path)
            break

    return {
        'openai_api_key': os.getenv('OPENAI_API_KEY'),
        'anthropic_api_key': os.getenv('ANTHROPIC_API_KEY'),
        'openai_api_base': os.getenv('OPENAI_API_BASE')
    }


def load_yaml_config(config_path: str) -> Dict[str, Any]:
    """加载 YAML 配置文件

    Args:
        config_path: 配置文件路径

    Returns:
        配置字典
    """
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    with open(path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f) or {}


def load_json_config(config_path: str) -> Dict[str, Any]:
    """加载 JSON 配置文件

    Args:
        config_path: 配置文件路径

    Returns:
        配置字典
    """
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")

    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def save_yaml_config(config: Dict[str, Any], config_path: str):
    """保存配置为 YAML 文件

    Args:
        config: 配置字典
        config_path: 配置文件路径
    """
    path = Path(config_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with open(path, 'w', encoding='utf-8') as f:
        yaml.dump(config, f, allow_unicode=True, default_flow_style=False)


def get_config(
    config_file: Optional[str] = None,
    spc_config_file: Optional[str] = None,
    rules_config_file: Optional[str] = None
) -> AppConfig:
    """获取全局配置实例

    Args:
        config_file: 主配置文件路径（YAML/JSON）
        spc_config_file: SPC配置文件路径
        rules_config_file: 矛盾规则配置文件路径

    Returns:
        应用配置实例
    """
    global _config

    if _config is not None and config_file is None:
        return _config

    # 加载环境变量
    env_config = load_env_config()

    # 初始化配置
    config = AppConfig()

    # 设置 LLM 配置
    config.llm.api_key = env_config.get('openai_api_key') or env_config.get('anthropic_api_key')
    config.llm.api_base = env_config.get('openai_api_base')

    # 加载 SPC 配置
    if spc_config_file:
        try:
            spc_data = load_yaml_config(spc_config_file)
            config.spc = SPCConfig.from_dict(spc_data)
        except Exception as e:
            print(f"警告: 加载SPC配置失败: {e}，使用默认配置")

    # 加载矛盾规则配置
    if rules_config_file:
        try:
            rules_data = load_yaml_config(rules_config_file)
            rules = load_rules_from_config(rules_data)
            config.rule_matcher = RuleMatcher(rules)
            config.rules_config_path = rules_config_file
        except Exception as e:
            print(f"警告: 加载矛盾规则配置失败: {e}，使用默认规则")
            config.rule_matcher = RuleMatcher()

    # 加载主配置文件（会覆盖上述配置）
    if config_file:
        try:
            config_path = Path(config_file)
            if config_path.suffix in ['.yaml', '.yml']:
                file_config = load_yaml_config(config_file)
            else:
                file_config = load_json_config(config_file)

            # 合并配置
            if 'spc' in file_config:
                config.spc = SPCConfig.from_dict(file_config['spc'])
            if 'llm' in file_config:
                llm_data = file_config['llm']
                if 'api_key' not in llm_data or llm_data['api_key'] is None:
                    llm_data['api_key'] = config.llm.api_key
                config.llm = LLMConfig.from_dict(llm_data)
            if 'output' in file_config:
                config.output = OutputConfig.from_dict(file_config['output'])
        except Exception as e:
            print(f"警告: 加载主配置文件失败: {e}")

    _config = config
    return config


def reset_config():
    """重置全局配置（用于测试）"""
    global _config
    _config = None


def create_default_spc_config() -> Dict[str, Any]:
    """创建默认 SPC 配置字典"""
    return {
        'control_limit_multiplier': 3.0,
        'univariate_threshold': 0.05,
        't2_threshold': 0.1,
        'min_samples': 10,
        'analysis_columns': [
            '床位占用率',
            '走廊加床率',
            '设备使用率',
            '门诊量',
            '患者满意度'
        ],
        'valid_ranges': {
            '床位占用率': [0.0, 1.0],
            '走廊加床率': [0.0, 0.5],
            '设备使用率': [0.0, 1.0],
            '门诊量': [0.0, 10000.0],
            '患者满意度': [0.0, 1.0]
        }
    }


def create_default_rules_config() -> Dict[str, Any]:
    """创建默认矛盾规则配置字典"""
    return {
        'rules': [
            {
                'rule_id': 'BED_CORRIDOR_01',
                'rule_name': '正规床位空置但走廊加床严重',
                'description': '正规床位占用率低于50%但走廊加床率高于20%，存在资源错配',
                'rule_type': 'comparison',
                'conditions': [
                    {'variable': '床位占用率', 'operator': '<', 'value': 0.5},
                    {'variable': '走廊加床率', 'operator': '>', 'value': 0.2}
                ],
                'severity': 'high',
                'keywords': ['床位', '走廊加床', '资源错配'],
                'category': 'bed'
            },
            {
                'rule_id': 'BED_UTIL_01',
                'rule_name': '床位占用率与门诊量不匹配',
                'description': '床位占用率低于40%但门诊量高于平均水平，床位资源未有效利用',
                'rule_type': 'comparison',
                'conditions': [
                    {'variable': '床位占用率', 'operator': '<', 'value': 0.4}
                ],
                'severity': 'medium',
                'keywords': ['床位', '门诊量', '资源利用'],
                'category': 'bed'
            },
            {
                'rule_id': 'EQUIP_OUTPATIENT_01',
                'rule_name': '设备高使用率低门诊量',
                'description': '设备使用率高于80%但门诊量低于平均水平50%，设备利用效率存疑',
                'rule_type': 'comparison',
                'conditions': [
                    {'variable': '设备使用率', 'operator': '>', 'value': 0.8},
                    {'variable': '门诊量', 'operator': 'percentile_below', 'value': 0.5}
                ],
                'severity': 'medium',
                'keywords': ['设备', '门诊量', '效率'],
                'category': 'equipment'
            },
            {
                'rule_id': 'SATISFACTION_CORRIDOR_01',
                'rule_name': '高满意度与高走廊加床矛盾',
                'description': '患者满意度高于90%但走廊加床率高于30%，数据逻辑矛盾',
                'rule_type': 'comparison',
                'conditions': [
                    {'variable': '患者满意度', 'operator': '>', 'value': 0.9},
                    {'variable': '走廊加床率', 'operator': '>', 'value': 0.3}
                ],
                'severity': 'high',
                'keywords': ['满意度', '走廊加床', '数据矛盾'],
                'category': 'satisfaction'
            },
            {
                'rule_id': 'SATISFACTION_BED_01',
                'rule_name': '低床位占用低满意度',
                'description': '床位占用率低且患者满意度低，资源与服务双重问题',
                'rule_type': 'comparison',
                'conditions': [
                    {'variable': '床位占用率', 'operator': '<', 'value': 0.5},
                    {'variable': '患者满意度', 'operator': '<', 'value': 0.7}
                ],
                'severity': 'medium',
                'keywords': ['床位', '满意度', '双重问题'],
                'category': 'satisfaction'
            },
            {
                'rule_id': 'SATISFACTION_BED_02',
                'rule_name': '高床位占用低满意度',
                'description': '床位占用率高(>85%)但患者满意度低(<70%)，可能存在服务瓶颈',
                'rule_type': 'comparison',
                'conditions': [
                    {'variable': '床位占用率', 'operator': '>', 'value': 0.85},
                    {'variable': '患者满意度', 'operator': '<', 'value': 0.7}
                ],
                'severity': 'high',
                'keywords': ['床位', '满意度', '服务瓶颈'],
                'category': 'satisfaction'
            },
            {
                'rule_id': 'EQUIP_SATISFACTION_01',
                'rule_name': '设备高使用率低满意度',
                'description': '设备使用率高但患者满意度低，设备与服务不匹配',
                'rule_type': 'comparison',
                'conditions': [
                    {'variable': '设备使用率', 'operator': '>', 'value': 0.85},
                    {'variable': '患者满意度', 'operator': '<', 'value': 0.7}
                ],
                'severity': 'medium',
                'keywords': ['设备', '满意度', '不匹配'],
                'category': 'equipment'
            },
            {
                'rule_id': 'COMPREHENSIVE_01',
                'rule_name': '多指标综合异常',
                'description': '同时满足多个单指标异常条件，可能存在系统性低效',
                'rule_type': 'custom',
                'conditions': [
                    {'variable': '床位占用率', 'operator': 'percentile_below', 'value': 0.25},
                    {'variable': '设备使用率', 'operator': 'percentile_below', 'value': 0.25}
                ],
                'severity': 'critical',
                'keywords': ['综合', '系统性', '多指标'],
                'category': 'comprehensive'
            }
        ]
    }


if __name__ == '__main__':
    # 测试配置加载
    print("测试 SPC 配置...")
    spc_config = create_default_spc_config()
    print(f"SPC Config: {json.dumps(spc_config, ensure_ascii=False, indent=2)}")

    print("\n测试矛盾规则配置...")
    rules_config = create_default_rules_config()
    print(f"Rules Config: {json.dumps(rules_config, ensure_ascii=False, indent=2)[:500]}...")

    print("\n测试配置加载器...")
    config = get_config()
    print(f"App Config: {config.to_dict()}")