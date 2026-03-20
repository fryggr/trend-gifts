"""
TrendBox MVP — TikTok Trends → Gifts
FastAPI backend: парсинг через Apify + анализ через Claude API
"""

import os
import json
import httpx
from datetime import datetime
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import Optional
import asyncio

app = FastAPI(title="TrendBox API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── ENV ───────────────────────────────────────────────────────────────────────
APIFY_TOKEN      = os.getenv("APIFY_TOKEN", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# ── GIFT CATEGORIES (маппинг) ─────────────────────────────────────────────────
GIFT_CATALOG = {
    "self-care": [
        {"name": "Spa-набор для дома", "price_min": 1200, "price_max": 3500, "emoji": "🛁"},
        {"name": "Аромадиффузор + масла", "price_min": 800, "price_max": 2200, "emoji": "🕯️"},
        {"name": "Набор для ванны (бомбочки, соли)", "price_min": 600, "price_max": 1800, "emoji": "🫧"},
    ],
    "haircare": [
        {"name": "Профессиональная маска для волос", "price_min": 500, "price_max": 2500, "emoji": "💆"},
        {"name": "Набор косметики Mirsi", "price_min": 1500, "price_max": 4000, "emoji": "✨"},
        {"name": "Расчёска + термозащита", "price_min": 700, "price_max": 1800, "emoji": "💇"},
    ],
    "morning-routine": [
        {"name": "Умный будильник + свет", "price_min": 2000, "price_max": 5000, "emoji": "🌅"},
        {"name": "Дневник привычек", "price_min": 400, "price_max": 1200, "emoji": "📓"},
        {"name": "Набор для утреннего ритуала", "price_min": 900, "price_max": 2800, "emoji": "☕"},
    ],
    "wellness": [
        {"name": "Набор для медитации", "price_min": 1000, "price_max": 3000, "emoji": "🧘"},
        {"name": "Фитнес-браслет", "price_min": 2500, "price_max": 8000, "emoji": "⌚"},
        {"name": "Травяные чаи + акупрессурный коврик", "price_min": 800, "price_max": 2500, "emoji": "🌿"},
    ],
    "skincare": [
        {"name": "Корейский уходовый сет", "price_min": 1200, "price_max": 4500, "emoji": "🌸"},
        {"name": "Нефритовый роллер + сыворотка", "price_min": 700, "price_max": 2200, "emoji": "💚"},
        {"name": "Маски для лица (10 шт.)", "price_min": 400, "price_max": 1500, "emoji": "🎭"},
    ],
    "cozy-home": [
        {"name": "Плед + термокружка", "price_min": 1500, "price_max": 3500, "emoji": "🏡"},
        {"name": "Ароматические свечи ручной работы", "price_min": 600, "price_max": 2000, "emoji": "🕯️"},
        {"name": "Уютный набор для чаепития", "price_min": 900, "price_max": 2800, "emoji": "🫖"},
    ],
    "productivity": [
        {"name": "Умный планировщик + ручки", "price_min": 800, "price_max": 2500, "emoji": "📊"},
        {"name": "Настольный органайзер", "price_min": 600, "price_max": 1800, "emoji": "🗂️"},
        {"name": "Подарочная коробка с книгами", "price_min": 1200, "price_max": 3000, "emoji": "📚"},
    ],
    "general": [
        {"name": "Универсальный подарочный набор", "price_min": 1000, "price_max": 3000, "emoji": "🎁"},
        {"name": "Сертификат на впечатления", "price_min": 2000, "price_max": 10000, "emoji": "🎟️"},
    ]
}


# ── SCHEMAS ───────────────────────────────────────────────────────────────────
class TrendItem(BaseModel):
    hashtag: str
    views: int
    videos_count: int
    growth_pct: Optional[float] = None

class TrendAnalysis(BaseModel):
    hashtag: str
    category: str
    intent: str
    gift_ideas: list
    confidence: float

class TrendsResponse(BaseModel):
    trends_raw: list[TrendItem]
    analyses: list[TrendAnalysis]
    updated_at: str


# ── APIFY: получить тренды ────────────────────────────────────────────────────
async def fetch_tiktok_trends(hashtags: list[str] | None = None) -> list[TrendItem]:
    """
    Запускает Apify Actor для получения трендовых хэштегов TikTok.
    Actor: scraper-engine/tiktok-trending-hashtags-analytics
    """
    if not APIFY_TOKEN:
        # MOCK данные если нет токена — для локальной разработки
        return _mock_trends()

    actor_id = "scraper-engine~tiktok-trending-hashtags-analytics"
    run_url = f"https://api.apify.com/v2/acts/{actor_id}/runs?token={APIFY_TOKEN}"

    payload = {
        "hashtags": hashtags or ["selfcare", "haircare", "morningroutine", "wellness", "skincare"],
        "resultsPerPage": 20,
        "country": "RU"
    }

    async with httpx.AsyncClient(timeout=120) as client:
        # Запустить Actor
        run_resp = await client.post(run_url, json=payload)
        if run_resp.status_code != 201:
            raise HTTPException(500, f"Apify run failed: {run_resp.text}")

        run_data = run_resp.json()
        run_id = run_data["data"]["id"]

        # Ждём завершения
        for _ in range(30):
            await asyncio.sleep(4)
            status_resp = await client.get(
                f"https://api.apify.com/v2/actor-runs/{run_id}?token={APIFY_TOKEN}"
            )
            status = status_resp.json()["data"]["status"]
            if status == "SUCCEEDED":
                break
            elif status in ("FAILED", "ABORTED"):
                raise HTTPException(500, f"Apify Actor failed: {status}")

        # Получить результаты
        dataset_id = run_data["data"]["defaultDatasetId"]
        items_resp = await client.get(
            f"https://api.apify.com/v2/datasets/{dataset_id}/items?token={APIFY_TOKEN}&format=json"
        )
        items = items_resp.json()

    result = []
    for item in items:
        result.append(TrendItem(
            hashtag=item.get("hashtag", ""),
            views=item.get("views", 0),
            videos_count=item.get("videoCount", 0),
            growth_pct=item.get("growthRate", None),
        ))

    return sorted(result, key=lambda x: x.views, reverse=True)[:10]


# ── CLAUDE: анализ трендов ────────────────────────────────────────────────────
async def analyze_trends_with_llm(trends: list[TrendItem]) -> list[TrendAnalysis]:
    """
    Отправляет тренды в Claude API.
    Claude определяет категорию, intent и маппит на подарки.
    """
    if not ANTHROPIC_API_KEY:
        return _mock_analyses(trends)

    trends_text = "\n".join([
        f"- #{t.hashtag} (просмотры: {t.views:,}, видео: {t.videos_count})"
        for t in trends
    ])

    prompt = f"""Ты эксперт по трендам и подарочным наборам. 
Проанализируй следующие тренды из TikTok и для каждого определи:
1. category — одна из: self-care, haircare, morning-routine, wellness, skincare, cozy-home, productivity, general
2. intent — что именно хотят люди (1 предложение, по-русски)
3. confidence — уверенность 0.0-1.0

Тренды:
{trends_text}

Ответь ТОЛЬКО валидным JSON массивом, без markdown, без пояснений:
[
  {{
    "hashtag": "selfcare",
    "category": "self-care",
    "intent": "Люди хотят ухаживать за собой и расслабляться",
    "confidence": 0.95
  }},
  ...
]"""

    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 1000,
                "messages": [{"role": "user", "content": prompt}]
            }
        )

    if resp.status_code != 200:
        raise HTTPException(500, f"Claude API error: {resp.text}")

    raw = resp.json()["content"][0]["text"].strip()
    # Убираем возможные markdown блоки
    raw = raw.replace("```json", "").replace("```", "").strip()
    llm_results = json.loads(raw)

    analyses = []
    for item in llm_results:
        category = item.get("category", "general")
        gifts = GIFT_CATALOG.get(category, GIFT_CATALOG["general"])
        analyses.append(TrendAnalysis(
            hashtag=item["hashtag"],
            category=category,
            intent=item["intent"],
            gift_ideas=gifts,
            confidence=item.get("confidence", 0.7),
        ))

    return analyses


