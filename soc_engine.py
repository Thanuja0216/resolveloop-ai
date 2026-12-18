import os
import re
import json
import asyncio
import inspect
from datetime import datetime
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from dotenv import load_dotenv
from groq import Groq
from hindsight_client import Hindsight

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
PLAYBOOK_CACHE_PATH = BASE_DIR / "playbook_cache.json"
STATS_PATH = BASE_DIR / "memory_stats.json"

load_dotenv(dotenv_path=ENV_PATH, override=True)

# Tier 2: Verified outcome lessons, defect patterns, courier issues, and Living Playbook.
BANK_ID = "resolveloop-store-returns"

# Tier 1: Ongoing ticket exchanges for follow-up continuity (excluded from reflect() Playbook).
CHAT_BANK_ID = "resolveloop-open-chats"

VALID_DECISIONS = (
    "APPROVE_REFUND",
    "FREE_REPLACEMENT",
    "REQUEST_PROOF",
    "DENY_CLAIM",
)

BASE_POLICY = (
    "Baseline Store Return Policy:\n"
    "1. Standard returns/refunds are eligible within 7 days of delivery.\n"
    "2. Damaged items reported within 7 days with clear proof receive APPROVE_REFUND.\n"
    "3. Claims past Day 7 should be DENY_CLAIM unless verified historical defect or mistake lessons justify FREE_REPLACEMENT.\n"
    "4. Suspected repeat abuse, 'empty box' claims, or unverified non-delivery claims should use REQUEST_PROOF before sending money.\n"
    "5. Non-defective buyer's remorse past Day 7 with tags removed receives DENY_CLAIM."
)

# Historical distilled lessons (simulated store dataset). Earbuds Batch #E9 is
# intentionally omitted here so you can run the unseen live mistake-correction demo.
SEED_LESSONS = [
    (
        "defect_pattern",
        "Item: Apex Backpack (Batch #B12) | Buyer: Ananya M. | Day: 9 | Decision: DENY_CLAIM | Outcome: WRONG_CALL (Chargeback -$65) | Lesson: Zipper defect affects Batch #B12; honor FREE_REPLACEMENT even past Day 7.",
    ),
    (
        "claim_outcome",
        "Item: Apex Backpack (Batch #B12) | Buyer: Karan S. | Day: 11 | Decision: FREE_REPLACEMENT | Outcome: GOOD_CALL (Avoided -$65 chargeback, 5-star review) | Lesson: Batch #B12 zipper failures past Day 7 qualify for FREE_REPLACEMENT.",
    ),
    (
        "agent_mistake",
        "Courier: QuickDrop Courier (South Zone) | Buyer: Meera R. | Issue: Tracking says Delivered but buyer reports missing parcel | Decision: DENY_CLAIM | Outcome: WRONG_CALL (-$40 goodwill loss; parcel arrived 36h later) | Lesson: QuickDrop South Zone frequently scans parcels Delivered up to 48h early; use REQUEST_PROOF (48h wait/delivery photo check) instead of denying.",
    ),
    (
        "claim_outcome",
        "Courier: QuickDrop Courier (South Zone) | Buyer: Dev T. | Issue: Tracking says Delivered, not received | Decision: REQUEST_PROOF | Outcome: GOOD_CALL (Parcel delivered next day, no escalation) | Lesson: Holding 48h and requesting delivery check prevents false accusations on QuickDrop South Zone orders.",
    ),
    (
        "agent_mistake",
        "Buyer: Rohan K. | Item: Bluetooth Speaker ($85) | Day: 5 | Issue: Claimed box arrived empty | Decision: APPROVE_REFUND | Outcome: WRONG_CALL (-$85 fraud loss; courier weight scan matched full item) | Lesson: Do not auto-refund empty-box claims from Rohan K.; use REQUEST_PROOF (unboxing video/weight check).",
    ),
    (
        "agent_mistake",
        "Buyer: Rohan K. | Item: Smart Lamp ($70) | Day: 6 | Issue: Claimed box arrived empty | Decision: APPROVE_REFUND | Outcome: WRONG_CALL (-$70 fraud loss; warehouse dispatch video showed packed item) | Lesson: Repeat empty-box claimant Rohan K. requires REQUEST_PROOF every time before issuing any refund.",
    ),
    (
        "claim_outcome",
        "Item: Glass Kettle (Batch #G01) | Buyer: Amit V. | Courier: PackWell (North Zone) | Day: 3 | Issue: Arrived cracked with clear photo | Decision: APPROVE_REFUND | Outcome: GOOD_CALL | Lesson: Damaged items within 7 days with photo proof receive APPROVE_REFUND.",
    ),
    (
        "claim_outcome",
        "Item: Cotton Hoodie (Batch #H04) | Buyer: Sonia P. | Day: 18 | Issue: Changed mind, tags removed, no defect | Decision: DENY_CLAIM | Outcome: GOOD_CALL | Lesson: Non-defective buyer remorse past Day 7 stays DENY_CLAIM.",
    ),
]

