"""优雅降级模块 - 统一处理错误和边界情况"""

import logging
import traceback
from typing import Any, Dict, Optional, Callable, Type
from enum import Enum
from functools import wraps

from .logger import get_logger

logger = get_logger("resource-inefficiency-detector.src.graceful_degradation")


class ErrorSeverity(Enum):
    """错误严重程度"""
    LOW = "low"          # 轻度异常，可忽略
    MEDIUM = "medium"    # 中度异常，影响部分功能
    HIGH = "high"        # 高度异常，影响核心功能
    CRITICAL = "critical"  # 严重错误，导致流程中断


class AppError(Exception):
    """应用基础异常类"""
    def __init__(self, message: str, severity: ErrorSeverity = ErrorSeverity.MEDIUM,
                 details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.message = message
        self.severity = severity
        self.details = details or {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            'error_type': self.__class__.__name__,
            'message': self.message,
            'severity': self.severity.value,
            'details': self.details
        }


class DataFileError(AppError):
    """数据文件错误"""
    def __init__(self, message: str, file_path: Optional[str] = None,
                 severity: ErrorSeverity = ErrorSeverity.HIGH):
        details = {'file_path': file_path} if file_path else {}
        super().__init__(message, severity, details)


class DataValidationError(AppError):
    """数据验证错误"""
    def __init__(self, message: str, missing_fields: Optional[list] = None,
                 invalid_records: Optional[int] = None,
                 severity: ErrorSeverity = ErrorSeverity.MEDIUM):
        details = {}
        if missing_fields:
            details['missing_fields'] = missing_fields
        if invalid_records is not None:
            details['invalid_records'] = invalid_records
        super().__init__(message, severity, details)


class APIKeyError(AppError):
    """API Key错误"""
    def __init__(self, message: str, provider: Optional[str] = None,
                 severity: ErrorSeverity = ErrorSeverity.HIGH):
        details = {'provider': provider} if provider else {}
        super().__init__(message, severity, details)


class LLMCallError(AppError):
    """LLM调用错误"""
    def __init__(self, message: str, original_error: Optional[Exception] = None,
                 severity: ErrorSeverity = ErrorSeverity.MEDIUM):
        details = {'original_error': str(original_error)} if original_error else {}
        super().__init__(message, severity, details)


class ConfigurationError(AppError):
    """配置错误"""
    def __init__(self, message: str, config_key: Optional[str] = None,
                 severity: ErrorSeverity = ErrorSeverity.HIGH):
        details = {'config_key': config_key} if config_key else {}
        super().__init__(message, severity, details)


class GracefulDegradation:
    """优雅降级处理器"""

    def __init__(self):
        self.error_history: list = []
        self.fallback_enabled = True
        self.max_history_size = 100

    def record_error(self, error: Exception, context: Optional[Dict[str, Any]] = None):
        """记录错误到历史"""
        error_record = {
            'error_type': type(error).__name__,
            'message': str(error),
            'context': context or {},
            'traceback': traceback.format_exc()
        }
        self.error_history.append(error_record)

        # 保持历史记录在限制内
        if len(self.error_history) > self.max_history_size:
            self.error_history = self.error_history[-self.max_history_size:]

        # 记录到日志
        if isinstance(error, AppError):
            logger.log(
                logging.ERROR if error.severity in [ErrorSeverity.HIGH, ErrorSeverity.CRITICAL]
                else logging.WARNING,
                f"[{error.severity.value}] {error.message}"
            )
        else:
            logger.error(f"[{type(error).__name__}] {str(error)}")

    def get_error_summary(self) -> Dict[str, Any]:
        """获取错误摘要"""
        error_counts: Dict[str, int] = {}
        for record in self.error_history:
            error_type = record['error_type']
            error_counts[error_type] = error_counts.get(error_type, 0) + 1

        return {
            'total_errors': len(self.error_history),
            'error_counts': error_counts,
            'recent_errors': self.error_history[-10:]
        }

    @staticmethod
    def handle_llm_failure(original_func: Callable) -> Callable:
        """LLM调用失败的装饰器"""
        @wraps(original_func)
        def wrapper(*args, **kwargs):
            try:
                return original_func(*args, **kwargs)
            except Exception as e:
                logger.warning(f"LLM调用失败，降级到模板报告: {e}")
                # 返回一个基础模板响应
                return {
                    'status': 'fallback',
                    'message': 'LLM调用失败，使用模板响应',
                    'original_error': str(e)
                }
        return wrapper

    @staticmethod
    def handle_data_error(default_return: Any = None) -> Callable:
        """数据处理错误的装饰器"""
        def decorator(func: Callable) -> Callable:
            @wraps(func)
            def wrapper(*args, **kwargs):
                try:
                    return func(*args, **kwargs)
                except FileNotFoundError as e:
                    logger.error(f"数据文件不存在: {e}")
                    raise DataFileError(f"数据文件不存在: {e}", file_path=str(e))
                except ValueError as e:
                    logger.error(f"数据验证错误: {e}")
                    raise DataValidationError(f"数据验证错误: {e}")
                except Exception as e:
                    logger.error(f"数据处理错误: {e}")
                    raise DataValidationError(f"数据处理错误: {str(e)}")
            return wrapper
        return decorator

    @staticmethod
    def safe_execute(func: Callable, default_return: Any = None,
                    log_errors: bool = True) -> Any:
        """安全执行函数，捕获异常并返回默认值"""
        try:
            return func()
        except Exception as e:
            if log_errors:
                logger.warning(f"安全执行失败 '{func.__name__}': {e}")
            return default_return


# 全局降级处理器实例
_degradation_handler: Optional[GracefulDegradation] = None


def get_degradation_handler() -> GracefulDegradation:
    """获取全局降级处理器"""
    global _degradation_handler
    if _degradation_handler is None:
        _degradation_handler = GracefulDegradation()
    return _degradation_handler


def reset_degradation_handler():
    """重置降级处理器"""
    global _degradation_handler
    _degradation_handler = None


def validate_api_key(api_key: Optional[str], provider: str = "openai") -> bool:
    """验证API Key格式"""
    if not api_key:
        return False

    # 简单的格式检查
    if provider == "openai":
        # OpenAI API Key 通常以 sk- 开头
        return api_key.startswith("sk-") and len(api_key) > 20
    elif provider == "anthropic":
        # Anthropic API Key 格式检查
        return api_key.startswith("sk-ant-") and len(api_key) > 30

    return len(api_key) > 10


def validate_data_file(file_path: str) -> tuple[bool, Optional[str]]:
    """验证数据文件

    Returns:
        (是否有效, 错误信息)
    """
    import os
    from pathlib import Path

    path = Path(file_path)

    if not path.exists():
        return False, f"文件不存在: {file_path}"

    if not path.is_file():
        return False, f"路径不是文件: {file_path}"

    # 检查文件大小
    file_size = path.stat().st_size
    if file_size == 0:
        return False, "文件为空"

    if file_size > 100 * 1024 * 1024:  # 100MB
        return False, f"文件过大 ({file_size / 1024 / 1024:.1f}MB)，请处理后重试"

    # 检查扩展名
    allowed_extensions = ['.csv', '.xlsx', '.xls']
    if path.suffix.lower() not in allowed_extensions:
        return False, f"不支持的文件类型: {path.suffix}，支持: {', '.join(allowed_extensions)}"

    return True, None


def validate_dataframe_schema(df, required_columns: list) -> tuple[bool, Optional[list]]:
    """验证DataFrame schema

    Returns:
        (是否有效, 缺失的列)
    """
    if df is None or df.empty:
        return False, required_columns

    missing = [col for col in required_columns if col not in df.columns]
    return len(missing) == 0, missing if missing else None


def create_fallback_result(error: Exception, operation: str) -> Dict[str, Any]:
    """创建降级结果"""
    return {
        'status': 'error',
        'operation': operation,
        'error': str(error),
        'error_type': type(error).__name__,
        'fallback': True,
        'message': f'{operation}执行失败，已启用降级处理'
    }
