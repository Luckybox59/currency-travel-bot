import telebot
from telebot import types
import re
from typing import Dict, Optional, Tuple
from datetime import datetime

from config import config
from database import DatabaseManager
from currency_api import (
    get_currency_by_country,
    convert_currency_cached,
    check_currency_availability
)

bot = telebot.TeleBot(config.TELEGRAM_BOT_TOKEN)
db = DatabaseManager()
user_states = {}


class UserState:
    """Класс для отслеживания состояния пользователя в многошаговых операциях."""

    def __init__(self, user_id: int):
        """Инициализация состояния пользователя.

        Args:
            user_id: ID пользователя Telegram
        """
        self.user_id = user_id
        self.state = None
        self.data = {}

    def set_state(self, state: str, data: dict = None):
        """Установить состояние пользователя.

        Args:
            state: Название состояния
            data: Дополнительные данные состояния
        """
        self.state = state
        if data:
            self.data.update(data)

    def clear_state(self):
        """Очистить состояние пользователя."""
        self.state = None
        self.data = {}

def get_user_state(user_id: int) -> UserState:
    """Получить или создать состояние пользователя.

    Args:
        user_id: ID пользователя Telegram

    Returns:
        UserState: Состояние пользователя
    """
    if user_id not in user_states:
        user_states[user_id] = UserState(user_id)
    return user_states[user_id]


def create_main_keyboard() -> types.InlineKeyboardMarkup:
    """Создать главную клавиатуру меню.

    Returns:
        InlineKeyboardMarkup: Клавиатура с основными функциями
    """
    keyboard = types.InlineKeyboardMarkup(row_width=2)
    buttons = [
        types.InlineKeyboardButton("🌍 Создать путешествие", callback_data="new_trip"),
        types.InlineKeyboardButton("📋 Мои путешествия", callback_data="my_trips"),
        types.InlineKeyboardButton("💰 Баланс", callback_data="balance"),
        types.InlineKeyboardButton("📊 История расходов", callback_data="history"),
        types.InlineKeyboardButton("⚙️ Изменить курс", callback_data="change_rate"),
    ]
    keyboard.add(*buttons)
    return keyboard


def send_main_menu(chat_id: int, message_text: str = "Выберите действие:"):
    """Отправить главное меню пользователю.

    Args:
        chat_id: ID чата
        message_text: Текст сообщения
    """
    keyboard = create_main_keyboard()
    bot.send_message(chat_id, message_text, reply_markup=keyboard)

@bot.message_handler(commands=['start'])
def handle_start(message):
    """Обработчик команды /start - приветствие и инициализация пользователя.

    Args:
        message: Сообщение от пользователя
    """
    user_id = message.from_user.id
    username = message.from_user.username
    first_name = message.from_user.first_name

    db.create_or_update_user(user_id, username, first_name)

    welcome_text = f"""Привет, {first_name}! 👋

Я — твой личный кошелёк для путешествий! 💼
Помогу отслеживать расходы в разных валютах и всегда знать баланс.

🌍 Начнём с создания твоего первого путешествия?
Просто нажми кнопку ниже!"""

    send_main_menu(message.chat.id, welcome_text)

@bot.message_handler(commands=['newtrip'])
def handle_new_trip_command(message):
    """Обработчик команды /newtrip - альтернативный способ создания путешествия.

    Args:
        message: Сообщение с командой
    """
    start_trip_creation(message.from_user.id, message.chat.id)


@bot.callback_query_handler(func=lambda call: call.data == "new_trip")
def handle_new_trip_callback(call):
    """Обработчик callback-кнопки создания путешествия.

    Args:
        call: Callback-запрос от кнопки
    """
    bot.answer_callback_query(call.id)
    start_trip_creation(call.from_user.id, call.message.chat.id)


def start_trip_creation(user_id: int, chat_id: int):
    """Начать процесс создания нового путешествия.

    Args:
        user_id: ID пользователя
        chat_id: ID чата
    """
    state = get_user_state(user_id)
    state.set_state('awaiting_home_country')

    text = """Отлично! Давай создадим новое путешествие. ✈️

Сначала укажи страну, из которой ты выезжаешь (например: Россия, Германия, США):"""

    bot.send_message(chat_id, text)

