import os
import random
import re
from pathlib import Path
import time
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from loguru import logger

load_dotenv()

CURRENT_DIR = Path(__file__).resolve().parent
LOG_DIR = CURRENT_DIR / "log" / "notify.log"
FILE_RAW = CURRENT_DIR / "page_content_raw.html"
FILE_FORMATE = CURRENT_DIR / "page_content_formate.html"

# Prime maximale en % (strictement inférieure). None désactive le critère de prime.
MAX_PRIME_PCT = 5.0

# Prix maximal de la pièce en € (strictement inférieur). None désactive le critère de prix.
MAX_PRICE_EUR = 500.0

logger.add(
    LOG_DIR,
    format="{time:YYYY-MM-DD HH:mm:ss.SSS} {level} {message}",
    level="INFO", 
    rotation="10 KB",
    retention=3,
    compression="zip"
)


class Product:
    def __init__(self, article):
        """Initialise une instance de Produit à partir de sa structure HTML."""
        self.article = article
        self.price = self._extract_price()
        self.lsp = self._check_lsp()
        self.prime = self._extract_prime()

    def _extract_price(self):
        """Extrait et formate le prix du produit en ciblant la balise spécifique."""
        price_element = self.article.find("p", class_=re.compile(r"text-xlarge.*text-bolder"))
        if price_element:
            # Sans espaces (milliers compris), sinon « 1 234,56 € » serait lu 1 €.
            text = re.sub(r"\s+", "", price_element.get_text())
            if match := re.search(r"(\d+(?:[.,]\d+)?)", text):
                return float(match.group(1).replace(",", "."))
        return None

    def _check_lsp(self):
        """Détermine si le produit bénéficie de l'option LSP dans le DOM."""
        return bool(self.article.find("div", class_="ribbon", string=re.compile("LSP", re.IGNORECASE)))

    def _extract_prime(self):
        """Extrait la prime en pourcentage, ou None si elle est introuvable."""
        for label in self.article.find_all("span", class_="text-small"):
            if not label.get_text(strip=True).lower().startswith("prime"):
                continue
            value = label.find_next_sibling("span", class_="text-bold")
            if value:
                text = re.sub(r"\s+", "", value.get_text())
                if match := re.search(r"(-?\d+(?:[.,]\d+)?)", text):
                    return float(match.group(1).replace(",", "."))
        return None


def save_html_files(response_text, soup):
    """Sauvegarde les requêtes HTML au format brut et indenté pour l'analyse locale."""
    with open(FILE_RAW, "w", encoding="utf-8") as f:
        f.write(response_text)
    with open(FILE_FORMATE, "w", encoding="utf-8") as f:
        f.write(soup.prettify())


