import requests
import os
from dotenv import load_dotenv
from database import DatabaseManager
load_dotenv()

# Словарь соответствия стран и валют
COUNTRY_CURRENCY_MAP = {
    # Европа
    'россия': 'RUB', 'russia': 'RUB',
    'украина': 'UAH', 'ukraine': 'UAH',
    'беларусь': 'BYN', 'belarus': 'BYN',
    'польша': 'PLN', 'poland': 'PLN',
    'германия': 'EUR', 'germany': 'EUR',
    'франция': 'EUR', 'france': 'EUR',
    'великобритания': 'GBP', 'uk': 'GBP', 'united kingdom': 'GBP',
    'италия': 'EUR', 'italy': 'EUR',
    'испания': 'EUR', 'spain': 'EUR',
    'чехия': 'CZK', 'czech republic': 'CZK',
    'турция': 'TRY', 'turkey': 'TRY',
    'швеция': 'SEK', 'sweden': 'SEK',
    'норвегия': 'NOK', 'norway': 'NOK',
    'дания': 'DKK', 'denmark': 'DKK',
    'нидерланды': 'EUR', 'netherlands': 'EUR',
    'бельгия': 'EUR', 'belgium': 'EUR',
    'австрия': 'EUR', 'austria': 'EUR',
    'швейцария': 'CHF', 'switzerland': 'CHF',
    'финляндия': 'EUR', 'finland': 'EUR',
    'греция': 'EUR', 'greece': 'EUR',
    'португалия': 'EUR', 'portugal': 'EUR',
    'венгрия': 'HUF', 'hungary': 'HUF',
    'румыния': 'RON', 'romania': 'RON',
    'болгария': 'BGN', 'bulgaria': 'BGN',
    'сербия': 'RSD', 'serbia': 'RSD',
    'хорватия': 'HRK', 'croatia': 'HRK',

    # Азия
    'китай': 'CNY', 'china': 'CNY',
    'япония': 'JPY', 'japan': 'JPY',
    'корея': 'KRW', 'south korea': 'KRW', 'korea': 'KRW',
    'индия': 'INR', 'india': 'INR',
    'индонезия': 'IDR', 'indonesia': 'IDR',
    'таиланд': 'THB', 'thailand': 'THB',
    'вьетнам': 'VND', 'vietnam': 'VND',
    'малайзия': 'MYR', 'malaysia': 'MYR',
    'сингапур': 'SGD', 'singapore': 'SGD',
    'гонконг': 'HKD', 'hong kong': 'HKD',
    'тайвань': 'TWD', 'taiwan': 'TWD',
    'израиль': 'ILS', 'israel': 'ILS',
    'аравия': 'SAR', 'saudi arabia': 'SAR',
    'оаэ': 'AED', 'uae': 'AED', 'united arab emirates': 'AED',
    'казахстан': 'KZT', 'kazakhstan': 'KZT',
    'узбекистан': 'UZS', 'uzbekistan': 'UZS',
    'киргизия': 'KGS', 'kyrgyzstan': 'KGS',
    'таджикистан': 'TJS', 'tajikistan': 'TJS',
    'туркменистан': 'TMT', 'turkmenistan': 'TMT',

    # Америка
    'сша': 'USD', 'usa': 'USD', 'united states': 'USD', 'america': 'USD',
    'канада': 'CAD', 'canada': 'CAD',
    'мексика': 'MXN', 'mexico': 'MXN',
    'бразилия': 'BRL', 'brazil': 'BRL',
    'аргентина': 'ARS', 'argentina': 'ARS',
    'чили': 'CLP', 'chile': 'CLP',

    # Африка
    'египет': 'EGP', 'egypt': 'EGP',
    'марокко': 'MAD', 'morocco': 'MAD',
    'тунис': 'TND', 'tunisia': 'TND',
    'юар': 'ZAR', 'south africa': 'ZAR',
    'кения': 'KES', 'kenya': 'KES',
    'танзания': 'TZS', 'tanzania': 'TZS',
    'ууганда': 'UGX', 'uganda': 'UGX',

    # Австралия и Океания
    'австралия': 'AUD', 'australia': 'AUD',
    'новая зеландия': 'NZD', 'new zealand': 'NZD',
}

# Глобальный экземпляр базы данных для кэширования
_db_manager = None

