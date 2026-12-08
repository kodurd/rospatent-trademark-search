# ТЗ · поиск товарных знаков

Локальный поиск по реестру Роспатента: по названию бренда и по изображению логотипа.

Один Python-файл с клиентом, один с сервером, одна страница интерфейса.

---

## Быстрый старт

```bash
pip install -r requirements.txt
python app.py
```

Открыть **http://127.0.0.1:8731**

Или двойным кликом по `start.bat` — он поставит сервер и откроет браузер.

---

## Что умеет

| Поиск | Параметры |
|---|---|
| **Словесный** | нечёткий `fuzzy` / точный `match`, наборы данных, страница, размер страницы |
| **По изображению** | товарные знаки `tmk_image` / промышленные образцы `dgn_image` |

Наборы данных: `trademarks`, `known_trademarks`, `international_trademarks`.

---

## Как это работает

Сайт Роспатента — SPA, которая ходит в поиск не по HTTP, а через
**Socket.IO поверх WebSocket**. Мы используем тот же канал, поэтому доступны
оба вида поиска, включая поиск по картинке.

```
1. connect   wss://searchplatform.rospatent.gov.ru/socket.io/?EIO=4&transport=websocket
2. recv     0{"sid": ...}
3. send     40/search,
   recv     40/search,{"sid": ...}
4. send     42/search,["send_task", payload]
5. recv     42/search,["send_results", {...}]
6. ping     recv 2  →  send 3
```

`payload` — обычный HTTP-запрос, который сервер выполняет за нас:

```json
{
  "method": "POST",
  "service_name": "esi-search",
  "service_path": "/api/v1/search",
  "params": {"page": 1, "size": 10},
  "data": {
    "query": {
      "data": {"search_query": "ромашка", "parameters": {"search_kind_id": "fuzzy"}},
      "type": "search_letter"
    },
    "filter": {},
    "info": "<base64>",
    "oisType": "trademarks"
  }
}
```

**Поле `info` обязательно.** Это base64 от строки
`<ip>;<id>-<фамилия>-<имя>-<email>-<орг>`. Без него сервер отвечает
«уменьшите размер запроса». Для анонимного клиента поля пользователя — `undefined`.

Для картинки меняется только `query`:

```json
{
  "data": {
    "search_kind_id": "tmk_image",
    "data_sources": ["trademarks"],
    "images": [{"file": "<base64>", "file_name": "logo.png", "bbox": []}],
    "primary": 0
  },
  "type": "search_image"
}
```

---

## API клиента

```python
from ros_patent_api import search_text, search_image

res = search_text("ромашка", kind="fuzzy")     # или kind="match"
res.total        # 317
res.page, res.pages, res.per_page
res.items[0]["appl_number"]        # номер заявки
res.items[0]["holders"]            # правообладатель
res.items[0]["files"][0]["file_url"]

with open("logo.png", "rb") as f:
    res = search_image(f.read(), kind="trademarks")   # или kind="designs"

# синхронные версии для скриптов
from ros_patent_api import search_text_sync
res = search_text_sync("ромашка", size=50)
```

Всё асинхронное из коробки; `search_text_sync` / `search_image_sync` — обёртки.

---

## Структура

```
.
├── ros_patent_api.py     # клиент: протокол, запросы, результат
├── app.py                # HTTP-сервер и два эндпоинта
├── static/index.html     # интерфейс (без сборки и зависимостей)
├── requirements.txt
└── start.bat             # запуск в один клик
```

Эндпоинты:

| Метод | Путь | Назначение |
|---|---|---|
| `GET` | `/search/letter?q=…&kind=fuzzy&page=1&size=10&sources=trademarks` | словесный поиск |
| `POST` | `/search/image` (multipart: `file`, `search_kind_id`) | поиск по картинке |
| `GET` | `/api/health` | проверка сервера |

---

## Ограничения

- Только `127.0.0.1` — наружу не открывается.
- Канал недокументированный: при обновлении сайта протокол может измениться.
- Не более трёх одновременных запросов (`LIMITER` в `app.py`).
- Роспатент даёт **100 запросов в сутки** с одного IP. При превышении сервер
  возвращает «Вы превысили максимально допустимое значение 100 запросов в сутки».
  Поэтому одинаковые запросы кэшируются на 10 минут (`CACHE_TTL` в `app.py`).
- Часть старых регистраций в реестре без оцифрованного изображения — это данные,
  а не ошибка.

---

## Правовое положение

Проект не связан с ФИПС и Роспатентом. Предназначен для точечных запросов
и ознакомительных целей, **не для массовой выгрузки реестра**. Публикуемые
данные реестра могут содержать персональные данные — не сохраняйте и не
распространяйте выгрузки. Ответственность за использование — на пользователе.

---

MIT © [kodurd](https://github.com/kodurd)