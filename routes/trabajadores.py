import re
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash
import mysql.connector
from db import conectar_db
from decorators import solo_admin
from db_helper import registrar_auditoria

trabajadores_bp = Blueprint('trabajadores', __name__, url_prefix='/trabajadores')

def validar_rut_chileno(rut_completo):
    rut_limpio = rut_completo.replace('.', '').replace(' ', '').upper()
    if '-' not in rut_limpio:
        return False
    partes = rut_limpio.split('-')
    if len(partes) != 2:
        return False
    cuerpo, dv = partes
    if not cuerpo.isdigit() or not (7 <= len(cuerpo) <= 8):
        return False
    if dv not in '0123456789K':
        return False

    suma = 0
    multiplo = 2
    for c in reversed(cuerpo):
        suma += int(c) * multiplo
        multiplo = 2 if multiplo == 7 else multiplo + 1

    resto = 11 - (suma % 11)
    dv_esperado = '0' if resto == 11 else ('K' if resto == 10 else str(resto))
    return dv == dv_esperado

def validar_email(correo):
    patron = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(patron, correo) is not None

@trabajadores_bp.route('/')
@solo_admin
def listar():
    q = request.args.get('q', '').strip()
    perfil = request.args.get('perfil', '').strip()
    estado = request.args.get('estado', '').strip()

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    sql = "SELECT * FROM trabajador WHERE 1=1"
    params = []

    if q:
        sql += " AND (rut LIKE %s OR nombres LIKE %s OR apellido_paterno LIKE %s OR apellido_materno LIKE %s OR correo_electronico LIKE %s)"
        like_q = f"%{q}%"
        params.extend([like_q, like_q, like_q, like_q, like_q])

    if perfil:
        sql += " AND id_perfil = %s"
        params.append(perfil)

    if estado:
        sql += " AND estado = %s"
        params.append(estado)

    sql += " ORDER BY id_perfil ASC, apellido_paterno ASC"
    cursor.execute(sql, tuple(params))
    trabajadores = cursor.fetchall()

    cursor.close()
    conexion.close()

    return render_template(
        'trabajadores.html',
        trabajadores=trabajadores,
        filtro_q=q,
        filtro_perfil=perfil,
        filtro_estado=estado
    )

@trabajadores_bp.route('/agregar', methods=['GET', 'POST'])
@solo_admin
def agregar():
    error = None
    if request.method == 'POST':
        rut = request.form['rut'].strip().upper()
        nombres = request.form['nombres'].strip()
        apellido_paterno = request.form['apellido_paterno'].strip()
        apellido_materno = request.form['apellido_materno'].strip()
        correo = request.form['correo'].strip().lower()
        password = request.form['password']
        id_perfil = request.form['id_perfil'].strip()

        if not validar_rut_chileno(rut):
            error = "El RUT ingresado no es válido (verifique el dígito verificador)."
        elif not validar_email(correo):
            error = "El formato del correo electrónico no es válido."
        elif len(password) < 4:
            error = "La contraseña debe tener al menos 4 caracteres."
        else:
            conexion = conectar_db()
            cursor = conexion.cursor(dictionary=True)

            cursor.execute("SELECT rut FROM trabajador WHERE rut = %s", (rut,))
            if cursor.fetchone():
                error = f"Ya existe un trabajador registrado con el RUT {rut}."
            else:
                cursor.execute("SELECT rut FROM trabajador WHERE correo_electronico = %s", (correo,))
                if cursor.fetchone():
                    error = f"El correo {correo} ya está asociado a otro trabajador."
                else:
                    clave_hash = generate_password_hash(password)
                    cursor.execute(
                        """
                        INSERT INTO trabajador (rut, nombres, apellido_paterno, apellido_materno, correo_electronico, contrasena, id_perfil, estado)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, '1')
                        """,
                        (rut, nombres, apellido_paterno, apellido_materno, correo, clave_hash, id_perfil)
                    )
                    registrar_auditoria(
                        cursor,
                        session['rut_usuario'],
                        f"Alta Trabajador ({rut})",
                        f"Se registró a {nombres} {apellido_paterno} con perfil {id_perfil}"
                    )
                    conexion.commit()
                    cursor.close()
                    conexion.close()
                    flash("Trabajador registrado correctamente.", "success")
                    return redirect(url_for('trabajadores.listar'))

            cursor.close()
            conexion.close()

    return render_template('agregar_trabajador.html', error=error)