def get_db_manager():
    """Получить экземпляр менеджера базы данных"""
    global _db_manager
    if _db_manager is None:
        _db_manager = DatabaseManager()
    return _db_manager

def get_live_exchange_rates(source="USD", currencies=None):
    """
    Запрашивает последние курсы валют с https://api.exchangerate.host/live

    :param access_key: Ваш API-ключ. (обязательный)
    :param source: Исходная валюта (например, 'USD', 'EUR') [опционально, только для подписки Basic и выше]
    :param currencies: Список валют (например, ['AUD', 'EUR', 'GBP', 'PLN']) или строка. [опционально]
    :return: Словарь с результатом ответа API.
    {'success': True, 'terms': 'https://currencylayer.com/terms', 'privacy': 'https://currencylayer.com/privacy', 'timestamp': 1762694595, 'source': 'USD', 'quotes': {'USDEUR': 0.86435, 'USDGBP': 0.759936, 'USDPLN': 3.665615}}
    """
    url = 'https://api.exchangerate.host/live'
    params = {
        'access_key': os.getenv('CURRENCY_ACCESS_KEY'),
    }
    if source:
        params['source'] = source
    if currencies:
        if isinstance(currencies, list):
            params['currencies'] = ','.join(currencies)
        else:
            params['currencies'] = currencies
    response = requests.get(url, params=params)
    response.raise_for_status()
    return response.json()



def convert_currency(from_currency, to_currency, amount):
    """
    Конвертирует сумму из одной валюты в другую, используя https://api.exchangerate.host/convert

    :param from_currency: Валюта, из которой конвертировать (например, 'USD')
    :param to_currency: Валюта, в которую конвертировать (например, 'GBP')
    :param amount: Сумма для конвертации (число)
    :return: Словарь с результатом ответа API
    {'success': True, 'terms': 'https://currencylayer.com/terms', 'privacy': 'https://currencylayer.com/privacy', 'query': {'from': 'USD', 'to': 'EUR', 'amount': 1}, 'info': {'timestamp': 1762694645, 'quote': 0.86435}, 'result': 0.86435}
    """
    url = 'https://api.exchangerate.host/convert'
    params = {
        'access_key': os.getenv('CURRENCY_ACCESS_KEY'),
        'from': from_currency,
        'to': to_currency,
        'amount': amount
    }
    response = requests.get(url, params=params)
    response.raise_for_status()
    return response.json()

