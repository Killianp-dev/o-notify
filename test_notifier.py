import os
import pytest
from unittest.mock import patch, MagicMock
from bs4 import BeautifulSoup

from main import Product, get_products, main_function, send_alert, check_gold_price, executer

# --- FAUSSES DONNÉES HTML POUR LES TESTS DES PRODUITS ---

HTML_LSP_CHEAP = """
<article class="product-card">
    <div class="ribbon">LSP</div>
    <p class="text-xlarge text-bolder">85,50 &nbsp;€</p>
</article>
"""

HTML_NO_LSP_EXPENSIVE = """
<article class="product-card">
    <p class="text-xlarge text-bolder">105.00 €</p>
</article>
"""

HTML_INVALID_PRICE = """
<article class="product-card">
    <p class="text-xlarge text-bolder">Prix sur demande</p>
</article>
"""

# --- FAUSSES DONNÉES HTML POUR LES TESTS DU COURS DE L'OR ---

HTML_GOLD_CHEAP = """
<table>
    <tr>
        <td class="cotation_name">Once d'or</td>
        <td class="cotation_amount">4 470,66 €</td>
    </tr>
</table>
"""

HTML_GOLD_EXPENSIVE = """
<table>
    <tr>
        <td class="cotation_name">Once d'or</td>
        <td class="cotation_amount">4 650,50 &nbsp;€</td>
    </tr>
</table>
"""

HTML_GOLD_NOT_FOUND = """
<table>
    <tr>
        <td class="cotation_name">Argent</td>
        <td class="cotation_amount">30,00 €</td>
    </tr>
</table>
"""


# --- TESTS UNITAIRES (PRODUITS) ---

def test_product_extraction_lsp_cheap():
    """Initialise une instance de Produit et teste l'extraction d'un badge LSP et d'un prix valide."""
    soup = BeautifulSoup(HTML_LSP_CHEAP, "html.parser")
    product = Product(soup.find("article"))
    
    assert product.price == 85.5
    assert product.lsp is True

def test_product_extraction_no_lsp_expensive():
    """Initialise une instance de Produit et teste l'extraction sans badge LSP."""
    soup = BeautifulSoup(HTML_NO_LSP_EXPENSIVE, "html.parser")
    product = Product(soup.find("article"))
    
    assert product.price == 105.0
    assert product.lsp is False

def test_product_extraction_invalid_price():
    """Initialise une instance de Produit et teste la robustesse de l'extraction si le prix n'est pas un nombre."""
    soup = BeautifulSoup(HTML_INVALID_PRICE, "html.parser")
    product = Product(soup.find("article"))
    
    assert product.price is None
    assert product.lsp is False

@pytest.mark.parametrize("texte, attendu", [
    ("1 234,56 €", 1234.56), ("1&nbsp;234,56&nbsp;€", 1234.56), ("1&#8239;234 €", 1234.0), ("499,99 €", 499.99)])
def test_product_extraction_prix_milliers(texte, attendu):
    """Lit un prix à séparateur de milliers en entier, sans le tronquer au premier groupe."""
    soup = BeautifulSoup(
        f'<article class="product-card"><p class="text-xlarge text-bolder">{texte}</p></article>', "html.parser")

    assert Product(soup.find("article")).price == attendu

@patch("main.save_html_files")
@patch("main.requests.get")
def test_get_products(mock_get, mock_save):
    """Effectue une fausse requête sur l'URL ciblée et valide le retour d'une liste d'objets Product."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.text = HTML_LSP_CHEAP + HTML_NO_LSP_EXPENSIVE
    mock_get.return_value = mock_response

    products = get_products("http://url-de-test.com")
    
    assert len(products) == 2
    assert products[0].price == 85.5
    assert products[1].price == 105.0
    mock_save.assert_called_once()

@pytest.mark.parametrize("texte, attendu", [("23.10%", 23.1), ("1,50 %", 1.5), (None, None)])
def test_product_extraction_prime(texte, attendu):
    """Lit la prime au format point ou virgule, et renvoie None si elle est absente."""
    bloc = f'<p><span class="text-small">prime : </span> <span class="text-bold">{texte}</span></p>' if texte else ""
    soup = BeautifulSoup(f'<article class="product-card">{bloc}</article>', "html.parser")

    assert Product(soup.find("article")).prime == attendu

@pytest.mark.parametrize("max_prime, lsp, prime, retenu", [
    (2.0, True, 1.5, True),
    (2.0, True, 2.0, False),
    (2.0, False, 0.5, False),
    (2.0, True, None, False),
    (None, True, None, True),
    (None, True, 23.1, True),
    (None, False, 0.5, False),
])
@patch("main.get_products")
@patch("main.send_alert")
def test_main_function(mock_send_alert, mock_get_products, max_prime, lsp, prime, retenu):
    """Un produit est retenu s'il est LSP et que sa prime respecte MAX_PRIME_PCT."""
    mock_get_products.return_value = [MagicMock(price=95.0, lsp=lsp, prime=prime)]

    with patch("main.MAX_PRIME_PCT", max_prime), patch("main.MAX_PRICE_EUR", 500.0):
        main_function("http://url-de-test.com")

    assert mock_send_alert.call_count == int(retenu)
    if retenu:
        message = mock_send_alert.call_args[0][0]
        assert "95.0€" in message
        assert (f"{prime}%" if prime is not None else "inconnue") in message