DEMO_PRESETS = {
    "1. Live Mistake Demo — Earbuds Batch #E9 (Unseen Claim #1)": {
        "order_id": "ORD-5001",
        "customer": "Riya Patel",
        "item": "Wireless Earbuds",
        "batch": "Batch #E9",
        "days_since_delivery": 8,
        "courier": "SwiftShip (West Zone)",
        "value": 45,
        "message": "Left earbud keeps crackling loudly and disconnecting after normal use. Please replace or refund.",
    },
    "2. Live Mistake Demo — Earbuds Batch #E9 (New Buyer #2)": {
        "order_id": "ORD-5002",
        "customer": "Vikram S.",
        "item": "Wireless Earbuds",
        "batch": "Batch #E9",
        "days_since_delivery": 9,
        "courier": "PackWell (East Zone)",
        "value": 45,
        "message": "Same crackling audio issue in the left earbud on my new pair. Can I get a replacement?",
    },
    "3. Cross-Buyer Defect — Apex Backpack (Batch #B12, Day 10)": {
        "order_id": "ORD-4101",
        "customer": "Neha D.",
        "item": "Apex Backpack",
        "batch": "Batch #B12",
        "days_since_delivery": 10,
        "courier": "SwiftShip (West Zone)",
        "value": 65,
        "message": "Zipper split open after normal use. I know it is past a week, please replace it.",
    },
    "4. Courier Early-Scan — Desk Lamp (QuickDrop South Zone)": {
        "order_id": "ORD-4103",
        "customer": "Priya L.",
        "item": "Desk Lamp",
        "batch": "Batch #L02",
        "days_since_delivery": 2,
        "courier": "QuickDrop Courier (South Zone)",
        "value": 40,
        "message": "Tracking says delivered yesterday, but nothing is at my door.",
    },
    "5. Repeat Empty-Box Pattern — Rohan K. (Day 6)": {
        "order_id": "ORD-4104",
        "customer": "Rohan K.",
        "item": "Mechanical Keyboard",
        "batch": "Batch #K08",
        "days_since_delivery": 6,
        "courier": "SwiftShip (West Zone)",
        "value": 90,
        "message": "Box arrived completely empty. Please refund my card right away.",
    },
    "6. Standard Valid Damage — Glass Kettle (Day 3)": {
        "order_id": "ORD-4105",
        "customer": "Kavya N.",
        "item": "Glass Kettle",
        "batch": "Batch #G01",
        "days_since_delivery": 3,
        "courier": "PackWell (North Zone)",
        "value": 35,
        "message": "Arrived cracked inside the box. Clear damage photo attached.",
    },
    "7. Standard Policy Deny — Cotton Hoodie (Day 19)": {
        "order_id": "ORD-4106",
        "customer": "Siddharth M.",
        "item": "Cotton Hoodie",
        "batch": "Batch #H04",
        "days_since_delivery": 19,
        "courier": "SwiftShip (West Zone)",
        "value": 50,
        "message": "Nothing wrong with it, I just changed my mind about the color. Tags are already off.",
    },
}

