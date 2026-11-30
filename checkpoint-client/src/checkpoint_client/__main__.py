import sys

# Importación absoluta: PyInstaller ejecuta este fichero como script de primer nivel (sin paquete padre) y una relativa falla.
from checkpoint_client.cli import main

sys.exit(main())
