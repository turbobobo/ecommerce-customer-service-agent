"""Embedding语义检索：归一化稠密向量，精确余弦Top-K，磁盘缓存。"""
import hashlib
import json
import os
import tempfile
import threading
from pathlib import Path
import numpy as np
from langchain_openai import OpenAIEmbeddings
from .config import settings

ROOT=Path(__file__).resolve().parent.parent
CACHE=ROOT / ".rag_cache"
lock=threading.Lock()
_index=None

def load_chunks():
    chunks=[]
    for path in sorted((ROOT/"knowledge").glob("*.md")):
        for paragraph in path.read_text(encoding="utf-8").split("\n\n"):
            text=paragraph.strip()
            if not text or text.startswith("#"):
                continue
            # 限制请求长度，保留少量重叠；稳定内容编号便于引用。
            for start in range(0,len(text),700):
                part=text[start:start+800]
                cid=hashlib.sha256((path.name+part).encode()).hexdigest()[:16]
                chunks.append({"source":path.name,"chunk_id":path.name+":"+cid,"text":part})
    return chunks

def embedder():
    if not settings.embedding_api_key:
        raise RuntimeError("请配置 EMBEDDING_API_KEY；Embedding与聊天密钥独立")
    return OpenAIEmbeddings(api_key=settings.embedding_api_key,base_url=settings.embedding_base_url,
        model=settings.embedding_model,check_embedding_ctx_length=False,
        model_kwargs={"encoding_format":"float"},chunk_size=10,request_timeout=30,max_retries=1)

def normalize(vectors):
    values=np.asarray(vectors,dtype=np.float32)
    if values.ndim!=2 or values.shape[1]==0 or not np.isfinite(values).all():
        raise RuntimeError("Embedding返回无效向量")
    norms=np.linalg.norm(values,axis=1,keepdims=True)
    if np.any(norms==0): raise RuntimeError("Embedding返回零向量")
    return values/norms

def get_index(force=False):
    global _index
    chunks=load_chunks()
    fingerprint=hashlib.sha256(json.dumps([settings.embedding_base_url,settings.embedding_model,chunks],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    with lock:
        if not force and _index and _index[0]==fingerprint:
            return _index[1:]
        if not chunks:
            return chunks,None
        path=CACHE/(fingerprint+".npy")
        vectors=None
        if path.exists() and not force:
            try:
                vectors=normalize(np.load(path,allow_pickle=False))
                if len(vectors)!=len(chunks): vectors=None
            except (ValueError,OSError,RuntimeError):
                vectors=None
        if vectors is None:
            vectors=normalize(embedder().embed_documents([c["text"] for c in chunks]))
            if len(vectors)!=len(chunks): raise RuntimeError("Embedding返回数量不匹配")
            CACHE.mkdir(exist_ok=True)
            fd,tmp=tempfile.mkstemp(dir=CACHE,suffix=".npy")
            try:
                with os.fdopen(fd,"wb") as f: np.save(f,vectors,allow_pickle=False)
                os.replace(tmp,path)
            finally:
                if os.path.exists(tmp): os.unlink(tmp)
        _index=(fingerprint,chunks,vectors)
        return chunks,vectors

def search(query: str):
    if not query.strip(): return []
    chunks,vectors=get_index()
    if vectors is None: return []
    q=normalize([embedder().embed_query(query)])[0]
    if len(q)!=vectors.shape[1]: raise RuntimeError("查询向量维度与索引不一致，请重建索引")
    scores=vectors@q
    return [dict(chunks[i],score=round(float(scores[i]),4)) for i in np.argsort(-scores)[:3]
            if scores[i]>=settings.rag_min_score]
