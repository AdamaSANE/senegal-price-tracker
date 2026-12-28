"""Initialisation et accès à la base SQLite des prix."""

import sqlite3
from pathlib import Path


def init_db(db_path: str = "data/prices.db") -> None:
    """Crée les tables nécessaires à la collecte des prix."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS produits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nom TEXT UNIQUE NOT NULL,
                categorie TEXT,
                unite TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS releves_prix (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                produit_id INTEGER NOT NULL,
                prix_fcfa REAL NOT NULL,
                marche TEXT,
                date_releve TEXT NOT NULL,
                FOREIGN KEY (produit_id) REFERENCES produits(id),
                CHECK (prix_fcfa >= 0)
            );
            """
        )


def ajouter_produit(
    nom: str,
    unite: str,
    categorie: str | None = None,
    db_path: str = "data/prices.db",
) -> int:
    """Ajoute un produit s'il est nouveau et retourne son identifiant."""
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute(
            "INSERT OR IGNORE INTO produits (nom, unite, categorie) VALUES (?, ?, ?)",
            (nom, unite, categorie),
        )
        row = conn.execute(
            "SELECT id FROM produits WHERE nom = ?",
            (nom,),
        ).fetchone()
        if row is None:
            raise RuntimeError("Impossible de récupérer l'identifiant du produit.")
        return int(row[0])


def ajouter_releve_prix(
    produit_id: int,
    prix_fcfa: float,
    date_releve: str,
    marche: str | None = None,
    db_path: str = "data/prices.db",
) -> int:
    """Enregistre un relevé de prix et retourne son identifiant."""
    if prix_fcfa < 0:
        raise ValueError("Le prix ne peut pas être négatif.")

    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON;")
        cursor = conn.execute(
            """
            INSERT INTO releves_prix (produit_id, prix_fcfa, marche, date_releve)
            VALUES (?, ?, ?, ?)
            """,
            (produit_id, prix_fcfa, marche, date_releve),
        )
        if cursor.lastrowid is None:
            raise RuntimeError("Impossible de récupérer l'identifiant du relevé.")
        return cursor.lastrowid