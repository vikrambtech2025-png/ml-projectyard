import re
from typing import Tuple, List
from collections import Counter

INTENT_PATTERNS = {
    "greeting": [r"\b(hi|hello|hey|yo|sup|good morning|good evening|greetings)\b"],
    "personal_info": [
        r"\b(my name|i am|i'm|i live|i work|my age|my email|my phone|my address|i was born)\b",
    ],
    "preference": [
        r"\b(i like|i love|i hate|i prefer|my favorite|i enjoy|i don't like)\b",
    ],
    "memory_query": [
        r"\b(do you remember|what did i|what was|recall|remember when|what is my|who am i)\b",
    ],
    "factual": [
        r"\b(who|what|where|when|why|how|explain|define|tell me about)\b",
    ],
    "opinion": [
        r"\b(think|opinion|what do you|how do you|recommend|suggest)\b",
    ],
    "command": [
        r"\b(write|create|generate|make|summarize|translate|analyze)\b",
    ],
}

PERSONAL_KEYWORDS = [
    "my", "i", "me", "mine", "myself",
    "name", "age", "birthday", "address", "phone", "email",
    "work", "job", "live", "city", "country",
    "wife", "husband", "partner", "son", "daughter", "child",
    "mother", "father", "parent", "friend", "family",
    "like", "love", "hate", "prefer", "favorite",
    "remember", "forget", "recall",
]


class QueryAnalyzer:
    @staticmethod
    def classify_intent(query: str) -> List[str]:
        query_lower = query.lower()
        intents = []
        for intent, patterns in INTENT_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, query_lower):
                    intents.append(intent)
                    break
        if not intents:
            intents.append("general")
        return intents

    @staticmethod
    def is_personal_query(query: str) -> bool:
        query_lower = query.lower()
        words = re.findall(r"\b[a-z]+\b", query_lower)
        return any(kw in words for kw in PERSONAL_KEYWORDS)

    @staticmethod
    def extract_key_terms(query: str) -> List[str]:
        stop_words = {
            "a", "an", "the", "is", "are", "was", "were", "be", "been",
            "i", "you", "he", "she", "it", "we", "they", "me", "him", "her",
            "to", "of", "in", "for", "on", "with", "at", "by", "from",
            "and", "or", "but", "so", "if", "because", "about", "into",
            "this", "that", "these", "those", "do", "does", "did", "have",
            "has", "had", "can", "will", "would", "could", "should", "may",
            "what", "when", "where", "which", "who", "whom", "why", "how",
            "my", "your", "his", "her", "our", "their", "its",
        }
        clean = re.sub(r"[^\w\s]", " ", query.lower())
        words = clean.split()
        return [w for w in words if w not in stop_words and len(w) > 2]

    @staticmethod
    def expand_query(query: str) -> str:
        expansions = {
            "name": "name called known as",
            "live": "live living stay staying reside located",
            "work": "work working job occupation profession",
            "like": "like enjoy love prefer favorite",
            "remember": "remember recall forget remind memory",
            "age": "age old years born",
            "food": "food eat meal dish cuisine",
            "movie": "movie film show watch",
        }
        query_lower = query.lower()
        expanded = set(query_lower.split())
        for word in query_lower.split():
            word = word.strip(".,!?;:")
            if word in expansions:
                expanded.update(expansions[word].split())
        return " ".join(expanded)

    @staticmethod
    def analyze_sentiment(query: str) -> dict:
        positive = {
            "happy", "great", "awesome", "amazing", "wonderful", "fantastic",
            "excellent", "love", "like", "enjoy", "thanks", "thank", "good",
            "beautiful", "perfect", "nice", "glad", "best", "fun", "exciting",
            "brilliant", "delighted", "pleased", "grateful",
        }
        negative = {
            "sad", "bad", "terrible", "horrible", "awful", "hate", "dislike",
            "angry", "frustrated", "annoyed", "upset", "worried", "scared",
            "boring", "ugly", "worst", "poor", "tired", "sick", "dump",
            "stupid", "useless", "wrong", "fail", "broken",
        }
        words = set(re.findall(r"\b[a-z]+\b", query.lower()))
        pos_count = len(words & positive)
        neg_count = len(words & negative)

        if pos_count > neg_count:
            label = "positive"
            score = min(pos_count / (pos_count + neg_count + 1) * 2, 1.0)
        elif neg_count > pos_count:
            label = "negative"
            score = min(neg_count / (pos_count + neg_count + 1) * 2, 1.0)
        else:
            label = "neutral"
            score = 0.0

        total = pos_count + neg_count
        if total == 0:
            label = "neutral"
            score = 0.0

        return {"label": label, "score": round(score, 2), "positive_words": pos_count, "negative_words": neg_count}

    @staticmethod
    def analyze(query: str) -> dict:
        return {
            "intents": QueryAnalyzer.classify_intent(query),
            "is_personal": QueryAnalyzer.is_personal_query(query),
            "key_terms": QueryAnalyzer.extract_key_terms(query),
            "expanded_query": QueryAnalyzer.expand_query(query),
            "sentiment": QueryAnalyzer.analyze_sentiment(query),
        }
