import json

from ecom_common.redis_client import get_redis

redis_client = get_redis(db=0)

CACHE_TTL = 300


def get_cached_recommendations(customer_id):

    key = f"recs:{customer_id}"

    data = redis_client.get(key)

    if data:

        return json.loads(data)

    return None


def cache_recommendations(customer_id, recommendations):

    key = f"recs:{customer_id}"

    redis_client.setex(key, CACHE_TTL, json.dumps(recommendations))


def invalidate_recommendation_cache(customer_id):

    key = f"recs:{customer_id}"

    redis_client.delete(key)
