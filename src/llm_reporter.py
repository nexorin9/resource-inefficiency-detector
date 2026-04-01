"""LLM报告生成模块 - 生成'为什么数据在说谎'的分析报告"""

import os
import json
import logging
from typing import Dict, Any, Optional, List
from pathlib import Path

from .graceful_degradation import validate_api_key, APIKeyError, LLMCallError
from .logger import get_logger

logger = get_logger("resource-inefficiency-detector.src.llm_reporter")


class LLMReporter:
    """LLM报告生成器"""

    def __init__(self, api_key: Optional[str] = None, model: str = "gpt-4"):
        """
        Args:
            api_key: OpenAI API Key，若不指定则从环境变量或.env文件加载
            model: 使用的模型
        """
        self.api_key = api_key or self._load_api_key()
        self.model = model
        self.client = None
        self._client_initialized = False

        if self.api_key:
            # 验证API Key格式
            if not validate_api_key(self.api_key, "openai"):
                logger.warning("API Key格式可能无效，将以降级模式运行")
            self._init_client()

    def _validate_api_key(self) -> bool:
        """验证API Key是否有效"""
        if not self.api_key:
            return False
        return validate_api_key(self.api_key, "openai")

    def _load_api_key(self) -> Optional[str]:
        """从环境变量或.env文件加载API Key"""
        # 优先从环境变量读取
        api_key = os.environ.get('OPENAI_API_KEY')
        if api_key:
            return api_key

        # 从当前目录的.env文件读取
        env_file = Path('.env')
        if env_file.exists():
            with open(env_file, 'r') as f:
                for line in f:
                    if line.strip().startswith('OPENAI_API_KEY='):
                        return line.strip().split('=', 1)[1].strip()

        # 从上级目录的.env文件读取
        parent_env = Path('../.env')
        if parent_env.exists():
            with open(parent_env, 'r') as f:
                for line in f:
                    if line.strip().startswith('OPENAI_API_KEY='):
                        return line.strip().split('=', 1)[1].strip()

        return None

    def _init_client(self):
        """初始化OpenAI客户端"""
        try:
            from openai import OpenAI
            self.client = OpenAI(api_key=self.api_key)
            self._client_initialized = True
        except ImportError:
            logger.warning("未安装openai库，降级到模板报告模式")
            self.client = None
            self._client_initialized = False
        except Exception as e:
            logger.warning(f"OpenAI客户端初始化失败: {e}")
            self.client = None
            self._client_initialized = False

    def generate_contradiction_narrative(self, contradiction: Dict[str, Any],
                                        dept_data: Dict[str, Any]) -> str:
        """生成矛盾归因叙述

        Args:
            contradiction: 矛盾信息
            dept_data: 科室数据

        Returns:
            归因叙述文本
        """
        prompt = f"""你是一位医院管理专家，分析以下数据矛盾现象：

矛盾类型：{contradiction.get('name', '未知')}
严重程度：{contradiction.get('severity', '未知')}
影响范围：{contradiction.get('count', 0)} 条记录
描述：{contradiction.get('description', '')}

受影响科室数据摘要：
{json.dumps(dept_data, ensure_ascii=False, indent=2)}

请分析这种矛盾现象的可能原因，用中性、专业的语气解释"数据为什么在说谎"。
重点关注：
1. 可能的系统性原因（流程、数据采集、人员）
2. 业务逻辑上的合理解释
3. 建议的核查方向

请用中文回答，控制在200字以内。"""

        if self.client and self._client_initialized:
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=500,
                    temperature=0.7
                )
                return response.choices[0].message.content
            except Exception as e:
                logger.warning(f"LLM调用失败，降级到模板报告: {e}")
                return self._generate_template_narrative(contradiction, dept_data)
        else:
            return self._generate_template_narrative(contradiction, dept_data)

    def _generate_template_narrative(self, contradiction: Dict[str, Any],
                                    dept_data: Dict[str, Any]) -> str:
        """生成模板化归因报告（降级模式）"""
        rule_name = contradiction.get('name', '未知矛盾')

        narratives = {
            '低床位占用_高走廊加床': (
                "正规床位占用率与走廊加床率出现背离，可能原因包括：\n"
                "1) 正规床位分区管理问题，部分科室床位被其他科室借用但统计口径未调整\n"
                "2) 走廊加床为临时性应急措施，数据采集时间点不同步\n"
                "3) 床位分配系统与实际使用存在时间差\n"
                "建议核查：床位调配记录、加床审批流程、数据统计时间节点。"
            ),
            '高设备使用_低门诊': (
                "设备使用率与门诊量不匹配，可能原因包括：\n"
                "1) 设备用于住院患者检查而非门诊（如大型检验设备、影像设备）\n"
                "2) 设备闲置时段未被正确记录，或使用被分散到其他科室\n"
                "3) 门诊量统计口径与设备使用统计口径存在时间范围差异\n"
                "建议核查：设备使用台账、门诊住院患者检查分配记录。"
            ),
            '高满意度_高投诉': (
                "患者满意度与投诉量同时偏高，数据矛盾可能源于：\n"
                "1) 满意度调查样本偏差，高满意度患者更倾向于填写问卷\n"
                "2) 投诉渠道畅通导致投诉量上升，这是良性信号\n"
                "3) 满意度评分项目与投诉问题类别不重叠\n"
                "建议核查：满意度调查问卷设计、投诉分类统计。"
            ),
            '高床位周转_低手术量': (
                "床位周转快但手术量低，可能原因包括：\n"
                "1) 以内科治疗为主科室，床位周转快但无需手术\n"
                "2) 日间手术占比较高，患者当天出院\n"
                "3) 床位周转率统计包含出入院人次而非实际住院天数\n"
                "建议核查：科室病种结构、日间手术开展情况。"
            )
        }

        return narratives.get(rule_name,
            f"检测到{rule_name}矛盾现象，建议进行数据溯源和流程核查。")

    def generate_department_report(self, dept_name: str,
                                   dept_data: Dict[str, Any],
                                   anomalies: Dict[str, Any],
                                   contradictions: List[Dict[str, Any]]) -> str:
        """生成科室综合报告

        Args:
            dept_name: 科室名称
            dept_data: 科室数据摘要
            anomalies: 异常检测结果
            contradictions: 矛盾信号列表

        Returns:
            科室综合报告文本
        """
        prompt = f"""你是一位医院运营管理专家，为科室生成数据分析报告。

科室名称：{dept_name}

数据摘要：
{json.dumps(dept_data, ensure_ascii=False, indent=2)}

异常检测结果：
- 多变量异常点：{anomalies.get('anomaly_count', 0)} 个
- 异常比例：{anomalies.get('anomaly_ratio', 0):.1%}

矛盾信号列表：
{json.dumps(contradictions, ensure_ascii=False, indent=2)}

请生成一份科室数据分析报告，包括：
1. 整体评价（30字以内）
2. 主要发现（3-5条）
3. 风险提示（如有）
4. 建议行动（如有）

请用中文、专业中性的语气回答，便于向科室主任汇报。"""

        if self.client and self._client_initialized:
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=800,
                    temperature=0.7
                )
                return response.choices[0].message.content
            except Exception as e:
                logger.warning(f"LLM调用失败，降级到模板报告: {e}")
                return self._generate_template_report(dept_name, dept_data, anomalies, contradictions)
        else:
            return self._generate_template_report(dept_name, dept_data, anomalies, contradictions)

    def _generate_template_report(self, dept_name: str,
                                   dept_data: Dict[str, Any],
                                   anomalies: Dict[str, Any],
                                   contradictions: List[Dict[str, Any]]) -> str:
        """生成模板化科室报告（降级模式）"""
        lines = [f"# {dept_name} 数据分析报告\n"]
        lines.append(f"**整体评价**：数据存在异常信号，需人工核查。\n")

        lines.append("## 主要发现\n")
        if anomalies.get('anomaly_count', 0) > 0:
            lines.append(f"- 多变量异常点：{anomalies['anomaly_count']} 个（占比 {anomalies['anomaly_ratio']:.1%}）\n")

        if contradictions:
            lines.append(f"- 检测到 {len(contradictions)} 种矛盾信号：\n")
            for c in contradictions:
                lines.append(f"  - [{c['severity']}] {c.get('rule_name', '未知')}：{c['description']}\n")

        single = anomalies.get('single_anomalies', {})
        for col, indices in single.items():
            if indices:
                lines.append(f"- {col}异常：{len(indices)} 条记录\n")

        lines.append("\n## 风险提示\n")
        if anomalies.get('anomaly_ratio', 0) > 0.2:
            lines.append("⚠️ 异常数据比例偏高，建议优先核查。\n")

        lines.append("\n## 建议行动\n")
        lines.append("1. 核实数据来源和统计口径\n")
        lines.append("2. 与科室确认是否存在特殊业务情况\n")
        lines.append("3. 追踪异常数据的原始单据\n")

        return ''.join(lines)
