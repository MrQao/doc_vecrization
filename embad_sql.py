"""Build the local Chroma index from registered SQLite documents."""
import argparse
from rag import embed_documents, load_encoder, open_collection


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download-model', action='store_true', help='Allow model download; default uses local cache only')
    parser.add_argument('--device', choices=['cpu','mps','cuda'])
    args = parser.parse_args()
    encoder = load_encoder(args.download_model, args.device)
    print(embed_documents(encoder, open_collection(create=True)))


if __name__ == '__main__':
    main()