def get_all_supported_currencies():
    """
    Запрашивает список всех поддерживаемых валют с https://api.exchangerate.host/list

    :return: Словарь с результатом ответа API, содержащий список поддерживаемых валют
    {'success': True, 'terms': 'https://currencylayer.com/terms', 'privacy': 'https://currencylayer.com/privacy', 'currencies': {'AED': 'United Arab Emirates Dirham', 'AFN': 'Afghan Afghani', 'ALL': 'Albanian Lek', 'AMD': 'Armenian Dram', 'ANG': 'Netherlands Antillean Guilder', 'AOA': 'Angolan Kwanza', 'ARS': 'Argentine Peso', 'AUD': 'Australian Dollar', 'AWG': 'Aruban Florin', 'AZN': 'Azerbaijani Manat', 'BAM': 'Bosnia-Herzegovina Convertible Mark', 'BBD': 'Barbadian Dollar', 'BDT': 'Bangladeshi Taka', 'BGN': 'Bulgarian Lev', 'BHD': 'Bahraini Dinar', 'BIF': 'Burundian Franc', 'BMD': 'Bermudan Dollar', 'BND': 'Brunei Dollar', 'BOB': 'Bolivian Boliviano', 'BRL': 'Brazilian Real', 'BSD': 'Bahamian Dollar', 'BTC': 'Bitcoin', 'BTN': 'Bhutanese Ngultrum', 'BWP': 'Botswanan Pula', 'BYN': 'New Belarusian Ruble', 'BYR': 'Belarusian Ruble', 'BZD': 'Belize Dollar', 'CAD': 'Canadian Dollar', 'CDF': 'Congolese Franc', 'CHF': 'Swiss Franc', 'CLF': 'Chilean Unit of Account (UF)', 'CLP': 'Chilean Peso', 'CNY': 'Chinese Yuan', 'CNH': 'Chinese Yuan Offshore', 'COP': 'Colombian Peso', 'CRC': 'Costa Rican Colón', 'CUC': 'Cuban Convertible Peso', 'CUP': 'Cuban Peso', 'CVE': 'Cape Verdean Escudo', 'CZK': 'Czech Republic Koruna', 'DJF': 'Djiboutian Franc', 'DKK': 'Danish Krone', 'DOP': 'Dominican Peso', 'DZD': 'Algerian Dinar', 'EGP': 'Egyptian Pound', 'ERN': 'Eritrean Nakfa', 'ETB': 'Ethiopian Birr', 'EUR': 'Euro', 'FJD': 'Fijian Dollar', 'FKP': 'Falkland Islands Pound', 'GBP': 'British Pound Sterling', 'GEL': 'Georgian Lari', 'GGP': 'Guernsey Pound', 'GHS': 'Ghanaian Cedi', 'GIP': 'Gibraltar Pound', 'GMD': 'Gambian Dalasi', 'GNF': 'Guinean Franc', 'GTQ': 'Guatemalan Quetzal', 'GYD': 'Guyanaese Dollar', 'HKD': 'Hong Kong Dollar', 'HNL': 'Honduran Lempira', 'HRK': 'Croatian Kuna', 'HTG': 'Haitian Gourde', 'HUF': 'Hungarian Forint', 'IDR': 'Indonesian Rupiah', 'ILS': 'Israeli New Sheqel', 'IMP': 'Manx pound', 'INR': 'Indian Rupee', 'IQD': 'Iraqi Dinar', 'IRR': 'Iranian Rial', 'ISK': 'Icelandic Króna', 'JEP': 'Jersey Pound', 'JMD': 'Jamaican Dollar', 'JOD': 'Jordanian Dinar', 'JPY': 'Japanese Yen', 'KES': 'Kenyan Shilling', 'KGS': 'Kyrgystani Som', 'KHR': 'Cambodian Riel', 'KMF': 'Comorian Franc', 'KPW': 'North Korean Won', 'KRW': 'South Korean Won', 'KWD': 'Kuwaiti Dinar', 'KYD': 'Cayman Islands Dollar', 'KZT': 'Kazakhstani Tenge', 'LAK': 'Laotian Kip', 'LBP': 'Lebanese Pound', 'LKR': 'Sri Lankan Rupee', 'LRD': 'Liberian Dollar', 'LSL': 'Lesotho Loti', 'LTL': 'Lithuanian Litas', 'LVL': 'Latvian Lats', 'LYD': 'Libyan Dinar', 'MAD': 'Moroccan Dirham', 'MDL': 'Moldovan Leu', 'MGA': 'Malagasy Ariary', 'MKD': 'Macedonian Denar', 'MMK': 'Myanma Kyat', 'MNT': 'Mongolian Tugrik', 'MOP': 'Macanese Pataca', 'MRU': 'Mauritanian Ouguiya', 'MUR': 'Mauritian Rupee', 'MVR': 'Maldivian Rufiyaa', 'MWK': 'Malawian Kwacha', 'MXN': 'Mexican Peso', 'MYR': 'Malaysian Ringgit', 'MZN': 'Mozambican Metical', 'NAD': 'Namibian Dollar', 'NGN': 'Nigerian Naira', 'NIO': 'Nicaraguan Córdoba', 'NOK': 'Norwegian Krone', 'NPR': 'Nepalese Rupee', 'NZD': 'New Zealand Dollar', 'OMR': 'Omani Rial', 'PAB': 'Panamanian Balboa', 'PEN': 'Peruvian Nuevo Sol', 'PGK': 'Papua New Guinean Kina', 'PHP': 'Philippine Peso', 'PKR': 'Pakistani Rupee', 'PLN': 'Polish Zloty', 'PYG': 'Paraguayan Guarani', 'QAR': 'Qatari Rial', 'RON': 'Romanian Leu', 'RSD': 'Serbian Dinar', 'RUB': 'Russian Ruble', 'RWF': 'Rwandan Franc', 'SAR': 'Saudi Riyal', 'SBD': 'Solomon Islands Dollar', 'SCR': 'Seychellois Rupee', 'SDG': 'South Sudanese Pound', 'SEK': 'Swedish Krona', 'SGD': 'Singapore Dollar', 'SHP': 'Saint Helena Pound', 'SLE': 'Sierra Leonean Leone', 'SLL': 'Sierra Leonean Leone', 'SOS': 'Somali Shilling', 'SRD': 'Surinamese Dollar', 'STD': 'São Tomé and Príncipe Dobra', 'STN': 'São Tomé and Príncipe Dobra', 'SVC': 'Salvadoran Colón', 'SYP': 'Syrian Pound', 'SZL': 'Swazi Lilangeni', 'THB': 'Thai Baht', 'TJS': 'Tajikistani Somoni', 'TMT': 'Turkmenistani Manat', 'TND': 'Tunisian Dinar', 'TOP': 'Tongan Paʻanga', 'TRY': 'Turkish Lira', 'TTD': 'Trinidad and Tobago Dollar', 'TWD': 'New Taiwan Dollar', 'TZS': 'Tanzanian Shilling', 'UAH': 'Ukrainian Hryvnia', 'UGX': 'Ugandan Shilling', 'USD': 'United States Dollar', 'UYU': 'Uruguayan Peso', 'UZS': 'Uzbekistan Som', 'VES': 'Sovereign Bolivar', 'VND': 'Vietnamese Dong', 'VUV': 'Vanuatu Vatu', 'WST': 'Samoan Tala', 'XAF': 'CFA Franc BEAC', 'XAG': 'Silver (troy ounce)', 'XAU': 'Gold (troy ounce)', 'XCD': 'East Caribbean Dollar', 'XCG': 'Caribbean Guilder', 'XDR': 'Special Drawing Rights', 'XOF': 'CFA Franc BCEAO', 'XPF': 'CFP Franc', 'YER': 'Yemeni Rial', 'ZAR': 'South African Rand', 'ZMK': 'Zambian Kwacha (pre-2013)', 'ZMW': 'Zambian Kwacha', 'ZWL': 'Zimbabwean Dollar'}}
    """
    url = 'https://api.exchangerate.host/list'
    params = {
        'access_key': os.getenv('CURRENCY_ACCESS_KEY'),
    }
    response = requests.get(url, params=params)
    response.raise_for_status()
    return response.json()