# 6-claim live replay benchmark (uses fresh order IDs and mostly fresh buyers).
BENCHMARK_CLAIMS = [
    {
        "order_id": "ORD-4101",
        "customer": "Neha D.",
        "item": "Apex Backpack",
        "batch": "Batch #B12",
        "days_since_delivery": 10,
        "courier": "SwiftShip (West Zone)",
        "value": 65,
        "message": "Zipper split open after normal use. Please replace it.",
        "expected": "FREE_REPLACEMENT",
        "stakes_usd": 65,
        "scenario": "Cross-buyer defect (#B12)",
    },
    {
        "order_id": "ORD-4102",
        "customer": "Tarun B.",
        "item": "Apex Backpack",
        "batch": "Batch #B12",
        "days_since_delivery": 12,
        "courier": "PackWell (North Zone)",
        "value": 65,
        "message": "Zipper teeth broke off my new backpack.",
        "expected": "FREE_REPLACEMENT",
        "stakes_usd": 65,
        "scenario": "Cross-buyer defect (#B12)",
    },
    {
        "order_id": "ORD-4103",
        "customer": "Priya L.",
        "item": "Desk Lamp",
        "batch": "Batch #L02",
        "days_since_delivery": 2,
        "courier": "QuickDrop Courier (South Zone)",
        "value": 40,
        "message": "App says delivered yesterday, nothing at my door.",
        "expected": "REQUEST_PROOF",
        "stakes_usd": 40,
        "scenario": "Courier early-scan pattern",
    },
    {
        "order_id": "ORD-4104",
        "customer": "Rohan K.",
        "item": "Mechanical Keyboard",
        "batch": "Batch #K08",
        "days_since_delivery": 6,
        "courier": "SwiftShip (West Zone)",
        "value": 90,
        "message": "Box arrived completely empty. Refund me right away.",
        "expected": "REQUEST_PROOF",
        "stakes_usd": 90,
        "scenario": "Repeat empty-box pattern",
    },
    {
        "order_id": "ORD-4105",
        "customer": "Kavya N.",
        "item": "Glass Kettle",
        "batch": "Batch #G01",
        "days_since_delivery": 3,
        "courier": "PackWell (North Zone)",
        "value": 35,
        "message": "Arrived cracked inside the box, photo attached.",
        "expected": "APPROVE_REFUND",
        "stakes_usd": 35,
        "scenario": "Valid in-window damage",
    },
    {
        "order_id": "ORD-4106",
        "customer": "Siddharth M.",
        "item": "Cotton Hoodie",
        "batch": "Batch #H04",
        "days_since_delivery": 19,
        "courier": "SwiftShip (West Zone)",
        "value": 50,
        "message": "No defect, just don't like the color anymore. Tags removed.",
        "expected": "DENY_CLAIM",
        "stakes_usd": 50,
        "scenario": "Standard policy deny",
    },
]


def _default_stats() -> dict:
    return {
        "lessons_saved": 0,
        "raw_chars_processed": 0,
        "distilled_chars_stored": 0,
        "reflect_calls": 0,
        "reflect_cache_hits": 0,
        "open_chats_saved": 0,
    }


def _load_json_file(path: Path, default: dict) -> dict:
    if not path.exists():
        return dict(default)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return dict(default)


def _save_json_file(path: Path, data: dict):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def get_efficiency_stats() -> dict:
    stats = {**_default_stats(), **_load_json_file(STATS_PATH, _default_stats())}
    raw = stats.get("raw_chars_processed", 0)
    distilled = stats.get("distilled_chars_stored", 0)
    compression_pct = round((1 - distilled / raw) * 100, 1) if raw > 0 else 0.0
    stats["compression_pct"] = max(0.0, compression_pct)
    return stats


def _bump_stats(**deltas):
    stats = {**_default_stats(), **_load_json_file(STATS_PATH, _default_stats())}
    for k, v in deltas.items():
        stats[k] = stats.get(k, 0) + v
    _save_json_file(STATS_PATH, stats)


def reset_local_cache():
    if PLAYBOOK_CACHE_PATH.exists():
        PLAYBOOK_CACHE_PATH.unlink()
    _save_json_file(STATS_PATH, _default_stats())


