from flask import Blueprint, render_template, request, redirect, url_for, session
from werkzeug.security import check_password_hash, generate_password_hash
from db import conectar_db

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        rut_ingresado = request.form['rut'].strip()
        pass_ingresada = request.form['password']

        conexion = conectar_db()
        cursor = conexion.cursor(dictionary=True)
        cursor.execute("SELECT * FROM trabajador WHERE rut = %s", (rut_ingresado,))
        usuario = cursor.fetchone()

        clave_valida = False
        if usuario:
            clave_bd = usuario['contrasena']
            if clave_bd.startswith(('pbkdf2:', 'scrypt:')):
                clave_valida = check_password_hash(clave_bd, pass_ingresada)
            elif clave_bd == pass_ingresada:
                # Migra automáticamente claves antiguas en texto plano a formato encriptado
                clave_valida = True
                nuevo_hash = generate_password_hash(pass_ingresada)
                cursor.execute("UPDATE trabajador SET contrasena = %s WHERE rut = %s", (nuevo_hash, rut_ingresado))
                conexion.commit()

        cursor.close()
        conexion.close()

        if usuario and clave_valida:
            if usuario['estado'] == '0':
                error = "Este usuario se encuentra inactivo en el sistema."
            else:
                session['rut_usuario'] = usuario['rut']
                session['usuario_logueado'] = f"{usuario['nombres']} {usuario['apellido_paterno']}"
                session['id_perfil'] = str(usuario['id_perfil'])

                if session['id_perfil'] == '1':
                    return redirect(url_for('dashboard.panel_admin'))
                else:
                    return redirect(url_for('dashboard.portal_trabajador'))
        else:
            error = "RUT o contraseña incorrectos. Intente nuevamente."

    return render_template('login.html', error=error)

@auth_bp.route('/salir')
def salir():
    session.clear()
    return redirect(url_for('auth.login'))