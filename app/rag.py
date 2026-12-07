"""本地字符 TF-IDF 检索，无需调用付费 embedding API。"""
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

chunks = []
for path in sorted((Path(__file__).resolve().parent.parent / "knowledge").glob("*.md")):
    for paragraph in path.read_text(encoding="utf-8").split("\n\n"):
        if paragraph.strip():
            chunks.append({"source": path.name, "chunk_id": f"{path.name}:{len(chunks)+1}", "text": paragraph.strip()})
vectorizer = TfidfVectorizer(analyzer="char", ngram_range=(1, 3))
matrix = vectorizer.fit_transform([x["text"] for x in chunks]) if chunks else None

def search(query: str):
    if matrix is None:
        return []
    scores = cosine_similarity(vectorizer.transform([query]), matrix)[0]
    return [dict(chunks[i], score=round(float(scores[i]), 3)) for i in scores.argsort()[::-1][:3] if scores[i] > 0.05]
