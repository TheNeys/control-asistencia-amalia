from flask import Flask
from config import Config
from db import inicializar_bd
from seed import cargar_datos_iniciales
from routes.auth import auth_bp
from routes.dashboard import dashboard_bp
from routes.trabajadores import trabajadores_bp
from routes.asistencia import asistencia_bp
from routes.jornadas import jornadas_bp
from routes.feriados import feriados_bp
from routes.incidencias import incidencias_bp
from routes.justificaciones import justificaciones_bp
from routes.horas_extras import horas_extras_bp
from routes.reportes import reportes_bp

app = Flask(__name__)
app.config.from_object(Config)

inicializar_bd()
cargar_datos_iniciales()

app.register_blueprint(auth_bp)
app.register_blueprint(dashboard_bp)
app.register_blueprint(trabajadores_bp)
app.register_blueprint(asistencia_bp)
app.register_blueprint(jornadas_bp)
app.register_blueprint(feriados_bp)
app.register_blueprint(incidencias_bp)
app.register_blueprint(justificaciones_bp)
app.register_blueprint(horas_extras_bp)
app.register_blueprint(reportes_bp)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)