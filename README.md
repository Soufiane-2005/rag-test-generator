# RAG Test Generator

## Présentation du projet

RAG Test Generator crée et évalue automatiquement des tests `pytest` pour une
fonction Python. Il analyse le code avec un service AST, recherche des exemples
de tests similaires, puis utilise Gemini pour générer des tests. Le projet les
exécute, mesure la couverture et peut demander une nouvelle version si les
résultats ne sont pas suffisants.

Le projet comprend une API FastAPI et une interface React. Le service AST est
un composant séparé, lancé avec Docker Compose. Ce projet est un prototype et
ne doit pas être exposé à des utilisateurs non fiables.

## Lancer le projet avec Docker

Prérequis : Docker Desktop avec Docker Compose, et une connexion Internet pour
télécharger les images et appeler Gemini.

1. Obtiens une clé API Gemini sur [Google AI Studio](https://aistudio.google.com/app/apikey).
2. À la racine du projet, crée `.env` à partir de l'exemple si le fichier n'existe pas :

   ```powershell
   if (-not (Test-Path .env)) { Copy-Item .env.example .env }
   ```

3. Dans `.env`, renseigne ces paramètres :

   ```dotenv
   LLM_PROVIDER=gemini
   LLM_API_KEY=ta-cle-api-gemini
   LLM_MODEL=gemini-2.5-flash
   GEMINI_EMBEDDING_MODEL=gemini-embedding-001
   ```

4. Construis et démarre les services depuis la racine :

   ```powershell
   docker compose up --build -d
   ```

L'interface est disponible à <http://localhost:5173> et l'API à
<http://localhost:8100>. La documentation interactive de l'API se trouve à
<http://localhost:8100/docs>. Vérifie l'état du service avec :

```powershell
Invoke-RestMethod -Uri "http://localhost:8100/health"
```

Pour arrêter les services sans supprimer les données enregistrées :

```powershell
docker compose down
```

Ne partage pas ta clé et ne l'ajoute pas au dépôt. Si elle a été exposée,
révoque-la dans Google AI Studio et crée-en une nouvelle.

## Lancer l'API et les tests localement

Python 3.12 est recommandé. Pour installer les dépendances et lancer les tests
depuis PowerShell :

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest
```

Pour lancer l'API, le service AST doit déjà être accessible sur le port 8000.
Dans `.env`, configure `AST_SERVICE_URL=http://localhost:8000`, puis démarre
l'API :

```powershell
python -m uvicorn app.main:app --reload --port 8100
```
