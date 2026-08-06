# coding: utf-8
"""本地 Web 控制面板模块"""
from core.logger import get_logger

logger = get_logger('client')

from .web_server import WebServer  # noqa: E402

__all__ = ['WebServer']