@bot.message_handler(func=lambda message: get_user_state(message.from_user.id).state == 'awaiting_home_country')
def handle_home_country_input(message):
    """Обработчик ввода страны отправления.

    Args:
        message: Сообщение с названием страны
    """
    user_id = message.from_user.id
    chat_id = message.chat.id
    country_name = message.text.strip()

    try:
        currency = get_currency_by_country(country_name)
        state = get_user_state(user_id)
        state.data['home_country'] = country_name
        state.data['home_currency'] = currency
        state.set_state('awaiting_destination_country')

        text = f"""Отлично! Ты из {country_name} ({currency}). 🇷🇺

Теперь укажи страну назначения (куда ты едешь):"""

        bot.send_message(chat_id, text)

    except ValueError as e:
        bot.send_message(chat_id, f"😅 {str(e)}\n\nПопробуй ввести другую страну:")

@bot.message_handler(func=lambda message: get_user_state(message.from_user.id).state == 'awaiting_destination_country')
def handle_destination_country_input(message):
    """Обработчик ввода страны назначения.

    Args:
        message: Сообщение с названием страны
    """
    user_id = message.from_user.id
    chat_id = message.chat.id
    country_name = message.text.strip()

    try:
        currency = get_currency_by_country(country_name)
        state = get_user_state(user_id)
        state.data['destination_country'] = country_name
        state.data['destination_currency'] = currency

        # Проверяем доступность валютной пары
        if not check_currency_availability(state.data['home_currency'], currency):
            bot.send_message(chat_id,
                f"😅 К сожалению, конвертация {state.data['home_currency']} → {currency} недоступна.\n\nПопробуй другую страну:")
            return

        # Получаем текущий курс
        try:
            conversion_result = convert_currency_cached(
                state.data['home_currency'],
                currency,
                1000  # Тестовая сумма для показа курса
            )

            if conversion_result.get('success'):
                current_rate = conversion_result['info']['quote']
                state.data['current_rate'] = current_rate

                # Создаем клавиатуру для подтверждения курса
                keyboard = types.InlineKeyboardMarkup(row_width=2)
                keyboard.add(
                    types.InlineKeyboardButton("✅ Да, подходит", callback_data="rate_approved"),
                    types.InlineKeyboardButton("❌ Нет, ввести вручную", callback_data="rate_manual")
                )

                text = f"""Отлично! Ты едешь в {country_name} ({currency}). 🏖️

Текущий курс обмена: 1000 {state.data['home_currency']} = {conversion_result['result']:.2f} {currency}

Подходит такой курс для твоего путешествия?"""

                bot.send_message(chat_id, text, reply_markup=keyboard)
                state.set_state('awaiting_rate_confirmation')
            else:
                raise Exception("Не удалось получить курс валют")

        except Exception as e:
            bot.send_message(chat_id, f"😅 Ошибка при получении курса: {str(e)}\n\nПопробуй другую страну:")

    except ValueError as e:
        bot.send_message(chat_id, f"😅 {str(e)}\n\nПопробуй ввести другую страну:")

@bot.callback_query_handler(func=lambda call: call.data in ['rate_approved', 'rate_manual'])
def handle_rate_confirmation(call):
    """Обработка подтверждения курса"""
    bot.answer_callback_query(call.id)
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    state = get_user_state(user_id)

    if call.data == 'rate_manual':
        # Запрашиваем ручной ввод курса
        text = f"""Хорошо, введи желаемый курс обмена вручную.

Сколько {state.data['destination_currency']} ты хочешь получить за 1 {state.data['home_currency']}?

Например: 0.15 (если 1 RUB = 0.15 USD)"""

        bot.send_message(chat_id, text)
        state.set_state('awaiting_manual_rate')
        return

    # Курс подтвержден, запрашиваем начальную сумму
    state.set_state('awaiting_initial_amount')
    text = f"""Отлично! Курс подтверждён. 💱

Теперь укажи начальную сумму в {state.data['home_currency']}, которую ты берёшь в путешествие:

(Например: 50000 или 1000.50)"""

    bot.send_message(chat_id, text)

@bot.message_handler(func=lambda message: get_user_state(message.from_user.id).state == 'awaiting_manual_rate')
def handle_manual_rate_input(message):
    """Обработка ручного ввода курса"""
    user_id = message.from_user.id
    chat_id = message.chat.id
    state = get_user_state(user_id)

    try:
        manual_rate = float(message.text.strip().replace(',', '.'))
        if manual_rate <= 0:
            raise ValueError("Курс должен быть положительным числом")

        state.data['current_rate'] = manual_rate
        state.data['is_manual_rate'] = True
        state.set_state('awaiting_initial_amount')

        text = f"""Отлично! Установлен курс: 1 {state.data['home_currency']} = {manual_rate} {state.data['destination_currency']} 💱

Теперь укажи начальную сумму в {state.data['home_currency']}, которую ты берёшь в путешествие:"""

        bot.send_message(chat_id, text)

    except ValueError:
        bot.send_message(chat_id, "😅 Введи корректное положительное число (например: 0.15 или 85.5)")