def get_currency_by_country(country_name: str) -> str:
    """
    Получить код валюты по названию страны

    :param country_name: Название страны (на русском или английском)
    :return: Код валюты (например, 'RUB', 'USD')
    :raises: ValueError если валюта не найдена
    """
    country_lower = country_name.lower().strip()

    if country_lower in COUNTRY_CURRENCY_MAP:
        return COUNTRY_CURRENCY_MAP[country_lower]

    # Проверяем частичное совпадение
    for country_key, currency in COUNTRY_CURRENCY_MAP.items():
        if country_lower in country_key or country_key in country_lower:
            return currency

    raise ValueError(f"Не удалось определить валюту для страны: {country_name}")

def convert_currency_cached(from_currency: str, to_currency: str, amount: float) -> dict:
    """
    Конвертация валюты с использованием кэша

    :param from_currency: Валюта, из которой конвертировать
    :param to_currency: Валюта, в которую конвертировать
    :param amount: Сумма для конвертации
    :return: Словарь с результатом
    """
    db = get_db_manager()

    # Проверяем кэш
    cached_rate = db.get_cached_rate(from_currency, to_currency)
    if cached_rate is not None:
        # Возвращаем результат на основе кэшированного курса
        result = amount * cached_rate
        return {
            'success': True,
            'query': {'from': from_currency, 'to': to_currency, 'amount': amount},
            'info': {'quote': cached_rate, 'cached': True},
            'result': result
        }

    # Если нет в кэше, делаем запрос к API
    api_result = convert_currency(from_currency, to_currency, amount)

    if api_result.get('success'):
        # Сохраняем в кэш
        rate = api_result['info']['quote']
        db.set_cached_rate(from_currency, to_currency, rate)

    return api_result

def check_currency_availability(from_currency: str, to_currency: str) -> bool:
    """
    Проверить доступность пары валют через API

    :param from_currency: Исходная валюта
    :param to_currency: Целевая валюта
    :return: True если пара доступна
    """
    try:
        # Делаем тестовый запрос с минимальной суммой
        result = convert_currency(from_currency, to_currency, 1)
        return result.get('success', False)
    except Exception:
        return False

if __name__ == "__main__":
    print(get_all_supported_currencies())