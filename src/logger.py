"""日志系统 - 集中配置日志记录"""

import logging
import os
import sys
from pathlib import Path
from logging.handlers import RotatingFileHandler
from datetime import datetime
from typing import Optional

# 默认日志目录
DEFAULT_LOG_DIR = Path(__file__).parent.parent / "logs"
DEFAULT_LOG_LEVEL = logging.INFO
DEFAULT_MAX_BYTES = 10 * 1024 * 1024  # 10MB
DEFAULT_BACKUP_COUNT = 5


def setup_logging(
    log_dir: Optional[Path] = None,
    log_level: int = DEFAULT_LOG_LEVEL,
    log_to_console: bool = True,
    log_to_file: bool = True,
    max_bytes: int = DEFAULT_MAX_BYTES,
    backup_count: int = DEFAULT_BACKUP_COUNT,
    name: str = "resource-inefficiency-detector"
) -> logging.Logger:
    """
    配置日志系统

    Args:
        log_dir: 日志文件目录，默认使用项目下的 logs/ 目录
        log_level: 日志级别，默认 INFO
        log_to_console: 是否输出到控制台，默认 True
        log_to_file: 是否输出到文件，默认 True
        max_bytes: 单个日志文件最大字节数，默认 10MB
        backup_count: 保留的备份文件数量，默认 5
        name: 日志记录器名称

    Returns:
        配置好的根日志记录器
    """
    if log_dir is None:
        log_dir = DEFAULT_LOG_DIR

    # 确保日志目录存在
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    # 获取根日志记录器
    logger = logging.getLogger(name)
    logger.setLevel(log_level)

    # 避免重复添加 handler
    if logger.handlers:
        return logger

    # 日志格式
    file_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    console_formatter = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(message)s',
        datefmt='%H:%M:%S'
    )

    # 添加文件处理器（带轮转）
    if log_to_file:
        # 生成带日期的日志文件名
        log_date = datetime.now().strftime('%Y%m%d')
        log_file = log_dir / f"analysis_{log_date}.log"
        error_log_file = log_dir / f"error_{log_date}.log"

        # 普通日志文件处理器
        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding='utf-8'
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)

        # 错误日志文件处理器（只记录 ERROR 及以上）
        error_handler = RotatingFileHandler(
            error_log_file,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding='utf-8'
        )
        error_handler.setLevel(logging.ERROR)
        error_handler.setFormatter(file_formatter)
        logger.addHandler(error_handler)

    # 添加控制台处理器
    if log_to_console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(log_level)
        console_handler.setFormatter(console_formatter)
        logger.addHandler(console_handler)

    return logger


def get_logger(name: str) -> logging.Logger:
    """
    获取指定名称的日志记录器

    Args:
        name: 模块名称，通常使用 __name__

    Returns:
        日志记录器实例
    """
    return logging.getLogger(name)


def set_log_level(level: int) -> None:
    """
    设置所有日志记录器的级别

    Args:
        level: 日志级别（如 logging.DEBUG, logging.INFO）
    """
    logging.getLogger().setLevel(level)


def get_log_dir() -> Path:
    """获取日志目录路径"""
    return DEFAULT_LOG_DIR


class AnalysisLogger:
    """分析过程日志记录器 - 用于追踪单个分析任务"""

    def __init__(self, task_id: Optional[str] = None):
        self.task_id = task_id or datetime.now().strftime('%Y%m%d_%H%M%S')
        self.logger = get_logger(f"analysis.{self.task_id}")

    def log_start(self, data_file: str, config: dict = None) -> None:
        """记录分析开始"""
        self.logger.info(f"="*50)
        self.logger.info(f"分析任务开始 - TaskID: {self.task_id}")
        self.logger.info(f"数据文件: {data_file}")
        if config:
            self.logger.info(f"配置: {config}")
        self.logger.info(f"="*50)

    def log_step(self, step: int, total: int, step_name: str) -> None:
        """记录分析步骤"""
        self.logger.info(f"[{step}/{total}] {step_name}")

    def log_data_loaded(self, record_count: int, department_count: int) -> None:
        """记录数据加载结果"""
        self.logger.info(f"数据加载完成: {record_count} 条记录, {department_count} 个科室")

    def log_detection_result(self, result_type: str, count: int, details: dict = None) -> None:
        """记录检测结果"""
        self.logger.info(f"{result_type}: 检测到 {count} 个异常")
        if details:
            for key, value in details.items():
                self.logger.debug(f"  {key}: {value}")

    def log_error(self, operation: str, error: Exception, context: dict = None) -> None:
        """记录错误"""
        self.logger.error(f"操作 '{operation}' 失败: {error}")
        if context:
            self.logger.error(f"上下文: {context}")

    def log_complete(self, summary: dict) -> None:
        """记录分析完成"""
        self.logger.info(f"="*50)
        self.logger.info(f"分析任务完成 - TaskID: {self.task_id}")
        for key, value in summary.items():
            self.logger.info(f"  {key}: {value}")
        self.logger.info(f"="*50)


def cleanup_old_logs(log_dir: Optional[Path] = None, days_to_keep: int = 30) -> int:
    """
    清理过期的日志文件

    Args:
        log_dir: 日志目录，默认使用默认日志目录
        days_to_keep: 保留天数，默认 30 天

    Returns:
        删除的文件数量
    """
    if log_dir is None:
        log_dir = DEFAULT_LOG_DIR

    log_dir = Path(log_dir)
    if not log_dir.exists():
        return 0

    import time
    cutoff_time = time.time() - (days_to_keep * 86400)
    deleted_count = 0

    for log_file in log_dir.glob("*.log*"):
        if log_file.is_file() and log_file.stat().st_mtime < cutoff_time:
            try:
                log_file.unlink()
                deleted_count += 1
            except OSError:
                pass

    return deleted_count
