"""Research scheduler; caller supplies verified feeds and evaluator."""
import logging
import threading

class ResearchScheduler:
    def __init__(self, symbols, evaluate, interval=900):
        if interval < 60:
            raise ValueError("interval too short")
        self.symbols = symbols
        self.evaluate = evaluate
        self.interval = interval
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
    def run_once(self):
        if not self.lock.acquire(blocking=False):
            return
        try:
            for symbol in dict.fromkeys(self.symbols()):
                if self.stop_event.is_set():
                    break
                try:
                    self.evaluate(symbol)
                except Exception:
                    logging.exception("Research evaluation failed for %s", symbol)
        finally:
            self.lock.release()
    def run(self):
        while not self.stop_event.is_set():
            try:
                self.run_once()
            except Exception:
                logging.exception("Research cycle failed")
            self.stop_event.wait(self.interval)
    def stop(self):
        self.stop_event.set()
