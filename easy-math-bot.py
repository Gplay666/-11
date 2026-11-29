import math
import random

from vk_api import VkApi
from vk_api.bot_longpoll import VkBotLongPoll, VkBotEventType

states = {}

HELP_TEXT = (
    'Команды:\n'
    'Начать - главное меню\n'
    'Уравнение - решить уравнение a*x^2 + b*x + c = 0\n'
    'Помощь - список команд\n'
    'Отмена - вернуться на шаг назад'
)


def get_config():
    config = {}
    with open('.env', encoding='utf-8') as file:
        for line in file:
            line = line.strip()
            if line:
                key, value = line.split('=', 1)
                config[key] = value
    return config


def send_message(api, peer_id, text):
    api.messages.send(
        peer_id=peer_id,
        message=text,
        random_id=random.randint(1, 2 ** 31 - 1)
    )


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


def get_question(step):
    if step == 'a':
        return 'Введите коэффициент a:'
    if step == 'b':
        return 'Введите коэффициент b:'
    return 'Введите коэффициент c:'


def main():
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

        peer_id = message['peer_id']
        text = message['text'].strip()
        command = text.lower()

        if command == 'начать':
            states.pop(peer_id, None)
            send_message(api, peer_id, 'Привет! Я решаю уравнения a*x^2 + b*x + c = 0.\n\n' + HELP_TEXT)
        elif command == 'помощь':
            send_message(api, peer_id, HELP_TEXT)
        elif command == 'отмена':
            if peer_id not in states:
                send_message(api, peer_id, 'Сейчас нечего отменять.\n\n' + HELP_TEXT)
            else:
                state = states[peer_id]
                if state['step'] == 'c':
                    state['step'] = 'b'
                    state.pop('b', None)
                    send_message(api, peer_id, 'Возврат на шаг назад. ' + get_question('b'))
                elif state['step'] == 'b':
                    state['step'] = 'a'
                    state.pop('a', None)
                    send_message(api, peer_id, 'Возврат на шаг назад. ' + get_question('a'))
                else:
                    states.pop(peer_id, None)
                    send_message(api, peer_id, 'Ввод отменён.\n\n' + HELP_TEXT)
        elif command == 'уравнение':
            states[peer_id] = {'step': 'a'}
            send_message(api, peer_id, get_question('a'))
        elif peer_id in states:
            state = states[peer_id]
            try:
                number = float(text.replace(',', '.'))
            except ValueError:
                send_message(api, peer_id, 'Нужно ввести число. ' + get_question(state['step']))
                continue

            if state['step'] == 'a':
                state['a'] = number
                state['step'] = 'b'
                send_message(api, peer_id, get_question('b'))
            elif state['step'] == 'b':
                state['b'] = number
                state['step'] = 'c'
                send_message(api, peer_id, get_question('c'))
            else:
                result = solve_equation(state['a'], state['b'], number)
                states.pop(peer_id, None)
                send_message(api, peer_id, result)
        else:
            send_message(api, peer_id, 'Неизвестная команда.\n\n' + HELP_TEXT)


if __name__ == '__main__':
    main()
