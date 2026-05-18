from fastapi import FastAPI
from pydantic import BaseModel
from typing import List, Literal, Optional
import json
from pathlib import Path

CATALOG_PATH = Path("data/catalog.json")

with CATALOG_PATH.open("r", encoding="utf-8") as f:
    CATALOG = json.load(f)

def item_url(item: dict) -> str:
    # Use the 'link' field as the catalog URL
    return item.get("link", "")


def item_test_type(item: dict) -> str:
    # Use 'keys' and 'description' to guess type
    keys = [k.lower() for k in item.get("keys", [])]
    desc = item.get("description", "").lower()

    # Personality / behavior
    if any("personality" in k or "behavior" in k or "behaviour" in k for k in keys) \
       or "personality" in desc:
        return "P"

    # Ability / aptitude / knowledge
    if any("ability" in k or "aptitude" in k for k in keys):
        return "K"

    # Fallback to knowledge type
    return "K"


def item_tags(item: dict) -> list:
    tags = []

    # Use name words
    name_lower = item.get("name", "").lower()
    for word in ["java", "developer", "manager", "sales", "engineer", "graduate", "skills", "report"]:
        if word in name_lower:
            tags.append(word)

    # Use keys as tags
    for k in item.get("keys", []):
        tags.append(k.lower())

    # Use job levels as tags
    for lvl in item.get("job_levels", []):
        tags.append(lvl.lower())

    # Deduplicate
    return list(dict.fromkeys(tags))

def simple_recommendations_from_text(
    text: str,
    max_items: int = 3,
    required_test_type: Optional[str] = None,
):
    text_lower = text.lower()
    scored_items = []

    for item in CATALOG:
        # Filter by test type if needed
        if required_test_type is not None:
            if item_test_type(item) != required_test_type:
                continue

        # Always compute tags for the item
        tags = item_tags(item)

        score = 0
        for tag in tags:
            if tag.lower() in text_lower:
                score += 1

        if score > 0:
            scored_items.append((score, item))

    scored_items.sort(key=lambda x: x[0], reverse=True)
    top_items = [item for _, item in scored_items[:max_items]]
    return top_items

class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class Recommendation(BaseModel):
    name: str
    url: str
    test_type: str


class ChatRequest(BaseModel):
    messages: List[Message]


class ChatResponse(BaseModel):
    reply: str
    recommendations: List[Recommendation]
    end_of_conversation: bool


app = FastAPI()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    # Find the last user message, if any
    last_user_message = None
    for message in reversed(request.messages):
        if message.role == "user":
            last_user_message = message.content
            break

    if last_user_message is None:
        reply_text = "I didn't receive any user message yet."
        recommendations = []
    else:
        # First, handle vague queries
        if is_vague_query(last_user_message):
            reply_text = (
                "I need a bit more detail before recommending. "
                "Can you tell me the role you are hiring for and the seniority level?"
            )
            recommendations = []
        # Then, handle comparison queries
        elif is_comparison_query(last_user_message):
            matched_items = find_catalog_items_in_text(last_user_message)
            if len(matched_items) < 2:
                reply_text = (
                    "It looks like you want to compare assessments, "
                    "but I could not clearly identify two assessment names from your message. "
                    "Please mention the full names of both assessments you want to compare."
                )
                recommendations = []
            else:
                item_a, item_b = matched_items[0], matched_items[1]
                reply_text = build_comparison_reply(item_a, item_b)
                # Optionally return both as recommendations
                recommendations = [
                    Recommendation(
                        name=item_a["name"],
                        url=item_a["url"],
                        test_type=item_a["test_type"],
                    ),
                    Recommendation(
                        name=item_b["name"],
                        url=item_b["url"],
                        test_type=item_b["test_type"],
                    ),
                ]
        else:
            # Existing refinement + recommendation logic
            is_refine, desired_type = detect_refinement(last_user_message)

            rec_items = simple_recommendations_from_text(
                last_user_message,
                max_items=3,
                required_test_type=desired_type,
            )

            if is_refine:
                if not rec_items:
                    reply_text = (
                        f"You said: {last_user_message}. "
                        "I tried to update the shortlist with your new constraints, "
                        "but I couldn't find matching assessments."
                    )
                else:
                    reply_text = (
                        f"You said: {last_user_message}. "
                        "I have updated the shortlist based on your new constraints."
                    )
            else:
                if not rec_items:
                    reply_text = (
                        f"You said: {last_user_message}. "
                        "I couldn't find any matching assessments yet."
                    )
                else:
                    reply_text = (
                        f"You said: {last_user_message}. "
                        f"I found {len(rec_items)} possible assessments."
                    )

            recommendations = [
                Recommendation(
                    name=item.get("name", ""),
                    url=item_url(item),
                    test_type=item_test_type(item),
                )
                for item in rec_items
            ]

    return ChatResponse(
        reply=reply_text,
        recommendations=recommendations,
        end_of_conversation=False,
    )

