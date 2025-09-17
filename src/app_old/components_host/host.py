from multiprocessing import Process, Queue


class Host(Process):
    def run(self):
        """Код, выполняемый в отдельном процессе."""