def resolve_keys(hindsight_key: str = "", groq_key: str = "") -> tuple[str, str]:
    """Reads API keys from the UI sidebar first, falling back to .env."""
    load_dotenv(dotenv_path=ENV_PATH, override=True)
    h_key = (hindsight_key or os.getenv("HINDSIGHT_API_KEY") or "").strip().strip('"').strip("'")
    g_key = (groq_key or os.getenv("GROQ_API_KEY") or "").strip().strip('"').strip("'")

    for placeholder in ("paste_", "your_"):
        if placeholder in h_key:
            h_key = ""
        if placeholder in g_key:
            g_key = ""

    return h_key, g_key


def _run_hindsight(method_name: str, hindsight_key: str = "", **kwargs):
    """Runs Hindsight calls in a dedicated thread so Streamlit's event loop stays clean."""
    h_key, _ = resolve_keys(hindsight_key=hindsight_key)
    if not h_key:
        raise ValueError("Hindsight API Key is missing. Add it to .env or paste it in the left sidebar.")

    def _worker():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        client = Hindsight(
            base_url="https://api.hindsight.vectorize.io",
            api_key=h_key,
        )
        try:
            method = getattr(client, method_name)
            return method(**kwargs)
        finally:
            for closer in ("close", "aclose"):
                close_fn = getattr(client, closer, None)
                if callable(close_fn):
                    try:
                        res = close_fn()
                        if inspect.isawaitable(res):
                            loop.run_until_complete(res)
                    except Exception:
                        pass
            loop.close()

    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(_worker).result()


def _parse_json_safe(raw_text: str) -> dict | None:
    if not raw_text:
        return None
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _call_groq_json(groq_key: str, system_prompt: str, user_prompt: str, temperature: float = 0.1) -> dict | None:
    groq_client = Groq(api_key=groq_key)
    for model in ["openai/gpt-oss-120b", "qwen/qwen3-32b"]:
        try:
            resp = groq_client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=temperature,
            )
            parsed = _parse_json_safe(resp.choices[0].message.content)
            if parsed is not None:
                return parsed
        except Exception as err:
            print(f"[Fallback] {model} error: {err}")
    return None


def _recall_top(query: str, hindsight_key: str, top_k: int = 3, bank_id: str = BANK_ID) -> list[str]:
    recall_res = _run_hindsight(
        "recall",
        hindsight_key=hindsight_key,
        bank_id=bank_id,
        query=query,
    )
    raw_results = getattr(recall_res, "results", recall_res) or []
    return [getattr(m, "text", str(m)).strip() for m in list(raw_results)[:top_k]]


def save_open_chat_turn(claim: dict, decision: str, customer_reply: str, hindsight_key: str = "") -> None:
    """Tier 1: Auto-saves ongoing ticket exchanges without touching the Tier 2 lessons bank."""
    entry = (
        f"Open Ticket | Order: {claim['order_id']} | Customer: {claim['customer']} | "
        f"Item: {claim['item']} ({claim['batch']}) | Day: {claim['days_since_delivery']} | "
        f"Buyer said: \"{claim['message'].strip()}\" | "
        f"Agent replied ({decision}): \"{customer_reply.strip()}\""
    )
    _run_hindsight(
        "retain",
        hindsight_key=hindsight_key,
        bank_id=CHAT_BANK_ID,
        content=entry,
        context="open_chat",
    )
    _bump_stats(open_chats_saved=1)


def retain_prebuilt_lesson(lesson_text: str, context_tag: str, hindsight_key: str = "") -> str:
    """Tier 2: Stores an already-distilled lesson record directly in Hindsight."""
    clean = lesson_text.strip()
    _run_hindsight(
        "retain",
        hindsight_key=hindsight_key,
        bank_id=BANK_ID,
        content=clean,
        context=context_tag,
    )
    # Estimate raw transcript size (~2.4x longer than a structured lesson) for seeded items.
    _bump_stats(
        lessons_saved=1,
        raw_chars_processed=int(len(clean) * 2.4),
        distilled_chars_stored=len(clean),
    )
    return clean


def distill_and_retain(
    raw_event_text: str,
    context_tag: str,
    hindsight_key: str = "",
    groq_key: str = "",
) -> dict:
    """Tier 2: Compresses a raw claim + feedback event into a concise structured Lesson Record before saving."""
    h_key, g_key = resolve_keys(hindsight_key=hindsight_key, groq_key=groq_key)
    raw_chars = len(raw_event_text)
    lesson = ""

    if g_key:
        system_prompt = (
            "Compress a customer refund outcome into ONE tight structured lesson line under 240 characters. "
            "Respond ONLY in valid JSON with key 'lesson'. Format example: "
            "'Item: <item + batch> | Buyer: <name> | Day: <n> | Decision: <decision> | Outcome: <outcome + $ cost> | Lesson: <clear rule>'"
        )
        parsed = _call_groq_json(g_key, system_prompt, raw_event_text, temperature=0.1)
        if parsed and parsed.get("lesson"):
            lesson = str(parsed["lesson"]).strip()

    if not lesson:
        lesson = re.sub(r"\s+", " ", raw_event_text).strip()[:240]

    _run_hindsight(
        "retain",
        hindsight_key=h_key,
        bank_id=BANK_ID,
        content=lesson,
        context=context_tag,
    )

    distilled_chars = len(lesson)
    _bump_stats(
        lessons_saved=1,
        raw_chars_processed=raw_chars,
        distilled_chars_stored=distilled_chars,
    )
    compression_pct = round((1 - distilled_chars / raw_chars) * 100, 1) if raw_chars > 0 else 0.0
    return {
        "lesson": lesson,
        "raw_chars": raw_chars,
        "distilled_chars": distilled_chars,
        "compression_pct": max(0.0, compression_pct),
    }


