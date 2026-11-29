#Этот бот вообще не часть задания, я его сделал чтобы вы всегда могли попробовать использовать ботов самостоятельно.
#А так как .env с ключём у меня один, переписывать ради этого ботов было лень, как и создавать группы, я сделал... это.
#Это почти полная копипаста, с немного поправленым порядком всяких там вещей и минимальным рефакторингом, чтобы названия не дублировались.
import json
import math
import random
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime

from vk_api import VkApi
from vk_api.bot_longpoll import VkBotLongPoll, VkBotEventType
from vk_api.keyboard import VkKeyboard

CBR_URL = 'https://www.cbr.ru/scripts/XML_daily.asp'
RETURN_COMMAND = 'вернуться к выбору ботов'

CURRENCIES = {
    'RUB': 'Рубль',
    'USD': 'Доллар',
    'EUR': 'Евро',
    'KZT': 'Тенге',
    'JPY': 'Йена'
}

BOTS = {
    '1': 'echo',
    'эхо-бот': 'echo',
    '2': 'math',
    'математический бот': 'math',
    '3': 'currency',
    'конвертер валют': 'currency'
}

MAIN_MENU_TEXT = (
    'Главное меню.\n\n'
    'Выберите бота:\n'
    '1. Эхо-бот\n'
    '2. Математический бот\n'
    '3. Конвертер валют\n\n'
    'Напишите номер или название бота.\n'
    'Внутри бота команда «Вернуться к выбору ботов» открывает это меню.'
)

ECHO_HELP = (
    'Эхо-бот.\n'
    'Напишите сообщение, и я повторю его.\n\n'
    'Команды:\n'
    'Начать - показать инструкцию\n'
    'Помощь - список команд\n'
    'Вернуться к выбору ботов - выйти в главное меню'
)

MATH_HELP = (
    'Команды:\n'
    'Начать - меню математического бота\n'
    'Уравнение - решить уравнение a*x^2 + b*x + c = 0\n'
    'Помощь - список команд\n'
    'Отмена - вернуться на шаг назад\n'
    'Вернуться к выбору ботов - выйти в главное меню'
)

CURRENCY_HELP = (
    'Команды:\n'
    'Начать - перевести сумму\n'
    'Помощь - список команд\n'
    'Отмена - сбросить перевод\n'
    'Вернуться к выбору ботов - выйти в главное меню'
)

active_bots = {}
math_states = {}
currency_states = {}

rates = {}
rates_date = ''
rates_updated_at = ''
last_update = 0


def get_config():
    config = {}
    with open('.env', encoding='utf-8') as file:
        for line in file:
            line = line.strip()
            if line:
                key, value = line.split('=', 1)
                config[key] = value
    return config


def send_message(api, peer_id, text, keyboard=None):
    params = {
        'peer_id': peer_id,
        'message': text,
        'random_id': random.randint(1, 2 ** 31 - 1)
    }
    if keyboard is not None:
        params['keyboard'] = keyboard
    api.messages.send(**params)


def handle_echo(api, peer_id, text):
    command = text.lower()

    if command == 'начать':
        send_message(api, peer_id, 'Эхо-бот запущен.\n\n' + ECHO_HELP)
    elif command == 'помощь':
        send_message(api, peer_id, ECHO_HELP)
    elif command == 'отмена':
        send_message(api, peer_id, 'В эхо-боте нечего отменять.\n\n' + ECHO_HELP)
    elif text.strip() == '':
        print('peer_id:', peer_id, '| text:', text)
        send_message(api, peer_id, 'Вы отправили сообщение без текста')
    else:
        print('peer_id:', peer_id, '| text:', text)
        send_message(api, peer_id, 'Эхо: ' + text)


def format_number(value):
    value = round(value, 4)
    if value == 0:
        value = 0.0
    return str(value)


def solve_equation(a, b, c):
    if a == 0:
        if b == 0:
            if c == 0:
                return 'x - любое число (0 = 0).'
            return 'Корней нет.'
        x = -c / b
        return 'Это линейное уравнение. x = ' + format_number(x)

    discriminant = b * b - 4 * a * c
    if discriminant < 0:
        return 'D = ' + format_number(discriminant) + '. Действительных корней нет.'
    if discriminant == 0:
        x = -b / (2 * a)
        return 'D = 0. x = ' + format_number(x)

    root = math.sqrt(discriminant)
    x1 = (-b - root) / (2 * a)
    x2 = (-b + root) / (2 * a)
    return 'D = ' + format_number(discriminant) + '. x1 = ' + format_number(x1) + ', x2 = ' + format_number(x2)


