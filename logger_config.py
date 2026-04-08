import logging
from logging.handlers import RotatingFileHandler

class ColorFormatter(logging.Formatter):
    COLORS = {
        logging.DEBUG: "\033[32m", # Green
        logging.INFO: "\033[36m", # Cyan
        logging.WARNING: "\033[33m", # Yellow
        logging.ERROR: "\033[31m", # Red
        logging.CRITICAL: "\033[41m", # Red background
    }

    RESET = "\033[0m"

    def format(self, record):
        color = self.COLORS.get(record.levelno, self.RESET)
        message = super().format(record)
        message = message.encode("utf-8", "replace").decode("utf-8")
        
        return f"{color}{message}{self.RESET}"

def setup_logger():
    logger = logging.getLogger("NAB")
    logger.setLevel(logging.DEBUG)
    # levels: debug, info, warning, error, critical
    
    # Prevent duplicates
    if logger.handlers:
        return logger
    
    # write logs to file and keep rotating backups
    file_handler = RotatingFileHandler("NoblesAndBarnes.log", maxBytes=5_000_000, backupCount=3, encoding="utf-8", errors="replace")

    file_formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    file_handler.setFormatter(file_formatter)

    console_handler = logging.StreamHandler()
    console_formatter = ColorFormatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    console_handler.setFormatter(console_formatter)
    
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger
