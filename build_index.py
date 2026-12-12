import argparse
from app.rag import get_index
if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--force",action="store_true")
    chunks,vectors=get_index(force=parser.parse_args().force)
    print("索引段落数：",len(chunks),"向量维度：", vectors.shape[1] if vectors is not None else 0)