def get_math_question(step):
    if step == 'a':
        return 'Введите коэффициент a:'
    if step == 'b':
        return 'Введите коэффициент b:'
    return 'Введите коэффициент c:'


def handle_math(api, peer_id, text):
    command = text.lower()

    if command == 'начать':
        math_states.pop(peer_id, None)
        send_message(api, peer_id, 'Привет! Я решаю уравнения a*x^2 + b*x + c = 0.\n\n' + MATH_HELP)
    elif command == 'помощь':
        send_message(api, peer_id, MATH_HELP)
    elif command == 'отмена':
        if peer_id not in math_states:
            send_message(api, peer_id, 'Сейчас нечего отменять.\n\n' + MATH_HELP)
        else:
            state = math_states[peer_id]
            if state['step'] == 'c':
                state['step'] = 'b'
                state.pop('b', None)
                send_message(api, peer_id, 'Возврат на шаг назад. ' + get_math_question('b'))
            elif state['step'] == 'b':
                state['step'] = 'a'
                state.pop('a', None)
                send_message(api, peer_id, 'Возврат на шаг назад. ' + get_math_question('a'))
            else:
                math_states.pop(peer_id, None)
                send_message(api, peer_id, 'Ввод отменён.\n\n' + MATH_HELP)
    elif command == 'уравнение':
        math_states[peer_id] = {'step': 'a'}
        send_message(api, peer_id, get_math_question('a'))
    elif peer_id in math_states:
        state = math_states[peer_id]
        try:
            number = float(text.replace(',', '.'))
        except ValueError:
            send_message(api, peer_id, 'Нужно ввести число. ' + get_math_question(state['step']))
            return

        if state['step'] == 'a':
            state['a'] = number
            state['step'] = 'b'
            send_message(api, peer_id, get_math_question('b'))
        elif state['step'] == 'b':
            state['b'] = number
            state['step'] = 'c'
            send_message(api, peer_id, get_math_question('c'))
        else:
            result = solve_equation(state['a'], state['b'], number)
            math_states.pop(peer_id, None)
            send_message(api, peer_id, result)
    else:
        send_message(api, peer_id, 'Неизвестная команда.\n\n' + MATH_HELP)


def load_rates():
    response = urllib.request.urlopen(CBR_URL, timeout=15)
    root = ET.fromstring(response.read())
    if root.tag != 'ValCurs':
        raise ValueError('Неверный ответ ЦБ РФ')

    new_rates = {'RUB': 1.0}
    for valute in root.findall('Valute'):
        code = valute.find('CharCode').text
        if code in CURRENCIES:
            nominal = float(valute.find('Nominal').text.replace(',', '.'))
            value = float(valute.find('Value').text.replace(',', '.'))
            new_rates[code] = value / nominal

    for code in CURRENCIES:
        if code not in new_rates:
            raise ValueError('Нет курса для ' + code)

    return new_rates, root.get('Date')

#Я знаю, что было сказано использовать другой сайт, но там нужно регаться и получать ключ, а это морока, так что я нашёл открытый API центробанка, лол
def update_rates():
    global rates, rates_date, rates_updated_at, last_update
    last_update = time.time()
    try:
        new_rates, date = load_rates()
    except Exception as error:
        print('Не удалось обновить курсы:', error)
        return False

    rates = new_rates
    rates_date = date
    rates_updated_at = datetime.now().strftime('%d.%m.%Y %H:%M')
    print('Курсы ЦБ РФ на', rates_date, 'обновлены', rates_updated_at)
    return True


def get_currency_keyboard():
    keyboard = VkKeyboard(inline=True)
    for index, code in enumerate(CURRENCIES):
        if index == 3:
            keyboard.add_line()
        keyboard.add_button(
            CURRENCIES[code] + ' (' + code + ')',
            payload=json.dumps({'currency': code})
        )
    return keyboard.get_keyboard()


def get_payload_currency(message):
    payload = message.get('payload')
    if not payload:
        return None
    try:
        data = json.loads(payload)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    code = data.get('currency')
    if code in CURRENCIES:
        return code
    return None


def get_rate_info():
    return 'Источник: ЦБ РФ (cbr.ru), курс на ' + rates_date + ', обновлено ' + rates_updated_at


def get_amount_question(state):
    return 'Введите сумму в ' + CURRENCIES[state['from']] + ' (' + state['from'] + '):'


