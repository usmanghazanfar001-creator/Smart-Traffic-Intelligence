"""Create the SQLite database, register the sample synthetic dataset and (optionally) train a first model.

Usage:  python init_db.py [--train]
"""
import argparse

from app import create_app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", action="store_true", help="train a Random Forest on the newest dataset")
    args = parser.parse_args()
    app = create_app()
    db, data = app.extensions["db"], app.extensions["data_service"]
    print(f"Database ready: {app.config['DATABASE']}")
    print(f"Datasets: {len(db.datasets())}")
    if args.train:
        if not db.datasets():
            data.generate()
        m = data.train(db.datasets()[0]["id"], {})
        print(f"Trained model #{m['id']}: {m['report']['metrics']['overall']}")


if __name__ == "__main__":
    main()
