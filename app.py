import filecmp, json, os, re, shutil, uuid, datetime as dt
from collections import Counter
import pandas as pd, streamlit as st, plotly.express as px

st.set_page_config(page_title="Control de Proyectos", page_icon="🏗️", layout="wide")
BASE = os.path.dirname(os.path.abspath(__file__))
AJUSTES = os.path.join(BASE, "ajustes_app.json")


def _carpeta_datos():
    """Carpeta donde se guardan los datos: variable CONTROL_DATA_DIR > ajustes_app.json > C:\\ControlProyectos."""
    p = os.environ.get("CONTROL_DATA_DIR", "")
    if not p and os.path.exists(AJUSTES):
        try:
            p = json.load(open(AJUSTES, encoding="utf-8")).get("carpeta", "")
        except Exception:
            p = ""
    if not p:
        p = r"C:\ControlProyectos" if os.name == "nt" else os.path.join(BASE, "datos")
    try:
        os.makedirs(p, exist_ok=True)
    except Exception:
        p = os.path.join(BASE, "datos")
        os.makedirs(p, exist_ok=True)
    return p


CARPETA = _carpeta_datos()
DATA, CFG = os.path.join(CARPETA, "tareas.csv"), os.path.join(CARPETA, "config.json")
VISTAS = os.path.join(CARPETA, "vistas.json")
NOTAS = os.path.join(CARPETA, "notas.json")
GRUPOS_ARCHIVO = os.path.join(CARPETA, "grupos.json")
COLORES_ARCHIVO = os.path.join(CARPETA, "colores_estados.json")
for _f in ("tareas.csv", "config.json"):  # migra datos de versiones anteriores (junto a app.py)
    if os.path.exists(os.path.join(BASE, _f)) and not os.path.exists(os.path.join(CARPETA, _f)):
        shutil.copy(os.path.join(BASE, _f), os.path.join(CARPETA, _f))


def _escribir_csv(d):
    """Escribe a un archivo temporal y lo renombra: nunca deja tareas.csv a medias."""
    tmp = DATA + ".tmp"
    d.to_csv(tmp, index=False)
    os.replace(tmp, DATA)


def respaldo():
    """Copia antes de guardar (omite si no cambió). Conserva los 20 más recientes + el último de cada día (60 días)."""
    if not os.path.exists(DATA):
        return
    carp = os.path.join(CARPETA, "respaldos")
    os.makedirs(carp, exist_ok=True)
    previos = sorted(f for f in os.listdir(carp) if f.startswith("tareas_") and f.endswith(".csv"))
    if previos and filecmp.cmp(DATA, os.path.join(carp, previos[-1]), shallow=False):
        return
    shutil.copy(DATA, os.path.join(carp, f"tareas_{dt.datetime.now():%Y%m%d_%H%M%S}.csv"))
    archivos = sorted((f for f in os.listdir(carp) if f.startswith("tareas_") and f.endswith(".csv")), reverse=True)
    conservar, dias = set(archivos[:20]), set()
    limite = (dt.datetime.now() - dt.timedelta(days=60)).strftime("%Y%m%d")
    for f in archivos:  # de más nuevo a más viejo: el primero de cada día es el último de ese día
        dia = f[7:15]
        if dia >= limite and dia not in dias:
            conservar.add(f)
            dias.add(dia)
    for f in archivos:
        if f not in conservar:
            os.remove(os.path.join(carp, f))


def leer_vistas():
    try:
        return json.load(open(VISTAS, encoding="utf-8"))
    except Exception:
        return {"vistas": {}, "predeterminada": ""}