@bot.message_handler(func=lambda message: get_user_state(message.from_user.id).state == 'awaiting_initial_amount')
def handle_initial_amount_input(message):
    """Обработка ввода начальной суммы"""
    user_id = message.from_user.id
    chat_id = message.chat.id
    state = get_user_state(user_id)

    try:
        initial_amount = float(message.text.strip().replace(',', '.'))
        if initial_amount <= 0:
            raise ValueError("Сумма должна быть положительной")

        # Создаем путешествие в БД
        trip_id = db.create_trip(
            user_id=user_id,
            home_country=state.data['home_country'],
            home_currency=state.data['home_currency'],
            destination_country=state.data['destination_country'],
            destination_currency=state.data['destination_currency'],
            exchange_rate=state.data['current_rate'],
            initial_amount_home=initial_amount,
            is_manual_rate=state.data.get('is_manual_rate', False)
        )

        # Очищаем состояние
        state.clear_state()

        # Получаем данные только что созданного путешествия из БД
        trip_data = db.get_trip_by_id(trip_id)
        if not trip_data:
            bot.send_message(chat_id, "😅 Ошибка при создании путешествия")
            return

        # Отправляем поздравление
        success_text = f"""🎉 Поздравляем! Путешествие создано!

📍 Маршрут: {trip_data['home_country']} → {trip_data['destination_country']}
💱 Курс: 1 {trip_data['home_currency']} = {trip_data['exchange_rate']} {trip_data['destination_currency']}
💰 Начальный баланс:
   • {trip_data['initial_amount_home']:,.0f} {trip_data['home_currency']}
   • {trip_data['current_balance_destination']:,.2f} {trip_data['destination_currency']}

Теперь просто отправь мне число — и я посчитаю расходы в валюте назначения! 💸"""

        send_main_menu(chat_id, success_text)

    except ValueError as e:
        bot.send_message(chat_id, f"😅 {str(e)}\n\nВведи положительное число (например: 50000 или 1000.50)")

@bot.callback_query_handler(func=lambda call: call.data == "my_trips")
def handle_my_trips(call):
    """Обработчик просмотра списка путешествий.

    Args:
        call: Callback-запрос
    """
    bot.answer_callback_query(call.id)
    user_id = call.from_user.id
    chat_id = call.message.chat.id

    trips = db.get_user_trips(user_id)

    if not trips:
        text = "😅 У тебя пока нет путешествий.\n\nСоздай первое путешествие:"
        send_main_menu(chat_id, text)
        return

    # Создаем клавиатуру со списком путешествий
    keyboard = types.InlineKeyboardMarkup()

    for trip in trips[:5]:  # Показываем максимум 5 последних
        trip_name = f"{trip['home_country']} → {trip['destination_country']}"
        callback_data = f"select_trip_{trip['trip_id']}"
        keyboard.add(types.InlineKeyboardButton(
            f"📍 {trip_name}",
            callback_data=callback_data
        ))

    keyboard.add(types.InlineKeyboardButton("⬅️ Назад", callback_data="back_to_main"))

    text = f"📋 Твои путешествия ({len(trips)}):\n\nВыбери активное путешествие:"
    bot.send_message(chat_id, text, reply_markup=keyboard)

@bot.callback_query_handler(func=lambda call: call.data.startswith("select_trip_"))
def handle_trip_selection(call):
    """Обработка выбора путешествия"""
    bot.answer_callback_query(call.id)
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    trip_id = int(call.data.split("_")[2])

    if db.set_active_trip(user_id, trip_id):
        trip = db.get_active_trip(user_id)
        if trip:
            text = f"""✅ Активное путешествие изменено!

📍 {trip['home_country']} → {trip['destination_country']}
💰 Баланс: {trip['current_balance_home']:,.0f} {trip['home_currency']} = {trip['current_balance_destination']:,.2f} {trip['destination_currency']}

Теперь все расчёты будут вестись для этого путешествия."""
        else:
            text = "😅 Ошибка при выборе путешествия."
    else:
        text = "😅 Не удалось изменить активное путешествие."

    send_main_menu(chat_id, text)

