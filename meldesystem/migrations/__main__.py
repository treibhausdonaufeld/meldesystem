import json
import logging
import sys

from ..config import settings
from ..db import db_pfad
from . import migrieren, stand

logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
befehl = sys.argv[1] if len(sys.argv) > 1 else 'status'
settings.data_dir.mkdir(parents=True, exist_ok=True)
if befehl == 'upgrade':
    print('Angewendet:', migrieren(db_pfad()) or 'nichts, schon aktuell')
elif befehl == 'status':
    print(json.dumps(stand(db_pfad()), ensure_ascii=False, indent=2))
else:
    sys.exit('Aufruf: python -m meldesystem.migrations [status|upgrade]')
