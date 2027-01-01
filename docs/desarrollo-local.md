# Desarrollo local

Se necesita Python 3.13, Node 24 y un PostgreSQL desechable (por ejemplo `docker run -d -p 127.0.0.1:5433:5432 -e POSTGRES_PASSWORD=local postgres:17-alpine`).

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r apps/api/requirements-dev.txt
export SALUD_RECORDS_DSN=postgresql://postgres:local@127.0.0.1:5433/postgres
python -m apps.api.migrate_records
python -m apps.api.cuentas hogar --familia familia-prueba     # crea los adultos de prueba
```

Para levantar la app completa como en el servidor, compila la web y usa la misma estructura que la imagen Docker:

```bash
npm --prefix apps/web ci && VITE_SALUD_SYNTHETIC_OCR=1 npm --prefix apps/web run build
mkdir -p /tmp/salud/app/apps /tmp/salud/documentos /tmp/salud/espejo
ln -sfn "$PWD/apps/api" /tmp/salud/app/apps/api && ln -sfn "$PWD/apps/web/dist" /tmp/salud/app/web
cp apps/api/main.py apps/api/pilot.py /tmp/salud/app/
cd /tmp/salud/app && SALUD_PILOT_HOSTS=127.0.0.1 SALUD_INTEGRATED_PILOT=1 \
  SALUD_DOCUMENT_STORAGE_DIR=/tmp/salud/documentos SALUD_DOCUMENT_MIRROR_DIR=/tmp/salud/espejo \
  SALUD_SYNTHETIC_OCR=1 python -m uvicorn pilot:app --host 127.0.0.1 --port 8000
```

Abre http://127.0.0.1:8000. Para trabajar en la web con recarga automática, usa `npm --prefix apps/web run dev` (http://127.0.0.1:5173, que reenvía `/api` al puerto 8000).

## Pruebas

```bash
python -m ruff check apps/api
SALUD_TEST_DSN=$SALUD_RECORDS_DSN python -m pytest -q apps/api   # sin SALUD_TEST_DSN se omiten las de base de datos
npm --prefix apps/web run build
```

Ensayo de punta a punta en navegador, con la app levantada y un hogar con `ana` / "clave de ensayo uno" y `beto` / "clave de ensayo dos" (así lo crea la CI en `pilot.yml`):

```bash
npm install --no-save --prefix /tmp/pw playwright && /tmp/pw/node_modules/.bin/playwright install chromium
NODE_PATH=/tmp/pw/node_modules SALUD_ESPEJO=/tmp/salud/espejo node apps/web/e2e/ensayo.mjs
```