@bot.callback_query_handler(func=lambda call: call.data == "balance")
def handle_balance(call):
    """Показать текущий баланс"""
    bot.answer_callback_query(call.id)
    user_id = call.from_user.id
    chat_id = call.message.chat.id

    trip = db.get_active_trip(user_id)
    if not trip:
        text = "😅 У тебя нет активного путешествия.\n\nСначала создай путешествие или выбери существующее:"
        send_main_menu(chat_id, text)
        return

    balance = db.get_trip_balance(trip['trip_id'])
    if balance:
        text = f"""💰 Текущий баланс

📍 Путешествие: {trip['home_country']} → {trip['destination_country']}

💵 Остаток: {balance['balance_home']:,.0f} {balance['home_currency']} = {balance['balance_destination']:,.2f} {balance['destination_currency']}

💱 Текущий курс: 1 {balance['home_currency']} = {trip['exchange_rate']} {balance['destination_currency']}"""

        if trip['is_manual_rate']:
            text += " (установлен вручную)"
    else:
        text = "😅 Ошибка при получении баланса."

    send_main_menu(chat_id, text)

@bot.message_handler(func=lambda message: get_user_state(message.from_user.id).state is None)
def handle_expense_input(message):
    """Обработчик ввода расходов - любое числовое сообщение.

    Args:
        message: Сообщение пользователя
    """
    user_id = message.from_user.id
    state = get_user_state(user_id)

    if state.state is not None:
        return

    chat_id = message.chat.id

    try:
        amount = float(message.text.strip().replace(',', '.'))
        if amount <= 0:
            return
    except ValueError:
        return

    # Проверяем активное путешествие
    trip = db.get_active_trip(user_id)
    if not trip:
        bot.send_message(chat_id, "😅 У тебя нет активного путешествия.\n\nСначала создай путешествие:")
        send_main_menu(chat_id)
        return

    # Проверяем достаточно ли средств
    if amount > trip['current_balance_destination']:
        bot.send_message(chat_id,
            f"😅 Недостаточно средств! У тебя только {trip['current_balance_destination']:,.2f} {trip['destination_currency']}")
        return

    # Рассчитываем эквивалент в домашней валюте
    home_equivalent = amount / trip['exchange_rate']

    # Создаем клавиатуру для подтверждения
    keyboard = types.InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        types.InlineKeyboardButton("✅ Да, учесть", callback_data=f"confirm_expense_{amount}_{home_equivalent}"),
        types.InlineKeyboardButton("❌ Нет, отменить", callback_data="cancel_expense")
    )

    text = f"""💸 Расход: {amount:,.2f} {trip['destination_currency']}

Это равно: {home_equivalent:,.2f} {trip['home_currency']}

Учесть как расход?"""

    bot.send_message(chat_id, text, reply_markup=keyboard)

@bot.callback_query_handler(func=lambda call: call.data.startswith("confirm_expense_"))
def handle_expense_confirmation(call):
    """Подтверждение расхода"""
    bot.answer_callback_query(call.id)
    user_id = call.from_user.id
    chat_id = call.message.chat.id

    # Парсим данные из callback
    parts = call.data.split("_")
    amount_destination = float(parts[2])
    amount_home = float(parts[3])

    trip = db.get_active_trip(user_id)
    if not trip:
        bot.send_message(chat_id, "😅 Ошибка: путешествие не найдено")
        return

    # Добавляем расход
    if db.add_expense(trip['trip_id'], amount_destination, amount_home):
        # Получаем обновленный баланс
        balance = db.get_trip_balance(trip['trip_id'])
        if balance:
            text = f"""✅ Расход учтён!

💸 Потрачено: {amount_destination:,.2f} {trip['destination_currency']} = {amount_home:,.2f} {trip['home_currency']}

💰 Остаток: {balance['balance_home']:,.0f} {balance['home_currency']} = {balance['balance_destination']:,.2f} {balance['destination_currency']}"""

            bot.send_message(chat_id, text)
        else:
            bot.send_message(chat_id, "✅ Расход учтён!")
    else:
        bot.send_message(chat_id, "😅 Ошибка при сохранении расхода")

@bot.callback_query_handler(func=lambda call: call.data == "cancel_expense")
def handle_expense_cancellation(call):
    """Отмена расхода"""
    bot.answer_callback_query(call.id, text="Расход отменён")
    # Ничего не делаем, просто подтверждаем отмену

