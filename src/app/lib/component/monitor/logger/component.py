from app.lib.component.monitor.base import BaseMonitorComponent


class LoggerMonitorComponent(BaseMonitorComponent):
    def on_signal(self, *args) -> None:
        self.logger.info(*args)


__all__ = ["LoggerMonitorComponent"]
