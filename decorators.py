from functools import wraps
from flask import session, redirect, url_for, render_template, request
from config import Config

def obtener_ip_cliente():
    ip = request.remote_addr or ''
    if ip.startswith('::ffff:'):
        ip = ip.replace('::ffff:', '', 1)
    return ip

def es_terminal_autorizado():
    if not Config.RESTRICCION_IP_ACTIVA:
        return True
    return obtener_ip_cliente() in Config.IPS_LOCAL_AUTORIZADAS

def login_required(f):
    @wraps(f)
    def decorada(*args, **kwargs):
        if 'usuario_logueado' not in session:
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorada

def solo_admin(f):
    @wraps(f)
    def decorada(*args, **kwargs):
        if 'usuario_logueado' not in session:
            return redirect(url_for('auth.login'))
        if session.get('id_perfil') != '1':
            return render_template('errores/403.html'), 403
        return f(*args, **kwargs)
    return decorada