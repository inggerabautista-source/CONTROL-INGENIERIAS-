import json, os, shutil, uuid, datetime as dt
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
for _f in ("tareas.csv", "config.json"):  # migra datos de versiones anteriores (junto a app.py)
    if os.path.exists(os.path.join(BASE, _f)) and not os.path.exists(os.path.join(CARPETA, _f)):
        shutil.copy(os.path.join(BASE, _f), os.path.join(CARPETA, _f))


def respaldo():
    """Copia automática de tareas.csv antes de cada guardado (conserva los últimos 30)."""
    if os.path.exists(DATA):
        carp = os.path.join(CARPETA, "respaldos")
        os.makedirs(carp, exist_ok=True)
        shutil.copy(DATA, os.path.join(carp, f"tareas_{dt.datetime.now():%Y%m%d_%H%M%S}.csv"))
        for f in sorted(os.listdir(carp))[:-30]:
            os.remove(os.path.join(carp, f))


def leer_vistas():
    try:
        return json.load(open(VISTAS, encoding="utf-8"))
    except Exception:
        return {"vistas": {}, "predeterminada": ""}


def escribir_vistas(v):
    json.dump(v, open(VISTAS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


VIEW_KEYS = ["f_anio", "f_trim", "f_mun", "gm", "gp", "gs", "gq"]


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
        "PERSONA ASIGNADA", "ENTREGADO A", "ULTIMO COMENTARIO", "LISTAS", "ID-INGSS", "RUTA", "ID TAREA", "CLAVE", "PREDECESORAS"]
FECHAS = ["FECHA DE INICIO", "FECHA LIMITE"]
OCULTAS = ["MUNICIPIO", "PROYECTO", "SECCION", "CLAVE", "PREDECESORAS"]
CALC = ["DEPENDE DE", "BLOQUEADA POR"]  # columnas calculadas (solo lectura)
VIS = ["NOMBRE", "FECHA DE INICIO", "FECHA LIMITE", "ESTADO", "BLOQUEADA POR", "PERSONA ASIGNADA", "ENTREGADO A",
       "ULTIMO COMENTARIO", "LISTAS", "ID-INGSS", "DEPENDE DE", "RUTA", "ID TAREA"]
INICIADOS = ["EN PROCESO", "RE-PROCESO", "COMPLETADO"]  # estados que exigen predecesoras completadas
ESTADOS0 = ["SIN INICIAR", "DETENIDO", "EN PROCESO", "RE-PROCESO", "COMPLETADO", "NO APLICA"]
LAB = {"ESTADO": "Estado", "n": "Actividades", "P": "Proyecto", "INI": "Inicio", "FIN": "Fin",
       "TAREA": "Tarea", "SEMANA": "Semana", "PERSONA ASIGNADA": "Persona", "PROYECTO": "Proyecto"}
OK, NA = "COMPLETADO", "NO APLICA"  # estados con significado especial en los cálculos
COLOR = {"SIN INICIAR": "#9e9e9e", "DETENIDO": "#e53935", "EN PROCESO": "#1e88e5",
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
def cargar():
    df = pd.read_csv(DATA, dtype=str).fillna("") if os.path.exists(DATA) else pd.DataFrame(columns=COLS)
    for c in COLS:
        if c not in df:
            df[c] = ""
    for c in FECHAS:
        df[c] = pd.to_datetime(df[c], errors="coerce").dt.date
    if len(df) and (df["CLAVE"].isin(["", "nan"])).any():
        df = asegurar_claves(df)
        df[COLS].to_csv(DATA, index=False)
    return df[COLS].reset_index(drop=True)


def guardar(df):
    respaldo()
    df = asegurar_claves(df)
    df["_o"] = df["SECCION"].map({s: i for i, s in enumerate(SECCIONES)}).fillna(99)
    df = df.sort_values(["MUNICIPIO", "PROYECTO", "_o"], kind="stable").drop(columns="_o")
    df.reset_index(drop=True).to_csv(DATA, index=False)
    st.session_state.v = st.session_state.get("v", 0) + 1


def estados():
    if os.path.exists(CFG):
        return json.load(open(CFG, encoding="utf-8")).get("estados", ESTADOS0)
    return ESTADOS0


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
    }


def avance(d):
    act = d[d["ESTADO"] != NA]
    return round(100 * (act["ESTADO"] == OK).sum() / len(act), 1) if len(act) else 0.0


def vencidas(d):
    f = pd.to_datetime(d["FECHA LIMITE"], errors="coerce")
    return d[(f < pd.Timestamp(dt.date.today())) & (~d["ESTADO"].isin([OK, NA]))]


def asegurar_claves(d):
    d = d.copy()
    for c in ("CLAVE", "PREDECESORAS"):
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
    """Impide iniciar/completar una tarea cuyas predecesoras no están completadas."""
    new, msgs = asegurar_claves(new), []
    prev = dict(zip(old["CLAVE"], old["ESTADO"]))
    for _ in range(10):
        v, cambio = vista(new), False
        for i, r in v.iterrows():
            k = r["CLAVE"]
            if r["BLOQUEADA POR"] and r["ESTADO"] in INICIADOS and k in prev and prev[k] != r["ESTADO"]:
                msgs.append(f"🔒 «{r['NOMBRE']}» no puede pasar a {r['ESTADO']}: primero debe completarse "
                            f"{r['BLOQUEADA POR']}. Se dejó en {prev[k]}.")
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


df, EST = cargar(), estados()
dfv = vista(df)
V = st.session_state.get("v", 0)
for _m in st.session_state.pop("avisos", []):
    st.warning(_m)

# ---------- sidebar: periodo ----------
st.sidebar.title("🏗️ Control de Proyectos")
if "vista_ini" not in st.session_state:  # abre la vista predeterminada, si existe
    st.session_state.vista_ini = True
    _vp = leer_vistas()
    st.session_state.update(_vp["vistas"].get(_vp.get("predeterminada", ""), {}))
anios = sorted({d.year for d in df["FECHA LIMITE"].dropna()} | {dt.date.today().year})
muns = sorted(m for m in df["MUNICIPIO"].unique() if m)
_san("f_anio", ["Todos"] + anios); _san("f_trim", ["Todos", 1, 2, 3, 4]); _san("f_mun", muns, True)
st.session_state.setdefault("f_anio", dt.date.today().year)
anio = st.sidebar.selectbox("Año", ["Todos"] + anios, key="f_anio")
trim = st.sidebar.selectbox("Trimestre", ["Todos", 1, 2, 3, 4], key="f_trim")
f_mun = st.sidebar.multiselect("Municipio", muns, key="f_mun")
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
    return d[m]


t1, t2, t3, tg, td, t4, t5 = st.tabs(["📊 Indicadores", "🗂️ Carátula por municipio", "📝 Actividades",
                                  "📈 Diagrama de Gantt", "🔗 Dependencias", "📅 Resumen trimestral / semanal", "⚙️ Configuración"])

# ---------- 1. INDICADORES ----------
with t1:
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
        v = vencidas(d)
        if len(v):
            st.subheader("⏰ Actividades vencidas")
            st.dataframe(v[["MUNICIPIO", "PROYECTO", "NOMBRE", "FECHA LIMITE", "ESTADO", "PERSONA ASIGNADA"]],
                         width="stretch", hide_index=True)

# ---------- 2. CARÁTULA ----------
with t2:
    if not muns:
        st.info("Sin proyectos todavía.")
    else:
        mun = st.selectbox("Municipio", muns, key="cm")
        dm = df[df["MUNICIPIO"] == mun]
        proys = sorted(dm["PROYECTO"].unique())
        cols = st.columns(min(4, len(proys)))
        for i, p in enumerate(proys):
            dp = dm[dm["PROYECTO"] == p]
            with cols[i % len(cols)]:
                st.markdown(f"**{p}**")
                st.progress(avance(dp) / 100, text=f"{avance(dp)}% · {len(vencidas(dp))} vencidas")
        proy = st.selectbox("Abrir proyecto", proys, key="cp")
        dp = dfv[(dfv["MUNICIPIO"] == mun) & (dfv["PROYECTO"] == proy)]
        editados = []
        for s in SECCIONES + [x for x in dp["SECCION"].unique() if x not in SECCIONES]:
            sub = dp[dp["SECCION"] == s]
            if sub.empty:
                continue
            with st.expander(f"{s} — {avance(sub)}%  ({len(sub)} act.)"):
                editados.append(st.data_editor(sub, key=f"e_{mun}_{proy}_{s}_{V}", num_rows="dynamic",
                                               column_order=VIS,
                                               column_config=col_cfg(EST), disabled=CALC, width="stretch"))
        if st.button("💾 Guardar proyecto", type="primary"):
            if editados:
                ed = pd.concat(editados).drop(columns=CALC, errors="ignore")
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
    solo_v = st.checkbox("Solo vencidas")
    sub = dfv
    if fm: sub = sub[sub["MUNICIPIO"].isin(fm)]
    if fp: sub = sub[sub["PROYECTO"].isin(fp)]
    if fe: sub = sub[sub["ESTADO"].isin(fe)]
    if fq: sub = sub[sub["PERSONA ASIGNADA"].isin(fq)]
    if solo_v: sub = vencidas(sub)
    st.caption(f"{len(sub)} actividades · edita directamente en la tabla (puedes agregar filas con ➕)")
    ed = st.data_editor(sub, key=f"all_{V}", num_rows="dynamic", column_config=col_cfg(EST), disabled=CALC,
                        column_order=["MUNICIPIO", "PROYECTO", "SECCION"] + VIS,
                        width="stretch", height=520)
    if st.button("💾 Guardar cambios", type="primary", key="sv_all"):
        guardar_validado(df, pd.concat([df.drop(sub.index), ed.drop(columns=CALC, errors="ignore")], ignore_index=True))
        st.rerun()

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
            ok["TAREA"] = (ok["BLOQUEADA POR"].map(lambda x: "🔒 " if x else "") + ok["NOMBRE"]
                           + "  [" + ok["PROYECTO"] + "]")
            ok["TAREA"] += ok.groupby("TAREA").cumcount().map(lambda n: "" if n == 0 else f" ({n + 1})")
            ok["SEM. INICIO"] = ok["INI"].dt.isocalendar().week.astype(int)
            ok["SEM. FIN"] = ok["FIN"].dt.isocalendar().week.astype(int)
            fig = px.timeline(ok, x_start="INI", x_end="FIN", y="TAREA", color="ESTADO",
                              color_discrete_map=COLOR, labels=LAB,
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
            pos = {k: i for i, k in enumerate(ok["CLAVE"])}
            ini_, fin_ = dict(zip(ok["CLAVE"], ok["INI"])), dict(zip(ok["CLAVE"], ok["FIN"]))
            for k, ps in zip(ok["CLAVE"], ok["PREDECESORAS"]):
                for p in str(ps).split(";"):
                    if p in pos:
                        choque = ini_[k] <= fin_[p]
                        fig.add_shape(type="line", xref="x", yref="y", x0=fin_[p].isoformat(), y0=pos[p],
                                      x1=ini_[k].isoformat(), y1=pos[k],
                                      line=dict(color="#e53935" if choque else "#607d8b", width=1.4))
            fig.update_layout(height=max(400, 26 * len(ok) + 120), margin=dict(l=10, r=10, t=30, b=10))
            st.plotly_chart(fig, width="stretch")
            st.caption("Arriba: número de semana (S) y fecha del lunes · línea roja punteada = hoy · líneas grises = dependencias · líneas rojas = dependencia con choque de fechas.")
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
        st.dataframe(P[P["PREDECESORAS"] != ""][["SECCION", "NOMBRE", "ESTADO", "DEPENDE DE", "BLOQUEADA POR"]],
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
                for f in ("tareas.csv", "config.json", "vistas.json"):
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
