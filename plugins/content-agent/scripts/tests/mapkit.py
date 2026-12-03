"""Builders for topical-map dictionaries shared by the map tests."""
from __future__ import annotations


def page(page_id, keyword, volume=100, kd=None, role="supporting", links=(), status="planned", url=None,
         content_type="blog_post", content_format="guide", **extra):
    return {
        "id": page_id,
        "main_keyword": keyword,
        "secondary_keywords": [],
        "search_volume": volume,
        "keyword_difficulty": kd,
        "classification": {
            "intent": "informational", "content_type": content_type, "content_format": content_format,
            "content_angle": None, "confidence": 0.72,
            "serp_features": [], "classified_at": "2026-12-03",
        },
        "role": role,
        "priority": 1,
        "links_to": list(links),
        "status": status,
        "url": url,
        **extra,
    }


def cluster(cluster_id, pages):
    return {"id": cluster_id, "title": cluster_id, "pages": list(pages)}


def pillar(pillar_id, hub_page, clusters):
    return {"id": pillar_id, "title": pillar_id, "hub_page": hub_page, "clusters": list(clusters)}


def map_of(*pillars):
    return {"niche": "demo", "updated_at": "2026-12-03", "pillars": list(pillars)}
