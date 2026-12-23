import os
import requests
from flask import Flask, render_template, request, redirect, url_for, flash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "cambiar-esta-clave-en-render")


class ConexionTurso:
    """Conexión a Turso usando su API HTTP."""

    def __init__(self, url, token):
        self.url = url.strip().replace("libsql://", "https://").rstrip("/") + "/v2/pipeline"
        self.headers = {"Authorization": "Bearer " + token.strip()}
        self.filas = []

    def execute(self, sql, parametros=()):
        args = []
        for valor in parametros:
            if isinstance(valor, float):
                args.append({"type": "float", "value": valor})
            else:
                args.append({"type": "text", "value": str(valor)})

        datos = {"requests": [
            {"type": "execute", "stmt": {"sql": sql, "args": args}},
            {"type": "close"},
        ]}
        respuesta = requests.post(self.url, json=datos, headers=self.headers, timeout=15)
        respuesta.raise_for_status()

        primero = respuesta.json()["results"][0]
        if primero["type"] == "error":
            raise RuntimeError(primero["error"]["message"])

        # Las columnas REAL llegan como número y las de texto como texto
        self.filas = [
            [celda.get("value") for celda in fila]
            for fila in primero["response"]["result"]["rows"]
        ]
        return self

    def fetchall(self):
        return self.filas

    def commit(self):
        pass  # Turso guarda cada cambio automáticamente

    def close(self):
        pass


def conectar():
    """Abre una conexión a Turso usando variables de entorno."""
    database_url = os.environ.get("TURSO_DATABASE_URL")
    auth_token = os.environ.get("TURSO_AUTH_TOKEN")

    if not database_url or not auth_token:
        raise RuntimeError(
            "Faltan TURSO_DATABASE_URL o TURSO_AUTH_TOKEN en las variables de entorno."
        )

    return ConexionTurso(database_url, auth_token)


def crear_tabla():
    conn = conectar()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS estudiantes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre TEXT NOT NULL,
                medio REAL NOT NULL,
                fin REAL NOT NULL,
                asistencia REAL NOT NULL,
                promedio REAL NOT NULL,
                recuperacion TEXT NOT NULL,
                resultado TEXT NOT NULL
            )
        """)
        conn.commit()
    finally:
        conn.close()


def evaluar_estudiante(medio, fin, asistencia, recuperacion=None):
    promedio = (medio + fin) / 2

    if asistencia < 75:
        return round(promedio, 2), "—", "Reprueba por faltas"

    if promedio < 4:
        return round(promedio, 2), "—", "Reprueba por notas"

    if promedio >= 7:
        return round(promedio, 2), "—", "Aprueba"

    if recuperacion is None:
        return round(promedio, 2), "Pendiente", "Debe dar recuperación"

    promedio_recuperacion = (promedio + recuperacion) / 2
    resultado = (
        "Aprueba con recuperación"
        if promedio_recuperacion >= 7
        else "Reprueba por notas con recuperación"
    )
    return round(promedio, 2), str(round(promedio_recuperacion, 2)), resultado


@app.route("/", methods=["GET", "POST"])
def index():
    error = None

    if request.method == "POST":
        accion = request.form.get("accion", "agregar")

        if accion == "limpiar":
            conn = conectar()
            try:
                conn.execute("DELETE FROM estudiantes")
                conn.commit()
            finally:
                conn.close()
            return redirect(url_for("index"))

        try:
            nombre = request.form.get("nombre", "").strip()
            medio = float(request.form.get("medio", ""))
            fin = float(request.form.get("fin", ""))
            asistencia = float(request.form.get("asistencia", ""))
            recuperacion_texto = request.form.get("recuperacion", "").strip()

            if not nombre:
                raise ValueError("Ingrese el nombre del estudiante.")
            if not (0 <= medio <= 10 and 0 <= fin <= 10):
                raise ValueError("Las notas de medio y fin de ciclo deben estar entre 0 y 10.")
            if not 0 <= asistencia <= 100:
                raise ValueError("La asistencia debe estar entre 0 y 100.")

            promedio_base = (medio + fin) / 2
            necesita_recuperacion = asistencia >= 75 and 4 <= promedio_base < 7
            recuperacion = None

            if necesita_recuperacion:
                if recuperacion_texto == "":
                    raise ValueError("Este estudiante necesita una nota de recuperación.")
                recuperacion = float(recuperacion_texto)
                if not 0 <= recuperacion <= 10:
                    raise ValueError("La nota de recuperación debe estar entre 0 y 10.")
            elif recuperacion_texto:
                recuperacion = float(recuperacion_texto)
                if not 0 <= recuperacion <= 10:
                    raise ValueError("La nota de recuperación debe estar entre 0 y 10.")

            promedio, nota_recuperacion, resultado = evaluar_estudiante(
                medio, fin, asistencia, recuperacion
            )

            conn = conectar()
            try:
                conn.execute(
                    """
                    INSERT INTO estudiantes
                    (nombre, medio, fin, asistencia, promedio, recuperacion, resultado)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        nombre, medio, fin, asistencia, promedio,
                        nota_recuperacion, resultado
                    ),
                )
                conn.commit()
            finally:
                conn.close()

            return redirect(url_for("index"))

        except ValueError as exc:
            error = str(exc)
        except Exception:
            app.logger.exception("No se pudo guardar el estudiante")
            error = "No se pudo guardar en la base de datos. Revise la configuración de Turso y los Logs de Render."

    conn = conectar()
    try:
        filas = conn.execute(
            """
            SELECT id, nombre, medio, fin, asistencia, promedio, recuperacion, resultado
            FROM estudiantes
            ORDER BY id
            """
        ).fetchall()
    finally:
        conn.close()

    estudiantes = [
        {
            "id": fila[0],
            "nombre": fila[1],
            "medio": fila[2],
            "fin": fila[3],
            "asistencia": fila[4],
            "promedio": fila[5],
            "recuperacion": fila[6],
            "resultado": fila[7],
        }
        for fila in filas
    ]

    total = len(estudiantes)
    aprobados = sum(1 for e in estudiantes if e["resultado"].startswith("Aprueba"))
    reprobados = total - aprobados

    return render_template(
        "index.html",
        estudiantes=estudiantes,
        total=total,
        aprobados=aprobados,
        reprobados=reprobados,
        error=error,
    )


@app.route("/health")
def health():
    """Ruta sencilla para comprobar que la aplicación responde."""
    return {"status": "ok"}


# Crea la tabla al iniciar la aplicación.
crear_tabla()

if __name__ == "__main__":
    puerto = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=puerto, debug=False)
