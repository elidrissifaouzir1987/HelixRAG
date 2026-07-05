# Déploiement Kubernetes — Omniscia (HelixRAG)

Manifestes **de base** (pas de chart Helm) pour un déploiement labo/POC. Ils
reprennent les mêmes images que le compose dev (`infra/docker/*`) et le même modèle
de configuration (secret unique + variables `HELIXRAG_*`).

## Prérequis

- Un cluster Kubernetes avec un provisionneur de volumes (`ReadWriteOnce` suffit
  pour un déploiement mono-nœud).
- Pour `ml-inference` : un nœud **GPU NVIDIA** + le device plugin
  (`nvidia.com/gpu`).
- Les images poussées dans un registre accessible : `helixrag/api:latest`,
  `helixrag/ml-inference:latest`, `helixrag/web:latest` (adapter les noms).
- Un contrôleur Ingress (ex. ingress-nginx) si vous utilisez `ingress.example.yaml`.

## Fichiers

| Fichier | Contenu |
|---|---|
| `namespace.yaml` | namespace `helixrag` |
| `secrets.example.yaml` | secret `helixrag-secrets` (**exemple** — copier en `secrets.yaml`) |
| `postgres.yaml` | StatefulSet pgvector + PVC + Service headless |
| `redis.yaml` | Deployment + Service Redis |
| `api.yaml` | Deployment API (+ **initContainer migrations Alembic**) + PVC blobs + Service |
| `workers.yaml` | Deployment workers ARQ (même image, commande `arq`) |
| `ml-inference.yaml` | Deployment GPU (`nvidia.com/gpu: 1`) + PVC cache modèles + Service |
| `web.yaml` | Deployment nginx + Service |
| `ingress.example.yaml` | Ingress **exemple** (host/TLS à adapter) |

## Ordre d'application

```bash
kubectl apply -f infra/k8s/namespace.yaml
cp infra/k8s/secrets.example.yaml infra/k8s/secrets.yaml   # puis éditer les valeurs
kubectl apply -f infra/k8s/secrets.yaml
kubectl apply -f infra/k8s/postgres.yaml
kubectl apply -f infra/k8s/redis.yaml
kubectl apply -f infra/k8s/ml-inference.yaml
kubectl apply -f infra/k8s/api.yaml        # l'initContainer joue `alembic upgrade head`
kubectl apply -f infra/k8s/workers.yaml
kubectl apply -f infra/k8s/web.yaml
cp infra/k8s/ingress.example.yaml infra/k8s/ingress.yaml   # puis éditer host/TLS
kubectl apply -f infra/k8s/ingress.yaml
```

## Notes

- **Migrations** : `api.yaml` applique le schéma via un initContainer
  (`alembic upgrade head`, `workingDir: /app/apps/api`) **avant** de démarrer l'API.
  `HELIXRAG_ENV=prod` désactive `create_all` : Alembic est autoritaire.
- **Blobs partagés** : le PVC `blobdata` est `ReadWriteOnce` (mono-nœud). En
  multi-nœuds, basculer sur un volume `ReadWriteMany` (NFS/CephFS) ou un BlobStore
  S3, sinon colocaliser `api` et `workers` sur le même nœud.
- **Premier démarrage ML** : les modèles se téléchargent au premier appel. Retirer
  temporairement `HF_HUB_OFFLINE`/`TRANSFORMERS_OFFLINE` de `ml-inference.yaml` pour
  ce premier remplissage du cache (PVC `mlcache`), puis les remettre.
- **SearXNG** : non inclus (optionnel). L'ajouter comme Deployment+Service et
  pointer l'URL dans Réglages → Recherche web si souhaité.

## Validation à sec

Avec `kubectl` :

```bash
kubectl apply --dry-run=client -f infra/k8s/
```

Sans `kubectl`, validation de la syntaxe YAML (PyYAML) :

```bash
python -c "import glob, yaml; [list(yaml.safe_load_all(open(f, encoding='utf-8'))) for f in glob.glob('infra/k8s/*.yaml')] and print('YAML OK')"
```
