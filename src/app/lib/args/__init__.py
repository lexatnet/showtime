"""Разбор аргументов командной строки (экспорт парсера)."""

from .args import parse_args, parser, ArgNamespace

__all__ = ["parse_args", "parser", "ArgNamespace"]