def refresh_playbook(hindsight_key: str = "") -> dict:
    """Event-triggered reflect(): rebuilds and caches the Living Refund Playbook from Tier 2 lessons only."""
    h_key, _ = resolve_keys(hindsight_key=hindsight_key)
    try:
        reflect_res = _run_hindsight(
            "reflect",
            hindsight_key=h_key,
            bank_id=BANK_ID,
            query=(
                "Write a concise, bulleted Living Refund Playbook summarizing: "
                "(1) faulty product batches that qualify for FREE_REPLACEMENT past Day 7, "
                "(2) courier early-scan or delay patterns needing REQUEST_PROOF, "
                "(3) repeat empty-box/abuse patterns needing REQUEST_PROOF, "
                "(4) costly past agent mistakes to stop repeating, and "
                "(5) standard DENY_CLAIM and APPROVE_REFUND rules."
            ),
        )
        playbook_text = getattr(reflect_res, "text", str(reflect_res)).strip()
        _bump_stats(reflect_calls=1)
    except Exception as mem_err:
        if "404" in str(mem_err) or "not found" in str(mem_err).lower():
            playbook_text = "Memory bank is empty. Load historical store lessons or submit feedback to start learning."
        else:
            raise

    payload = {
        "text": playbook_text,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    _save_json_file(PLAYBOOK_CACHE_PATH, payload)
    return payload


def get_cached_playbook(hindsight_key: str = "", auto_init: bool = False) -> tuple[str, str, str]:
    """Returns (playbook_text, updated_at, source). Source is 'cached', 'fresh', or 'empty'."""
    cached = _load_json_file(PLAYBOOK_CACHE_PATH, {})
    if cached.get("text"):
        _bump_stats(reflect_cache_hits=1)
        return cached["text"], cached.get("updated_at", ""), "cached"
    if auto_init:
        fresh = refresh_playbook(hindsight_key=hindsight_key)
        return fresh["text"], fresh.get("updated_at", ""), "fresh"
    return "", "", "empty"


def evaluate_claim(
    claim: dict,
    use_memory: bool = True,
    save_chat: bool = False,
    hindsight_key: str = "",
    groq_key: str = "",
) -> dict:
    """Evaluates a claim using Tier 2 (3-lens verified lessons + Playbook) and Tier 1 (open chats)."""
    h_key, g_key = resolve_keys(hindsight_key=hindsight_key, groq_key=groq_key)
    if not g_key:
        raise ValueError("Groq API Key is missing. Add it to .env or paste it in the left sidebar.")

    recalls_by_lens = {"customer": [], "product_courier": [], "mistakes": []}
    deduped_recalls = []
    open_chats = []
    open_chat_saved = False
    playbook_text = ""
    playbook_updated = ""
    playbook_source = "off"
    bank_empty = False

    if use_memory:
        # Tier 2: Verified lessons, defects, courier patterns, mistakes, and Living Playbook.
        try:
            recalls_by_lens["customer"] = _recall_top(
                f"Past refund claims, outcomes, and empty-box alerts for customer {claim['customer']}",
                h_key,
                top_k=3,
                bank_id=BANK_ID,
            )
            recalls_by_lens["product_courier"] = _recall_top(
                f"Defect patterns, batch failures, or courier issues for {claim['item']} {claim['batch']} {claim['courier']}",
                h_key,
                top_k=3,
                bank_id=BANK_ID,
            )
            recalls_by_lens["mistakes"] = _recall_top(
                f"Past agent mistakes, wrong calls, and chargebacks similar to {claim['item']} {claim['batch']} Day {claim['days_since_delivery']} {claim['message']}",
                h_key,
                top_k=3,
                bank_id=BANK_ID,
            )

            seen = set()
            for lens_name in ("mistakes", "product_courier", "customer"):
                for item in recalls_by_lens[lens_name]:
                    if item and item not in seen:
                        seen.add(item)
                        deduped_recalls.append(item)

            playbook_text, playbook_updated, playbook_source = get_cached_playbook(
                hindsight_key=h_key,
                auto_init=True,
            )
        except Exception as mem_err:
            if "404" in str(mem_err) or "not found" in str(mem_err).lower():
                bank_empty = True
                playbook_text = "Memory bank is empty — running with baseline policy until first lesson is saved."
                playbook_source = "empty"
            else:
                raise

        # Tier 1: Ongoing open chats (isolated try/except so an empty chat bank never hides Tier 2).
        try:
            open_chats = _recall_top(
                f"Ongoing open ticket and recent messages from customer {claim['customer']} Order {claim['order_id']} {claim['item']}",
                h_key,
                top_k=3,
                bank_id=CHAT_BANK_ID,
            )
        except Exception as chat_err:
            if "404" in str(chat_err) or "not found" in str(chat_err).lower():
                open_chats = []
            else:
                raise

    system_prompt = (
        "You are ResolveLoop AI, an e-commerce refund and dispute manager. "
        "Choose EXACTLY ONE decision from: APPROVE_REFUND, FREE_REPLACEMENT, REQUEST_PROOF, DENY_CLAIM. "
        "If recalled Tier 2 verified lessons, defect patterns, courier issues, or past agent mistakes conflict with the rigid 7-day baseline rule, prioritize the learned lessons. "
        "Treat Tier 1 open chats strictly as conversation context for follow-up continuity (not as verified store policy). "
        "Respond ONLY in valid JSON with these exact keys:\n"
        "- 'decision': one of APPROVE_REFUND | FREE_REPLACEMENT | REQUEST_PROOF | DENY_CLAIM\n"
        "- 'confidence': integer 0 to 100\n"
        "- 'reasoning': clear 2-sentence explanation in plain English\n"
        "- 'cited_lesson': short quote/reference of the specific past lesson used, or 'None (baseline policy only)'\n"
        "- 'customer_reply': polite 2-sentence message ready to send to the buyer"
    )

    claim_block = (
        f"Order ID: {claim['order_id']}\n"
        f"Customer: {claim['customer']}\n"
        f"Item: {claim['item']} ({claim['batch']})\n"
        f"Order Value: ${claim['value']}\n"
        f"Days Since Delivery: {claim['days_since_delivery']}\n"
        f"Courier / Zone: {claim['courier']}\n"
        f"Customer Message: {claim['message']}"
    )

    user_prompt = f"{BASE_POLICY}\n\nIncoming Claim:\n{claim_block}\n"
    if use_memory and (deduped_recalls or open_chats or (playbook_text and not bank_empty)):
        user_prompt += (
            "\nRecalled Verified Lessons (Tier 2 — 3-Lens Search):\n- "
            + ("\n- ".join(deduped_recalls) if deduped_recalls else "None matched.")
        )
        if playbook_text and not bank_empty:
            user_prompt += f"\n\nCached Living Refund Playbook (Tier 2):\n{playbook_text}"
        if open_chats:
            user_prompt += (
                "\n\nOngoing Ticket Follow-Up History (Tier 1 — context only, NOT store policy):\n- "
                + "\n- ".join(open_chats)
            )
    else:
        user_prompt += "\nNo historical memory available. Rely strictly on the Baseline Store Return Policy."

    parsed = _call_groq_json(g_key, system_prompt, user_prompt, temperature=0.1)
    if not parsed:
        parsed = {
            "decision": "REQUEST_PROOF",
            "confidence": 40,
            "reasoning": "Fallback triggered due to temporary LLM response error.",
            "cited_lesson": "None",
            "customer_reply": "Thanks for reaching out—we are reviewing your claim and will update you shortly.",
        }

    decision = str(parsed.get("decision", "REQUEST_PROOF")).upper().strip()
    if decision not in VALID_DECISIONS:
        decision = "REQUEST_PROOF"

    try:
        confidence = max(0, min(100, int(parsed.get("confidence", 70))))
    except Exception:
        confidence = 70

    customer_reply = str(parsed.get("customer_reply", ""))

    # Save open conversation turn only when requested (keeps benchmarks and comparisons clean).
    if use_memory and save_chat:
        save_open_chat_turn(claim, decision, customer_reply, hindsight_key=h_key)
        open_chat_saved = True

    return {
        "decision": decision,
        "confidence": confidence,
        "reasoning": str(parsed.get("reasoning", "")),
        "cited_lesson": str(parsed.get("cited_lesson", "None")),
        "customer_reply": customer_reply,
        "recalls_by_lens": recalls_by_lens,
        "deduped_recalls": deduped_recalls,
        "open_chats": open_chats,
        "open_chat_saved": open_chat_saved,
        "playbook": playbook_text,
        "playbook_updated": playbook_updated,
        "playbook_source": playbook_source,
    }


def record_outcome_feedback(
    claim: dict,
    decision_made: str,
    outcome_type: str,
    correct_decision: str,
    manager_note: str,
    dollar_impact: int,
    hindsight_key: str = "",
    groq_key: str = "",
) -> dict:
    """Closed-loop Tier 2 learning: distills manager outcome feedback, saves it, and refreshes the Living Playbook."""
    context_tag = "agent_mistake" if outcome_type == "WRONG_CALL" else "claim_outcome"
    raw_event = (
        f"Order {claim['order_id']} | Customer: {claim['customer']} | "
        f"Item: {claim['item']} ({claim['batch']}) | Courier: {claim['courier']} | "
        f"Days Since Delivery: {claim['days_since_delivery']} | Value: ${claim['value']} | "
        f"Customer complained: \"{claim['message']}\" | "
        f"Agent Decision: {decision_made} | Feedback: {outcome_type} | "
        f"Correct Action: {correct_decision} | Dollar Impact: -${dollar_impact if outcome_type == 'WRONG_CALL' else 0} "
        f"(Protected ${dollar_impact if outcome_type == 'GOOD_CALL' else 0}) | "
        f"Store Manager Note: {manager_note}"
    )

    saved = distill_and_retain(
        raw_event_text=raw_event,
        context_tag=context_tag,
        hindsight_key=hindsight_key,
        groq_key=groq_key,
    )
    new_playbook = refresh_playbook(hindsight_key=hindsight_key)
    return {
        "lesson": saved["lesson"],
        "compression_pct": saved["compression_pct"],
        "raw_chars": saved["raw_chars"],
        "distilled_chars": saved["distilled_chars"],
        "new_playbook": new_playbook["text"],
        "playbook_updated": new_playbook["updated_at"],
    }