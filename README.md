# 5Coin — Backend

API FastAPI para la aplicación 5Coin.

## Requisitos

- Python 3.11+
- MySQL

## Configuración

1. Copia el archivo de entorno:

   ```bash
   cp .env.example .env
   ```

2. Edita `.env` con tus credenciales de MySQL, JWT y SMTP.

3. Crea el entorno virtual e instala dependencias:

   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

4. Aplica migraciones:

   ```bash
   alembic upgrade head
   ```

5. Inicia el servidor:

   ```bash
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```
