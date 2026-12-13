"""Create the matched PDF and text corpora used in the three experiments."""

import argparse
import re
import unicodedata
from pathlib import Path

from pypdf import PdfReader, PdfWriter


ROOT = Path(__file__).resolve().parent
LECTURES = ROOT.parents[1] / "05-人工神经网络"
EXCERPTS = (
    ("学习17-文本嵌入表示", 19, 24),
    ("学习19-Transformer", 25, 30),
    ("学习21-LLM拓展", 29, 32),
)


def normalized_text(page):
    text = unicodedata.normalize("NFKC", page.extract_text() or "")
    return "\n".join(re.sub(r"[\t ]+", " ", line).strip() for line in text.splitlines()).strip()


def prepare_lightrag():
    corpus = ROOT / "语料"
    output = corpus / "LightRAG"
    sources = sorted((corpus / "PDF").glob("《人工智能原理-模型与算法》讲义2026秋季-*.pdf"))
    if len(sources) != 5:
        raise SystemExit(f"应选中五份完整讲义，当前匹配 {len(sources)} 份。")

    output.mkdir(parents=True, exist_ok=True)
    for source in sources:
        chapter = source.stem.split("2026秋季-", 1)[1]
        sections = [f"# {chapter}"]
        reader = PdfReader(source)
        for number, page in enumerate(reader.pages, start=1):
            extracted = normalized_text(page)
            sections.append(f"## {chapter} · 原 PDF 第 {number} 页\n\n{extracted}")
        (output / f"{chapter}.md").write_text("\n\n".join(sections) + "\n", encoding="utf-8")
        print(f"{chapter}：{len(reader.pages)} 页")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lightrag", action="store_true", help="prepare the five complete lectures for LightRAG")
    if parser.parse_args().lightrag:
        prepare_lightrag()
        return

    pdf_dir = ROOT / "语料" / "PDF"
    text_dir = ROOT / "语料" / "Markdown"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    text_dir.mkdir(parents=True, exist_ok=True)

    for title, first, last in EXCERPTS:
        reader = PdfReader(LECTURES / f"{title}.pdf")
        writer = PdfWriter()
        sections = [f"# {title}"]
        for number in range(first, last + 1):
            page = reader.pages[number - 1]
            writer.add_page(page)
            extracted = normalized_text(page)
            sections.append(f"## 原 PDF 第 {number} 页\n\n{extracted}")
        name = f"{title}（原PDF第{first}–{last}页）"
        writer.add_metadata({"/Title": name})
        writer.write(pdf_dir / f"{name}.pdf")
        (text_dir / f"{name}.md").write_text("\n\n".join(sections) + "\n", encoding="utf-8")
        print(f"{name}：{len(writer.pages)} 页")


if __name__ == "__main__":
    main()
