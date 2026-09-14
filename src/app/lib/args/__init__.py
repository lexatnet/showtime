"""Разбор аргументов командной строки (экспорт парсера)."""

from .args import ArgNamespace, parse_args, parser

__all__ = ["parse_args", "parser", "ArgNamespace"]
