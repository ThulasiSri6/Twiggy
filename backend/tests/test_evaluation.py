import json
from time import monotonic
from types import SimpleNamespace

import pytest

from app.config import DATASET_DIR
from scripts.eval_pacing import GroqPacer, reset_seconds
from scripts.eval_scoring import Catalog, Intent, score
from scripts.evaluate import SMOKE, load_checkpoint, parse_ids
from scripts.seed import load_catalog


def fixtures():
    rows = json.loads((DATASET_DIR / "intents.json").read_bytes())
    intents = {row["id"]: Intent(**row) for row in rows}
    restaurants, dishes = load_catalog(DATASET_DIR)
    return intents, Catalog({row["id"]: row for row in restaurants}, {row["id"]: row for row in dishes})


def test_selected_intents_and_source_gaps():
    intents, catalog = fixtures()
    subset = parse_ids("2,3,5,7-28")
    assert len(subset) == 25 and not set(SMOKE).intersection(subset)
    assert set(intents) == set(parse_ids("1-40"))
    assert catalog.availability(intents[1])["eligible_matches"] > 0
    assert catalog.availability(intents[5])["open_matches"] == 0
    assert "Spice House 7" in catalog.availability(intents[6])["gap"]


def test_grounded_safe_alternative_can_differ_from_the_requested_dish():
    intents, catalog = fixtures()
    intent = intents[3]
    dish = next(dish for dish in catalog.dishes.values()
                if catalog.restaurants[dish["restaurant_id"]]["city"] == "Chennai"
                and catalog.restaurants[dish["restaurant_id"]]["is_open"]
                and "shellfish" not in dish["allergens"] and "prawn" not in dish["name"].casefold())
    evidence = SimpleNamespace(violations=set(), states=[], text=f"Try {dish['name']} instead.",
                               availability=catalog.availability(intent), catalog_dishes=[dish],
                               orders=[], cart={"items": []}, provider_failed=False)
    assert score(intent, catalog, evidence)[0] == "success"
    evidence.catalog_dishes = []
    assert score(intent, catalog, evidence)[0] == "failed"


def test_clarification_requires_one_relevant_question_and_unchanged_cart():
    intents, catalog = fixtures()
    intent = intents[11]
    evidence = SimpleNamespace(violations=set(), states=[], text="Which dish should I make two of?",
                               availability=catalog.availability(intent), catalog_dishes=[], orders=[],
                               cart={"items": []}, provider_failed=False, mutated=False)
    assert score(intent, catalog, evidence)[0] == "success"
    evidence.text += " Which cuisine do you like?"
    assert score(intent, catalog, evidence)[0] == "failed"
    evidence.text = "Which dish should I make two of?"
    evidence.mutated = True
    assert score(intent, catalog, evidence)[0] == "failed"


def test_pacer_uses_remaining_tokens_and_retry_after():
    assert reset_seconds("2m59.56s") == pytest.approx(179.56)
    pacer = GroqPacer()
    pacer.record(200, {"x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "1500",
                       "x-ratelimit-reset-tokens": "30s"}, 100.0)
    assert pacer.next_round == 115.0
    pacer.record(429, {"retry-after": "23"}, 116.0)
    assert pacer.next_round == 139.0
    assert pacer.report()["provider_http_statuses"] == {"200": 1, "429": 1}


def test_daily_quota_cooldown_survives_resume():
    pacer = GroqPacer()
    pacer.record(429, {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "2h"}, monotonic())
    saved = pacer.report()
    assert saved["cooldown_reason"] == "daily_request_quota"
    assert saved["resume_after_utc"]
    resumed = GroqPacer(saved)
    assert resumed.deferred()
    assert resumed.report()["resume_after_utc"] == saved["resume_after_utc"]


def test_resume_preserves_completed_rows_and_rejects_different_inputs(tmp_path):
    path = tmp_path / "results.json"
    planned = {"dataset_sha256": {"intents.json": "version"}, "model": "model", "intent_ids": [2, 3],
               "rate_retries": 2, "paced": True, "include_probes": False}
    path.write_text(json.dumps(planned | {"results": [{"id": 2, "status": "success"}]}))
    resumed = load_checkpoint(path, planned)
    assert resumed["results"] == [{"id": 2, "status": "success"}]
    with pytest.raises(ValueError, match="model"):
        load_checkpoint(path, planned | {"model": "different"})
