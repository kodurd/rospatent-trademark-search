<div align="center">

# ТЗ · поиск товарных знаков

**Локальный поиск по реестру Роспатента — по названию бренда и по логотипу.**

Один файл с клиентом, один с сервером, одна страница интерфейса.<br>
Без токенов, без сборки, без зависимостей на фронтенде.

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![License](https://img.shields.io/badge/License-MIT-3DA639?style=flat-square)](LICENSE)
![Token](https://img.shields.io/badge/API%20token-not%20required-f2c14e?style=flat-square)

</div>

---

## ✨ Возможности

| | |
|---|---|
| 🔤 **Словесный поиск** | нечёткое `fuzzy` или точное `match` совпадение |
| 🖼 **Поиск по изображению** | загрузка или перетаскивание, поиск визуально похожих обозначений |
| 🗂 **Наборы данных** | товарные знаки РФ, общеизвестные, международные |
| 🃏 **Карточки результата** | изображение знака, номер, статус, правообладатель, классы МКТУ, ссылка в ФИПС |
| 📄 **Пагинация** | первая / назад / вперёд / последняя, переход по номеру страницы |
| ⚡ **Кэш на 10 минут** | одинаковые запросы не тратят дневной лимит |
| 🪶 **Ноль сборки** | интерфейс — один HTML-файл |

## 🚀 Быстрый старт

```bash
pip install -r requirements.txt
python app.py
```

Открыть **[http://127.0.0.1:8731](http://127.0.0.1:8731)**

> [!TIP]
> На Windows проще двойным кликом по **`start.bat`** — он сам поставит зависимости и откроет браузер.

## 🧠 Как это работает

Сайт Роспатента — SPA, которая ищет не по HTTP, а через **Socket.IO поверх WebSocket**.
Проект говорит на том же протоколе, поэтому доступны оба вида поиска, включая картинки.

```mermaid
sequenceDiagram
    participant C as Клиент
    participant S as searchplatform

    C->>S: connect wss://…/socket.io/?EIO=4&transport=websocket
    S-->>C: 0{"sid": …}
    C->>S: 40/search,
    S-->>C: 40/search,{"sid": …}
    C->>S: 42/search,["send_task", payload]
    S-->>C: 42/search,["send_results", {…}]
    Note over C,S: сервер шлёт "2" → клиент отвечает "3"
```

<details>
<summary><b>Payload запроса</b> — обычный HTTP-запрос, который сервер выполняет за нас</summary>

<br>

```json
{
  "method": "POST",
  "service_name": "esi-search",
  "service_path": "/api/v1/search",
  "params": { "page": 1, "size": 10 },
  "data": {
    "query": {
      "data": {
        "search_query": "ромашка",
        "parameters": { "search_kind_id": "fuzzy" }
      },
      "type": "search_letter"
    },
    "filter": {},
    "info": "<base64>",
    "oisType": "trademarks"
  }
}
```

</details>

<details>
<summary><b>Поиск по изображению</b> — меняется только <code>query</code></summary>

<br>

```json
{
  "data": {
    "search_kind_id": "tmk_image",
    "data_sources": ["trademarks"],
    "images": [{ "file": "<base64>", "file_name": "logo.png", "bbox": [] }],
    "primary": 0
  },
  "type": "search_image"
}
```

</details>

> [!IMPORTANT]
> Поле `info` обязательно. Это base64 от строки `<ip>;<id>-<фамилия>-<имя>-<email>-<орг>`.
> Без него сервер отвечает «уменьшите размер запроса». Для анонимного клиента поля пользователя — `undefined`.

## 🐍 Python API

```python
from ros_patent_api import search_text, search_image

res = search_text("ромашка", kind="fuzzy")        # или kind="match"
res.total, res.page, res.pages, res.per_page
res.items[0]["appl_number"]                       # номер заявки
res.items[0]["holders"]                           # правообладатель

with open("logo.png", "rb") as f:
    res = search_image(f.read(), kind="trademarks")   # или kind="designs"
```

Всё асинхронное из коробки. Для скриптов — синхронные обёртки:

```python
from ros_patent_api import search_text_sync
res = search_text_sync("ромашка", size=50)
```

## 🗺 Эндпоинты

| Метод | Путь | Назначение |
|:-----:|------|------------|
| `GET` | `/search/letter?q=…&kind=fuzzy&page=1&size=10&sources=trademarks` | словесный поиск |
| `POST` | `/search/image` — multipart: `file`, `search_kind_id` | поиск по картинке |
| `GET` | `/api/health` | проверка сервера |

## 📁 Структура

```
.
├── ros_patent_api.py     клиент: протокол, запросы, результат
├── app.py                HTTP-сервер и два эндпоинта
├── static/index.html     интерфейс
├── requirements.txt
└── start.bat             запуск в один клик
```

## ⚠️ Ограничения

- Слушает только `127.0.0.1` — наружу не открывается.
- Канал недокументированный: при обновлении сайта протокол может измениться.
- Не больше трёх одновременных запросов (`LIMITER` в `app.py`).
- **100 запросов в сутки** с одного IP. При превышении сервер вернёт
  «Вы превысили максимально допустимое значение 100 запросов в сутки».
- Часть старых регистраций в реестре без оцифрованного изображения — это данные, а не ошибка.

> [!WARNING]
> Проект не связан с ФИПС и Роспатентом. Предназначен для точечных запросов
> и ознакомительных целей, **не для массовой выгрузки реестра**. Данные реестра
> могут содержать персональные данные — не сохраняйте и не распространяйте
> выгрузки. Ответственность за использование — на пользователе.

---

<div align="center">

[![MIT](https://img.shields.io/badge/license-MIT-3DA639?style=for-the-badge)](LICENSE)

MIT © [kodurd](https://github.com/kodurd)

</div>