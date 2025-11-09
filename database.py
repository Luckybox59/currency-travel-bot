import sqlite3
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from config import config

class DatabaseManager:
    """Менеджер базы данных для управления пользователями, путешествиями и расходами."""

    def __init__(self, db_name: str = None):
        """Инициализация менеджера базы данных.

        Args:
            db_name: Имя файла базы данных (опционально)
        """
        self.db_name = db_name or config.DATABASE_NAME
        self.init_db()

    def get_connection(self):
        """Получить соединение с базой данных.

        Returns:
            sqlite3.Connection: Соединение с БД
        """
        return sqlite3.connect(self.db_name)

    def init_db(self):
        """Инициализировать базу данных и создать таблицы."""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    first_name TEXT,
                    last_name TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    active_trip_id INTEGER,
                    language_code TEXT DEFAULT 'ru'
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS trips (
                    trip_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    trip_name TEXT,
                    home_country TEXT NOT NULL,
                    home_currency TEXT NOT NULL,
                    destination_country TEXT NOT NULL,
                    destination_currency TEXT NOT NULL,
                    exchange_rate REAL NOT NULL,
                    is_manual_rate BOOLEAN DEFAULT FALSE,
                    initial_amount_home REAL NOT NULL,
                    current_balance_home REAL NOT NULL,
                    current_balance_destination REAL NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users (user_id)
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS expenses (
                    expense_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trip_id INTEGER NOT NULL,
                    amount_destination REAL NOT NULL,
                    amount_home REAL NOT NULL,
                    description TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (trip_id) REFERENCES trips (trip_id)
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS currency_cache (
                    cache_key TEXT PRIMARY KEY,
                    exchange_rate REAL NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            conn.commit()

    def create_or_update_user(self, user_id: int, username: str = None,
                            first_name: str = None, last_name: str = None,
                            language_code: str = 'ru') -> None:
        """Создать или обновить пользователя в базе данных.

        Args:
            user_id: ID пользователя Telegram
            username: Username пользователя
            first_name: Имя пользователя
            last_name: Фамилия пользователя
            language_code: Код языка
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO users
                (user_id, username, first_name, last_name, language_code)
                VALUES (?, ?, ?, ?, ?)
            ''', (user_id, username, first_name, last_name, language_code))
            conn.commit()

    def create_trip(self, user_id: int, home_country: str, home_currency: str,
                   destination_country: str, destination_currency: str,
                   exchange_rate: float, initial_amount_home: float,
                   is_manual_rate: bool = False) -> int:
        """Создать новое путешествие.

        Args:
            user_id: ID пользователя
            home_country: Страна отправления
            home_currency: Валюта страны отправления
            destination_country: Страна назначения
            destination_currency: Валюта страны назначения
            exchange_rate: Курс обмена
            initial_amount_home: Начальная сумма в домашней валюте
            is_manual_rate: Флаг ручного курса

        Returns:
            int: ID созданного путешествия
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()

            # Рассчитываем начальный баланс в валюте назначения
            initial_balance_destination = initial_amount_home * exchange_rate

            cursor.execute('''
                INSERT INTO trips
                (user_id, home_country, home_currency, destination_country,
                 destination_currency, exchange_rate, initial_amount_home,
                 current_balance_home, current_balance_destination, is_manual_rate)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (user_id, home_country, home_currency, destination_country,
                  destination_currency, exchange_rate, initial_amount_home,
                  initial_amount_home, initial_balance_destination, is_manual_rate))

            trip_id = cursor.lastrowid

            # Устанавливаем активное путешествие
            cursor.execute('''
                UPDATE users SET active_trip_id = ? WHERE user_id = ?
            ''', (trip_id, user_id))

            conn.commit()
            return trip_id

    def get_user_trips(self, user_id: int) -> List[Dict]:
        """Получить список всех путешествий пользователя.

        Args:
            user_id: ID пользователя

        Returns:
            List[Dict]: Список путешествий
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT trip_id, trip_name, home_country, home_currency,
                       destination_country, destination_currency, exchange_rate,
                       current_balance_home, current_balance_destination,
                       created_at
                FROM trips
                WHERE user_id = ?
                ORDER BY created_at DESC
            ''', (user_id,))

            columns = [desc[0] for desc in cursor.description]
            trips = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return trips

    def get_active_trip(self, user_id: int) -> Optional[Dict]:
        """Получить активное путешествие пользователя.

        Args:
            user_id: ID пользователя

        Returns:
            Optional[Dict]: Данные активного путешествия или None
        """
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT t.*, u.active_trip_id
                FROM trips t
                JOIN users u ON t.trip_id = u.active_trip_id
                WHERE u.user_id = ?
            ''', (user_id,))

            row = cursor.fetchone()
            if row:
                columns = [desc[0] for desc in cursor.description]
                return dict(zip(columns, row))
            return None

    def set_active_trip(self, user_id: int, trip_id: int) -> bool:
        """Установка активного путешествия"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE users SET active_trip_id = ? WHERE user_id = ?
            ''', (trip_id, user_id))
            conn.commit()
            return cursor.rowcount > 0

    def add_expense(self, trip_id: int, amount_destination: float,
                   amount_home: float, description: str = None) -> bool:
        """Добавление расхода"""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            # Добавляем расход
            cursor.execute('''
                INSERT INTO expenses
                (trip_id, amount_destination, amount_home, description)
                VALUES (?, ?, ?, ?)
            ''', (trip_id, amount_destination, amount_home, description))

            # Обновляем баланс путешествия
            cursor.execute('''
                UPDATE trips
                SET current_balance_home = current_balance_home - ?,
                    current_balance_destination = current_balance_destination - ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE trip_id = ?
            ''', (amount_home, amount_destination, trip_id))

            conn.commit()
            return True

    def get_trip_expenses(self, trip_id: int, limit: int = None,
                         offset: int = 0) -> Tuple[List[Dict], int]:
        """Получение расходов путешествия с пагинацией"""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            # Получаем общее количество
            cursor.execute('SELECT COUNT(*) FROM expenses WHERE trip_id = ?', (trip_id,))
            total_count = cursor.fetchone()[0]

            # Получаем расходы
            query = '''
                SELECT expense_id, amount_destination, amount_home, description, created_at
                FROM expenses
                WHERE trip_id = ?
                ORDER BY created_at DESC
            '''

            if limit:
                query += ' LIMIT ? OFFSET ?'
                cursor.execute(query, (trip_id, limit, offset))
            else:
                cursor.execute(query, (trip_id,))

            columns = [desc[0] for desc in cursor.description]
            expenses = [dict(zip(columns, row)) for row in cursor.fetchall()]

            return expenses, total_count

    def update_trip_rate(self, trip_id: int, new_rate: float, is_manual: bool = True) -> bool:
        """Обновление курса обмена для путешествия"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE trips
                SET exchange_rate = ?, is_manual_rate = ?, updated_at = CURRENT_TIMESTAMP
                WHERE trip_id = ?
            ''', (new_rate, is_manual, trip_id))
            conn.commit()
            return cursor.rowcount > 0

    def get_cached_rate(self, from_currency: str, to_currency: str) -> Optional[float]:
        """Получение кэшированного курса валют"""
        cache_key = f"{from_currency}_{to_currency}"
        expiry_time = datetime.now() - timedelta(hours=config.CACHE_EXPIRY_HOURS)

        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT exchange_rate FROM currency_cache
                WHERE cache_key = ? AND created_at > ?
            ''', (cache_key, expiry_time))

            result = cursor.fetchone()
            return result[0] if result else None

    def set_cached_rate(self, from_currency: str, to_currency: str, rate: float) -> None:
        """Сохранение курса валют в кэш"""
        cache_key = f"{from_currency}_{to_currency}"

        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO currency_cache
                (cache_key, exchange_rate, created_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
            ''', (cache_key, rate))
            conn.commit()

    def get_trip_by_id(self, trip_id: int) -> Optional[Dict]:
        """Получение полной информации о путешествии по ID"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT trip_id, user_id, home_country, home_currency,
                       destination_country, destination_currency, exchange_rate,
                       initial_amount_home, current_balance_home,
                       current_balance_destination, is_manual_rate, created_at
                FROM trips WHERE trip_id = ?
            ''', (trip_id,))

            row = cursor.fetchone()
            if row:
                columns = [desc[0] for desc in cursor.description]
                return dict(zip(columns, row))
            return None

    def get_trip_balance(self, trip_id: int) -> Optional[Dict]:
        """Получение баланса путешествия"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT current_balance_home, current_balance_destination,
                       home_currency, destination_currency
                FROM trips WHERE trip_id = ?
            ''', (trip_id,))

            row = cursor.fetchone()
            if row:
                return {
                    'balance_home': row[0],
                    'balance_destination': row[1],
                    'home_currency': row[2],
                    'destination_currency': row[3]
                }
            return None