def get_products(url):
    """Effectue une requête sur l'URL ciblée, parse le HTML et retourne une liste d'objets Product."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36"}
    try:
        response = requests.get(url, headers=headers)
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, "html.parser")
            save_html_files(response.text, soup)

            articles = soup.find_all("article", class_="product-card")
            products = [Product(article) for article in articles]
            return products
        else:
            logger.error(f"❌ Erreur {response.status_code}: Impossible de récupérer la page")
            return []
    except Exception as e:
        logger.error(f"❌ Erreur lors de la requête : {e}")
        return []


def send_alert(message):
    """Transmet une notification sur mobile via le service Pushover."""
    try:
        response = requests.post("https://api.pushover.net/1/messages.json",
                                 data={
                                     "token": os.environ["PUSHOVER_TOKEN"],
                                     "user": os.environ["PUSHOVER_USER"],
                                     "message": message
                                 })
        response.raise_for_status()
        logger.success("✅ Alerte envoyée avec succès.")
    except requests.RequestException as e:
        logger.error(f"❌ Impossible d'envoyer l'alerte : {str(e)}")


def check_gold_price(url, n):
    """Extrait le cours de l'once d'or en temps réel et notifie si le palier limite n est franchi."""
    logger.info("▶️ Vérification du cours de l'or...")
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36"
    }
    try:
        response = requests.get(url, headers=headers)
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, "html.parser")
            
            once_cell = soup.find("td", class_="cotation_name", string=re.compile("Once d'or", re.IGNORECASE))
            
            if once_cell:
                price_cell = once_cell.find_next_sibling("td", class_="cotation_amount")
                
                if price_cell:
                    text = price_cell.get_text(strip=True).replace("\xa0", "").replace(" ", "").replace("€", "")
                    
                    if match := re.search(r"(\d+(?:[.,]\d+)?)", text):
                        price = float(match.group(1).replace(",", "."))
                        logger.success(f"💰 Cours de l'or actuel : {price}€")
                        
                        if price > n:
                            send_alert(
                                f"🚀 Alerte Or : Le cours de l'once a dépassé {n}€ ! (Actuel : {price}€)"
                            )
                        return price
            logger.warning("⚠️ Impossible de trouver l'élément 'Once d'or' ou 'cotation_amount' dans la page.")
        else:
            logger.error(f"❌ Erreur {response.status_code}: Impossible de récupérer la page du cours de l'or")
    except Exception as e:
        logger.error(f"❌ Erreur lors de la requête du cours de l'or : {e}")
        
    return None


def main_function(url):
    """Analyse les produits d'une page et alerte sur les produits LSP dont la prime est sous MAX_PRIME_PCT et le prix sous MAX_PRICE_EUR."""
    logger.info("▶️ Début de l'exécution de main_function")
    products = get_products(url)
    for product in products:
        logger.success(f"Produit analysé - Prix : {product.price}€ | LSP : {product.lsp} | Prime : {product.prime}%")
        
        if (
            product.lsp is True
            and (MAX_PRIME_PCT is None or (product.prime is not None and product.prime < MAX_PRIME_PCT))
            and (MAX_PRICE_EUR is None or (product.price is not None and product.price < MAX_PRICE_EUR))
        ):
            prix = f"{product.price}€" if product.price is not None else "inconnu"
            prime = f"{product.prime}%" if product.prime is not None else "inconnue"
            send_alert(f"⚠️ Alerte : produit LSP, prix {prix}, prime {prime} !")
            
    logger.info("✅ Fin de l'exécution de main_function")


url_target_1 = "https://www.aucoffre.com/recherche/metal-3/marketing_list-4/stype-171/produit?page="
url_target_2 = "https://www.aucoffre.com/recherche/metal-1/marketing_list-5/stype-1/produit"
url_gold_course = "https://www.aucoffre.com/cours-or"
URL_CIBLE = "https://app.aucoffre.com/recherche/metal-1/marketing_list-5/stype-1/lsp-1/produit"  # URL à renseigner par Killian


def executer(url_cible):
    """Parcourt l'URL ciblée (pages 1 et 2 si elle se termine par « page= », sinon une seule requête)."""
    if not url_cible:
        logger.warning("⚠️ URL_CIBLE est vide : aucune requête effectuée, arrêt du script.")
        return

    time.sleep(random.uniform(1.5, 3.0))
    
    pages = range(1, 3) if url_cible.endswith("page=") else [None]
    for page in pages:
        url = url_cible if page is None else f"{url_cible}{page}"
        logger.info(f"🔍 Traitement de l'URL ciblée : {url}")
        main_function(url)

        delai = random.uniform(3.0, 6.0)
        logger.info(f"⏳ Temporisation de {delai:.2f} secondes...")
        time.sleep(delai)

        # logger.info(f"🔍 Traitement de la page {page} (Cible 2)")
        # main_function(url_target_2)

        delai_fin_boucle = random.uniform(4.0, 7.0)
        logger.info(f"⏳ Fin de cycle, temporisation de {delai_fin_boucle:.2f} secondes...")
        time.sleep(delai_fin_boucle)


if __name__ == "__main__":
    # check_gold_price(url_gold_course, 4400.0)
    
    executer(URL_CIBLE)
