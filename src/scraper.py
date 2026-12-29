"""Collecte de relevés de prix depuis des API JSON et des pages HTML."""

from collections.abc import Mapping
from dataclasses import dataclass
import math
import re

import requests
from bs4 import BeautifulSoup


_CHAMPS_REQUIS = ("nom", "unite", "prix_fcfa", "date_releve")
_CHAMPS_OPTIONNELS = ("marche", "categorie")
_USER_AGENT = (
    "Mozilla/5.0 (compatible; SenegalPriceTracker/1.0; "
    "+https://github.com/AdamaSANE/senegal-price-tracker)"
)


@dataclass(frozen=True)
class RelevePrix:
    nom: str
    unite: str
    prix_fcfa: float
    date_releve: str
    marche: str | None = None
    categorie: str | None = None


def _texte_obligatoire(valeur: object, champ: str) -> str:
    if not isinstance(valeur, str) or not valeur.strip():
        raise ValueError(f"Le champ '{champ}' doit être un texte non vide.")
    return valeur.strip()


def _texte_optionnel(valeur: object, champ: str) -> str | None:
    if valeur is None or valeur == "":
        return None
    return _texte_obligatoire(valeur, champ)


def _prix_float(valeur: object) -> float:
    if isinstance(valeur, bool) or valeur is None:
        raise ValueError("Le prix doit être un nombre valide.")

    if isinstance(valeur, (int, float)):
        prix = float(valeur)
    elif isinstance(valeur, str):
        correspondance = re.search(r"[+-]?\d[\d\s.,'’]*", valeur)
        if correspondance is None:
            raise ValueError("Le prix ne contient aucun nombre valide.")

        nombre = re.sub(r"\s+", "", correspondance.group())
        nombre = nombre.replace("'", "").replace("’", "")
        if "," in nombre and "." in nombre:
            if nombre.rfind(",") > nombre.rfind("."):
                nombre = nombre.replace(".", "").replace(",", ".")
            else:
                nombre = nombre.replace(",", "")
        elif "," in nombre:
            groupes = nombre.split(",")
            if len(groupes) > 1 and all(len(groupe) == 3 for groupe in groupes[1:]):
                nombre = "".join(groupes)
            else:
                nombre = nombre.replace(",", ".")
        elif nombre.count(".") > 1:
            groupes = nombre.split(".")
            if all(len(groupe) == 3 for groupe in groupes[1:]):
                nombre = "".join(groupes)
            else:
                nombre = "".join(groupes[:-1]) + "." + groupes[-1]
        elif "." in nombre and len(nombre.rsplit(".", 1)[1]) == 3:
            nombre = nombre.replace(".", "")

        try:
            prix = float(nombre)
        except ValueError as exc:
            raise ValueError("Le prix ne contient aucun nombre valide.") from exc
    else:
        raise ValueError("Le prix doit être un nombre ou un texte numérique.")

    if not math.isfinite(prix) or prix < 0:
        raise ValueError("Le prix doit être un nombre fini positif ou nul.")
    return prix


def _creer_releve(champs: Mapping[str, object]) -> RelevePrix:
    return RelevePrix(
        nom=_texte_obligatoire(champs.get("nom"), "nom"),
        unite=_texte_obligatoire(champs.get("unite"), "unite"),
        prix_fcfa=_prix_float(champs.get("prix_fcfa")),
        date_releve=_texte_obligatoire(champs.get("date_releve"), "date_releve"),
        marche=_texte_optionnel(champs.get("marche"), "marche"),
        categorie=_texte_optionnel(champs.get("categorie"), "categorie"),
    )


def collecter_api_json(url: str, timeout: int = 10) -> list[RelevePrix]:
    """Récupère une liste JSON de relevés et valide les champs de chaque entrée."""
    reponse = requests.get(url, timeout=timeout)
    reponse.raise_for_status()
    donnees = reponse.json()
    if not isinstance(donnees, list):
        raise ValueError("La réponse JSON doit être une liste de relevés.")

    releves = []
    for index, entree in enumerate(donnees):
        if not isinstance(entree, Mapping):
            raise ValueError(f"Le relevé à l'index {index} doit être un objet JSON.")
        try:
            releves.append(_creer_releve(entree))
        except ValueError as exc:
            raise ValueError(f"Relevé invalide à l'index {index} : {exc}") from exc
    return releves


def collecter_html(
    url: str,
    selecteurs: dict[str, str],
    timeout: int = 10,
) -> list[RelevePrix]:
    """Extrait des relevés HTML à partir de sélecteurs CSS parallèles."""
    champs_autorises = set(_CHAMPS_REQUIS + _CHAMPS_OPTIONNELS)
    champs_inconnus = set(selecteurs) - champs_autorises
    if champs_inconnus:
        raise ValueError(f"Sélecteurs inconnus : {', '.join(sorted(champs_inconnus))}.")
    for champ in _CHAMPS_REQUIS:
        if champ not in selecteurs or not selecteurs[champ].strip():
            raise ValueError(f"Un sélecteur CSS est requis pour '{champ}'.")
    for champ, selecteur in selecteurs.items():
        if not selecteur.strip():
            raise ValueError(f"Le sélecteur CSS pour '{champ}' ne peut pas être vide.")

    reponse = requests.get(
        url,
        headers={"User-Agent": _USER_AGENT},
        timeout=timeout,
    )
    reponse.raise_for_status()
    soup = BeautifulSoup(reponse.text, "html.parser")
    valeurs = {
        champ: [element.get_text(" ", strip=True) for element in soup.select(selecteur)]
        for champ, selecteur in selecteurs.items()
    }

    nombre_releves = len(valeurs["nom"])
    if nombre_releves == 0:
        raise ValueError("Aucun relevé n'a été trouvé avec les sélecteurs fournis.")
    for champ in _CHAMPS_REQUIS:
        if len(valeurs[champ]) != nombre_releves:
            raise ValueError(
                f"Le sélecteur '{champ}' a retourné {len(valeurs[champ])} "
                f"élément(s), au lieu de {nombre_releves}."
            )
    for champ in _CHAMPS_OPTIONNELS:
        if champ in valeurs and len(valeurs[champ]) not in (0, nombre_releves):
            raise ValueError(
                f"Le sélecteur '{champ}' doit retourner zéro ou "
                f"{nombre_releves} élément(s)."
            )

    releves = []
    for index in range(nombre_releves):
        champs: dict[str, object] = {
            champ: elements[index] if elements else None
            for champ, elements in valeurs.items()
        }
        try:
            releves.append(_creer_releve(champs))
        except ValueError as exc:
            raise ValueError(f"Relevé HTML invalide à l'index {index} : {exc}") from exc
    return releves