def escribir_vistas(v):
    json.dump(v, open(VISTAS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


VIEW_KEYS = ["f_anio", "f_trim", "f_mun", "f_sec", "cm", "cp", "gm", "gp", "gs", "gq"]


def abrir_vista(nombre):
    st.session_state.update(leer_vistas()["vistas"].get(nombre, {}))


def borrar_vista(nombre):
    v = leer_vistas()
    v["vistas"].pop(nombre, None)
    if v.get("predeterminada") == nombre:
        v["predeterminada"] = ""
    escribir_vistas(v)


def _san(k, ops, multi=False):
    """Evita errores si una vista guardada trae valores que ya no existen."""
    if k in st.session_state:
        if multi:
            st.session_state[k] = [x for x in st.session_state[k] if x in ops]
        elif st.session_state[k] not in ops:
            del st.session_state[k]
COLS = ["MUNICIPIO", "PROYECTO", "SECCION", "NOMBRE", "FECHA DE INICIO", "FECHA LIMITE", "ESTADO",
        "PERSONA ASIGNADA", "ENTREGADO A", "ULTIMO COMENTARIO", "LISTAS", "ID-INGSS", "RUTA", "ID TAREA", "CLAVE", "PREDECESORAS", "TAREA PADRE", "GRUPO", "PRIORIDAD"]
FECHAS = ["FECHA DE INICIO", "FECHA LIMITE"]
OCULTAS = ["MUNICIPIO", "PROYECTO", "SECCION", "CLAVE", "PREDECESORAS", "TAREA PADRE", "GRUPO"]
CALC = ["DEPENDE DE", "BLOQUEADA POR", "SUBTAREA DE", "SUBTAREAS"]  # columnas calculadas (solo lectura)
VIS = ["NOMBRE", "PRIORIDAD", "GRUPO", "SUBTAREAS", "FECHA DE INICIO", "FECHA LIMITE", "ESTADO", "BLOQUEADA POR", "PERSONA ASIGNADA", "ENTREGADO A",
       "ULTIMO COMENTARIO", "LISTAS", "ID-INGSS", "DEPENDE DE", "RUTA", "ID TAREA"]
INICIADOS = ["EN PROCESO", "RE-PROCESO", "COMPLETADO"]  # estados que exigen predecesoras completadas
ESTADOS0 = ["SIN INICIAR", "DETENIDO", "EN PROCESO", "RE-PROCESO", "COMPLETADO", "NO APLICA"]
LAB = {"ESTADO": "Estado", "n": "Actividades", "P": "Proyecto", "INI": "Inicio", "FIN": "Fin",
       "TAREA": "Tarea", "SEMANA": "Semana", "PERSONA ASIGNADA": "Persona", "PROYECTO": "Proyecto"}
OK, NA = "COMPLETADO", "NO APLICA"  # estados con significado especial en los cálculos
COLOR = {"PARTIDA": "#37474f", "SIN INICIAR": "#9e9e9e", "DETENIDO": "#e53935", "EN PROCESO": "#1e88e5",
         "RE-PROCESO": "#fb8c00", "COMPLETADO": "#43a047", "NO APLICA": "#cfd8dc"}

PLANTILLA_TXT = """
#Administración de proyecto
Carpeta oficial en el servidor (S)|ACC / Autodesk Construction Cloud|Cotizaciones Autorizadas|Acuerdos firmados (Externos)|Propeller|Sobrevuelos|KMZ - Límite de propiedad|KMZ - Planimetría|Planeación de fechas de proyecto ( Gantt Baseline)
#Preliminares
Planimetría (Visto bueno)|Presupuesto Paramétrico|Presupuesto Base|Asignación Programada|Inicio de obra [Indicar Mes y Año]
#Gestoría de servicios
S.A.D.M.|C.F.E.|C.F.E.|Alumbrado público|Gas natural|Voz y datos|Permisos federales / estatales|Municipales
#Estudios
Levantamiento para rectificación del límite de propiedad|Topografía|Mecánica de suelos|Diseño de pavimentos y Estudio geotécnico|Hidrológico e hidráulico|Movilidad [Antes estudio de impacto vial]|Impacto urbano regional|Geofísico|Geológico|Geohidrológico|Diseño estructural de muros de contención y bardas|Diseño estructural de obras pluviales|Estudio de vibraciones por compactación|Validación de pavimentos|Aforo de pozo y estudio de calidad del agua
#Infraestructura Primaria
Infraestructura de agua potable|Tanques de almacenamiento de agua potable|Estación de bombeo [Agua Potable]|Planta potabilizadora de agua|Infraestructura de drenaje sanitario|Planta de tratamiento de aguas residuales [PTAR]|Cárcamo de bombeo [Sanitario]|Infraestructura pluvial
#Proyectos Ejecutivos
Plano de topografía|Rasantes para urbanización|Volumetría de vialidades|1er Entrega Infraworks|Volumetría de plataformas|Red de drenaje pluvial y escurrimientos superficiales|Diseño de bombeos e intersecciones|Diseño de pavimentos y cordones|Red de drenaje sanitario|Red de agua potable|2da Entrega Infraworks|Visto Bueno del equipamiento urbano (Pórtico, hito y palapa)|Volumetría de áreas verdes y equipamiento|Pantallas de muros de contención|Muros de contención y barda perimetral|Muros de contención entre plataformas (Solo si aplica)|Trazo de manzanas|Trazo de lotes|Trazo de red eléctrica (M.T y B.T)|Trazo de red de alumbrado público|Trazo de red de gas natural|Trazo de red de voz y datos|Cruce de ingenierías|Cruce de cimentaciones y equipamientos municipales|Verificación del trazo de lotes y manzanas con autorizado ejecutivo y ventas|3er Entrega Infraworks (Final)|Entrega ejecutiva de lotes y servicios
#Municipalización
Terminación de ejecución de obra|Tiro de segunda etapa de carpeta asfaltica|Señalización y pintura|Recopilación de pruebas de laboratorio de vialidades|Dictamen de entrega recepción de pavimentos (Solicitud al Perito)|Constancia de municipalización
#Tareas Especiales
Sondeos de Manzana para calculo de cimentación de viviendas.
"""
PLANTILLA, _sec = {}, None
for ln in PLANTILLA_TXT.strip().splitlines():
    if ln.startswith("#"):
        _sec = ln[1:]
    else:
        PLANTILLA[_sec] = ln.split("|")
SECCIONES = list(PLANTILLA)


def norm(x):
    t = str(x).strip().upper()
    for a, b in zip("ÁÉÍÓÚÜ", "AEIOUU"):
        t = t.replace(a, b)
    return t


SEC_CANON = {norm(s): s for s in SECCIONES}
SEC_CANON["INFRAESTRUCTURA"] = "Infraestructura Primaria"
# Encabezados de la plantilla (Plantilla_ingenierias.xlsx) y su equivalente interno
ENC = ["Task ID", "Task Name", "Start Date", "Due Date", "Status", "Assignee", "Entregado A (labels)",
       "Latest Comment", "Lists", "ID-INGS (number)"]
ENC_COL = ["ID TAREA", "NOMBRE", "FECHA DE INICIO", "FECHA LIMITE", "ESTADO", "PERSONA ASIGNADA",
           "ENTREGADO A", "ULTIMO COMENTARIO", "LISTAS", "ID-INGSS"]
ALIAS = {norm(a): b for a, b in zip(ENC, ENC_COL)}
ALIAS.update({"ID": "ID TAREA", "NOMBRE DE TAREA": "NOMBRE", "FECHA INICIO": "FECHA DE INICIO",
              "FECHA DE ENTREGA": "FECHA LIMITE", "RESPONSABLE": "PERSONA ASIGNADA", "ID-INGS": "ID-INGSS",
              "ID INGSS": "ID-INGSS"})
ALIAS.update({norm(c): c for c in COLS})


def leer_excel(f, nombre):
    """Lee la plantilla (secciones como títulos + encabezados repetidos) o una tabla plana."""
    f.seek(0)
    raw = (pd.read_csv(f, header=None, dtype=object) if nombre.lower().endswith(".csv")
           else pd.read_excel(f, header=None, dtype=object))
    cols, sec, filas = None, "", []
    for _, r in raw.iterrows():
        v = ["" if pd.isna(x) else x for x in r]
        mapa = [ALIAS.get(norm(x)) if isinstance(x, str) else None for x in v]
        if sum(m is not None for m in mapa) >= 3:  # fila de encabezados
            cols = mapa
            continue
        llenos = [x for x in v if str(x).strip()]
        if not llenos:
            continue
        if len(llenos) == 1 and str(v[0]).strip() and (cols is None or cols[0] != "NOMBRE"):  # título de sección
            sec = SEC_CANON.get(norm(v[0]), str(v[0]).strip())
            continue
        if cols is None:
            continue
        fila = {c: "" for c in COLS}
        for m, x in zip(cols, v):
            if m:
                fila[m] = x
        if str(fila["NOMBRE"]).strip():
            if not str(fila["SECCION"]).strip():
                fila["SECCION"] = sec
            filas.append(fila)
    return pd.DataFrame(filas, columns=COLS)


def plantilla_df(mun="", pry="Nombre del proyecto"):
    return pd.DataFrame([dict(zip(COLS, [""] * len(COLS)), MUNICIPIO=mun, PROYECTO=pry, SECCION=s, NOMBRE=n,
                              ESTADO=ESTADOS0[0], LISTAS=pry) for s, it in PLANTILLA.items() for n in it])


def excel_proyecto(d):
    """Genera un Excel con el mismo formato de Plantilla_ingenierias.xlsx."""
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Tasks"
    ws.append([])
    for s in SECCIONES + [x for x in d["SECCION"].unique() if x not in SECCIONES]:
        sub = d[d["SECCION"] == s]
        if sub.empty:
            continue
        ws.append([s])
        ws.cell(ws.max_row, 1).font = Font(bold=True, size=13)
        ws.append(ENC)
        for c in ws[ws.max_row]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="1F4E78")
        for _, r in sub.iterrows():
            fila = []
            for c in ENC_COL:
                x = r[c]
                x = None if (x is None or (not isinstance(x, str) and pd.isna(x))) else x
                if c == "ID-INGSS" and isinstance(x, str) and x.isdigit():
                    x = int(x)
                fila.append(x)
            ws.append(fila)
            for i in (3, 4):
                ws.cell(ws.max_row, i).number_format = "DD/MM/YYYY"
    for col, w in zip("ABCDEFGHIJ", [12, 60, 13, 13, 14, 28, 20, 45, 30, 12]):
        ws.column_dimensions[col].width = w
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


# ---------- datos ----------
def leer_grupos():
    try:
        with open(GRUPOS_ARCHIVO, encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}

def escribir_grupos(v):
    temporal = GRUPOS_ARCHIVO + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(v, f, ensure_ascii=False, indent=2)
    os.replace(temporal, GRUPOS_ARCHIVO)

def clave_grupos(municipio, proyecto, seccion):
    return json.dumps([municipio, proyecto, seccion], ensure_ascii=False)

def grupos_partida(registro, municipio, proyecto, seccion):
    return registro.get(clave_grupos(municipio, proyecto, seccion), [])

def mover_tarea_y_subtareas(base, clave, seccion, grupo):
    """Conserva IDs, dependencias y notas; mueve descendientes junto con la tarea."""
    nuevo = base.copy()
    fila = nuevo[nuevo["CLAVE"] == clave]
    if fila.empty:
        raise ValueError("No se encontró la tarea")
    r = fila.iloc[0]
    proyecto = (nuevo["MUNICIPIO"] == r["MUNICIPIO"]) & (nuevo["PROYECTO"] == r["PROYECTO"])
    claves = {clave}
    for _ in range(len(nuevo) + 1):
        hijos = set(nuevo.loc[proyecto & nuevo["TAREA PADRE"].isin(claves), "CLAVE"])
        if hijos.issubset(claves):
            break
        claves |= hijos
    sel = proyecto & nuevo["CLAVE"].isin(claves)
    nuevo.loc[sel, "SECCION"] = seccion
    nuevo.loc[sel, "GRUPO"] = grupo
    return nuevo

def cargar():
    df = pd.read_csv(DATA, dtype=str).fillna("") if os.path.exists(DATA) else pd.DataFrame(columns=COLS)
    for c in COLS:
        if c not in df:
            df[c] = ""
    df["PRIORIDAD"] = df["PRIORIDAD"].replace("", "NORMAL").fillna("NORMAL")
    for c in FECHAS:
        df[c] = pd.to_datetime(df[c], errors="coerce").dt.date
    df["SECCION"] = df["SECCION"].map(lambda x: SEC_CANON.get(norm(x), x))
    if len(df) and (df["CLAVE"].isin(["", "nan"])).any():
        df = asegurar_claves(df)
        _escribir_csv(df[COLS])
    return df[COLS].reset_index(drop=True)


def guardar(df):
    df = asegurar_claves(df)
    df["_o"] = df["SECCION"].map({s: i for i, s in enumerate(SECCIONES)}).fillna(99)
    df = df.sort_values(["MUNICIPIO", "PROYECTO", "_o"], kind="stable").drop(columns="_o")
    salida = ordenar_jerarquia(df).reset_index(drop=True)
    try:
        respaldo()
        _escribir_csv(salida)
    except OSError as e:  # p. ej. tareas.csv abierto en Excel, disco lleno o sin permisos
        pend = os.path.join(CARPETA, f"tareas_PENDIENTE_{dt.datetime.now():%Y%m%d_%H%M%S}.csv")
        try:
            salida.to_csv(pend, index=False)
            extra = f"Tus cambios se guardaron aparte en `{pend}`."
        except OSError:
            extra = "Tampoco se pudo crear una copia de emergencia."
        st.error(f"⚠️ No se pudo guardar en `{DATA}`: {e}. Cierra el archivo si lo tienes abierto en Excel y vuelve a intentar. {extra}")
        st.stop()
    st.session_state.v = st.session_state.get("v", 0) + 1
    st.session_state.ultimo_guardado = dt.datetime.now().strftime("%H:%M:%S")


def estados():
    if os.path.exists(CFG):
        return json.load(open(CFG, encoding="utf-8")).get("estados", ESTADOS0)
    return ESTADOS0


COLORES_PREDETERMINADOS = {
    "SIN INICIAR": "#94A3B8", "DETENIDO": "#EF4444",
    "EN PROCESO": "#3B82F6", "RE-PROCESO": "#F97316",
    "COMPLETADO": "#22C55E", "NO APLICA": "#A78BFA",
}

def leer_colores():
    try:
        with open(COLORES_ARCHIVO, encoding="utf-8") as f:
            personalizados = json.load(f)
        if not isinstance(personalizados, dict):
            personalizados = {}
    except (OSError, ValueError):
        personalizados = {}
    return {**COLORES_PREDETERMINADOS, **{
        k: v for k, v in personalizados.items()
        if isinstance(v, str) and len(v) == 7 and v.startswith("#")
        and all(c in "0123456789abcdefABCDEF" for c in v[1:])}}

def guardar_colores(colores):
    temporal = COLORES_ARCHIVO + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(colores, f, ensure_ascii=False, indent=2)
    os.replace(temporal, COLORES_ARCHIVO)

COLOR = {"PARTIDA": "#37474f", **leer_colores()}  # los gráficos usan tu paleta


def color_texto(hex_color):
    rgb = [int(hex_color[i:i+2], 16) for i in (1, 3, 5)]
    return "#111827" if (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) > 150 else "#FFFFFF"

PRIORIDADES = ["BAJA", "NORMAL", "ALTA", "URGENTE"]
COLORES_PRIORIDAD = {"BAJA": "#64748B", "NORMAL": "#2563EB", "ALTA": "#F59E0B", "URGENTE": "#DC2626"}

def tabla_estados(d):
    """Resalta solamente la celda ESTADO en tablas de consulta."""
    if "ESTADO" not in d.columns and "PRIORIDAD" not in d.columns:
        return d
    colores = leer_colores()
    def estilo(valor):
        c = colores.get(str(valor))
        return f"background-color: {c}; color: {color_texto(c)}; font-weight: bold" if c else ""
    styled = d.style
    if "ESTADO" in d.columns:
        styled = styled.map(estilo, subset=["ESTADO"])
    if "PRIORIDAD" in d.columns:
        def estilo_prioridad(valor):
            c = COLORES_PRIORIDAD.get(str(valor), COLORES_PRIORIDAD["NORMAL"])
            return f"background-color: {c}; color: {color_texto(c)}; font-weight: bold"
        styled = styled.map(estilo_prioridad, subset=["PRIORIDAD"])
    return styled

def col_cfg(est):
    return {
        "FECHA DE INICIO": st.column_config.DateColumn("FECHA DE INICIO", format="DD/MM/YYYY"),
        "FECHA LIMITE": st.column_config.DateColumn("FECHA LIMITE", format="DD/MM/YYYY"),
        "ESTADO": st.column_config.SelectboxColumn("ESTADO", options=est, default=est[0], required=True),
        "NOMBRE": st.column_config.TextColumn("NOMBRE", width="large"),
        "ULTIMO COMENTARIO": st.column_config.TextColumn("ULTIMO COMENTARIO", width="large"),
        "RUTA": st.column_config.TextColumn("RUTA (carpeta o link)", width="medium"),
        "BLOQUEADA POR": st.column_config.TextColumn("🔒 BLOQUEADA POR", width="medium"),
        "DEPENDE DE": st.column_config.TextColumn("DEPENDE DE", width="medium"),
        "GRUPO": st.column_config.TextColumn("GRUPO", width="medium"),
        "PRIORIDAD": st.column_config.SelectboxColumn("PRIORIDAD", options=["NORMAL", "ALTA", "URGENTE", "BAJA"], width="small"),
        "SUBTAREAS": st.column_config.TextColumn("SUBTAREAS", width="small"),
        "SUBTAREA DE": st.column_config.TextColumn("SUBTAREA DE", width="medium"),
    }


def avance(d):
    act = d[d["ESTADO"] != NA]
    return round(100 * (act["ESTADO"] == OK).sum() / len(act), 1) if len(act) else 0.0


def vencidas(d):
    f = pd.to_datetime(d["FECHA LIMITE"], errors="coerce")
    return d[(f < pd.Timestamp(dt.date.today())) & (~d["ESTADO"].isin([OK, NA]))]


def asegurar_claves(d):
    d = d.copy()
    for c in ("CLAVE", "PREDECESORAS", "TAREA PADRE"):
        d[c] = d[c].fillna("").astype(str).replace("nan", "")
    vac = d["CLAVE"] == ""
    d.loc[vac, "CLAVE"] = [uuid.uuid4().hex[:8] for _ in range(int(vac.sum()))]
    return d


def vista(d):
    """Agrega columnas calculadas: DEPENDE DE y BLOQUEADA POR (predecesoras aún no completadas)."""
    d = asegurar_claves(d)
    nom, est = dict(zip(d["CLAVE"], d["NOMBRE"])), dict(zip(d["CLAVE"], d["ESTADO"]))
    lst = lambda s: [k for k in str(s).split(";") if k in nom]
    d["DEPENDE DE"] = d["PREDECESORAS"].map(lambda s: "; ".join(nom[k] for k in lst(s)))
    d["BLOQUEADA POR"] = d["PREDECESORAS"].map(lambda s: "; ".join(nom[k] for k in lst(s) if est[k] not in (OK, NA)))
    d["SUBTAREA DE"] = d["TAREA PADRE"].map(lambda k: nom.get(k, ""))
    tot, hechas = Counter(), Counter()
    for p, e in zip(d["TAREA PADRE"], d["ESTADO"]):
        if p and e != NA:
            tot[p] += 1
            hechas[p] += int(e == OK)
    d["SUBTAREAS"] = d["CLAVE"].map(lambda k: f"{hechas[k]}/{tot[k]}" if tot[k] else "")
    return d


def ancestros(d, k):
    pr, vis, pila = dict(zip(d["CLAVE"], d["PREDECESORAS"])), set(), [k]
    while pila:
        for p in str(pr.get(pila.pop(), "")).split(";"):
            if p and p not in vis:
                vis.add(p)
                pila.append(p)
    return vis


def aplicar_reglas(old, new):
    """Bloquea iniciar tareas con predecesoras pendientes y completar tareas con subtareas pendientes."""
    new, msgs = asegurar_claves(new), []
    prev = dict(zip(old["CLAVE"], old["ESTADO"]))
    for _ in range(10):
        v, cambio, hij = vista(new), False, {}
        for k, p, e in zip(v["CLAVE"], v["TAREA PADRE"], v["ESTADO"]):
            if p:
                hij.setdefault(p, []).append(e)
        for i, r in v.iterrows():
            k = r["CLAVE"]
            if k not in prev or prev[k] == r["ESTADO"]:
                continue
            if r["ESTADO"] == OK and any(e not in (OK, NA) for e in hij.get(k, [])):
                msgs.append(f"🧩 «{r['NOMBRE']}» no puede completarse: tiene subtareas pendientes. Se dejó en {prev[k]}.")
            elif r["BLOQUEADA POR"] and r["ESTADO"] in INICIADOS:
                msgs.append(f"🔒 «{r['NOMBRE']}» no puede pasar a {r['ESTADO']}: primero debe completarse "
                            f"{r['BLOQUEADA POR']}. Se dejó en {prev[k]}.")
            else:
                continue
            new.at[i, "ESTADO"] = prev[k]
            cambio = True
        if not cambio:
            break
    return new, msgs


def guardar_validado(old, new):
    new, msgs = aplicar_reglas(old, new)
    guardar(new)
    st.session_state.avisos = msgs


def reprograma(d, solo=None):
    """Mueve el inicio de las sucesoras al día siguiente del fin de su predecesora (conserva la duración)."""
    d, n = d.copy(), 0
    idx = {k: i for i, k in zip(d.index, d["CLAVE"])}
    for _ in range(len(d) + 1):
        mov = False
        for i in d.index:
            if (solo is not None and i not in solo) or d.at[i, "ESTADO"] in (OK, NA):
                continue
            fines = [d.at[idx[p], "FECHA LIMITE"] for p in str(d.at[i, "PREDECESORAS"]).split(";")
                     if p in idx and d.at[idx[p], "ESTADO"] != NA and pd.notna(d.at[idx[p], "FECHA LIMITE"])]
            ini, fin = d.at[i, "FECHA DE INICIO"], d.at[i, "FECHA LIMITE"]
            if not fines or pd.isna(ini):
                continue
            minimo = max(fines) + dt.timedelta(days=1)
            if ini < minimo:
                dur = (fin - ini).days if pd.notna(fin) else None
                d.at[i, "FECHA DE INICIO"] = minimo
                if dur is not None:
                    d.at[i, "FECHA LIMITE"] = minimo + dt.timedelta(days=dur)
                mov, n = True, n + 1
        if not mov:
            break
    return d, n


def etiquetas(d, proy=False):
    base = [(f"{p} · " if proy else "") + f"{s} · {n}" for p, s, n in zip(d["PROYECTO"], d["SECCION"], d["NOMBRE"])]
    cnt, vistos, out = Counter(base), Counter(), {}
    for k, b in zip(d["CLAVE"], base):
        vistos[b] += 1
        out[k] = b if cnt[b] == 1 else f"{b} ({vistos[b]})"
    return out


def leer_notas():
    try:
        return json.load(open(NOTAS, encoding="utf-8"))
    except Exception:
        return {}


def escribir_notas(n):
    json.dump(n, open(NOTAS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def ordenar_jerarquia(d):
    """Cada subtarea queda justo debajo de su tarea principal."""
    claves, hijos = set(d["CLAVE"]), {}
    for i, p in zip(d.index, d["TAREA PADRE"]):
        if p and p in claves:
            hijos.setdefault(p, []).append(i)
    orden = []
    for i, k, p in zip(d.index, d["CLAVE"], d["TAREA PADRE"]):
        if p and p in claves:
            continue
        orden += [i] + hijos.get(k, [])
    return d.loc[orden]


_dlg = [False]  # solo se puede abrir una ventana por ejecución


def sv():
    return st.session_state.get("selv", 0)


def abrir_detalle(clave):
    if _dlg[0]:
        return
    _dlg[0] = True
    st.session_state.selv = sv() + 1  # reinicia las selecciones para que no se reabra solo
    detalle(clave)


def lista_seleccionable(d, key, cols):
    cfg = {k: v for k, v in col_cfg(EST).items() if k in FECHAS}
    ev = st.dataframe(tabla_estados(d), column_order=cols, column_config=cfg, hide_index=True, width="stretch",
                      on_select="rerun", selection_mode="single-row", key=f"{key}_{sv()}")
    filas = ev.selection.rows if ev is not None and getattr(ev, "selection", None) else []
    if filas:
        abrir_detalle(d.iloc[filas[0]]["CLAVE"])


def _volver(clave):
    st.session_state.avisos_dlg = st.session_state.pop("avisos", [])
    st.session_state.reabrir = clave
    st.rerun()


@st.dialog("📋 Detalle de la tarea", width="large")
def detalle(clave):
    base, est_l = cargar(), estados()
    d = vista(base)
    f = d[d["CLAVE"] == clave]
    if f.empty:
        st.error("La tarea ya no existe.")
        return
    r, i = f.iloc[0], f.index[0]
    for m in st.session_state.pop("avisos_dlg", []):
        st.warning(m)
    st.markdown(f"### {r['NOMBRE']}")
    ruta = f"{r['MUNICIPIO']} › {r['PROYECTO']} › {r['SECCION']}"
    if r["SUBTAREA DE"]:
        ruta += f" › subtarea de «{r['SUBTAREA DE']}»"
    st.caption(ruta)
    ini, fin = r["FECHA DE INICIO"], r["FECHA LIMITE"]
    sem = lambda x: f"S{x.isocalendar()[1]}"
    plazo = "—"
    if pd.notna(fin) and r["ESTADO"] not in (OK, NA):
        dias = (fin - dt.date.today()).days
        plazo = f"Vencida hace {-dias} d" if dias < 0 else f"Faltan {dias} d"
    c = st.columns(4)
    c[0].metric("Estado", r["ESTADO"])
    c[1].metric("Inicio", f"{ini:%d/%m/%y} · {sem(ini)}" if pd.notna(ini) else "—")
    c[2].metric("Fecha límite", f"{fin:%d/%m/%y} · {sem(fin)}" if pd.notna(fin) else "—")
    c[3].metric("Plazo", plazo)
    sucs = d[d["PREDECESORAS"].map(lambda s: clave in str(s).split(";"))]["NOMBRE"].tolist()
    info = {"Persona asignada": r["PERSONA ASIGNADA"], "Entregado a": r["ENTREGADO A"], "ID-INGSS": r["ID-INGSS"],
            "ID tarea": r["ID TAREA"], "Listas": r["LISTAS"], "Depende de": r["DEPENDE DE"],
            "Sucesoras (esperan a esta)": "; ".join(sucs), "Último comentario": r["ULTIMO COMENTARIO"]}
    st.markdown("  \n".join(f"**{k}:** {v}" for k, v in info.items() if v))
    if r["RUTA"]:
        st.markdown("**Ruta:** " + (f"[{r['RUTA']}]({r['RUTA']})" if r["RUTA"].lower().startswith("http") else f"`{r['RUTA']}`"))
    if r["BLOQUEADA POR"]:
        st.warning(f"🔒 Bloqueada: falta completar {r['BLOQUEADA POR']}")
    hijos = d[d["TAREA PADRE"] == clave]
    tot = int((hijos["ESTADO"] != NA).sum())
    if tot:
        hechas = int((hijos["ESTADO"] == OK).sum())
        st.progress(hechas / tot, text=f"Subtareas: {hechas}/{tot} completadas")
    es_sub = bool(r["TAREA PADRE"])
    ops = ["📝 Notas", "✏️ Editar"] if es_sub else ["📝 Notas", "🧩 Subtareas", "✏️ Editar"]
    sec = st.radio("Sección", ops, horizontal=True, label_visibility="collapsed", key=f"dsec_{clave}")

    if sec.startswith("📝"):
        with st.form(f"fn_{clave}", clear_on_submit=True):
            txt = st.text_area("Nueva nota", height=90)
            c = st.columns(2)
            autor = c[0].text_input("Autor", value=st.session_state.get("autor_nota", ""))
            sync = c[1].checkbox("Actualizar «último comentario» con esta nota", True)
            if st.form_submit_button("➕ Agregar nota", type="primary") and txt.strip():
                n = leer_notas()
                n.setdefault(clave, []).append({"id": uuid.uuid4().hex[:8], "fecha": f"{dt.datetime.now():%d/%m/%Y %H:%M}",
                                                "autor": autor.strip(), "texto": txt.strip()})
                escribir_notas(n)
                st.session_state.autor_nota = autor
                if sync:
                    b2 = base.copy()
                    b2.at[i, "ULTIMO COMENTARIO"] = txt.strip().replace("\n", " ")[:300]
                    guardar(b2)
        notas = leer_notas().get(clave, [])
        if not notas:
            st.caption("Aún no hay notas en esta tarea.")
        for n in reversed(notas):
            with st.container(border=True):
                st.markdown(f"**{n['fecha']}** · {n['autor'] or 'Sin autor'}")
                st.write(n["texto"])
                if st.button("🗑️ Borrar nota", key=f"bn_{n['id']}"):
                    nn = leer_notas()
                    nn[clave] = [x for x in nn.get(clave, []) if x["id"] != n["id"]]
                    escribir_notas(nn)
                    st.rerun(scope="fragment")
        st.caption("Cierra la ventana (✕) para volver; las tablas se actualizan al interactuar con ellas.")

    elif sec.startswith("🧩"):
        st.caption("Agrega filas con ➕. La tarea principal no podrá marcarse COMPLETADO hasta que todas sus "
                   "subtareas estén COMPLETADO o NO APLICA.")
        ed = st.data_editor(hijos, key=f"sb_{clave}_{V}", num_rows="dynamic", width="stretch",
                            column_order=["NOMBRE", "ESTADO", "FECHA DE INICIO", "FECHA LIMITE", "PERSONA ASIGNADA"],
                            column_config=col_cfg(est_l))
        if st.button("💾 Guardar subtareas", type="primary"):
            e2 = ed.drop(columns=CALC, errors="ignore")
            e2["MUNICIPIO"], e2["PROYECTO"], e2["SECCION"], e2["TAREA PADRE"] = r["MUNICIPIO"], r["PROYECTO"], r["SECCION"], clave
            e2["ESTADO"] = e2["ESTADO"].fillna(est_l[0])
            guardar_validado(base, pd.concat([base.drop(hijos.index), e2], ignore_index=True))
            _volver(clave)

    else:
        with st.form(f"fe_{clave}"):
            c = st.columns(3)
            e_est = c[0].selectbox("Estado", est_l, index=est_l.index(r["ESTADO"]) if r["ESTADO"] in est_l else 0)
            e_ini = c[1].date_input("Inicio", value=ini if pd.notna(ini) else None, format="DD/MM/YYYY")
            e_fin = c[2].date_input("Fecha límite", value=fin if pd.notna(fin) else None, format="DD/MM/YYYY")
            c = st.columns(3)
            e_per = c[0].text_input("Persona asignada", r["PERSONA ASIGNADA"])
            e_ent = c[1].text_input("Entregado a", r["ENTREGADO A"])
            e_ing = c[2].text_input("ID-INGSS", r["ID-INGSS"])
            e_rut = st.text_input("Ruta (carpeta o link)", r["RUTA"])
            e_com = st.text_input("Último comentario", r["ULTIMO COMENTARIO"])
            if st.form_submit_button("💾 Guardar cambios", type="primary"):
                n = base.copy()
                for col, v in {"ESTADO": e_est, "FECHA DE INICIO": e_ini, "FECHA LIMITE": e_fin,
                               "PERSONA ASIGNADA": e_per, "ENTREGADO A": e_ent, "ID-INGSS": e_ing,
                               "RUTA": e_rut, "ULTIMO COMENTARIO": e_com}.items():
                    n.at[i, col] = v
                guardar_validado(base, n)
                _volver(clave)


VERS = os.path.join(CARPETA, "versiones")


def _seguro(t):
    return re.sub(r"[^A-Za-z0-9áéíóúñÁÉÍÓÚÑ \-]", "-", str(t)).strip()


def cambios_pendientes(keys, req=()):
    """True si alguna tabla editable tiene cambios aún no guardados (se usa para el autoguardado)."""
    for k in keys:
        d = st.session_state.get(k)
        if not isinstance(d, dict):
            continue
        if d.get("edited_rows") or d.get("deleted_rows"):
            return True
        for r in d.get("added_rows", []):
            if str(r.get("NOMBRE", "")).strip() and all(str(r.get(c, "")).strip() for c in req):
                return True
    return False


def _grupos_de(sel):
    llaves, out = set(zip(sel["MUNICIPIO"], sel["PROYECTO"])), {}
    for k, v in leer_grupos().items():
        try:
            m, p, _s = json.loads(k)
        except Exception:
            continue
        if (m, p) in llaves:
            out[k] = v
    return out


def paquete(sel):
    """Archivo de programación (.json): tareas, grupos, dependencias, subtareas y notas."""
    t = sel[COLS].copy()
    for c in FECHAS:
        t[c] = t[c].map(lambda x: x.isoformat() if pd.notna(x) else "")
    nts = leer_notas()
    return json.dumps({"formato": "control-proyectos", "version": 2,
                       "creado": dt.datetime.now().isoformat(timespec="seconds"),
                       "estados": estados(), "tareas": t.fillna("").astype(str).to_dict("records"),
                       "grupos": _grupos_de(sel), "notas": {k: nts[k] for k in t["CLAVE"] if k in nts}},
                      ensure_ascii=False, indent=1).encode("utf-8")


def leer_paquete(b):
    pk = json.loads(b.decode("utf-8"))
    if pk.get("formato") != "control-proyectos":
        raise ValueError("El archivo no es una programación de esta app.")
    t = pd.DataFrame(pk["tareas"])
    for c in COLS:
        if c not in t:
            t[c] = ""
    t = t[COLS].fillna("").astype(str)
    t["PRIORIDAD"] = t["PRIORIDAD"].replace("", "NORMAL")
    for c in FECHAS:
        t[c] = pd.to_datetime(t[c].replace("", None), errors="coerce").dt.date
    return pk, t


def aplicar_paquete(pk, t, modo="Combinar", copia=False, sufijo=" (copia)"):
    t, notas_pk, gr = t.copy(), pk.get("notas", {}), pk.get("grupos", {})
    if copia:
        mapa = {k: uuid.uuid4().hex[:8] for k in t["CLAVE"]}
        t["CLAVE"] = t["CLAVE"].map(mapa)
        for c in ("PREDECESORAS", "TAREA PADRE"):
            t[c] = t[c].map(lambda s: ";".join(mapa[x] for x in str(s).split(";") if x in mapa))
        t["PROYECTO"] = t["PROYECTO"] + sufijo
        notas_pk = {mapa[k]: v for k, v in notas_pk.items() if k in mapa}
        gr = {json.dumps([m, p + sufijo, s], ensure_ascii=False): v for k, v in gr.items() for m, p, s in [json.loads(k)]}
    base = cargar()
    llaves = set(zip(t["MUNICIPIO"], t["PROYECTO"]))
    if modo == "Reemplazar todo":
        nuevo, reg = t, {}
    else:
        keep = pd.Series([(m, p) not in llaves for m, p in zip(base["MUNICIPIO"], base["PROYECTO"])], index=base.index)
        nuevo = pd.concat([base[keep], t], ignore_index=True)
        reg = {k: v for k, v in leer_grupos().items() if (lambda x: (x[0], x[1]) not in llaves)(json.loads(k))}
    guardar(nuevo)
    reg.update(gr)
    escribir_grupos(reg)
    n = leer_notas()
    n.update(notas_pk)
    escribir_notas(n)


def lista_versiones():
    if not os.path.isdir(VERS):
        return []
    out = []
    for f in sorted(os.listdir(VERS), reverse=True):
        p = f[:-5].split("__")
        if f.endswith(".json") and len(p) == 4:
            out.append({"archivo": f, "municipio": p[0], "proyecto": p[1], "nombre": p[2],
                        "fecha": dt.datetime.strptime(p[3], "%Y%m%d_%H%M%S")})
    return out


df, EST = cargar(), estados()
dfv = vista(df)
V = st.session_state.get("v", 0)
for _m in st.session_state.pop("avisos", []):
    (st.success if _m.startswith("✅") else st.warning)(_m)

# ---------- sidebar: periodo ----------
st.sidebar.title("🏗️ Control de Proyectos")
st.sidebar.toggle("💾 Autoguardar cambios de las tablas", value=True, key="autoguardar",
                  help="Guarda solo al editar una celda, agregar una fila con nombre o borrar una fila. También puedes usar los botones Guardar.")
st.sidebar.caption(f"📁 Datos en: `{CARPETA}`")
if os.path.exists(DATA):
    st.sidebar.caption(f"Último guardado: {dt.datetime.fromtimestamp(os.path.getmtime(DATA)):%d/%m/%Y %H:%M:%S} · {len(df)} actividades")
with st.sidebar.expander("🎨 Colores de estados", expanded=False):
    st.caption("Elige el color de cada estado. Se guardará y aparecerá al volver a abrir la aplicación.")
    colores_actuales = leer_colores()
    with st.form("form_colores_estados"):
        nuevos_colores = {}
        for nombre_estado in EST:
            nuevos_colores[nombre_estado] = st.color_picker(
                nombre_estado, value=colores_actuales.get(nombre_estado, "#64748B"),
                key=f"color_estado_{nombre_estado}")
        guardar_paleta = st.form_submit_button("💾 Guardar colores", type="primary")
    if guardar_paleta:
        guardar_colores(nuevos_colores)
        st.toast("Colores guardados para próximas sesiones")
        st.rerun()
    if st.button("Restablecer colores originales", key="restablecer_colores"):
        guardar_colores(COLORES_PREDETERMINADOS)
        for _e in EST:  # sin esto los selectores conservan el color anterior
            st.session_state.pop(f"color_estado_{_e}", None)
        st.rerun()

if "vista_ini" not in st.session_state:  # abre la vista predeterminada, si existe
    st.session_state.vista_ini = True
    _vp = leer_vistas()
    st.session_state.update(_vp["vistas"].get(_vp.get("predeterminada", "")) or _vp.get("ultima") or {})
anios = sorted({d.year for d in df["FECHA LIMITE"].dropna()} | {dt.date.today().year})
muns = sorted(m for m in df["MUNICIPIO"].unique() if m)
_san("f_anio", ["Todos"] + anios); _san("f_trim", ["Todos", 1, 2, 3, 4]); _san("f_mun", muns, True)
st.session_state.setdefault("f_anio", dt.date.today().year)
anio = st.sidebar.selectbox("Año", ["Todos"] + anios, key="f_anio")
trim = st.sidebar.selectbox("Trimestre", ["Todos", 1, 2, 3, 4], key="f_trim")
f_mun = st.sidebar.multiselect("Municipio", muns, key="f_mun")
secs_all = SECCIONES + [x for x in df["SECCION"].unique() if x and x not in SECCIONES]
_san("f_sec", secs_all, True)
f_sec = st.sidebar.multiselect("Partida", secs_all, key="f_sec")
with st.sidebar.expander("💾 Mi vista"):
    st.caption("Guarda tus filtros (año, trimestre, municipio y filtros del Gantt).")
    nv = st.text_input("Nombre de la vista", key="nv")
    pred = st.checkbox("Abrir siempre con esta vista", key="vp")
    if st.button("Guardar vista") and nv.strip():
        _v = leer_vistas()
        _v["vistas"][nv.strip()] = {k: st.session_state[k] for k in VIEW_KEYS if k in st.session_state}
        if pred:
            _v["predeterminada"] = nv.strip()
        escribir_vistas(_v)
        st.toast("Vista guardada")
        st.rerun()
    _vs = leer_vistas()
    if _vs["vistas"]:
        sel = st.selectbox("Vistas guardadas", list(_vs["vistas"]), key="vsel")
        c1, c2 = st.columns(2)
        c1.button("Abrir", on_click=abrir_vista, args=(sel,))
        c2.button("Borrar", on_click=borrar_vista, args=(sel,))
        if _vs.get("predeterminada"):
            st.caption(f"Predeterminada: {_vs['predeterminada']}")


def filtrar(d):
    f = pd.to_datetime(d["FECHA LIMITE"])
    m = pd.Series(True, index=d.index)
    if anio != "Todos":
        m &= (f.dt.year == anio) | f.isna()
    if trim != "Todos":
        m &= f.dt.quarter == trim
    if f_mun:
        m &= d["MUNICIPIO"].isin(f_mun)
    if f_sec:
        m &= d["SECCION"].isin(f_sec)
    return d[m]


t1, t2, t3, tg, td, t4, tgr, tp, t5 = st.tabs(["📊 Indicadores", "🗂️ Carátula por municipio", "📝 Actividades",
                                  "📈 Diagrama de Gantt", "🔗 Dependencias", "📅 Resumen trimestral / semanal", "🗃️ Grupos y partidas", "📁 Programación", "⚙️ Configuración"])

# ---------- 1. INDICADORES ----------
with t1:
    st.markdown("**Estados de actividades**")
    _pal = leer_colores()
    _etiquetas = " ".join(
        f'<span style="display:inline-block;background:{_pal.get(e, "#64748B")};'
        f'color:{color_texto(_pal.get(e, "#64748B"))};padding:5px 10px;'
        f'border-radius:9px;margin:3px;font-weight:650">{e}</span>'
        for e in EST)
    st.markdown(_etiquetas, unsafe_allow_html=True)
    st.caption("Personaliza estos colores desde 🎨 Colores de estados en el menú lateral.")
    st.markdown("**Prioridad de atención:** 🔴 URGENTE · 🟠 ALTA · 🔵 NORMAL · ⚪ BAJA")
    d = filtrar(dfv)
    if d.empty:
        st.info("Aún no hay datos. Crea un proyecto en la pestaña ⚙️ Configuración.")
    else:
        c = st.columns(6)
        c[0].metric("Actividades", len(d))
        c[1].metric("Avance global", f"{avance(d)}%")
        c[2].metric("En proceso", int((d["ESTADO"] == "EN PROCESO").sum()))
        c[3].metric("Detenidas", int((d["ESTADO"] == "DETENIDO").sum()))
        c[4].metric("⏰ Vencidas", len(vencidas(d)))
        c[5].metric("🔒 Bloqueadas", int(((d["BLOQUEADA POR"] != "") & ~d["ESTADO"].isin([OK, NA])).sum()))
        g1, g2 = st.columns(2)
        e = d["ESTADO"].value_counts().reset_index()
        e.columns = ["ESTADO", "n"]
        g1.plotly_chart(px.pie(e, names="ESTADO", values="n", hole=.45, color="ESTADO",
                               color_discrete_map=COLOR, labels=LAB, title="Por estado"), width="stretch")
        av = pd.DataFrame([{"P": f"{m} / {p}", "Avance %": avance(g)}
                           for (m, p), g in d.groupby(["MUNICIPIO", "PROYECTO"])])
        g2.plotly_chart(px.bar(av, x="Avance %", y="P", orientation="h", range_x=[0, 100],
                               title="Avance por proyecto", labels=LAB), width="stretch")
        pe = d[d["PERSONA ASIGNADA"] != ""].groupby(["PERSONA ASIGNADA", "ESTADO"]).size().reset_index(name="n")
        pp = d.groupby(["PROYECTO", "ESTADO"]).size().reset_index(name="n")
        g3, g4 = st.columns(2)
        g3.plotly_chart(px.bar(pe, x="PERSONA ASIGNADA", y="n", color="ESTADO", color_discrete_map=COLOR, labels=LAB,
                               title="Por persona"), width="stretch")
        g4.plotly_chart(px.bar(pp, x="PROYECTO", y="n", color="ESTADO", color_discrete_map=COLOR, labels=LAB,
                               title="Por proyecto y estado"), width="stretch")
        orden = [x for x in secs_all if x in set(d["SECCION"])]
        pa = d.groupby(["SECCION", "ESTADO"]).size().reset_index(name="n")
        h1, h2 = st.columns([3, 2])
        h1.plotly_chart(px.bar(pa, x="SECCION", y="n", color="ESTADO", color_discrete_map=COLOR,
                               labels={**LAB, "SECCION": "Partida"}, title="Por partida y estado",
                               category_orders={"SECCION": orden}), width="stretch")
        h2.markdown("**Avance por partida**")
        h2.dataframe(pd.DataFrame([{"Partida": x, "Actividades": len(g), "Completadas": int((g["ESTADO"] == OK).sum()),
                                    "Avance %": avance(g)} for x in orden for g in [d[d["SECCION"] == x]]]),
                     hide_index=True, width="stretch")
        v = vencidas(d)
        if len(v):
            st.subheader("⏰ Actividades vencidas")
            st.dataframe(tabla_estados(v[["MUNICIPIO", "PROYECTO", "NOMBRE", "FECHA LIMITE", "ESTADO", "PERSONA ASIGNADA"]]),
                         width="stretch", hide_index=True)

# ---------- 2. CARÁTULA ----------
with t2:
    if not muns:
        st.info("Sin proyectos todavía.")
    else:
        _san("cm", muns)
        mun = st.selectbox("Municipio", muns, key="cm")
        dm = df[df["MUNICIPIO"] == mun]
        proys = sorted(dm["PROYECTO"].unique())
        cols = st.columns(min(4, len(proys)))
        for i, p in enumerate(proys):
            dp = dm[dm["PROYECTO"] == p]
            with cols[i % len(cols)]:
                st.markdown(f"**{p}**")
                st.progress(avance(dp) / 100, text=f"{avance(dp)}% · {len(vencidas(dp))} vencidas")
        _san("cp", proys)
        proy = st.selectbox("Abrir proyecto", proys, key="cp")
        dp = dfv[(dfv["MUNICIPIO"] == mun) & (dfv["PROYECTO"] == proy)]
        modo_c = st.radio("Modo", ["✏️ Editar", "🔎 Ver detalle (clic en una fila)"], horizontal=True, key="mc")
        editando = modo_c.startswith("✏️")
        abrir_c = st.checkbox("Abrir todas las partidas", False, key="cab")
        editados, claves_ed = [], []
        for s in SECCIONES + [x for x in dp["SECCION"].unique() if x not in SECCIONES]:
            sub = dp[dp["SECCION"] == s]
            if sub.empty:
                continue
            with st.expander(f"{s} — {avance(sub)}%  ({len(sub)} act.)", expanded=abrir_c):
                if editando:
                    claves_ed.append(f"e_{mun}_{proy}_{s}_{V}")
                    editados.append((s, st.data_editor(sub, key=claves_ed[-1], num_rows="dynamic",
                                                       column_order=VIS, column_config=col_cfg(EST), disabled=CALC,
                                                       width="stretch")))
                else:
                    lista_seleccionable(sub, f"cs_{mun}_{proy}_{s}", VIS)
        _auto = editando and st.session_state.get("autoguardar", True) and cambios_pendientes(claves_ed)
        if editando and (st.button("💾 Guardar proyecto", type="primary") or _auto):
            if editados:
                partes = []
                for s_, e_ in editados:
                    e_ = e_.drop(columns=CALC, errors="ignore").copy()
                    e_["SECCION"] = e_["SECCION"].replace("", pd.NA).fillna(s_)
                    partes.append(e_)
                ed = pd.concat(partes)
                ed = ed[ed["NOMBRE"].fillna("").astype(str).str.strip() != ""]
                ed["MUNICIPIO"], ed["PROYECTO"] = mun, proy
                resto = df.drop(dp.index)
                guardar_validado(df, pd.concat([resto, ed], ignore_index=True))
                st.rerun()

# ---------- 3. ACTIVIDADES ----------
with t3:
    a, b, c_, d_ = st.columns(4)
    fm = a.multiselect("Municipio ", muns, key="am")
    fp = b.multiselect("Proyecto", sorted(df["PROYECTO"].unique()), key="ap")
    fe = c_.multiselect("Estado", EST, key="ae")
    fq = d_.multiselect("Persona", sorted(x for x in df["PERSONA ASIGNADA"].unique() if x), key="aq")
    prioridad_filtro = st.multiselect("Filtrar por prioridad", PRIORIDADES, key="f_prioridad_actividades")
    solo_v = st.checkbox("Solo vencidas")
    sub = dfv
    if fm: sub = sub[sub["MUNICIPIO"].isin(fm)]
    if fp: sub = sub[sub["PROYECTO"].isin(fp)]
    if fe: sub = sub[sub["ESTADO"].isin(fe)]
    if prioridad_filtro: sub = sub[sub["PRIORIDAD"].isin(prioridad_filtro)]
    if fq: sub = sub[sub["PERSONA ASIGNADA"].isin(fq)]
    if solo_v: sub = vencidas(sub)
    c = st.columns([2, 1, 1])
    modo_a = c[0].radio("Modo", ["✏️ Editar", "🔎 Ver detalle (clic en una fila)"], horizontal=True, key="ma")
    agrupar = c[1].checkbox("Agrupar por partida", True, key="ag")
    abrir_a = c[2].checkbox("Abrir todas las partidas", False, key="aab")
    editando_a = modo_a.startswith("✏️")
    cols_a = ["MUNICIPIO", "PROYECTO"] + ([] if agrupar else ["SECCION"]) + VIS
    if not editando_a:
        st.caption("Haz clic en una fila para abrir el detalle de la tarea (resumen, subtareas y notas).")
    elif not agrupar:
        st.caption(f"{len(sub)} actividades · edita directamente en la tabla (puedes agregar filas con ➕)")
    if agrupar:
        st.caption(f"{len(sub)} actividades agrupadas por partida"
                   + (" · edita en cada partida y pulsa Guardar (filas nuevas con ➕: indica municipio y proyecto)" if editando_a else ""))
        editados_a, claves_a = [], []
        for s_ in secs_all + ([""] if (sub["SECCION"] == "").any() else []):
            g_ = sub[sub["SECCION"] == s_]
            if g_.empty:
                continue
            with st.expander(f"{s_ or '(Sin partida)'} — {avance(g_)}%  ({len(g_)} act.)", expanded=abrir_a):
                if editando_a:
                    claves_a.append(f"all_{s_}_{V}")
                    editados_a.append((s_, st.data_editor(g_, key=f"all_{s_}_{V}", num_rows="dynamic", disabled=CALC,
                                                          column_config=col_cfg(EST), column_order=cols_a, width="stretch")))
                else:
                    lista_seleccionable(g_, f"act_{s_}", cols_a)
        _auto_a = editando_a and st.session_state.get("autoguardar", True) and cambios_pendientes(claves_a, ("MUNICIPIO", "PROYECTO"))
        if editando_a and (st.button("💾 Guardar cambios", type="primary", key="sv_all") or _auto_a):
            partes = []
            for s_, e_ in editados_a:
                e_ = e_.drop(columns=CALC, errors="ignore").copy()
                e_["SECCION"] = e_["SECCION"].replace("", pd.NA).fillna(s_)
                partes.append(e_)
            guardar_validado(df, pd.concat([df.drop(sub.index)] + partes, ignore_index=True))
            st.rerun()
    elif editando_a:
        ed = st.data_editor(sub, key=f"all_{V}", num_rows="dynamic", column_config=col_cfg(EST), disabled=CALC,
                            column_order=cols_a, width="stretch", height=520)
        _auto_u = st.session_state.get("autoguardar", True) and cambios_pendientes([f"all_{V}"], ("MUNICIPIO", "PROYECTO"))
        if st.button("💾 Guardar cambios", type="primary", key="sv_all2") or _auto_u:
            guardar_validado(df, pd.concat([df.drop(sub.index), ed.drop(columns=CALC, errors="ignore")], ignore_index=True))
            st.rerun()
    else:
        lista_seleccionable(sub, "act", cols_a)

# ---------- GANTT ----------
with tg:
    if df.empty:
        st.info("Sin datos todavía.")
    else:
        c = st.columns(4)
        _san("gm", ["Todos"] + muns)
        gm = c[0].selectbox("Municipio", ["Todos"] + muns, key="gm")
        dg = dfv if gm == "Todos" else dfv[dfv["MUNICIPIO"] == gm]
        _o_p = ["Todos"] + sorted(dg["PROYECTO"].unique()); _san("gp", _o_p)
        gp = c[1].selectbox("Proyecto", _o_p, key="gp")
        dg = dg if gp == "Todos" else dg[dg["PROYECTO"] == gp]
        _o_s = [x for x in SECCIONES if x in set(dg["SECCION"])]; _san("gs", _o_s, True)
        gs = c[2].multiselect("Sección", _o_s, key="gs")
        _o_q = sorted(x for x in dg["PERSONA ASIGNADA"].unique() if x); _san("gq", _o_q, True)
        gq = c[3].multiselect("Persona", _o_q, key="gq")
        if gs: dg = dg[dg["SECCION"].isin(gs)]
        if gq: dg = dg[dg["PERSONA ASIGNADA"].isin(gq)]
        gbase = dg.copy()
        dg = dg.assign(INI=pd.to_datetime(dg["FECHA DE INICIO"], errors="coerce"),
                       FIN=pd.to_datetime(dg["FECHA LIMITE"], errors="coerce"))
        ok = dg.dropna(subset=["INI", "FIN"])
        ok = ok[ok["FIN"] >= ok["INI"]].copy()
        st.caption(f"{len(ok)} actividades con ambas fechas · {len(dg) - len(ok)} sin fechas completas "
                   f"(prográmalas abajo). 🔒 = bloqueada por una predecesora. Hoy: semana {dt.date.today().isocalendar()[1]}.")
        if not ok.empty:
            ok["_o"] = ok["SECCION"].map({s: i for i, s in enumerate(SECCIONES)}).fillna(99)
            ok = ok.sort_values(["PROYECTO", "_o", "INI"])
            ok["TAREA"] = (ok["BLOQUEADA POR"].map(lambda x: "🔒 " if x else "") + ok["TAREA PADRE"].map(lambda x: "↳ " if x else "") + ok["NOMBRE"]
                           + "  [" + ok["PROYECTO"] + "]")
            ok["TAREA"] += ok.groupby("TAREA").cumcount().map(lambda n: "" if n == 0 else f" ({n + 1})")
            ok["SEM. INICIO"] = ok["INI"].dt.isocalendar().week.astype(int)
            ok["SEM. FIN"] = ok["FIN"].dt.isocalendar().week.astype(int)
            grupos = []
            for (pry_, sec_), g_ in ok.groupby(["PROYECTO", "SECCION"], sort=False):
                grupos.append(pd.DataFrame([{
                    "TAREA": f"▌ {sec_ or '(Sin partida)'}" + (f" · {pry_}" if gp == "Todos" else "") + f"  ({avance(gbase[(gbase['PROYECTO'] == pry_) & (gbase['SECCION'] == sec_)])}%)",
                    "INI": g_["INI"].min(), "FIN": g_["FIN"].max(), "ESTADO": "PARTIDA", "CLAVE": "", "NOMBRE": sec_,
                    "PROYECTO": pry_, "SECCION": sec_, "PREDECESORAS": "", "TAREA PADRE": "", "BLOQUEADA POR": "",
                    "PERSONA ASIGNADA": "", "ENTREGADO A": "", "SEM. INICIO": int(g_["SEM. INICIO"].min()),
                    "SEM. FIN": int(g_["SEM. FIN"].max())}]))
                grupos.append(g_)
            ok = pd.concat(grupos, ignore_index=True)
            fig = px.timeline(ok, x_start="INI", x_end="FIN", y="TAREA", color="ESTADO",
                              color_discrete_map=COLOR, labels=LAB, custom_data=["CLAVE"],
                              hover_data=["SEM. INICIO", "SEM. FIN", "SECCION", "PERSONA ASIGNADA", "ENTREGADO A", "BLOQUEADA POR"])
            fig.update_yaxes(autorange="reversed", title=None, categoryorder="array",
                             categoryarray=list(ok["TAREA"]))
            mn, mx = ok["INI"].min(), ok["FIN"].max()
            lunes = pd.date_range(mn - pd.Timedelta(days=mn.weekday()), mx + pd.Timedelta(days=7), freq="7D")
            lunes = lunes[::(1 if len(lunes) <= 30 else 2 if len(lunes) <= 60 else 4)]
            fig.update_xaxes(side="top", tickmode="array", tickvals=[x.strftime("%Y-%m-%d") for x in lunes],
                             ticktext=[f"S{x.isocalendar()[1]}<br>{x:%d/%m}" for x in lunes],
                             showgrid=True, gridcolor="rgba(128,128,128,.25)")
            hoy_s = dt.date.today().isoformat()
            fig.add_shape(type="line", x0=hoy_s, x1=hoy_s, y0=0, y1=1, yref="paper",
                          line=dict(color="red", dash="dash", width=2))
            # Controles visuales: no modifican fechas ni dependencias guardadas.
            st.markdown("**Visualización de dependencias**")
            modo_lineas = st.radio(
                "Mostrar conexiones", ["Sin dependencias", "Todas las dependencias", "Solo conflictos"],
                index=0, horizontal=True, key="gantt_modo_lineas")
            tareas_visibles = ok[ok["CLAVE"].astype(str).str.strip() != ""].copy()
            opciones_foco = [""] + tareas_visibles["CLAVE"].tolist()
            nombres_foco = dict(zip(tareas_visibles["CLAVE"], tareas_visibles["TAREA"]))
            foco = st.selectbox("Resaltar dependencias directas de una tarea (opcional)",
                                opciones_foco, format_func=lambda k: nombres_foco.get(k, "Todas las tareas"),
                                key="gantt_foco")
            st.caption("Seleccionar una tarea resalta sus conexiones entrantes y salientes. "
                       "La selección no modifica la programación.")
            pos = {k: i for i, k in enumerate(ok["CLAVE"])}
            ini_, fin_ = dict(zip(ok["CLAVE"], ok["INI"])), dict(zip(ok["CLAVE"], ok["FIN"]))
            # Evitar conexiones entre proyectos distintos, incluso si hay filtros activos.
            proyecto_por_clave = dict(zip(ok["CLAVE"], ok["PROYECTO"]))
            for k, ps in zip(ok["CLAVE"], ok["PREDECESORAS"]):
                for p in str(ps).split(";"):
                    if p not in pos or proyecto_por_clave.get(p) != proyecto_por_clave.get(k):
                        continue
                    choque = ini_[k] <= fin_[p]
                    if modo_lineas == "Sin dependencias":
                        continue
                    if modo_lineas == "Solo conflictos" and not choque:
                        continue
                    directa = bool(foco) and foco in (p, k)
                    # Cuando se elige una tarea, atenuar las conexiones ajenas.
                    color_linea = ("#ff5252" if choque else "#90a4ae")
                    if foco and not directa:
                        color_linea = "rgba(128,128,128,0.12)"
                    fig.add_shape(type="line", xref="x", yref="y",
                                  x0=fin_[p].isoformat(), y0=pos[p],
                                  x1=ini_[k].isoformat(), y1=pos[k],
                                  line=dict(color=color_linea,
                                            width=3.5 if directa else 1.2))
            if foco and foco in pos:
                fig.add_hrect(y0=pos[foco]-0.43, y1=pos[foco]+0.43,
                              fillcolor="rgba(255,193,7,0.16)", line_width=0)
            fig.update_layout(height=max(400, 26 * len(ok) + 120), margin=dict(l=10, r=10, t=30, b=10))
            ev = st.plotly_chart(fig, width="stretch", on_select="rerun", selection_mode="points", key=f"gch_{sv()}")
            pts = ev.selection.points if ev is not None and getattr(ev, "selection", None) else []
            if pts:
                cd = pts[0].get("customdata")
                k_ = (cd[0] if cd else None) or dict(zip(ok["TAREA"], ok["CLAVE"])).get(pts[0].get("y"))
                if k_:
                    abrir_detalle(k_)
            st.caption("Barras oscuras (▌): resumen de partida · clic en barra: detalle · "
                       "línea roja punteada: hoy · gris: dependencia sin choque · "
                       "rojo diagonal: conflicto de fechas · amarillo: tarea resaltada. "
                       "Los controles solo cambian la visualización.")
        # --- choques de fechas con predecesoras
        _, n_ch = reprograma(df, solo=set(gbase.index))
        if n_ch:
            st.warning(f"⚠️ {n_ch} tarea(s) empiezan antes de que termine su predecesora.")
            if st.button("🔄 Reprogramar sucesoras automáticamente"):
                nuevo, _ = reprograma(df, solo=set(gbase.index))
                guardar_validado(df, nuevo); st.rerun()
        st.subheader("✏️ Programar fechas desde el Gantt")
        if gbase.empty:
            st.caption("No hay actividades con estos filtros.")
        else:
            with st.expander("⚡ Programación rápida (inicio + duración)", expanded=True):
                et = etiquetas(gbase, proy=(gp == "Todos"))
                tk = st.selectbox("Tarea", list(et), format_func=et.get, key="qt")
                row = df[df["CLAVE"] == tk].iloc[0]
                ini0, fin0 = row["FECHA DE INICIO"], row["FECHA LIMITE"]
                dur0 = (fin0 - ini0).days + 1 if pd.notna(ini0) and pd.notna(fin0) and fin0 >= ini0 else 7
                c = st.columns(4)
                qi = c[0].date_input("Inicio", value=ini0 if pd.notna(ini0) else dt.date.today(), key=f"qi_{tk}_{V}")
                qd = c[1].number_input("Duración (días)", 1, 2000, int(dur0), key=f"qd_{tk}_{V}")
                c[1].caption(f"Semana {qi.isocalendar()[1]} → semana {(qi + dt.timedelta(days=int(qd) - 1)).isocalendar()[1]}")
                qm = c[2].checkbox("Mover sucesoras si chocan", True, key="qm")
                if c[3].button("📌 Programar", type="primary"):
                    nuevo = df.copy()
                    nuevo.at[row.name, "FECHA DE INICIO"] = qi
                    nuevo.at[row.name, "FECHA LIMITE"] = qi + dt.timedelta(days=int(qd) - 1)
                    if qm:
                        nuevo, _ = reprograma(nuevo)
                    guardar_validado(df, nuevo); st.rerun()
            if st.button("🔎 Abrir detalle de la tarea elegida arriba", key="gdet"):
                abrir_detalle(tk)
            ED = ["NOMBRE", "FECHA DE INICIO", "FECHA LIMITE", "ESTADO", "PERSONA ASIGNADA"]
            ge = st.data_editor(gbase, key=f"ged_{V}", width="stretch", column_config=col_cfg(EST),
                                column_order=["PROYECTO", "SECCION"] + ED[:4] + ["BLOQUEADA POR", "PERSONA ASIGNADA"],
                                disabled=["PROYECTO", "SECCION", "BLOQUEADA POR"], height=380)
            if st.button("💾 Guardar fechas", key="sv_g"):
                nuevo = df.copy()
                nuevo.loc[ge.index, ED] = ge[ED]
                guardar_validado(df, nuevo); st.rerun()

# ---------- DEPENDENCIAS ----------
with td:
    st.caption("Una tarea con predecesoras **no puede pasar a EN PROCESO, RE-PROCESO ni COMPLETADO** hasta que todas "
               "sus predecesoras estén COMPLETADO o NO APLICA.")
    if df.empty:
        st.info("Sin datos todavía.")
    else:
        c = st.columns(2)
        pm = c[0].selectbox("Municipio", muns, key="dpm")
        pp = c[1].selectbox("Proyecto", sorted(df[df["MUNICIPIO"] == pm]["PROYECTO"].unique()), key="dpp")
        P = dfv[(dfv["MUNICIPIO"] == pm) & (dfv["PROYECTO"] == pp)]
        et = etiquetas(P)
        t = st.selectbox("Tarea", list(et), format_func=et.get, key=f"dt_{pm}_{pp}")
        act = [k for k in str(P.loc[P["CLAVE"] == t, "PREDECESORAS"].iloc[0]).split(";") if k in et]
        if st.button("🔎 Abrir detalle de esta tarea", key="ddet"):
            abrir_detalle(t)
        nue = st.multiselect("Esta tarea NO puede iniciar hasta que se completen:", [k for k in et if k != t],
                             default=act, format_func=et.get, key=f"dd_{t}_{V}")
        if st.button("💾 Guardar dependencias", type="primary"):
            ciclo = [et[k] for k in nue if t in ancestros(df, k)]
            if ciclo:
                st.error("Esto crearía un ciclo (dependencia circular) con: " + ", ".join(ciclo))
            else:
                n = df.copy()
                n.loc[n["CLAVE"] == t, "PREDECESORAS"] = ";".join(nue)
                guardar(n); st.rerun()
        st.markdown("**⛓️ Encadenar una sección** (cada tarea depende de la anterior, en el orden de la lista)")
        c = st.columns([3, 1])
        sc = c[0].selectbox("Sección", list(dict.fromkeys(P["SECCION"])), key="dsc")
        if c[1].button("Encadenar"):
            ks, n = P[P["SECCION"] == sc]["CLAVE"].tolist(), df.copy()
            for a, b in zip(ks, ks[1:]):
                i = n.index[n["CLAVE"] == b][0]
                ps = [x for x in str(n.at[i, "PREDECESORAS"]).split(";") if x]
                n.at[i, "PREDECESORAS"] = ";".join(ps + ([a] if a not in ps else []))
            guardar(n); st.rerun()
        st.markdown("**Tareas con dependencias en este proyecto**")
        st.dataframe(tabla_estados(P[P["PREDECESORAS"] != ""][["SECCION", "NOMBRE", "ESTADO", "DEPENDE DE", "BLOQUEADA POR"]]),
                     width="stretch", hide_index=True)

# ---------- 4. RESUMEN ----------
with t4:
    y = st.number_input("Año", 2020, 2100, dt.date.today().year, key="ry")
    q = st.selectbox("Trimestre ", [1, 2, 3, 4], index=(dt.date.today().month - 1) // 3, key="rq")
    f = pd.to_datetime(df["FECHA LIMITE"])
    rq = df[(f.dt.year == y) & (f.dt.quarter == q)].copy()
    st.subheader(f"Resumen T{q} {y}")
    if rq.empty:
        st.info("No hay actividades con fecha límite en este trimestre.")
    else:
        c = st.columns(4)
        c[0].metric("Actividades", len(rq)); c[1].metric("Avance", f"{avance(rq)}%")
        c[2].metric("Completadas", int((rq["ESTADO"] == OK).sum())); c[3].metric("Vencidas", len(vencidas(rq)))
        piv = rq.pivot_table(index=["MUNICIPIO", "PROYECTO"], columns="ESTADO", values="NOMBRE",
                             aggfunc="count", fill_value=0)
        st.dataframe(piv, width="stretch")
        rq["SEMANA"] = pd.to_datetime(rq["FECHA LIMITE"]).dt.isocalendar().week.astype(int)
        w = rq.groupby(["SEMANA", "ESTADO"]).size().reset_index(name="n")
        st.plotly_chart(px.bar(w, x="SEMANA", y="n", color="ESTADO", color_discrete_map=COLOR, labels=LAB,
                               title="Entregas por semana del año"), width="stretch")
        st.download_button("⬇️ Descargar resumen (CSV)", rq.to_csv(index=False).encode("utf-8-sig"),
                           f"resumen_T{q}_{y}.csv")
    st.subheader("📆 Seguimiento de esta semana")
    hoy = dt.date.today()
    ini = hoy - dt.timedelta(days=hoy.weekday()); fin = ini + dt.timedelta(days=6)
    fs = pd.to_datetime(df["FECHA LIMITE"], errors="coerce")
    sem = df[(fs >= pd.Timestamp(ini)) & (fs <= pd.Timestamp(fin))]
    st.caption(f"Semana {hoy.isocalendar()[1]}: {ini:%d/%m} – {fin:%d/%m}")
    st.dataframe(sem[["MUNICIPIO", "PROYECTO", "NOMBRE", "FECHA LIMITE", "ESTADO", "PERSONA ASIGNADA",
                      "ULTIMO COMENTARIO"]], width="stretch", hide_index=True)

# ---------- GRUPOS Y MOVIMIENTOS ----------
with tgr:
    st.subheader("🗃️ Grupos personalizados y movimiento de tareas")
    st.caption("Las ocho partidas se muestran siempre. Los grupos son propios de cada proyecto. "
               "Mover una tarea también mueve sus subtareas y conserva sus datos y dependencias.")
    if not muns:
        st.info("Primero crea un proyecto en Configuración.")
    else:
        c = st.columns(2)
        mg = c[0].selectbox("Municipio", muns, key="gr_mun")
        pg_opts = sorted(df.loc[df["MUNICIPIO"] == mg, "PROYECTO"].unique())
        pg = c[1].selectbox("Proyecto", pg_opts, key="gr_proy")
        proyecto_df = df[(df["MUNICIPIO"] == mg) & (df["PROYECTO"] == pg)]
        registro = leer_grupos()
        secciones_proyecto = SECCIONES + [x for x in proyecto_df["SECCION"].unique() if x and x not in SECCIONES]
        secg = st.selectbox("Partida a administrar", secciones_proyecto, key="gr_sec")
        kreg = clave_grupos(mg, pg, secg)
        existentes = list(grupos_partida(registro, mg, pg, secg))
        with st.form("crear_grupo"):
            nombre_grupo = st.text_input("Nuevo grupo personalizado", placeholder="Ej. Ingeniería hidráulica")
            crear = st.form_submit_button("➕ Crear grupo")
        if crear:
            nombre_grupo = nombre_grupo.strip()
            if not nombre_grupo or nombre_grupo == "Sin grupo":
                st.error("Escribe un nombre distinto de 'Sin grupo'.")
            elif nombre_grupo in existentes:
                st.warning("Ese grupo ya existe en esta partida.")
            else:
                registro[kreg] = existentes + [nombre_grupo]
                escribir_grupos(registro)
                st.rerun()
        if existentes:
            st.markdown("**Administrar grupos**")
            grupo_actual = st.selectbox("Grupo", existentes, key="gr_actual")
            with st.form("editar_grupo"):
                nuevo_nombre = st.text_input("Renombrar grupo", value=grupo_actual)
                a, b = st.columns(2)
                renombrar = a.form_submit_button("✏️ Renombrar")
                eliminar = b.form_submit_button("🗑️ Eliminar grupo")
            if renombrar:
                nuevo_nombre = nuevo_nombre.strip()
                if not nuevo_nombre or nuevo_nombre == "Sin grupo" or (nuevo_nombre in existentes and nuevo_nombre != grupo_actual):
                    st.error("Nombre vacío, reservado o duplicado.")
                else:
                    registro[kreg] = [nuevo_nombre if x == grupo_actual else x for x in existentes]
                    nuevo = df.copy()
                    mask = (nuevo["MUNICIPIO"] == mg) & (nuevo["PROYECTO"] == pg) & (nuevo["SECCION"] == secg) & (nuevo["GRUPO"] == grupo_actual)
                    nuevo.loc[mask, "GRUPO"] = nuevo_nombre
                    guardar(nuevo)
                    escribir_grupos(registro)
                    st.rerun()
            if eliminar:
                registro[kreg] = [x for x in existentes if x != grupo_actual]
                nuevo = df.copy()
                mask = (nuevo["MUNICIPIO"] == mg) & (nuevo["PROYECTO"] == pg) & (nuevo["SECCION"] == secg) & (nuevo["GRUPO"] == grupo_actual)
                nuevo.loc[mask, "GRUPO"] = ""
                guardar(nuevo)
                escribir_grupos(registro)
                st.rerun()
            with st.form("reordenar_grupos"):
                orden = st.selectbox("Grupo que deseas reordenar", existentes, key="gr_orden")
                direccion = st.radio("Mover", ["Subir", "Bajar"], horizontal=True)
                cambiar_orden = st.form_submit_button("↕️ Reordenar grupo")
            if cambiar_orden:
                i = existentes.index(orden)
                j = max(0, i - 1) if direccion == "Subir" else min(len(existentes) - 1, i + 1)
                existentes[i], existentes[j] = existentes[j], existentes[i]
                registro[kreg] = existentes
                escribir_grupos(registro)
                st.rerun()
        st.divider()
        st.subheader("↔️ Mover tarea entre grupos o partidas")
        tareas = proyecto_df[proyecto_df["TAREA PADRE"].fillna("") == ""]
        if tareas.empty:
            st.info("No hay tareas principales en este proyecto.")
        else:
            nombres = etiquetas(tareas)
            if True:
                seleccion = st.selectbox("Tarea que deseas mover", list(nombres), format_func=nombres.get)
                origen = tareas[tareas["CLAVE"] == seleccion].iloc[0]
                destino_sec = st.selectbox("Partida destino", secciones_proyecto,
                                          index=secciones_proyecto.index(origen["SECCION"]) if origen["SECCION"] in secciones_proyecto else 0)
                destino_grupos = ["Sin grupo"] + grupos_partida(registro, mg, pg, destino_sec)
                grupo_actual_tarea = origen["GRUPO"] if origen["GRUPO"] in destino_grupos else "Sin grupo"
                destino_grupo = st.selectbox("Grupo destino", destino_grupos,
                                            index=destino_grupos.index(grupo_actual_tarea))
                confirmar = st.button("💾 Mover tarea y sus subtareas", type="primary")
            if confirmar:
                nuevo = mover_tarea_y_subtareas(df, seleccion, destino_sec,
                                                "" if destino_grupo == "Sin grupo" else destino_grupo)
                guardar(nuevo)
                st.success("Tarea trasladada sin cambiar su identificador, notas ni dependencias.")
                st.rerun()
        st.divider()
        st.subheader("📂 Vista por partida y grupo")
        for seccion in secciones_proyecto:
            ds = proyecto_df[proyecto_df["SECCION"] == seccion]
            with st.expander(f"{seccion} · {len(ds)} actividades", expanded=(seccion == secg)):
                grupos = ["Sin grupo"] + grupos_partida(registro, mg, pg, seccion)
                otros = [x for x in ds["GRUPO"].fillna("").unique() if x and x not in grupos]
                for grupo in grupos + otros:
                    dg = ds[ds["GRUPO"].fillna("") == ("" if grupo == "Sin grupo" else grupo)]
                    with st.container(border=True):
                        st.markdown(f"**{grupo}** · {len(dg)} tareas/subtareas")
                        if dg.empty:
                            st.caption("Grupo vacío")
                        else:
                            st.dataframe(tabla_estados(vista(dg)), column_order=["NOMBRE", "SUBTAREA DE", "PRIORIDAD", "ESTADO", "FECHA LIMITE", "PERSONA ASIGNADA"],
                                         hide_index=True, width="stretch")

# ---------- PROGRAMACIÓN (guardar / compartir / abrir) ----------
with tp:
    st.info(f"💾 Lo que editas se guarda en `{CARPETA}`. Al volver otro día abre la app y continúa donde te quedaste "
            "(también se recuerdan tus filtros). Aquí puedes guardar versiones con nombre, compartir un archivo o abrir uno recibido.")
    if os.path.exists(DATA):
        st.caption(f"Última modificación de los datos: {dt.datetime.fromtimestamp(os.path.getmtime(DATA)):%d/%m/%Y %H:%M:%S} · "
                   f"{len(df)} actividades · {df[['MUNICIPIO', 'PROYECTO']].drop_duplicates().shape[0]} proyecto(s)")
    st.subheader("⬇️ Guardar / compartir una programación")
    st.caption("El archivo .json incluye tareas, fechas, estados, prioridades, grupos, dependencias, subtareas y notas.")
    opc = sorted({f"{m} · {p}" for m, p in zip(df["MUNICIPIO"], df["PROYECTO"])})
    ps = st.multiselect("Proyectos a incluir (vacío = todos)", opc, key="pk_sel")
    sel_ = df[[f"{m} · {p}" in ps for m, p in zip(df["MUNICIPIO"], df["PROYECTO"])]] if ps else df
    if sel_.empty:
        st.caption("Aún no hay datos para guardar.")
    else:
        nom_ = (_seguro(ps[0]) if len(ps) == 1 else "programacion") + f"_{dt.date.today():%Y%m%d}"
        c = st.columns(2)
        c[0].download_button("⬇️ Descargar programación (.json)", paquete(sel_), f"{nom_}.json", "application/json")
        c[1].download_button("⬇️ Descargar Excel (formato plantilla)", excel_proyecto(sel_), f"{nom_}.xlsx")
    st.subheader("📂 Abrir una programación guardada o recibida")
    up = st.file_uploader("Archivo de programación (.json)", type="json", key="pk_up")
    if up is not None:
        try:
            pk, t_ = leer_paquete(up.getvalue())
        except Exception as e:
            pk, t_ = None, None
            st.error(f"No se pudo leer el archivo: {e}")
        if pk is not None:
            prs = sorted(set(t_["MUNICIPIO"] + " · " + t_["PROYECTO"]))
            st.success(f"Contiene {len(prs)} proyecto(s): {', '.join(prs)} · {len(t_)} tareas · creado {pk.get('creado', '?')}")
            m_ = st.radio("¿Cómo abrirla?", ["Reemplazar los proyectos del archivo (conserva los demás)",
                                              "Agregar como copia (no toca lo que ya tienes)", "Reemplazar todo"], key="pk_modo")
            suf = st.text_input("Sufijo para la copia", " (copia)") if m_.startswith("Agregar") else ""
            if st.button("📂 Abrir programación", type="primary"):
                aplicar_paquete(pk, t_, "Reemplazar todo" if m_ == "Reemplazar todo" else "Combinar", m_.startswith("Agregar"), suf)
                st.session_state.avisos = [f"✅ Programación abierta: {len(t_)} tareas. (Se creó un respaldo antes de cambiar.)"]
                st.rerun()
    st.subheader("🕘 Versiones de un proyecto")
    st.caption("Guarda una foto con nombre (por ejemplo «Línea base» o «Revisión semana 40») y vuelve a ella cuando quieras.")
    if muns:
        c = st.columns(3)
        vm = c[0].selectbox("Municipio", muns, key="vm")
        vp_ = c[1].selectbox("Proyecto", sorted(df[df["MUNICIPIO"] == vm]["PROYECTO"].unique()), key="vpr")
        vn = c[2].text_input("Nombre de la versión", key="vn")
        if st.button("💾 Guardar versión") and vn.strip():
            os.makedirs(VERS, exist_ok=True)
            fn = f"{_seguro(vm)}__{_seguro(vp_)}__{_seguro(vn)}__{dt.datetime.now():%Y%m%d_%H%M%S}.json"
            open(os.path.join(VERS, fn), "wb").write(paquete(df[(df["MUNICIPIO"] == vm) & (df["PROYECTO"] == vp_)]))
            st.toast("Versión guardada")
            st.rerun()
        vs_ = [v for v in lista_versiones() if v["municipio"] == _seguro(vm) and v["proyecto"] == _seguro(vp_)]
        if vs_:
            vsel = st.selectbox("Versiones guardadas", vs_, format_func=lambda v: f"{v['nombre']} · {v['fecha']:%d/%m/%Y %H:%M}", key="vsl")
            raw_ = open(os.path.join(VERS, vsel["archivo"]), "rb").read()
            c = st.columns(3)
            if c[0].button("↩️ Restaurar esta versión"):
                pk, t_ = leer_paquete(raw_)
                aplicar_paquete(pk, t_, "Combinar")
                st.session_state.avisos = [f"✅ Se restauró la versión «{vsel['nombre']}»."]
                st.rerun()
            c[1].download_button("⬇️ Descargar versión", raw_, vsel["archivo"], "application/json")
            if c[2].button("🗑️ Borrar versión"):
                os.remove(os.path.join(VERS, vsel["archivo"]))
                st.rerun()
        else:
            st.caption("Este proyecto aún no tiene versiones guardadas.")

# ---------- 5. CONFIGURACIÓN ----------
with t5:
    st.subheader("➕ Nuevo proyecto (carga las 6 secciones automáticamente)")
    with st.form("nuevo"):
        c = st.columns(4)
        nm, npry = c[0].text_input("Municipio"), c[1].text_input("Proyecto")
        ni, nres = c[2].date_input("Fecha de inicio", value=None), c[3].text_input("Persona asignada (opcional)")
        if st.form_submit_button("Crear proyecto") and nm and npry:
            filas = [{"MUNICIPIO": nm, "PROYECTO": npry, "SECCION": s, "NOMBRE": n, "FECHA DE INICIO": ni,
                      "FECHA LIMITE": None, "ESTADO": EST[0], "PERSONA ASIGNADA": nres, "ENTREGADO A": "",
                      "ULTIMO COMENTARIO": "", "LISTAS": npry, "ID-INGSS": "", "ID TAREA": "", "RUTA": ""}
                     for s, items in PLANTILLA.items() for n in items]
            guardar(pd.concat([df, pd.DataFrame(filas)], ignore_index=True))
            st.success("Proyecto creado"); st.rerun()
    st.subheader("📥 Cargar desde tu plantilla de Excel")
    st.markdown("Usa el mismo formato de **Plantilla_ingenierias.xlsx** (títulos de sección, encabezados *Task ID, Task Name, "
                "Start Date, Due Date, Status, Assignee, Entregado A, Latest Comment, Lists, ID-INGS*). "
                "El **proyecto** se toma de la columna *Lists* (primer nombre). El **municipio** no viene en la plantilla: escríbelo abajo.")
    st.download_button("⬇️ Descargar plantilla en blanco", excel_proyecto(plantilla_df()), "Plantilla_ingenierias.xlsx")
    xf = st.file_uploader("Sube tu archivo Excel (.xlsx) o CSV", type=["xlsx", "csv"], key="xf")
    c = st.columns(3)
    dmun = c[0].text_input("Municipio del archivo")
    dpry = c[1].text_input("Proyecto (opcional; vacío = columna Lists)")
    modo = c[2].radio("Modo", ["Agregar", "Reemplazar todo"], horizontal=True)
    if xf is not None:
        nuevo = leer_excel(xf, xf.name)
        if nuevo.empty:
            st.error("No se encontraron actividades en el archivo. Revisa que tenga los encabezados de la plantilla.")
        else:
            for c_ in nuevo.columns:
                if c_ not in FECHAS:
                    nuevo[c_] = nuevo[c_].map(lambda x: str(x).strip()).str.replace(r"\.0$", "", regex=True)
            if dmun: nuevo.loc[nuevo["MUNICIPIO"] == "", "MUNICIPIO"] = dmun
            if dpry: nuevo.loc[nuevo["PROYECTO"] == "", "PROYECTO"] = dpry
            sin = nuevo["PROYECTO"] == ""
            nuevo.loc[sin, "PROYECTO"] = nuevo.loc[sin, "LISTAS"].str.split(",").str[0].str.strip()
            ruta = (nuevo["RUTA"] == "") & nuevo["ULTIMO COMENTARIO"].str.match(r"^(S:\\|\\\\|https?://)", case=False)
            nuevo.loc[ruta, "RUTA"] = nuevo.loc[ruta, "ULTIMO COMENTARIO"]
            nuevo["ESTADO"] = nuevo["ESTADO"].str.upper()
            malos = ~nuevo["ESTADO"].isin(EST)
            nuevo.loc[malos, "ESTADO"] = EST[0]
            for c_ in FECHAS:
                nuevo[c_] = pd.to_datetime(nuevo[c_].replace("", None), errors="coerce", dayfirst=True).dt.date
            st.dataframe(nuevo.drop(columns=["ID TAREA"]).head(15), width="stretch", hide_index=True)
            falta_mun = int((nuevo["MUNICIPIO"] == "").sum())
            st.caption(f"{len(nuevo)} actividades · {nuevo['PROYECTO'].nunique()} proyecto(s): "
                       f"{', '.join(sorted(nuevo['PROYECTO'].unique()))} · {int(malos.sum())} con estado no reconocido "
                       f"(se pusieron en '{EST[0]}').")
            if falta_mun:
                st.warning("Escribe el **Municipio** del archivo para poder importar.")
            if modo == "Reemplazar todo":
                st.warning("«Reemplazar todo» borra lo que ya tienes. Descarga antes un respaldo.")
            if st.button("✅ Importar", type="primary", disabled=bool(falta_mun)):
                guardar(nuevo if modo == "Reemplazar todo" else pd.concat([df, nuevo], ignore_index=True))
                st.success("Importación terminada"); st.rerun()
    st.subheader("📤 Exportar un proyecto a Excel (misma plantilla)")
    if muns:
        c = st.columns(2)
        em = c[0].selectbox("Municipio", muns, key="xm")
        ep = c[1].selectbox("Proyecto", sorted(df[df["MUNICIPIO"] == em]["PROYECTO"].unique()), key="xp")
        st.download_button("⬇️ Descargar Excel del proyecto",
                           excel_proyecto(df[(df["MUNICIPIO"] == em) & (df["PROYECTO"] == ep)]), f"{ep}.xlsx")
    else:
        st.caption("Aún no hay proyectos para exportar.")
    st.subheader("🎨 Estados (uno por línea)")
    txt = st.text_area("Estados", "\n".join(EST), height=150)
    st.caption(f"Los cálculos de avance usan '{OK}' y '{NA}'; si los renombras, cambia OK/NA al inicio de app.py.")
    if st.button("Guardar estados"):
        json.dump({"estados": [x.strip().upper() for x in txt.splitlines() if x.strip()]},
                  open(CFG, "w", encoding="utf-8"), ensure_ascii=False)
        st.rerun()
    st.subheader("🗑️ Eliminar proyecto")
    if muns:
        c = st.columns(2)
        dm_ = c[0].selectbox("Municipio", muns, key="dm")
        dp_ = c[1].selectbox("Proyecto", sorted(df[df["MUNICIPIO"] == dm_]["PROYECTO"].unique()), key="dp")
        sel_ = (df["MUNICIPIO"] == dm_) & (df["PROYECTO"] == dp_)
        ok_ = st.checkbox(f"Confirmo que quiero eliminar «{dp_}» ({dm_}) con sus {int(sel_.sum())} actividades",
                          key=f"cf_{dm_}_{dp_}")
        if st.button("🗑️ Eliminar proyecto", disabled=not ok_, type="primary"):
            guardar(df[~sel_])
            st.session_state.avisos = [f"🗑️ Proyecto «{dp_}» eliminado. Puedes recuperarlo en «Respaldos automáticos»."]
            st.rerun()
    else:
        st.caption("No hay proyectos.")
    st.subheader("💽 Respaldo")
    st.download_button("⬇️ Descargar respaldo (CSV)", df.to_csv(index=False).encode("utf-8-sig"), "tareas.csv")
    up = st.file_uploader("Restaurar respaldo CSV", type="csv")
    if up and st.button("Restaurar"):
        open(DATA, "wb").write(up.read()); st.rerun()
    st.subheader("📁 Carpeta de datos en tu disco")
    st.write(f"Los datos se guardan en: `{CARPETA}`")
    if os.environ.get("CONTROL_DATA_DIR"):
        st.info("La variable de entorno CONTROL_DATA_DIR está definida y tiene prioridad sobre este ajuste.")
    nueva = st.text_input("Cambiar carpeta (ej. D:\\Proyectos\\Datos)", CARPETA, key=f"carp_{CARPETA}")
    copiar = st.checkbox("Copiar los datos actuales a la nueva carpeta", True)
    if st.button("Usar esta carpeta") and nueva.strip() and nueva.strip() != CARPETA:
        err = ""
        try:
            os.makedirs(nueva.strip(), exist_ok=True)
            if copiar:
                for f in ("tareas.csv", "config.json", "vistas.json", "notas.json", "grupos.json"):
                    o, n_ = os.path.join(CARPETA, f), os.path.join(nueva.strip(), f)
                    if os.path.exists(o) and not os.path.exists(n_):
                        shutil.copy(o, n_)
            json.dump({"carpeta": nueva.strip()}, open(AJUSTES, "w", encoding="utf-8"))
        except Exception as e:
            err = str(e)
        if err:
            st.error(f"No se pudo usar esa carpeta: {err}")
        else:
            st.rerun()
    st.subheader("🕘 Respaldos automáticos")
    _carp = os.path.join(CARPETA, "respaldos")
    _bk = sorted(os.listdir(_carp), reverse=True) if os.path.isdir(_carp) else []
    if _bk:
        st.caption("Se crea uno antes de cada guardado (se conservan los últimos 30).")
        _sel = st.selectbox("Respaldo", _bk, key="bk")
        if st.button("Restaurar este respaldo"):
            respaldo()
            shutil.copy(os.path.join(_carp, _sel), DATA)
            st.rerun()
    else:
        st.caption("Aún no hay respaldos.")

# ---------- reabrir la ventana de detalle después de guardar ----------
if "reabrir" in st.session_state:
    abrir_detalle(st.session_state.pop("reabrir"))

# ---------- recordar la última vista para continuar otro día ----------
_ult = {k: st.session_state[k] for k in VIEW_KEYS if k in st.session_state}
_vv = leer_vistas()
if _vv.get("ultima") != _ult:
    _vv["ultima"] = _ult
    escribir_vistas(_vv)
