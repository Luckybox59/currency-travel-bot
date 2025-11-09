import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Конфигурация приложения - загружает настройки из переменных окружения."""

    TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
    CURRENCY_ACCESS_KEY = os.getenv('CURRENCY_ACCESS_KEY')

    CACHE_EXPIRY_HOURS = int(os.getenv('CACHE_EXPIRY_HOURS', 1))

    DATABASE_NAME = os.getenv('DATABASE_NAME', 'travel_wallet.db')

    MAX_EXPENSES_PER_PAGE = int(os.getenv('MAX_EXPENSES_PER_PAGE', 10))

    @classmethod
    def validate(cls):
        """Проверить наличие обязательных настроек.

        Raises:
            ValueError: Если отсутствуют обязательные настройки
        """
        required_settings = [
            ('TELEGRAM_BOT_TOKEN', cls.TELEGRAM_BOT_TOKEN),
            ('CURRENCY_ACCESS_KEY', cls.CURRENCY_ACCESS_KEY),
        ]

        missing = [name for name, value in required_settings if not value]
        if missing:
            raise ValueError(f"Отсутствуют обязательные настройки: {', '.join(missing)}")

        return True


config = Config()
config.validate()
