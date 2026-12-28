import os
from functools import lru_cache
from pathlib import Path

from langchain_community.vectorstores import FAISS
from langchain_groq import ChatGroq
from langchain_huggingface import HuggingFaceEmbeddings
from pydantic import BaseModel


class Answer(BaseModel):
    found: bool
    answer: str


@lru_cache
def store():
    text = Path("data/faq.md").read_text(encoding="utf-8")
    chunks = [part.strip() for part in text.split("## ") if part.strip()]
    embeddings = HuggingFaceEmbeddings(
        model_name="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
    return FAISS.from_texts(chunks, embeddings)


def answer_question(question):
    context = "\n\n".join(d.page_content for d in store().similarity_search(question, k=3))
    llm = ChatGroq(model=os.environ["GROQ_MODEL"], temperature=0)
    chain = llm.with_structured_output(Answer, method="json_schema", strict=True)
    return chain.invoke(
        "Answer only from the context, in the customer's language. If the context does not "
        "directly answer the question, set found to false and leave answer empty. "
        "A visit or service charge is not the total repair cost.\n\n"
        f"Context:\n{context}\n\nQuestion: {question}")