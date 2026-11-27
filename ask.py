"""Ask questions using local BGE, Chroma, SQLite and LM Studio."""
import argparse
from rag import answer_question, load_encoder, open_collection, reference_labels, rewrite_question


def show_answer(question, encoder, collection, top_k, verbose):
    answer, lookup = answer_question(question, encoder, collection, top_k, verbose)
    print('\n模型回答：\n'+answer)
    for label in reference_labels(answer):
        source = lookup.get(label)
        if source is None:
            print(f'[{label}]：无对应资料')
            continue
        print(f"\n[{label}] {source['filename']} > {source['title']}")
        print(f"文档 ID：{source['document_id']}；一级块 ID：{source['parent_id']}；二级块：{source['child_ids']}")
        print(f"来源：{source['source_path']}；小节原文行：{source['line_start']}—{source['line_end']}")
    return answer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--question', help='Ask one question, then exit')
    parser.add_argument('--top-k', type=int, default=3)
    parser.add_argument('--verbose', action='store_true', help='Print retrieved context')
    parser.add_argument('--download-model', action='store_true')
    parser.add_argument('--device', choices=['cpu','mps','cuda'])
    args = parser.parse_args()
    if args.top_k < 1:
        parser.error('--top-k must be positive')
    encoder = load_encoder(args.download_model, args.device)
    collection = open_collection()
    if args.question:
        try:
            show_answer(args.question, encoder, collection, args.top_k, args.verbose)
        except (RuntimeError, ValueError) as exc:
            parser.exit(1, f'{exc}\n')
        return
    history = []
    while True:
        try:
            question = input('\n请输入问题，exit 退出，clear 清空历史：').strip()
            if question.lower() == 'exit':
                break
            if question.lower() == 'clear':
                history.clear()
                print('历史已清空')
                continue
            if not question:
                continue
            search_question = rewrite_question(question, history)
            print('本次检索问题：'+search_question)
            answer = show_answer(search_question, encoder, collection, args.top_k, args.verbose)
            history.extend([dict(role='user',content=search_question),dict(role='assistant',content=answer)])
        except (EOFError, KeyboardInterrupt):
            print('\n问答结束')
            break
        except (RuntimeError, ValueError) as exc:
            print(f'本轮失败：{exc}')


if __name__ == '__main__':
    main()