# ── MOCK данные (fallback без API-ключей) ─────────────────────────────────────
def _mock_trends() -> list[TrendItem]:
    return [
        TrendItem(hashtag="selfcare", views=2_100_000_000, videos_count=45_000_000, growth_pct=12.3),
        TrendItem(hashtag="haircare", views=1_700_000_000, videos_count=32_000_000, growth_pct=8.1),
        TrendItem(hashtag="morningroutine", views=980_000_000, videos_count=18_000_000, growth_pct=15.7),
        TrendItem(hashtag="skincare", views=3_200_000_000, videos_count=67_000_000, growth_pct=5.2),
        TrendItem(hashtag="wellness", views=750_000_000, videos_count=12_000_000, growth_pct=22.4),
        TrendItem(hashtag="cozyhome", views=620_000_000, videos_count=9_500_000, growth_pct=18.9),
    ]

def _mock_analyses(trends: list[TrendItem]) -> list[TrendAnalysis]:
    mapping = {
        "selfcare":      ("self-care",      "Люди хотят позаботиться о себе и найти ритуалы расслабления"),
        "haircare":      ("haircare",        "Люди ищут профессиональный уход за волосами в домашних условиях"),
        "morningroutine":("morning-routine", "Люди хотят выстроить продуктивное утро и лучше начинать день"),
        "skincare":      ("skincare",        "Люди ищут эффективные средства для ухода за кожей лица"),
        "wellness":      ("wellness",        "Люди стремятся к балансу между телом и ментальным здоровьем"),
        "cozyhome":      ("cozy-home",       "Люди хотят создать уютную атмосферу дома"),
        "productivity":  ("productivity",    "Люди хотят организовать время и повысить эффективность"),
    }
    result = []
    for t in trends:
        cat, intent = mapping.get(t.hashtag, ("general", "Популярный тренд, актуальный подарок"))
        result.append(TrendAnalysis(
            hashtag=t.hashtag,
            category=cat,
            intent=intent,
            gift_ideas=GIFT_CATALOG.get(cat, GIFT_CATALOG["general"]),
            confidence=0.85,
        ))
    return result


# ── ROUTES ────────────────────────────────────────────────────────────────────
@app.get("/api/trends", response_model=TrendsResponse)
async def get_trends(hashtags: str | None = None):
    """
    Главный эндпоинт:
    1. Парсит тренды с TikTok через Apify
    2. Анализирует через Claude
    3. Возвращает подборки подарков
    
    ?hashtags=selfcare,haircare,wellness — опциональная фильтрация
    """
    tag_list = hashtags.split(",") if hashtags else None

    trends_raw = await fetch_tiktok_trends(tag_list)
    analyses   = await analyze_trends_with_llm(trends_raw)

    return TrendsResponse(
        trends_raw=trends_raw,
        analyses=analyses,
        updated_at=datetime.now().isoformat(),
    )

@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "apify_configured": bool(APIFY_TOKEN),
        "claude_configured": bool(ANTHROPIC_API_KEY),
        "mode": "live" if (APIFY_TOKEN and ANTHROPIC_API_KEY) else "mock"
    }

# Статика (фронт)
app.mount("/", StaticFiles(directory="../frontend", html=True), name="static")
