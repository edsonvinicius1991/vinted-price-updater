import logging
import queue
import os
from typing import Optional

class QueueHandler(logging.Handler):
    """
    Handler de log customizado que envia mensagens para uma fila.
    Isso permite que a GUI consuma os logs de forma thread-safe.
    """
    
    def __init__(self, log_queue: queue.Queue):
        super().__init__()
        self.log_queue = log_queue

    def emit(self, record):
        try:
            msg = self.format(record)
            self.log_queue.put(msg)
        except Exception:
            self.handleError(record)

def setup_logger(queue_obj: Optional[queue.Queue] = None) -> logging.Logger:
    """
    Configura o logger da aplicação.
    
    Args:
        queue_obj: Fila para onde os logs serão enviados (para GUI).
        
    Returns:
        Logger configurado.
    """
    logger = logging.getLogger("VintedUpdater")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    for handler in list(logger.handlers):
        logger.removeHandler(handler)
    
    # Formato do log
    formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s', datefmt='%H:%M:%S')
    
    portable_mode = os.environ.get("VINTED_PORTABLE", "").strip() == "1"
    if not portable_mode:
        file_handler = logging.FileHandler('vinted_updater.log', encoding='utf-8')
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    
    # Handler de Console (padrão)
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)
    
    # Handler de Fila (se fornecido)
    if queue_obj:
        queue_handler = QueueHandler(queue_obj)
        queue_handler.setFormatter(formatter)
        logger.addHandler(queue_handler)
        
    return logger
