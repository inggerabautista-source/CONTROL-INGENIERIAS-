import json, os, datetime as dt
import pandas as pd, streamlit as st, plotly.express as px

st.set_page_config(page_title="Control de Proyectos", page_icon="🏗️", layout="wide")
DATA, CFG = "tareas.csv", "config.json"
COLS = ["MUNICIPIO", "PROYECTO", "SECCION", "NOMBRE", "FECHA DE INICIO", "FECHA LIMITE", "ESTADO",
        "PERSONA ASIGNADA", "ENTREGADO A", "ULTIMO COMENTARIO", "LISTAS", "ID-INGSS", "RUTA", "ID TAREA"]
FECHAS = ["FECHA DE INICIO", "FECHA LIMITE"]
OCULTAS = ["MUNICIPIO", "PROYECTO", "SECCION"]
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
    return df[COLS].reset_index(drop=True)


def guardar(df):
    df = df.copy()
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
    }


def avance(d):
    act = d[d["ESTADO"] != NA]
    return round(100 * (act["ESTADO"] == OK).sum() / len(act), 1) if len(act) else 0.0


def vencidas(d):
    f = pd.to_datetime(d["FECHA LIMITE"], errors="coerce")
    return d[(f < pd.Timestamp(dt.date.today())) & (~d["ESTADO"].isin([OK, NA]))]


df, EST = cargar(), estados()
V = st.session_state.get("v", 0)

# ---------- sidebar: periodo ----------
st.sidebar.title("🏗️ Control de Proyectos")
anios = sorted({d.year for d in df["FECHA LIMITE"].dropna()} | {dt.date.today().year})
anio = st.sidebar.selectbox("Año", ["Todos"] + anios, index=anios.index(dt.date.today().year) + 1)
trim = st.sidebar.selectbox("Trimestre", ["Todos", 1, 2, 3, 4])
muns = sorted(m for m in df["MUNICIPIO"].unique() if m)
f_mun = st.sidebar.multiselect("Municipio", muns)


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


t1, t2, t3, tg, t4, t5 = st.tabs(["📊 Indicadores", "🗂️ Carátula por municipio", "📝 Actividades",
                                  "📈 Diagrama de Gantt", "📅 Resumen trimestral / semanal", "⚙️ Configuración"])

# ---------- 1. INDICADORES ----------
with t1:
    d = filtrar(df)
    if d.empty:
        st.info("Aún no hay datos. Crea un proyecto en la pestaña ⚙️ Configuración.")
    else:
        c = st.columns(5)
        c[0].metric("Actividades", len(d))
        c[1].metric("Avance global", f"{avance(d)}%")
        c[2].metric("En proceso", int((d["ESTADO"] == "EN PROCESO").sum()))
        c[3].metric("Detenidas", int((d["ESTADO"] == "DETENIDO").sum()))
        c[4].metric("⏰ Vencidas", len(vencidas(d)))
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
        dp = df[(df["MUNICIPIO"] == mun) & (df["PROYECTO"] == proy)]
        editados = []
        for s in SECCIONES + [x for x in dp["SECCION"].unique() if x not in SECCIONES]:
            sub = dp[dp["SECCION"] == s]
            if sub.empty:
                continue
            with st.expander(f"{s} — {avance(sub)}%  ({len(sub)} act.)"):
                editados.append(st.data_editor(sub, key=f"e_{mun}_{proy}_{s}_{V}", num_rows="dynamic",
                                               column_order=[c for c in COLS if c not in OCULTAS],
                                               column_config=col_cfg(EST), width="stretch"))
        if st.button("💾 Guardar proyecto", type="primary"):
            if editados:
                ed = pd.concat(editados)
                ed["MUNICIPIO"], ed["PROYECTO"] = mun, proy
                resto = df.drop(dp.index)
                guardar(pd.concat([resto, ed], ignore_index=True))
                st.rerun()

