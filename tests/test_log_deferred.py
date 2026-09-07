import logging

from app.lib.log import DeferredLoggerAdapter, DefferedCallProxy


def _logger_with_handler():
    records = []
    handler = logging.Handler()
    handler.emit = lambda record: records.append(record.getMessage())
    logger = logging.getLogger("test-deferred")
    logger.handlers = [handler]
    logger.setLevel(logging.DEBUG)
    return logger, records


def test_deferred_logger_adapter_queues_and_resolves():
    logger, records = _logger_with_handler()
    adapter = DeferredLoggerAdapter(logger)
    adapter.info("hello %s", "world")
    assert records == []
    adapter.resolve_call()
    assert records == ["hello world"]


def test_deferred_logger_adapter_all_methods_deferred():
    logger, records = _logger_with_handler()
    adapter = DeferredLoggerAdapter(logger)
    adapter.debug("a")
    adapter.error("b")
    adapter.warning("c")
    assert records == []
    adapter.resolve_call()
    assert records == ["a", "b", "c"]


def test_deffered_call_proxy_queues_and_resolves():
    hits = []

    class Obj:
        def ping(self, value):
            hits.append(value)

    proxy = DefferedCallProxy(Obj())
    proxy.ping(1)
    assert hits == []
    proxy.resolve_call()
    assert hits == [1]