@bot.callback_query_handler(func=lambda call: call.data == "history")
def handle_history(call):
    """Показать историю расходов"""
    bot.answer_callback_query(call.id)
    user_id = call.from_user.id
    chat_id = call.message.chat.id

    trip = db.get_active_trip(user_id)
    if not trip:
        text = "😅 У тебя нет активного путешествия.\n\nСначала создай путешествие:"
        send_main_menu(chat_id, text)
        return

    # Получаем расходы
    expenses, total_count = db.get_trip_expenses(trip['trip_id'], limit=config.MAX_EXPENSES_PER_PAGE)

    if not expenses:
        text = "📊 История расходов пуста\n\nНачни тратить — и я всё запишу! 😉"
        send_main_menu(chat_id, text)
        return

    # Формируем текст истории
    text = f"📊 История расходов\n\n📍 {trip['home_country']} → {trip['destination_country']}\n\n"

    total_spent_home = 0
    total_spent_destination = 0

    for expense in expenses:
        date_str = datetime.fromisoformat(expense['created_at']).strftime('%d.%m %H:%M')
        text += f"💸 {expense['amount_destination']:,.0f} {trip['destination_currency']} = {expense['amount_home']:,.0f} {trip['home_currency']} ({date_str})\n"

        total_spent_destination += expense['amount_destination']
        total_spent_home += expense['amount_home']

    text += f"\n📈 Всего потрачено: {total_spent_destination:,.0f} {trip['destination_currency']} = {total_spent_home:,.0f} {trip['home_currency']}"

    if total_count > config.MAX_EXPENSES_PER_PAGE:
        text += f"\n\nПоказаны последние {config.MAX_EXPENSES_PER_PAGE} расходов из {total_count}"

    send_main_menu(chat_id, text)

@bot.callback_query_handler(func=lambda call: call.data == "change_rate")
def handle_change_rate(call):
    """Изменение курса обмена"""
    bot.answer_callback_query(call.id)
    user_id = call.from_user.id
    chat_id = call.message.chat.id

    trip = db.get_active_trip(user_id)
    if not trip:
        text = "😅 У тебя нет активного путешествия.\n\nСначала создай путешествие:"
        send_main_menu(chat_id, text)
        return

    # Получаем реальный курс из API
    try:
        real_rate_result = convert_currency_cached(
            trip['home_currency'],
            trip['destination_currency'],
            1  # Обмен 1 единицы
        )

        if real_rate_result.get('success'):
            real_rate = real_rate_result['result']
        else:
            real_rate = None
    except Exception:
        real_rate = None

    # Создаем клавиатуру для выбора действия
    keyboard = types.InlineKeyboardMarkup(row_width=1)

    if real_rate is not None:
        # Рассчитываем разницу в процентах
        current_rate = trip['exchange_rate']
        difference = ((real_rate - current_rate) / current_rate) * 100

        # Определяем символ изменения
        if difference > 0:
            diff_symbol = "📈"
            diff_text = f"(+{difference:.1f}%)"
        elif difference < 0:
            diff_symbol = "📉"
            diff_text = f"({difference:.1f}%)"
        else:
            diff_symbol = "➡️"
            diff_text = "(без изменений)"

        keyboard.add(
            types.InlineKeyboardButton(
                f"✅ Применить реальный курс: {real_rate:.4f}",
                callback_data=f"apply_real_rate_{real_rate}"
            )
        )
        keyboard.add(
            types.InlineKeyboardButton(
                "✏️ Ввести другой курс",
                callback_data="enter_manual_rate"
            )
        )

        text = f"""⚙️ Изменение курса обмена

💱 Текущий курс: 1 {trip['home_currency']} = {current_rate} {trip['destination_currency']}
🌐 Реальный курс: 1 {trip['home_currency']} = {real_rate:.4f} {trip['destination_currency']} {diff_symbol} {diff_text}

Выберите действие:"""

    else:
        # Если не удалось получить реальный курс, показываем только ручной ввод
        keyboard.add(
            types.InlineKeyboardButton(
                "✏️ Ввести курс вручную",
                callback_data="enter_manual_rate"
            )
        )

        text = f"""⚙️ Изменение курса обмена

💱 Текущий курс: 1 {trip['home_currency']} = {trip['exchange_rate']} {trip['destination_currency']}
❌ Не удалось получить актуальный курс из API

Выберите действие:"""

    bot.send_message(chat_id, text, reply_markup=keyboard)