# ---------- 3. ACTIVIDADES ----------
with t3:
    a, b, c_, d_ = st.columns(4)
    fm = a.multiselect("Municipio ", muns, key="am")
    fp = b.multiselect("Proyecto", sorted(df["PROYECTO"].unique()), key="ap")
    fe = c_.multiselect("Estado", EST, key="ae")
    fq = d_.multiselect("Persona", sorted(x for x in df["PERSONA ASIGNADA"].unique() if x), key="aq")
    solo_v = st.checkbox("Solo vencidas")
    sub = df
    if fm: sub = sub[sub["MUNICIPIO"].isin(fm)]
    if fp: sub = sub[sub["PROYECTO"].isin(fp)]
    if fe: sub = sub[sub["ESTADO"].isin(fe)]
    if fq: sub = sub[sub["PERSONA ASIGNADA"].isin(fq)]
    if solo_v: sub = vencidas(sub)
    st.caption(f"{len(sub)} actividades · edita directamente en la tabla (puedes agregar filas con ➕)")
    ed = st.data_editor(sub, key=f"all_{V}", num_rows="dynamic", column_config=col_cfg(EST),
                        width="stretch", height=520)
    if st.button("💾 Guardar cambios", type="primary", key="sv_all"):
        guardar(pd.concat([df.drop(sub.index), ed], ignore_index=True))
        st.rerun()

# ---------- GANTT ----------
with tg:
    if df.empty:
        st.info("Sin datos todavía.")
    else:
        c = st.columns(4)
        gm = c[0].selectbox("Municipio", ["Todos"] + muns, key="gm")
        dg = df if gm == "Todos" else df[df["MUNICIPIO"] == gm]
        gp = c[1].selectbox("Proyecto", ["Todos"] + sorted(dg["PROYECTO"].unique()), key="gp")
        dg = dg if gp == "Todos" else dg[dg["PROYECTO"] == gp]
        gs = c[2].multiselect("Sección", [x for x in SECCIONES if x in set(dg["SECCION"])], key="gs")
        gq = c[3].multiselect("Persona", sorted(x for x in dg["PERSONA ASIGNADA"].unique() if x), key="gq")
        if gs: dg = dg[dg["SECCION"].isin(gs)]
        if gq: dg = dg[dg["PERSONA ASIGNADA"].isin(gq)]
        dg = dg.assign(INI=pd.to_datetime(dg["FECHA DE INICIO"], errors="coerce"),
                       FIN=pd.to_datetime(dg["FECHA LIMITE"], errors="coerce"))
        ok = dg.dropna(subset=["INI", "FIN"])
        ok = ok[ok["FIN"] >= ok["INI"]].copy()
        st.caption(f"{len(ok)} actividades con ambas fechas · {len(dg) - len(ok)} sin fechas completas "
                   "(captúralas en la pestaña Actividades o Carátula para que aparezcan).")
        if not ok.empty:
            ok["TAREA"] = ok["NOMBRE"] + "  [" + ok["PROYECTO"] + "]"
            ok["_o"] = ok["SECCION"].map({s: i for i, s in enumerate(SECCIONES)}).fillna(99)
            ok = ok.sort_values(["PROYECTO", "_o", "INI"])
            fig = px.timeline(ok, x_start="INI", x_end="FIN", y="TAREA", color="ESTADO",
                              color_discrete_map=COLOR, labels=LAB, hover_data=["SECCION", "PERSONA ASIGNADA", "ENTREGADO A"])
            fig.update_yaxes(autorange="reversed", title=None, categoryorder="array",
                             categoryarray=list(ok["TAREA"]))
            hoy_s = dt.date.today().isoformat()
            fig.add_shape(type="line", x0=hoy_s, x1=hoy_s, y0=0, y1=1, yref="paper",
                          line=dict(color="red", dash="dash", width=2))
            fig.update_layout(height=max(400, 26 * len(ok) + 120), margin=dict(l=10, r=10, t=30, b=10))
            st.plotly_chart(fig, width="stretch")
            st.caption("Línea roja = hoy. Las fechas se editan en Actividades o en la Carátula.")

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
        c = st.columns(3)
        dm_ = c[0].selectbox("Municipio", muns, key="dm")
        dp_ = c[1].selectbox("Proyecto", sorted(df[df["MUNICIPIO"] == dm_]["PROYECTO"].unique()), key="dp")
        if c[2].button("Eliminar") and st.checkbox("Confirmo eliminar", key="cf"):
            guardar(df[~((df["MUNICIPIO"] == dm_) & (df["PROYECTO"] == dp_))]); st.rerun()
    st.subheader("💽 Respaldo")
    st.download_button("⬇️ Descargar respaldo (CSV)", df.to_csv(index=False).encode("utf-8-sig"), "tareas.csv")
    up = st.file_uploader("Restaurar respaldo CSV", type="csv")
    if up and st.button("Restaurar"):
        open(DATA, "wb").write(up.read()); st.rerun()