def handle_currency(api, peer_id, message, text):
    command = text.lower()

    if command == 'начать':
        currency_states.pop(peer_id, None)
        if not rates and not update_rates():
            send_message(api, peer_id, 'Курсы валют сейчас недоступны. Попробуйте позже.')
            return
        currency_states[peer_id] = {'step': 'from'}
        send_message(api, peer_id, 'Выберите исходную валюту:', get_currency_keyboard())
    elif command == 'помощь':
        send_message(api, peer_id, CURRENCY_HELP)
    elif command == 'отмена':
        if peer_id in currency_states:
            currency_states.pop(peer_id, None)
            send_message(api, peer_id, 'Выбор отменён.\n\n' + CURRENCY_HELP)
        else:
            send_message(api, peer_id, 'Сейчас нечего отменять.\n\n' + CURRENCY_HELP)
    elif peer_id in currency_states:
        state = currency_states[peer_id]

        if state['step'] == 'from' or state['step'] == 'to':
            code = get_payload_currency(message)
            if code is None:
                send_message(api, peer_id, 'Выберите валюту кнопкой ниже.', get_currency_keyboard())
                return

            if state['step'] == 'from':
                state['from'] = code
                state['step'] = 'to'
                send_message(api, peer_id, 'Выберите целевую валюту:', get_currency_keyboard())
            else:
                state['to'] = code
                state['step'] = 'amount'
                send_message(api, peer_id, get_amount_question(state))
        else:
            try:
                amount = float(text.replace(',', '.'))
            except ValueError:
                amount = 0

            if not math.isfinite(amount) or amount <= 0:
                send_message(api, peer_id, 'Введите положительное число. ' + get_amount_question(state))
                return

            from_code = state['from']
            to_code = state['to']
            result = amount * rates[from_code] / rates[to_code]
            rate = rates[from_code] / rates[to_code]
            currency_states.pop(peer_id, None)

            answer = (
                str(round(amount, 2)) + ' ' + from_code + ' = ' + str(round(result, 2)) + ' ' + to_code + '\n' +
                'Курс: 1 ' + from_code + ' = ' + str(round(rate, 4)) + ' ' + to_code + '\n' +
                get_rate_info()
            )
            send_message(api, peer_id, answer)
    else:
        send_message(api, peer_id, 'Неизвестная команда.\n\n' + CURRENCY_HELP)


def start_bot(api, peer_id, bot_name):
    if bot_name == 'echo':
        send_message(api, peer_id, 'Эхо-бот запущен.\n\n' + ECHO_HELP)
    elif bot_name == 'math':
        handle_math(api, peer_id, 'начать')
    else:
        handle_currency(api, peer_id, {}, 'начать')


def handle_message(api, message):
    peer_id = message['peer_id']
    text = message['text'].strip()
    command = text.lower()

    if command == RETURN_COMMAND:
        active_bots.pop(peer_id, None)
        math_states.pop(peer_id, None)
        currency_states.pop(peer_id, None)
        send_message(api, peer_id, MAIN_MENU_TEXT)
        return

    bot_name = active_bots.get(peer_id)

    if bot_name is None:
        if command in BOTS:
            bot_name = BOTS[command]
            active_bots[peer_id] = bot_name
            start_bot(api, peer_id, bot_name)
        elif command == 'начать' or command == 'помощь':
            send_message(api, peer_id, MAIN_MENU_TEXT)
        elif command == 'отмена':
            send_message(api, peer_id, 'Сейчас нечего отменять.\n\n' + MAIN_MENU_TEXT)
        else:
            send_message(api, peer_id, 'Неизвестная команда.\n\n' + MAIN_MENU_TEXT)
    elif bot_name == 'echo':
        handle_echo(api, peer_id, text)
    elif bot_name == 'math':
        handle_math(api, peer_id, text)
    else:
        handle_currency(api, peer_id, message, text)


def main():
    update_rates()

    config = get_config()
    vk = VkApi(token=config['VK_API'])
    api = vk.get_api()
    long_poll = VkBotLongPoll(vk, int(config['GROUP_ID']))

    for event in long_poll.listen():
        if event.type != VkBotEventType.MESSAGE_NEW:
            continue

        message = event.object.message
        if message['from_id'] < 0:
            continue

        if time.time() - last_update >= 24 * 60 * 60:
            update_rates()

        handle_message(api, message)


if __name__ == '__main__':
    main()
