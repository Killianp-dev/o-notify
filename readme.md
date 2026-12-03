# o-notify

Outil Python personnel pour surveiller [AuCoffre.com](https://www.aucoffre.com) : il lit le prix et la prime affichés, détecte le badge **LSP**, et envoie une notification [Pushover](https://pushover.net) quand la prime est assez basse. Il peut aussi suivre le cours de l’once d’or.

Ce n’est **pas** un projet affilié à AuCoffre. Le HTML du site peut changer à tout moment : si le parseur casse, commencez par inspecter les fichiers HTML sauvegardés (voir ci-dessous).

## Fonctionnalités

- Récupération des fiches produit (`article.product-card`) avec un User-Agent navigateur
- Extraction du prix et de la prime, détection du ruban LSP
- Alerte Pushover (prix et prime) si un produit **LSP** a une prime **strictement inférieure** à `MAX_PRIME_PCT`
- Règle de prix (prix ≥ seuil) disponible mais désactivée, en commentaire dans `main.py`
- Optionnel : alerte si le cours de l’once d’or dépasse un seuil
- Journaux [Loguru](https://github.com/Delgan/loguru) avec rotation dans `log/notify.log`
- Pause aléatoire entre les requêtes pour limiter la charge
- Sauvegarde locale du dernier HTML récupéré (`page_content_raw.html` et `page_content_formate.html`)

## Prérequis

- Python 3.10+ (3.8 devrait fonctionner)
- Un compte [Pushover](https://pushover.net) (application + utilisateur)

## Installation

```bash
git clone https://github.com/Killianp-dev/o-notify.git
cd o-notify
python3 -m venv .venv
source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
```

Pour les tests :

```bash
pip install pytest
```

## Configuration

Créez un fichier `.env` à la racine (ne le commitez jamais) :

```env
PUSHOVER_TOKEN=votre_app_token
PUSHOVER_USER=votre_user_key
```

Les réglages se font dans `main.py` :

| Paramètre | Rôle |
| --- | --- |
| `URL_CIBLE` | Page surveillée. Vide : le script s’arrête sans requête |
| `MAX_PRIME_PCT` | Prime maximale en %, `2.0` par défaut. `None` : seul le label LSP compte |
| `url_gold_course` | Page du cours de l’or |
| `check_gold_price(..., 4400.0)` | Alerte or si cours > 4400 € (commentaire par défaut) |

Pour activer le suivi de l’once d’or, décommentez l’appel à `check_gold_price` dans `main.py`.

Pour réactiver la règle de prix, décommentez la ligne de prix dans la condition de `main_function` **et** le seuil `79.0` dans `executer`.

## Utilisation

```bash
python main.py
```

Si `URL_CIBLE` se termine par `page=`, le script lit les pages 1 et 2. Sinon, il fait une seule requête sur l’URL telle quelle. Des temporisations aléatoires encadrent les requêtes.

### Planification (cron)

Exemple : toutes les 15 minutes, de 8 h à 20 h 45 :

```cron
*/15 8-20 * * * /chemin/vers/o-notify/.venv/bin/python /chemin/vers/o-notify/main.py
```

Les alertes ne sont pas mémorisées : un produit qui reste sous le seuil est signalé à chaque exécution.

## Tests

Les tests unitaires mockent le réseau. Ils ne frappent pas AuCoffre.

```bash
pytest test_notifier.py -v -m "not integration"
```

Un test optionnel, marqué `integration`, envoie une **vraie** notification Pushover si `PUSHOVER_TOKEN` et `PUSHOVER_USER` sont définis. La commande ci-dessus l’exclut. Pour le lancer seul :

```bash
pytest test_notifier.py -v -m integration
```

Sans ces variables, il est ignoré (`pytest.skip`).

## Fichiers générés

| Fichier | Contenu |
| --- | --- |
| `page_content_raw.html` | HTML brut de la dernière page |
| `page_content_formate.html` | Même contenu, indenté |
| `log/notify.log` | Journal d’exécution (rotation + compression) |

Ces fichiers sont ignorés par Git.

## Limites

- Le parseur dépend des classes CSS actuelles du site (`product-card`, `ribbon`, `cotation_name`, etc.).
- Respectez les conditions d’utilisation du site et évitez les fréquences trop élevées.
- Les clés Pushover donnent accès à vos notifications : gardez-les hors du dépôt.

## Licence

MIT.
