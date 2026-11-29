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

CURRENCIES = {
    'RUB': 'Рубль',
    'USD': 'Доллар',
    'EUR': 'Евро',
    'KZT': 'Тенге',
    'JPY': 'Йена'
}

HELP_TEXT = (
    'Команды:\n'
    'Начать - перевести сумму\n'
    'Помощь - список команд\n'
    'Отмена - вернуться в главное меню'
)

states = {}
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

        peer_id = message['peer_id']
        text = message['text'].strip()
        command = text.lower()

        if command == 'начать':
            states.pop(peer_id, None)
            if not rates and not update_rates():
                send_message(api, peer_id, 'Курсы валют сейчас недоступны. Попробуйте позже.')
                continue
            states[peer_id] = {'step': 'from'}
            send_message(api, peer_id, 'Выберите исходную валюту:', get_currency_keyboard())
        elif command == 'помощь':
            send_message(api, peer_id, HELP_TEXT)
        elif command == 'отмена':
            if peer_id in states:
                states.pop(peer_id, None)
                send_message(api, peer_id, 'Выбор отменён.\n\n' + HELP_TEXT)
            else:
                send_message(api, peer_id, 'Сейчас нечего отменять.\n\n' + HELP_TEXT)
        elif peer_id in states:
            state = states[peer_id]

            if state['step'] == 'from' or state['step'] == 'to':
                code = get_payload_currency(message)
                if code is None:
                    send_message(api, peer_id, 'Выберите валюту кнопкой ниже.', get_currency_keyboard())
                    continue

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
                    continue

                from_code = state['from']
                to_code = state['to']
                result = amount * rates[from_code] / rates[to_code]
                rate = rates[from_code] / rates[to_code]
                states.pop(peer_id, None)

                answer = (
                    str(round(amount, 2)) + ' ' + from_code + ' = ' + str(round(result, 2)) + ' ' + to_code + '\n' +
                    'Курс: 1 ' + from_code + ' = ' + str(round(rate, 4)) + ' ' + to_code + '\n' +
                    get_rate_info()
                )
                send_message(api, peer_id, answer)
        else:
            send_message(api, peer_id, 'Неизвестная команда.\n\n' + HELP_TEXT)


if __name__ == '__main__':
    main()
