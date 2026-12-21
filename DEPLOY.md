# Mettre AI–XR Explorer en ligne sur Oracle Cloud (gratuit)

Résultat : le site accessible à tous sur `http://<IP publique>` (ou `https://votre-domaine`).
Durée : environ 45 min, dont 20 min d'attente.

```
Internet ──► Caddy (ports 80/443) ──► interface web
                     └── /api ──► API ──► MongoDB + Ollama (privés)
```

---

## 1. Préparer le code (sur votre PC)

Le serveur récupère le code depuis GitHub : poussez d'abord vos modifications.

```powershell
git rm --cached .env        # la clé SerpAPI ne doit pas être publiée
git add .
git commit -m "Déploiement Oracle Cloud"
git push
```

## 2. Créer la machine (console Oracle)

1. Créez un compte sur [oracle.com/cloud/free](https://www.oracle.com/cloud/free/).
   Une carte bancaire est demandée pour vérification (rien n'est débité en « Always Free »).
   La **région** choisie est définitive : prenez-en une proche (Paris, Marseille, Francfort…).
2. **Compute → Instances → Create instance**
   - **Image** : Ubuntu 24.04
   - **Shape** : `VM.Standard.A1.Flex` (Ampere, ARM) → **2 OCPU, 12 Go de RAM**
     (ne dépassez pas : c'est la limite gratuite, au-delà la machine peut être supprimée)
   - **Réseau** : créer un réseau (VCN) avec sous-réseau public, **assigner une IPv4 publique**
   - **Clé SSH** : « Générer une paire de clés » → **téléchargez la clé privée**
   - Créer. Si « Out of capacity » s'affiche : réessayez plus tard ou changez de domaine de disponibilité.
3. Notez l'**adresse IP publique** de l'instance.

## 3. Ouvrir les ports 80 et 443

**a. Dans la console Oracle** : Instance → sous-réseau → **Security List** → **Add Ingress Rules**

| Source CIDR | Protocole | Port de destination |
|---|---|---|
| `0.0.0.0/0` | TCP | `80` |
| `0.0.0.0/0` | TCP | `443` |

**b. Sur la machine** (les images Ubuntu d'Oracle bloquent aussi les ports en interne) :

```bash
ssh -i chemin/vers/cle.key ubuntu@<IP>

sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
sudo netfilter-persistent save
```

## 4. Installer et lancer

```bash
# Docker
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker ubuntu
exit                                   # puis reconnectez-vous en SSH

# Code
git clone https://github.com/ThiHangNguyen/searchprojet.git
cd searchprojet

# Lancement (première fois : ~15 min, téléchargement du LLM inclus)
docker compose -f docker-compose.prod.yml up -d --build

# Construction de la base d'articles (~5 min)
docker compose -f docker-compose.prod.yml run --rm api sh scripts/build_db.sh
```

Ouvrez **http://\<IP\>** : les trois voyants en haut à droite doivent être verts.

---

## Options

**Nom de domaine + HTTPS** : faites pointer le domaine (enregistrement DNS `A`) vers l'IP, puis :

```bash
cat > .env <<EOF
SITE_ADDRESS=mon-domaine.fr
ALLOWED_ORIGINS=https://mon-domaine.fr
EOF
docker compose -f docker-compose.prod.yml up -d
```

Le certificat HTTPS est obtenu automatiquement.

**Autres réglages** (même fichier `.env`) :

| Variable | Défaut | Rôle |
|---|---|---|
| `OLLAMA_MODEL` | `qwen2.5:3b` | Modèle du LLM |
| `ASK_RATE_LIMIT` | `5` | Questions par minute et par visiteur |
| `MAX_ARTICLES` | `1000` | Articles récupérés par `build_db.sh` |

## Au quotidien

| Action | Commande |
|---|---|
| Voir les logs | `docker compose -f docker-compose.prod.yml logs -f api` |
| Mettre à jour le site | `git pull && docker compose -f docker-compose.prod.yml up -d --build` |
| Mettre à jour les articles | `docker compose -f docker-compose.prod.yml run --rm api sh scripts/build_db.sh` |
| Tout arrêter | `docker compose -f docker-compose.prod.yml down` |

## À savoir

- Sans carte graphique, une réponse du LLM prend environ 20 à 40 s.
- Oracle peut récupérer une instance gratuite qui reste **inutilisée** trop longtemps : gardez le site actif.
- Seul Caddy est exposé ; MongoDB et Ollama ne sont pas accessibles depuis internet.
