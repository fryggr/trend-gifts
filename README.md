# TrendBox MVP — TikTok Trends → Gifts

Парсим тренды TikTok → анализируем через Claude → показываем актуальные подарочные подборки.

## Стек
- **Backend**: Python / FastAPI
- **Парсинг TikTok**: Apify (`scraper-engine/tiktok-trending-hashtags-analytics`)
- **LLM-анализ**: Claude API (claude-sonnet)
- **Frontend**: Vanilla HTML/JS (один файл, без сборки)

---

## Быстрый старт

### 1. Установи зависимости
```bash
cd backend
pip install -r requirements.txt
```

### 2. Настрой ключи
```bash
cp .env.example .env
# Отредактируй .env — вставь APIFY_TOKEN и ANTHROPIC_API_KEY
```

**Где взять ключи:**
| Ключ | Где получить | Стоимость |
|------|-------------|-----------|
| `APIFY_TOKEN` | https://console.apify.com → Settings → Integrations | $5 бесплатно при регистрации |
| `ANTHROPIC_API_KEY` | https://console.anthropic.com/api-keys | ~$0.003 за запрос |

> ⚡ **Без ключей** сервер запустится в mock-режиме с тестовыми данными — удобно для разработки.

### 3. Запусти сервер
```bash
cd backend
uvicorn main:app --reload --port 8000
```

Открой: http://localhost:8000

---

## API

### `GET /api/trends`
Основной эндпоинт. Парсит тренды и анализирует через LLM.

**Параметры:**
- `hashtags` (опционально) — список хэштегов через запятую

**Пример:**
```
GET /api/trends?hashtags=selfcare,haircare,wellness
```

**Ответ:**
```json
{
  "trends_raw": [
    {
      "hashtag": "selfcare",
      "views": 2100000000,
      "videos_count": 45000000,
      "growth_pct": 12.3
    }
  ],
  "analyses": [
    {
      "hashtag": "selfcare",
      "category": "self-care",
      "intent": "Люди хотят позаботиться о себе и найти ритуалы расслабления",
      "gift_ideas": [
        {
          "name": "Spa-набор для дома",
          "price_min": 1200,
          "price_max": 3500,
          "emoji": "🛁"
        }
      ],
      "confidence": 0.95
    }
  ],
  "updated_at": "2026-03-20T12:34:56"
}
```

### `GET /api/health`
Проверка статуса и режима работы.

---

## Архитектура

```
Browser → FastAPI → Apify Actor (TikTok scraper)
                 ↓
              Claude API (trend → intent → category)
                 ↓
           Gift Catalog (category → products)
                 ↓
            Response JSON
```

---

## Roadmap

- [x] MVP: ручной каталог подарков + Apify + Claude
- [ ] Добавить WebSocket для real-time обновлений
- [ ] Кэш Redis (не парсить чаще раза в час)
- [ ] Персонализация: фильтр по получателю подарка
- [ ] Подключить реальный каталог товаров (YML/API магазина)
- [ ] Автоматический cron (обновление раз в день)
- [ ] Метрики: клики по карточкам → конверсия

---

## Кастомизация каталога

Отредактируй `GIFT_CATALOG` в `backend/main.py` — добавь реальные товары из своего магазина:

```python
GIFT_CATALOG = {
    "self-care": [
        {
            "name": "Название товара",
            "price_min": 1200,
            "price_max": 3500,
            "emoji": "🛁",
            "url": "https://yourshop.ru/product/123"  # опционально
        },
    ],
    ...
}
```
