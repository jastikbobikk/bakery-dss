"""RAG-компонент: пошук фрагментів регламентів у базі знань і генерація рекомендації.

Пошук (retrieval): TF-IDF за символьними n-грамами (3–5) – стійкий до відмінків
української мови; косинусна подібність запиту і фрагментів (розділів «## »).
Генерація: якщо задано ANTHROPIC_API_KEY – відповідь формує LLM (Claude) строго
на основі знайдених фрагментів; інакше – офлайн-режим: екстрактивна відповідь із
найрелевантніших речень знайдених фрагментів з посиланнями на джерела.
"""
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

KB_DIR = Path(__file__).resolve().parent.parent / "knowledge_base"
DEFAULT_MODEL = "claude-haiku-5-5"


@dataclass
class Chunk:
    source: str
    title: str
    text: str


def load_chunks(kb_dir: Path = KB_DIR) -> list:
    chunks = []
    for f in sorted(kb_dir.glob("*.md")):
        doc_title = ""
        for block in re.split(r"\n(?=## )", f.read_text(encoding="utf-8")):
            lines = block.strip().splitlines()
            if not lines:
                continue
            if lines[0].startswith("# "):
                doc_title = lines[0][2:].strip()
                lines = lines[1:]
                if not lines:
                    continue
            if lines[0].startswith("## "):
                title, body = lines[0][3:].strip(), " ".join(lines[1:]).strip()
                chunks.append(Chunk(f.name, f"{doc_title}: {title}", body))
    return chunks


class Retriever:
    def __init__(self, chunks):
        self.chunks = chunks
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), lowercase=True, sublinear_tf=True)
        self.matrix = self.vec.fit_transform([f"{c.title}. {c.text}" for c in chunks])

    def search(self, query: str, k: int = 3):
        sims = cosine_similarity(self.vec.transform([query]), self.matrix).ravel()
        idx = np.argsort(-sims)[:k]
        return [(self.chunks[i], float(sims[i])) for i in idx]


@lru_cache(maxsize=1)
def retriever() -> Retriever:
    return Retriever(load_chunks())


DEICTIC = re.compile(r"^(На ці|У цей|У ці|Ці |Цей |Ця |Це )")


def _sentences(text: str):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def extractive_answer(question: str, hits, per_chunk: int = 2) -> str:
    """Офлайн-генерація: з кожного знайденого фрагмента – per_chunk найрелевантніших
    запиту речень у порядку тексту, згруповані за розділами з посиланням на джерело."""
    vec = retriever().vec
    q = vec.transform([question])
    out = []
    for ch, _ in hits:
        sents = _sentences(ch.text)
        sims = cosine_similarity(q, vec.transform(sents)).ravel()
        keep = set(np.argsort(-sims)[:per_chunk].tolist())
        # речення, що посилається на попереднє («На ці дні…»), не має сенсу без нього
        keep |= {i - 1 for i in keep if i > 0 and DEICTIC.match(sents[i])}
        keep = sorted(keep)
        out.append(f"**{ch.title.split(': ')[-1]}** [{ch.source}]: " + " ".join(sents[i] for i in keep))
    return "\n\n".join(out)


def llm_answer(question: str, hits, context_note: str = "") -> str:
    import anthropic
    ctx = "\n\n".join(f"[{c.source} – {c.title}]\n{c.text}" for c, _ in hits)
    prompt = (f"Фрагменти регламентів підприємства:\n{ctx}\n\n"
              f"{context_note}\nПитання: {question}\n\n"
              "Дай коротку практичну рекомендацію українською мовою (3–5 пунктів), спираючись "
              "ЛИШЕ на наведені фрагменти. Після кожного пункту вкажи джерело у квадратних дужках. "
              "Якщо у фрагментах немає відповіді – так і напиши.")
    client = anthropic.Anthropic()
    msg = client.messages.create(model=os.getenv("ANTHROPIC_MODEL", DEFAULT_MODEL), max_tokens=600,
                                 messages=[{"role": "user", "content": prompt}])
    return msg.content[0].text


def answer(question: str, k: int = 3, context_note: str = "", use_llm=None) -> dict:
    hits = retriever().search(question, k)
    if use_llm is None:
        use_llm = bool(os.getenv("ANTHROPIC_API_KEY"))
    mode = "офлайн (екстрактивна відповідь)"
    text = None
    if use_llm:
        try:
            text = llm_answer(question, hits, context_note)
            mode = f"LLM ({os.getenv('ANTHROPIC_MODEL', DEFAULT_MODEL)})"
        except Exception as e:  # мережа, ключ, ліміти – переходимо в офлайн-режим
            mode = f"офлайн (LLM недоступна: {type(e).__name__})"
    if text is None:
        text = extractive_answer(question, hits)
    return {"answer": text, "mode": mode,
            "sources": [{"source": c.source, "title": c.title, "score": round(s, 3)} for c, s in hits]}