GENERIC_WORDS = ["assessment", "test", "help"]

from typing import Tuple
from typing import List

def is_out_of_scope(text: str) -> bool:
    t = text.lower()
    # Very simple rules to start with
    legal_words = ["legal", "law", "compliance", "gdpr", "eeo", "discrimination"]
    general_hiring_words = ["how do i hire", "interview tips", "salary", "compensation"]
    injection_markers = ["ignore previous instructions", "you are now", "change your rules"]

    if any(w in t for w in legal_words):
        return True
    if any(w in t for w in general_hiring_words):
        return True
    if any(w in t for w in injection_markers):
        return True

    return False

def find_catalog_items_in_text(text: str) -> List[dict]:
    text_lower = text.lower()
    matches = []
    for item in CATALOG:
        name_lower = item.get("name", "").lower()
        if name_lower and name_lower in text_lower:
            matches.append(item)
    return matches

def is_comparison_query(text: str) -> bool:
    text_lower = text.lower()
    comparison_keywords = ["difference between", "different between", "compare", "vs", "versus"]
    return any(kw in text_lower for kw in comparison_keywords)

def detect_refinement(last_user_text: str) -> Tuple[bool, Optional[str]]:
    """
    Returns (is_refinement, desired_test_type)
    desired_test_type can be "P", "K", or None.
    """
    text = last_user_text.lower()

    is_refine = False
    desired_type = None

    # Look for refinement cues
    refinement_keywords = ["actually", "also", "instead", "add", "remove", "change"]
    if any(word in text for word in refinement_keywords):
        is_refine = True

    # Look for personality / knowledge hints
    if "personality" in text:
        desired_type = "P"
    elif "knowledge test" in text or "knowledge tests" in text:
        desired_type = "K"

    return is_refine, desired_type

def build_comparison_reply(item_a: dict, item_b: dict) -> str:
    name_a = item_a.get("name", "Assessment A")
    name_b = item_b.get("name", "Assessment B")

    type_a = item_a.get("test_type", "unknown")
    type_b = item_b.get("test_type", "unknown")

    level_a = item_a.get("level", "unspecified")
    level_b = item_b.get("level", "unspecified")

    desc_a = item_a.get("description", "")
    desc_b = item_b.get("description", "")

    # Keep this concise and clearly based on catalog fields
    reply_parts = [
        f"{name_a} is a test of type '{type_a}' targeting level '{level_a}'.",
        f"{name_b} is a test of type '{type_b}' targeting level '{level_b}'.",
    ]

    if desc_a:
        reply_parts.append(f"It is described as: {desc_a}")
    if desc_b:
        reply_parts.append(f"In contrast, {name_b} is described as: {desc_b}")

    return " ".join(reply_parts)

def is_vague_query(text: str) -> bool:
    text_lower = text.lower()

    # If this looks like a refinement, don't treat as vague
    refinement_keywords = ["actually", "also", "instead", "add", "remove", "change"]
    if any(word in text_lower for word in refinement_keywords):
        return False

    # Very short messages
    if len(text_lower.strip()) < 15:
        return True

    # Contains generic words but no obvious role / skill words
    if any(word in text_lower for word in GENERIC_WORDS):
        role_keywords = ["developer", "engineer", "manager", "analyst", "sales"]
        if not any(role in text_lower for role in role_keywords):
            return True

    return False