@pytest.mark.parametrize("max_price, price, retenu", [
    (500.0, 499.99, True),
    (500.0, 500.0, False),
    (500.0, 702.08, False),
    (500.0, None, False),
    (None, 702.08, True),
    (None, None, True),
])
@patch("main.get_products")
@patch("main.send_alert")
def test_main_function_prix(mock_send_alert, mock_get_products, max_price, price, retenu):
    """Un produit LSP à prime basse n'est retenu que si son prix respecte MAX_PRICE_EUR."""
    mock_get_products.return_value = [MagicMock(price=price, lsp=True, prime=1.0)]

    with patch("main.MAX_PRIME_PCT", 2.0), patch("main.MAX_PRICE_EUR", max_price):
        main_function("http://url-de-test.com")

    assert mock_send_alert.call_count == int(retenu)

@patch("main.time.sleep")
@patch("main.logger.warning")
@patch("main.requests.get")
def test_executer_url_cible_vide(mock_get, mock_warning, mock_sleep):
    """Sans URL ciblée : avertissement logué, aucune requête ni temporisation."""
    executer("")

    mock_get.assert_not_called()
    mock_sleep.assert_not_called()
    mock_warning.assert_called_once()

@pytest.mark.parametrize("url_cible, attendues", [
    ("http://url-de-test.com/produit", ["http://url-de-test.com/produit"]),
    ("http://url-de-test.com/produit?page=", [
        "http://url-de-test.com/produit?page=1", "http://url-de-test.com/produit?page=2"]),
])
@patch("main.time.sleep")
@patch("main.main_function")
def test_executer_pagination(mock_main_function, mock_sleep, url_cible, attendues):
    """L'URL ciblée est paginée seulement si elle se termine par « page= »."""
    executer(url_cible)

    assert [appel.args[0] for appel in mock_main_function.call_args_list] == attendues


# --- TESTS UNITAIRES (COURS DE L'OR) ---

@patch("main.send_alert")
@patch("main.requests.get")
def test_check_gold_price_below_threshold(mock_get, mock_send_alert):
    """Extrait le cours de l'once d'or simulé en deçà du palier limite n (aucune alerte attendue)."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.text = HTML_GOLD_CHEAP
    mock_get.return_value = mock_response

    # Appel de la fonction avec un seuil n = 4500.0
    price = check_gold_price("http://url-de-test.com", 4500.0)
    
    assert price == 4470.66
    mock_send_alert.assert_not_called()

@patch("main.send_alert")
@patch("main.requests.get")
def test_check_gold_price_above_threshold(mock_get, mock_send_alert):
    """Extrait le cours de l'once d'or simulé au-delà du palier limite n (alerte attendue)."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.text = HTML_GOLD_EXPENSIVE
    mock_get.return_value = mock_response

    # Appel de la fonction avec un seuil n = 4600.0
    price = check_gold_price("http://url-de-test.com", 4600.0)
    
    assert price == 4650.50
    mock_send_alert.assert_called_once()
    assert "4650.5" in mock_send_alert.call_args[0][0]
    assert "4600" in mock_send_alert.call_args[0][0]

@patch("main.send_alert")
@patch("main.requests.get")
def test_check_gold_price_not_found(mock_get, mock_send_alert):
    """Teste la robustesse si l'élément HTML 'Once d'or' est introuvable."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.text = HTML_GOLD_NOT_FOUND
    mock_get.return_value = mock_response

    price = check_gold_price("http://url-de-test.com", 4400.0)
    
    assert price is None
    mock_send_alert.assert_not_called()


# --- TEST D'INTÉGRATION RÉEL (RÉSEAU + API PUSHOVER) ---

@pytest.mark.integration
@patch("main.logger.error")
@patch("main.logger.success")
def test_real_pushover_notification(mock_logger_success, mock_logger_error):
    """
    Transmet une notification de test sur l'API Pushover pour vérifier la validité des variables d'environnement.
    """
    token = os.environ.get("PUSHOVER_TOKEN")
    user = os.environ.get("PUSHOVER_USER")
    
    if not token or not user:
        pytest.skip("⚠️ Les variables PUSHOVER_TOKEN et PUSHOVER_USER ne sont pas définies.")
        
    message = "🧪 Ceci est un test automatisé depuis pytest pour vérifier la configuration de l'API."
    
    send_alert(message)
    
    assert not mock_logger_error.called, "❌ Erreur détectée dans les logs : la configuration de l'API Pushover semble invalide."
    assert mock_logger_success.called, "✅ Le message n'a pas pu être envoyé à Pushover."