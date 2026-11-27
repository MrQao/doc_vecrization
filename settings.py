"""Shared project-relative paths and local model settings."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / '.env')


def project_path(value):
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path


DB_PATH = project_path(os.getenv('RAG_DB_PATH', 'sqldb/knowledge.db'))
CHROMA_PATH = project_path(os.getenv('RAG_CHROMA_PATH', 'output/chroma_db'))
COLLECTION_NAME = os.getenv('RAG_COLLECTION', 'report_bge_small_zh_v1_5')
EMBEDDING_MODEL = os.getenv('RAG_EMBEDDING_MODEL', 'BAAI/bge-small-zh-v1.5')
LLM_MODEL = os.getenv('RAG_LLM_MODEL', 'qwen3.5-9b')
LM_STUDIO_URL = os.getenv('LM_STUDIO_BASE_URL', 'http://127.0.0.1:1234/v1').rstrip('/')
QUERY_INSTRUCTION = os.getenv('RAG_QUERY_INSTRUCTION', '为这个句子生成表示以用于检索相关文章：')