@trabajadores_bp.route('/editar/<rut>', methods=['GET', 'POST'])
@solo_admin
def editar(rut):
    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    cursor.execute("SELECT * FROM trabajador WHERE rut = %s", (rut,))
    trabajador = cursor.fetchone()

    if not trabajador:
        cursor.close()
        conexion.close()
        flash("El trabajador solicitado no existe.", "error")
        return redirect(url_for('trabajadores.listar'))

    error = None
    if request.method == 'POST':
        nombres = request.form['nombres'].strip()
        apellido_paterno = request.form['apellido_paterno'].strip()
        apellido_materno = request.form['apellido_materno'].strip()
        correo = request.form['correo'].strip().lower()
        id_perfil = request.form['id_perfil'].strip()
        estado = request.form['estado'].strip()

        es_admin_actual = str(trabajador['id_perfil']) == '1'

        if not validar_email(correo):
            error = "El formato del correo electrónico no es válido."
        elif es_admin_actual and id_perfil != '1':
            error = "Por seguridad, no se permite cambiar el perfil de un Administrador a otro rol."
        elif rut == session.get('rut_usuario') and estado == '0':
            error = "No puedes desactivar tu propia cuenta mientras tienes la sesión iniciada."
        else:
            if es_admin_actual and estado == '0':
                cursor.execute("SELECT COUNT(*) AS total FROM trabajador WHERE id_perfil = '1' AND estado = '1'")
                if cursor.fetchone()['total'] <= 1:
                    error = "Debe existir al menos un Administrador activo en el sistema."

            if not error:
                cursor.execute("SELECT rut FROM trabajador WHERE correo_electronico = %s AND rut != %s", (correo, rut))
                if cursor.fetchone():
                    error = f"El correo {correo} ya pertenece a otro trabajador."
                else:
                    cursor.execute(
                        """
                        UPDATE trabajador
                        SET nombres = %s, apellido_paterno = %s, apellido_materno = %s,
                            correo_electronico = %s, id_perfil = %s, estado = %s
                        WHERE rut = %s
                        """,
                        (nombres, apellido_paterno, apellido_materno, correo, id_perfil, estado, rut)
                    )
                    registrar_auditoria(
                        cursor,
                        session['rut_usuario'],
                        f"Edición Trabajador ({rut})",
                        f"Actualización de datos/estado (Perfil: {id_perfil}, Estado: {estado})"
                    )
                    conexion.commit()
                    cursor.close()
                    conexion.close()
                    flash("Datos del trabajador actualizados correctamente.", "success")
                    return redirect(url_for('trabajadores.listar'))

    cursor.close()
    conexion.close()
    return render_template('editar_trabajador.html', trabajador=trabajador, error=error)

@trabajadores_bp.route('/eliminar/<rut>')
@solo_admin
def eliminar(rut):
    if rut == session.get('rut_usuario'):
        flash("Acción denegada: No puedes eliminar tu propia cuenta de administrador en sesión.", "error")
        return redirect(url_for('trabajadores.listar'))

    conexion = conectar_db()
    cursor = conexion.cursor(dictionary=True)

    cursor.execute("SELECT * FROM trabajador WHERE rut = %s", (rut,))
    trabajador = cursor.fetchone()

    if not trabajador:
        cursor.close()
        conexion.close()
        flash("El trabajador no existe.", "error")
        return redirect(url_for('trabajadores.listar'))

    if str(trabajador['id_perfil']) == '1':
        cursor.close()
        conexion.close()
        flash("Las cuentas con perfil Administrador no pueden eliminarse; edita su estado a Inactivo si corresponde.", "error")
        return redirect(url_for('trabajadores.listar'))

    # Verificar integridad referencial antes de eliminar
    dependencias = [
        ("asistencia", "rut_trabajador", "registros de asistencia"),
        ("jornada_laboral", "rut_trabajador", "jornadas laborales asignadas"),
        ("justificacion", "rut_registra", "justificaciones registradas")
    ]
    for tabla, columna, descripcion in dependencias:
        cursor.execute(f"SELECT COUNT(*) AS total FROM `{tabla}` WHERE `{columna}` = %s", (rut,))
        if cursor.fetchone()['total'] > 0:
            cursor.close()
            conexion.close()
            flash(
                f"No se puede eliminar al trabajador porque posee {descripcion} en el sistema. Cámbialo a estado Inactivo.",
                "error"
            )
            return redirect(url_for('trabajadores.listar'))

    try:
        cursor.execute("DELETE FROM trabajador WHERE rut = %s", (rut,))
        registrar_auditoria(
            cursor,
            session['rut_usuario'],
            f"Eliminación Trabajador ({rut})",
            f"Se eliminó a {trabajador['nombres']} {trabajador['apellido_paterno']}"
        )
        conexion.commit()
        flash("Trabajador eliminado correctamente.", "success")
    except mysql.connector.IntegrityError:
        conexion.rollback()
        flash("No se puede eliminar el trabajador por restricciones de integridad referencial.", "error")
    finally:
        cursor.close()
        conexion.close()

    return redirect(url_for('trabajadores.listar'))