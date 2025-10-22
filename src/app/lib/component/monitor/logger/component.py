from app.lib.component.monitor.base import BaseMonitorComponent


class LoggerMonitorComponent(BaseMonitorComponent):

    def on_signal(self, *args):
        self.logger.info(*args)


__all__ = ["LoggerMonitorComponent"]