@bot.callback_query_handler(func=lambda call: call.data.startswith("apply_real_rate_"))
def handle_apply_real_rate(call):
    """Применение реального курса из API"""
    bot.answer_callback_query(call.id)
    user_id = call.from_user.id
    chat_id = call.message.chat.id

    # Извлекаем курс из callback_data
    rate_str = call.data.replace("apply_real_rate_", "")
    try:
        new_rate = float(rate_str)
    except ValueError:
        bot.send_message(chat_id, "😅 Ошибка обработки курса")
        return

    trip = db.get_active_trip(user_id)
    if not trip:
        bot.send_message(chat_id, "😅 Ошибка: путешествие не найдено")
        return

    # Обновляем курс
    if db.update_trip_rate(trip['trip_id'], new_rate, is_manual=False):
        text = f"""✅ Курс обновлён до актуального!

🌐 Новый курс: 1 {trip['home_currency']} = {new_rate:.4f} {trip['destination_currency']}

Все дальнейшие расчёты будут использовать актуальный курс."""

        send_main_menu(chat_id, text)
    else:
        bot.send_message(chat_id, "😅 Ошибка при обновлении курса")

@bot.callback_query_handler(func=lambda call: call.data == "enter_manual_rate")
def handle_enter_manual_rate(call):
    """Переход к ручному вводу курса"""
    bot.answer_callback_query(call.id)
    user_id = call.from_user.id
    chat_id = call.message.chat.id

    trip = db.get_active_trip(user_id)
    if not trip:
        bot.send_message(chat_id, "😅 Ошибка: путешествие не найдено")
        return

    state = get_user_state(user_id)
    state.set_state('awaiting_new_rate')

    text = f"""✏️ Ручной ввод курса

Текущий курс: 1 {trip['home_currency']} = {trip['exchange_rate']} {trip['destination_currency']}

Введи новый курс (сколько {trip['destination_currency']} за 1 {trip['home_currency']}):"""

    bot.send_message(chat_id, text)

@bot.message_handler(func=lambda message: get_user_state(message.from_user.id).state == 'awaiting_new_rate')
def handle_new_rate_input(message):
    """Обработка ввода нового курса"""
    user_id = message.from_user.id
    chat_id = message.chat.id
    state = get_user_state(user_id)

    try:
        new_rate = float(message.text.strip().replace(',', '.'))
        if new_rate <= 0:
            raise ValueError("Курс должен быть положительным числом")

        trip = db.get_active_trip(user_id)
        if not trip:
            bot.send_message(chat_id, "😅 Ошибка: путешествие не найдено")
            state.clear_state()
            return

        # Обновляем курс (ручной ввод - отмечаем как manual)
        if db.update_trip_rate(trip['trip_id'], new_rate, is_manual=True):
            state.clear_state()

            text = f"""✅ Курс обновлён!

💱 Новый курс: 1 {trip['home_currency']} = {new_rate} {trip['destination_currency']}

Все дальнейшие расчёты будут использовать новый курс."""

            send_main_menu(chat_id, text)
        else:
            bot.send_message(chat_id, "😅 Ошибка при обновлении курса")

    except ValueError as e:
        bot.send_message(chat_id, f"😅 {str(e)}\n\nВведи положительное число (например: 0.15 или 85.5)")

@bot.callback_query_handler(func=lambda call: call.data == "back_to_main")
def handle_back_to_main(call):
    """Возврат в главное меню"""
    bot.answer_callback_query(call.id)
    send_main_menu(call.message.chat.id, "Выберите действие:")

# Обработчики команд (альтернативный способ управления)
@bot.message_handler(commands=['switch'])
def handle_switch_command(message):
    """Команда переключения путешествия"""
    handle_my_trips(type('Call', (), {'id': None, 'from_user': message.from_user, 'message': message, 'data': 'my_trips'})())

@bot.message_handler(commands=['balance'])
def handle_balance_command(message):
    """Команда просмотра баланса"""
    handle_balance(type('Call', (), {'id': None, 'from_user': message.from_user, 'message': message, 'data': 'balance'})())

@bot.message_handler(commands=['history'])
def handle_history_command(message):
    """Команда просмотра истории"""
    handle_history(type('Call', (), {'id': None, 'from_user': message.from_user, 'message': message, 'data': 'history'})())

@bot.message_handler(commands=['setrate'])
def handle_setrate_command(message):
    """Команда изменения курса"""
    handle_change_rate(type('Call', (), {'id': None, 'from_user': message.from_user, 'message': message, 'data': 'change_rate'})())

# Запуск бота
if __name__ == "__main__":
    print("🚀 Запуск Travel Wallet Bot...")
    bot.polling(none_stop=True, interval=1)
