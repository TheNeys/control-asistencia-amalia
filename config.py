import os

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'clave_secreta_amalia_2026')
    DB_HOST = os.environ.get('DB_HOST', 'localhost')
    DB_USER = os.environ.get('DB_USER', 'root')
    DB_PASSWORD = os.environ.get('DB_PASSWORD', '')
    DB_NAME = os.environ.get('DB_NAME', 'minimarket')

    # Control de acceso por IP (Tailscale / Terminal del local)
    RESTRICCION_IP_ACTIVA = True
    IPS_LOCAL_AUTORIZADAS = [
        '127.0.0.1',
        '::1',
        '100.112.235.55'
    ]