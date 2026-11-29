import random

from vk_api import VkApi
from vk_api.bot_longpoll import VkBotLongPoll, VkBotEventType


def get_config():
    config = {}
    with open('.env', encoding='utf-8') as file:
        for line in file:
            line = line.strip()
            if line:
                key, value = line.split('=', 1)
                config[key] = value
    return config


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
        text = message['text']
        print('peer_id:', peer_id, '| text:', text)

        if text.strip() == '':
            answer = 'Вы отправили сообщение без текста'
        else:
            answer = 'Эхо: ' + text

        api.messages.send(
            peer_id=peer_id,
            message=answer,
            random_id=random.randint(1, 2 ** 31 - 1)
        )


if __name__ == '__main__':
    main()
