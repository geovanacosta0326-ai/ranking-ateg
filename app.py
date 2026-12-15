# -*- coding: utf-8 -*-
import streamlit as st
import pandas as pd
import os
import plotly.graph_objects as go
from sqlalchemy import create_engine, URL, text
from dotenv import load_dotenv

load_dotenv()

def safe_float(val, default=0.0):
    try:
        v = float(val)
        return default if pd.isna(v) else v
    except (TypeError, ValueError):
        return default

def score_bar(val, cor="#2f7d4f"):
    pct = round(safe_float(val) * 100, 1)
    return f'<div class="score-bar-wrap"><div class="score-bar-fill" style="width:{pct}%;background:{cor}"></div></div>'


# Quem tem menos visitas que isso no mês recebe o selo "poucas visitas"
# (as notas em % e os indicadores de "sem problema" ficam fáceis de tirar 10
# com pouca atividade, então o selo avisa quem lê o ranking).
POUCAS_VISITAS = 15


def _valor_heatmap(row, col):
    """
    Valor a colorir na célula do heatmap (escala 0-1). Retorna None (célula
    fica neutra) na avaliação subjetiva quando o técnico não tem nota
    lançada no período — esse critério não conta na média dele, então não
    faz sentido colorir como se fosse nota 0 (ruim).
    """
    if col == "n_avaliacao_subjetiva" and pd.isna(row.get("avaliacao_subjetiva")):
        return None
    return safe_float(row[col])


def _texto_heatmap(row, col, colunas_absolutas):
    """
    Texto mostrado dentro da célula do heatmap: valor absoluto + nota entre
    parênteses. Exceção: na avaliação subjetiva o valor absoluto JÁ é a
    nota (escala 0-10 direto do Sistema de Avaliação), então não repete —
    e mostra "sem avaliação" quando o técnico não tem nota lançada no
    período (esse critério simplesmente não entra na média dele).
    """
    col_abs, fmt = colunas_absolutas[col]
    valor_abs = row[col_abs]
    if col == "n_avaliacao_subjetiva":
        return "Não avaliado" if pd.isna(valor_abs) else f"{safe_float(valor_abs):.2f}"
    if col == "n_taxa_ori_concluidas" and "pct_ori_concluidas" in row.index:
        return fmt.format(safe_float(valor_abs)) + f" ({safe_float(row['pct_ori_concluidas']):.1f}% do total) (nota {safe_float(row[col]) * 10:.1f})"
    return fmt.format(safe_float(valor_abs)) + f" ({safe_float(row[col]) * 10:.1f})"


def _texto_celula_heatmap(row, col, colunas_absolutas):
    """
    Texto CURTO dentro da célula (só o valor absoluto) — a nota entre
    parênteses fica no hover, senão não cabe com 8 colunas.
    """
    col_abs, fmt = colunas_absolutas[col]
    valor_abs = row[col_abs]
    if col == "n_avaliacao_subjetiva" and pd.isna(valor_abs):
        return "sem aval."
    if col == "n_avaliacao_subjetiva":
        return f"{safe_float(valor_abs):.2f}"
    if col == "n_taxa_ori_concluidas" and "pct_ori_concluidas" in row.index:
        # orientações concluídas: quantidade + percentual do total, para dar para comparar
        return fmt.format(safe_float(valor_abs)) + f" ({safe_float(row['pct_ori_concluidas']):.0f}%)"
    return fmt.format(safe_float(valor_abs))


_CONECTORES_NOME = {"DA", "DE", "DO", "DAS", "DOS", "E"}


def _abreviar_nome(nome):
    """'FRANCISCO GLEISON RIBEIRO DOS SANTOS ARAÚJO' -> 'FRANCISCO G. R. S. ARAÚJO'."""
    partes = str(nome).split()
    if len(partes) <= 2:
        return str(nome)
    meio = [p[0] + "." for p in partes[1:-1] if p.upper() not in _CONECTORES_NOME]
    return " ".join([partes[0]] + meio + [partes[-1]])


# Rótulos curtos (2 linhas) das colunas do heatmap, sem inclinar o texto
ROTULOS_HEATMAP = {
    "n_prop_ativas":         "Prop.<br>Ativas",
    "n_prop_inativas":       "Prop.<br>Inativas",
    "n_total_visitas":       "Total<br>Visitas",
    "n_taxa_validade":       "Visitas<br>Válidas",
    "n_ori_geral":           "Total<br>Orient.",
    "n_taxa_ori_concluidas": "Orient.<br>Concl.",
    "n_multi_projetos":      "Repet.<br>Projeto",
    "n_avaliacao_subjetiva": "Aval.<br>Superv.",
}


ALTURA_LINHA_RANK = 40   # px: altura de cada técnico, igual na lista de classificação e no heatmap


def montar_heatmap(df_plot, col_nome, indicadores, colunas_absolutas, abreviar=False, altura_linha=None):
    """Heatmap 'Score por indicador' (usado no ranking de técnicos e de supervisores)."""
    chaves = list(indicadores.keys())
    nomes = df_plot[col_nome].tolist()
    z = [[_valor_heatmap(row, c) for c in chaves] for _, row in df_plot.iterrows()]
    texto = [[_texto_celula_heatmap(row, c, colunas_absolutas) for c in chaves] for _, row in df_plot.iterrows()]
    hover = [[f"{row[col_nome]}<br>{indicadores[c]}: {_texto_heatmap(row, c, colunas_absolutas)}" for c in chaves]
             for _, row in df_plot.iterrows()]
    labels = [ROTULOS_HEATMAP.get(c, indicadores[c]) for c in chaves]

    fig = go.Figure(go.Heatmap(
        z=z, x=labels, y=nomes,
        colorscale=[[0.0,"#c96a4d"],[0.35,"#e8c48a"],[0.6,"#cfe3d5"],[0.8,"#5b9e6f"],[1.0,"#14532d"]], zmin=0, zmax=1, showscale=True,
        colorbar=dict(thickness=10, len=0.6, tickformat=".0%", x=1.0),
        xgap=2, ygap=2,
        customdata=hover,
        hovertemplate="%{customdata}<extra></extra>",
    ))

    annotations = []
    for i, row_vals in enumerate(z):
        for j, val in enumerate(row_vals):
            if val is None:
                txt_color = "#5b6b60"
            else:
                txt_color = "#14261a" if 0.25 <= val <= 0.75 else "white"
            annotations.append(dict(
                x=labels[j], y=nomes[i], text=texto[i][j], showarrow=False,
                font=dict(size=11, color=txt_color), xref="x", yref="y",
            ))

    fig.update_layout(
        height=(len(nomes) * altura_linha + 60) if altura_linha else max(200, len(nomes) * 34 + 70),
        margin=dict(l=0, r=0, t=50, b=10),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(size=11, color="#14261a"),
        xaxis=dict(side="top", tickangle=0, tickfont=dict(size=10, color="#14261a"), domain=[0, 0.94]),
        yaxis=dict(
            autorange="reversed", tickfont=dict(size=10, color="#14261a"), automargin=True,
            tickvals=nomes,
            ticktext=[
                (_abreviar_nome(n) if abreviar else n) + (" ⚠️" if sem else "")
                for n, sem, poucas in zip(
                    nomes,
                    df_plot["avaliacao_subjetiva"].isna().tolist() if col_nome == "tecnico_responsavel" and "avaliacao_subjetiva" in df_plot.columns else [False] * len(nomes),
                    (pd.to_numeric(df_plot["total_visitas_presenciais"], errors="coerce").fillna(0) < POUCAS_VISITAS).tolist() if col_nome == "tecnico_responsavel" and "total_visitas_presenciais" in df_plot.columns else [False] * len(nomes),
                )
            ],
        ),
        annotations=annotations,
    )
    return fig

def recalcular_scores(df_grupo):
    """
    Tabela fixa de critérios (não é mais min-max relativo ao grupo).
    Cada critério vira uma nota 5-10 conforme faixa fixa (arredondada
    para baixo), depois dividida por 10 para manter a escala 0-1 usada
    no resto do app. nota_final = média simples dos critérios (7 objetivos
    + avaliação subjetiva do supervisor, quando essa coluna existir —
    mesmo peso dos demais; sem avaliação lançada no período conta 0,
    igual ao tratamento dos outros critérios quando faltam dados).
    """
    df_g = df_grupo.copy()

    def clamp(serie, lo=5, hi=10):
        return serie.clip(lower=lo, upper=hi)

    # SEM PISO DE 5: a tabela oficial vale de 25 a 30 e abaixo disso a nota
    # continua caindo (proporcional) até 0. Quem faz zero tira 0.
    def nota_meta(v):
        # Propriedades Ativas / Total de Visitas: 30=10, 29=9, 28=8, 27=7, 26=6, 25=5;
        # abaixo de 25 cai proporcionalmente até 0 (0.2 ponto por visita).
        v = safe_float(v) // 1
        if v >= 25:
            return min(10.0, v - 20)
        return max(0.0, v * 0.2)

    df_g["n_prop_ativas"] = df_g["propriedades_ativas"].apply(nota_meta) / 10.0
    df_g["n_total_visitas"] = df_g["total_visitas_presenciais"].apply(nota_meta) / 10.0

    # Propriedades Inativas (invertido): 0=10, 1=9, 2=8, ... 10 ou mais=0
    df_g["n_prop_inativas"] = df_g["propriedades_inativas"].apply(safe_float).apply(
        lambda v: max(0.0, min(10.0, 10 - (v // 1)))
    ) / 10.0

    # Visitas Válidas (%) e Orientações Concluídas (%): nota proporcional ao percentual
    # (100%=10, 97%=9,7, 50%=5, 9,7%=0,97, 0%=0) — sem degrau de 10 em 10.
    df_g["n_taxa_validade"] = df_g["pct_visitas_validas"].apply(safe_float).apply(
        lambda v: max(0.0, min(10.0, v / 10.0))
    ) / 10.0
    df_g["n_taxa_ori_concluidas"] = df_g["pct_ori_concluidas"].apply(safe_float).apply(
        lambda v: max(0.0, min(10.0, v / 10.0))
    ) / 10.0

    # Total de Orientações: faixas fixas com larguras diferentes
    def nota_orientacoes(v):
        v = safe_float(v)
        if v >= 220: return 10
        if v >= 200: return 9
        if v >= 180: return 8
        if v >= 170: return 7
        if v >= 165: return 6
        return 5.0 * max(0.0, v) / 164.0   # abaixo de 165: cai proporcionalmente até 0
    df_g["n_ori_geral"] = df_g["total_orientacoes_geral"].apply(nota_orientacoes) / 10.0

    # Repetição de Projeto: binário — 0 repetições=10, 1 ou mais=5
    df_g["n_multi_projetos"] = df_g["qtd_multiplos_projetos"].apply(
        lambda v: 10 if safe_float(v) == 0 else 5
    ) / 10.0

    cols = ["n_prop_ativas","n_total_visitas","n_ori_geral",
            "n_taxa_validade","n_taxa_ori_concluidas","n_prop_inativas","n_multi_projetos"]

    # Avaliação subjetiva (Sistema de Avaliação) — 8º critério, mesmo peso dos
    # demais QUANDO existe. Escala 0-10 do sistema convertida pra 0-1. Se o
    # técnico ainda não tem avaliação lançada nesse período, esse critério
    # simplesmente NÃO entra na conta daquele técnico (a média cai pra 7
    # critérios só pra ele) — não tratamos "sem avaliação" como nota 0, pra
    # não penalizar quem ainda não foi avaliado.
    tem_coluna_avaliacao = "avaliacao_subjetiva" in df_g.columns
    if tem_coluna_avaliacao:
        df_g["n_avaliacao_subjetiva"] = df_g["avaliacao_subjetiva"].apply(
            lambda v: max(0.0, min(1.0, safe_float(v) / 10.0))
        )
        cols = cols + ["n_avaliacao_subjetiva"]

    def nota(row):
        # Sem avaliação do supervisor = 0 nesse critério (ele continua entrando na média)
        cols_validos = list(cols)
        media = sum(safe_float(row[c]) for c in cols_validos) / len(cols_validos)
        return round(media, 4)

    df_g["nota_final"] = df_g.apply(nota, axis=1)
    df_g["pos"] = df_g["nota_final"].rank(method="dense", ascending=False).astype(int)
    return df_g

@st.cache_resource
def get_engine():
    url = URL.create(
        "postgresql+psycopg2",
        username=os.getenv("REMOTE_DB_USER", "postgres"),
        password=os.getenv("REMOTE_DB_PASS"),
        host=os.getenv("REMOTE_DB_HOST", "177.22.38.27"),
        port=int(os.getenv("REMOTE_DB_PORT", "6432")),
        database=os.getenv("REMOTE_DB_NAME", "painel_ateg"),
    )
    return create_engine(url, pool_pre_ping=True, pool_recycle=1800)


def publicar_resultado_painel_visitas(xl, dt_inicio, dt_fim):
    """Grava o resultado final (posição, nota, avaliação) de todos os técnicos do período em
    public.ranking_resultado (servidor painel_ateg). O painel de visitas lê dessa tabela (aba Desempenho).
    Republicar o mesmo período substitui o que já estava lá."""
    d = pd.DataFrame({
        "periodo_inicio": pd.to_datetime(dt_inicio).date(), "periodo_fim": pd.to_datetime(dt_fim).date(),
        "tecnico": xl["Técnico"].values, "supervisor": xl["Supervisor"].values,
        "posicao_geral": xl["Posição geral"].values, "posicao_supervisor": xl["Posição no supervisor"].values,
        "tecnicos_no_supervisor": xl["Total de técnicos no supervisor"].values,
        "nota_final": xl["Nota Final"].values, "avaliacao_supervisor": xl["Avaliação (Supervisor)"].values,
        "propriedades_ativas": xl["Propriedades Ativas"].values, "propriedades_inativas": xl["Propriedades Inativas"].values,
        "visitas": xl["Visitas"].values, "pct_visitas_validas": xl["% Visitas Válidas"].values,
        "orientacoes": xl["Orientações"].values, "pct_ori_concluidas": xl["% Orientações Concluídas"].values,
        "aviso": xl["Aviso"].values,
    })
    d["sem_avaliacao"] = d["avaliacao_supervisor"].isna()
    # Em período de mais de um mês, quem trocou de supervisor aparece uma vez por supervisor.
    # A tabela guarda uma linha por técnico: fica a do supervisor com mais visitas (empate: melhor posição).
    d = (d.assign(_vis=pd.to_numeric(d["visitas"], errors="coerce").fillna(0),
                  _pos=pd.to_numeric(d["posicao_geral"], errors="coerce").fillna(10**9))
           .sort_values(["tecnico", "_vis", "_pos"], ascending=[True, False, True])
           .drop_duplicates(subset=["tecnico"], keep="first")
           .drop(columns=["_vis", "_pos"]))
    with get_engine().begin() as c:
        c.execute(text("""CREATE TABLE IF NOT EXISTS public.ranking_resultado (
            periodo_inicio date NOT NULL, periodo_fim date NOT NULL, tecnico text NOT NULL, supervisor text,
            posicao_geral int, posicao_supervisor int, tecnicos_no_supervisor int,
            nota_final double precision, avaliacao_supervisor double precision, sem_avaliacao boolean,
            propriedades_ativas int, propriedades_inativas int, visitas int,
            pct_visitas_validas double precision, orientacoes int, pct_ori_concluidas double precision,
            aviso text, publicado_em timestamp NOT NULL DEFAULT now(),
            PRIMARY KEY (periodo_inicio, periodo_fim, tecnico))"""))
        c.execute(text("DELETE FROM public.ranking_resultado WHERE periodo_inicio = :i AND periodo_fim = :f"),
                  {"i": d["periodo_inicio"].iloc[0], "f": d["periodo_fim"].iloc[0]})
        d.to_sql("ranking_resultado", c, schema="public", if_exists="append", index=False, method="multi", chunksize=200)
        c.execute(text("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'painel_leitura')
            THEN GRANT SELECT ON public.ranking_resultado TO painel_leitura; END IF; END $$"""))
    return len(d)

@st.cache_data(ttl=600, show_spinner=False)
def listar_tabelas():
    try:
        engine = get_engine()
        with engine.connect() as conn:
            return pd.read_sql("""
                SELECT table_schema, table_name
                FROM information_schema.tables
                WHERE table_type = 'BASE TABLE'
                  AND table_schema NOT IN ('pg_catalog','information_schema')
                ORDER BY table_schema, table_name
            """, conn)
    except Exception as e:
        return pd.DataFrame({"erro": [str(e)]})

@st.cache_data(ttl=60, show_spinner=False)
def fonte_do_supervisor():
    """Diz de onde o ranking está tirando o supervisor: (usa_planilha, qtd, banco)."""
    try:
        eng = get_engine()
        banco = eng.url.database
        with eng.connect() as c:
            if not c.execute(text("SELECT to_regclass('public.supervisor_tecnico_periodo') IS NOT NULL")).scalar():
                return False, 0, banco
            return True, c.execute(text("SELECT COUNT(*) FROM public.supervisor_tecnico_periodo")).scalar(), banco
    except Exception:
        return False, 0, "?"


@st.cache_data(ttl=600, show_spinner=False)
def buscar_dados(dt_inicio: str, dt_fim: str):
    _di, _df = pd.Timestamp(dt_inicio), pd.Timestamp(dt_fim)
    n_meses = max(1, (_df.year - _di.year) * 12 + (_df.month - _di.month) + 1)
    engine = get_engine()

    # Supervisor do técnico NO PERÍODO: vem da planilha do Relatório Mensal
    # (tabela public.supervisor_tecnico_periodo, carregada por
    # importar_supervisores_mensal.py) — fonte oficial, com início e fim de
    # cada relatório. Sem relatório no período, vale o relatório mais recente
    # do técnico (até 180 dias antes). A API (supervisor_atual da visita) fica
    # só como último recurso, ou se a tabela ainda não tiver sido importada.
    cte_supervisor_atual_api = """UltimoSupervisorAtualPorTecnico AS (
    SELECT DISTINCT ON (tecnico_responsavel)
        tecnico_responsavel,
        supervisor_atual AS ultimo_supervisor
    FROM VisitasComRank
    ORDER BY tecnico_responsavel, dt_visita_original DESC
),"""
    cte_supervisor_atual_relatorio = """UltimoSupervisorAtualPorTecnico AS (
    SELECT u.tecnico_responsavel,
           COALESCE(rm.supervisor, u.supervisor_visita) AS ultimo_supervisor
    FROM (
        SELECT DISTINCT ON (tecnico_responsavel)
            tecnico_responsavel,
            supervisor_atual AS supervisor_visita
        FROM VisitasComRank
        ORDER BY tecnico_responsavel, dt_visita_original DESC
    ) u
    LEFT JOIN LATERAL (
        SELECT s.supervisor
        FROM public.supervisor_tecnico_periodo s
        WHERE s.tecnico_norm = trim(regexp_replace(
                  translate(upper(u.tecnico_responsavel),
                            'ÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ', 'AAAAAEEEEIIIIOOOOOUUUUC'),
                  '\\s+', ' ', 'g'))
          AND s.dt_inicio <= (SELECT dt_fim FROM Parametros)
          -- 1º: relatório que cruza o período; 2º (técnico sem relatório no
          -- período): o relatório mais recente, até 180 dias antes do início
          AND s.dt_fim    >= (SELECT dt_inicio FROM Parametros) - 180
        ORDER BY (s.dt_fim >= (SELECT dt_inicio FROM Parametros)) DESC,
                 s.dt_inicio DESC, s.dt_fim DESC
        LIMIT 1
    ) rm ON TRUE
),"""
    # FONTE OFICIAL (igual ao Sistema de Avaliação de Técnicos): o supervisor é
    # o do VÍNCULO do técnico (tabela public.vinculo_tecnico) no último dia do
    # mês final do período — mesma regra de tecnicos_do_supervisor_no_mes():
    #   1) vínculo ativo cujo início efetivo é <= fim do mês;
    #   2) vínculo encerrado DEPOIS do fim do mês por "Mudança de supervisor"
    #      ou "Técnico desativado" (ele ainda era daquele supervisor no mês).
    # Técnico sem vínculo no mês fica no grupo "SEM VÍNCULO NO MÊS".
    _norm = ("trim(regexp_replace(translate(upper({c}), "
             "'ÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ', 'AAAAAEEEEIIIIOOOOOUUUUC'), '\\s+', ' ', 'g'))")
    cte_supervisor_atual_vinculo = f"""UltimoSupervisorAtualPorTecnico AS (
    SELECT u.tecnico_responsavel,
           COALESCE(vm.supervisor, 'SEM VÍNCULO NO MÊS') AS ultimo_supervisor
    FROM (
        SELECT DISTINCT tecnico_responsavel FROM VisitasComRank
    ) u
    LEFT JOIN LATERAL (
        SELECT b.supervisor
        FROM (
            SELECT v.supervisor, v.data_desvinculacao, v.motivo_desvinculacao,
                   GREATEST(
                       v.data_inicio,
                       COALESCE((
                           SELECT MAX(p.data_desvinculacao)
                           FROM public.vinculo_tecnico p
                           WHERE p.id <> v.id
                             AND p.supervisor <> v.supervisor
                             AND p.data_desvinculacao IS NOT NULL
                             AND p.motivo_desvinculacao LIKE 'Mudança de supervisor%'
                             AND {_norm.format(c='p.tecnico')} = {_norm.format(c='v.tecnico')}
                             AND p.data_desvinculacao <= COALESCE(v.data_desvinculacao, CURRENT_DATE)
                       ), v.data_inicio)
                   ) AS inicio_efetivo
            FROM public.vinculo_tecnico v
            WHERE {_norm.format(c='v.tecnico')} = {_norm.format(c='u.tecnico_responsavel')}
        ) b
        WHERE b.inicio_efetivo <= (date_trunc('month', (SELECT dt_fim FROM Parametros))
                                   + interval '1 month - 1 day')::date
          AND (
                b.data_desvinculacao IS NULL
                OR ((b.motivo_desvinculacao LIKE 'Mudança de supervisor%'
                     OR b.motivo_desvinculacao LIKE 'Técnico desativado%')
                    AND b.data_desvinculacao >= (date_trunc('month', (SELECT dt_fim FROM Parametros))
                                                 + interval '1 month - 1 day')::date)
              )
        ORDER BY b.inicio_efetivo DESC
        LIMIT 1
    ) vm ON TRUE
),"""
    # Técnicos que a AVALIAÇÃO lista para o supervisor no mês, mesmo sem nenhuma
    # visita no período (ex.: de férias/afastado). Entram no ranking com zeros,
    # para a lista ser a mesma da avaliação.
    cte_tecnicos_vinculo_mes = f"""TecnicosVinculoMes AS (
    SELECT n.tecnico, vm.supervisor
    FROM (SELECT DISTINCT tecnico FROM public.vinculo_tecnico) n
    LEFT JOIN LATERAL (
        SELECT b.supervisor
        FROM (
            SELECT v.supervisor, v.data_desvinculacao, v.motivo_desvinculacao,
                   GREATEST(
                       v.data_inicio,
                       COALESCE((
                           SELECT MAX(p.data_desvinculacao)
                           FROM public.vinculo_tecnico p
                           WHERE p.id <> v.id
                             AND p.supervisor <> v.supervisor
                             AND p.data_desvinculacao IS NOT NULL
                             AND p.motivo_desvinculacao LIKE 'Mudança de supervisor%'
                             AND {_norm.format(c='p.tecnico')} = {_norm.format(c='v.tecnico')}
                             AND p.data_desvinculacao <= COALESCE(v.data_desvinculacao, CURRENT_DATE)
                       ), v.data_inicio)
                   ) AS inicio_efetivo
            FROM public.vinculo_tecnico v
            WHERE {_norm.format(c='v.tecnico')} = {_norm.format(c='n.tecnico')}
        ) b
        WHERE b.inicio_efetivo <= (date_trunc('month', (SELECT dt_fim FROM Parametros))
                                   + interval '1 month - 1 day')::date
          AND (
                b.data_desvinculacao IS NULL
                OR ((b.motivo_desvinculacao LIKE 'Mudança de supervisor%'
                     OR b.motivo_desvinculacao LIKE 'Técnico desativado%')
                    AND b.data_desvinculacao >= (date_trunc('month', (SELECT dt_fim FROM Parametros))
                                                 + interval '1 month - 1 day')::date)
              )
        ORDER BY b.inicio_efetivo DESC
        LIMIT 1
    ) vm ON TRUE
    WHERE vm.supervisor IS NOT NULL
),"""
    try:
        with engine.connect() as _c:
            _tem_vinculo, _tem_tabela, _tem_aval, _tem_vw = _c.execute(text(
                "SELECT to_regclass('public.vinculo_tecnico') IS NOT NULL, "
                "to_regclass('public.supervisor_tecnico_periodo') IS NOT NULL, "
                "to_regclass('public.avaliacoes_tecnicos') IS NOT NULL, "
                "to_regclass('public.vw_visitas') IS NOT NULL"
            )).one()
    except Exception:
        _tem_vinculo = False
        _tem_tabela = False
        _tem_aval = False
        _tem_vw = False

    # FONTE DAS VISITAS: a view public.vw_visitas (visita presencial/válida já como
    # verdadeiro/falso, status e orientações prontos). Os nomes das colunas são
    # traduzidos para os que o restante da consulta já usa. Sem a view, usa a
    # tabela antiga acompanhamento_mensal_visitas.
    if _tem_vw:
        _cte_fonte = """Fonte AS (
    SELECT id_visita,
           id_propriedade,
           dt_visita                  AS dt_visita_original,
           tecnico                    AS tecnico_responsavel,
           supervisor                 AS supervisor_atual,
           NULL::text                 AS supervisor_anterior,
           projeto,
           projeto::text              AS id_projeto,
           atividade,
           CASE WHEN presencial THEN 'SIM' ELSE 'NAO' END       AS visita_presencial,
           CASE WHEN valida     THEN 'Valida' ELSE 'Invalida' END AS visita_valida,
           vinculo_status,
           ori_total                  AS ori_total_geral,
           ori_concluida
    FROM public.vw_visitas
),"""
    else:
        _cte_fonte = "Fonte AS (SELECT * FROM public.acompanhamento_mensal_visitas),"
    if _tem_vinculo and _tem_vw:
        # IGUAL AO PAINEL DE VISITAS: supervisor = o da última visita do técnico DENTRO DO PERÍODO
        # escolhido (pelas visitas; o painel usa a mesma regra por mês). O vínculo só completa
        # técnicos sem visita (TecnicosVinculoMes).
        cte_supervisor_atual = cte_supervisor_atual_api + "\n" + cte_tecnicos_vinculo_mes
    elif _tem_vinculo:
        cte_supervisor_atual = cte_supervisor_atual_vinculo + "\n" + cte_tecnicos_vinculo_mes
    elif False:
        cte_supervisor_atual = cte_supervisor_atual_vinculo + "\n" + cte_tecnicos_vinculo_mes
    else:
        cte_supervisor_atual = (
            cte_supervisor_atual_relatorio if _tem_tabela else cte_supervisor_atual_api
        )

    if _tem_vinculo:
        _union_sem_visita = f"""
    UNION ALL
    SELECT tv.tecnico, 0, 0, 0, 0, 0, 0, 0, 0::NUMERIC, 0::NUMERIC, 0
    FROM TecnicosVinculoMes tv
    WHERE {_norm.format(c='tv.tecnico')} NOT IN (
        SELECT {_norm.format(c='t0.tecnico_responsavel')} FROM Taxas t0
        WHERE t0.tecnico_responsavel IS NOT NULL
    )
    AND {_norm.format(c='tv.tecnico')} IN (
        SELECT {_norm.format(c='a.tecnico')} FROM public.avaliacoes_tecnicos a
        WHERE a.mes_referencia BETWEEN '{dt_inicio}' AND '{dt_fim}'
          AND {_norm.format(c='a.supervisor')} = {_norm.format(c='tv.supervisor')}
    )
    AND NOT EXISTS (
        SELECT 1 FROM public.vinculo_tecnico d
        WHERE {_norm.format(c='d.tecnico')} = {_norm.format(c='tv.tecnico')}
          AND d.motivo_desvinculacao LIKE 'Técnico desativado%'
          AND NOT EXISTS (
              SELECT 1 FROM public.vinculo_tecnico r
              WHERE {_norm.format(c='r.tecnico')} = {_norm.format(c='d.tecnico')}
                AND r.id <> d.id
                AND (r.data_desvinculacao IS NULL OR r.data_inicio > d.data_desvinculacao)
          )
    )
"""
    else:
        _union_sem_visita = ""

    # Técnico SEM VISITA no período NÃO aparece no ranking (mesmo avaliado):
    # sem visita não há desempenho para ranquear.
    _union_sem_visita = ""

    # Quem SAIU (vínculo encerrado por "Técnico desativado" até o fim do mês final
    # do período e sem novo vínculo depois) não entra no ranking.
    if _tem_vinculo:
        _fim_mes = ("(date_trunc('month', (SELECT dt_fim FROM Parametros))"
                    " + interval '1 month - 1 day')::date")
        _filtro_saiu = f"""
    WHERE NOT EXISTS (
        SELECT 1 FROM public.vinculo_tecnico d
        WHERE {_norm.format(c='d.tecnico')} = {_norm.format(c='tecnico_responsavel')}
          AND d.motivo_desvinculacao LIKE 'Técnico desativado%'
          AND d.data_desvinculacao < {_fim_mes}
          AND NOT EXISTS (
              SELECT 1 FROM public.vinculo_tecnico r
              WHERE {_norm.format(c='r.tecnico')} = {_norm.format(c='d.tecnico')}
                AND r.id <> d.id
                AND (r.data_desvinculacao IS NULL OR r.data_inicio > d.data_desvinculacao)
          )
    )"""
    else:
        _filtro_saiu = ""
    _join_tvm = (
        "    LEFT JOIN TecnicosVinculoMes tvm ON tvm.tecnico = t.tecnico_responsavel"
        if _tem_vinculo else "    LEFT JOIN (SELECT NULL::text AS tecnico, NULL::text AS supervisor) tvm ON FALSE"
    )

    query = f"""
WITH {_cte_fonte}
Parametros AS (
    SELECT
        '{dt_inicio}'::DATE AS dt_inicio,
        '{dt_fim}'::DATE    AS dt_fim
),

-- ══════════════════════════════════════════════════════════
-- 1. CAP DE 30 VISITAS POR TÉCNICO **POR MÊS** (primeiras 30 de cada mês)
-- ══════════════════════════════════════════════════════════
VisitasComRank AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY tecnico_responsavel, date_trunc('month', dt_visita_original)
               ORDER BY dt_visita_original ASC
           ) AS rn_visita
    FROM Fonte
    WHERE dt_visita_original BETWEEN (SELECT dt_inicio FROM Parametros)
                        AND (SELECT dt_fim    FROM Parametros)
),

-- Apenas as primeiras 30 visitas de cada técnico em cada mês do período
VisitasCap AS (
    SELECT * FROM VisitasComRank WHERE rn_visita <= 30
),

-- ══════════════════════════════════════════════════════════
-- 2. HISTÓRICO GLOBAL (sem cap, para multi-projetos)
-- ══════════════════════════════════════════════════════════
ProjetosSertao AS (
    -- normaliza só os nomes de projeto DISTINTOS (antes era linha a linha na tabela toda)
    SELECT d.p
    FROM (SELECT DISTINCT projeto::text AS p FROM Fonte) d
    WHERE regexp_replace(
              translate(upper(coalesce(d.p, '')), 'ÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ', 'AAAAAEEEEIIIIOOOOOUUUUC'),
              '\\s+', ' ', 'g'
          ) LIKE '%SERTAO EMPREENDEDOR%'
),
HistoricoCompletoProjetos AS (
    -- só os técnicos que têm visita no período (o resto nunca é usado)
    SELECT m.tecnico_responsavel, m.id_propriedade,
           COUNT(DISTINCT m.id_projeto) AS total_projetos_por_propriedade
    FROM Fonte m
    WHERE m.tecnico_responsavel IN (SELECT tecnico_responsavel FROM VisitasComRank)
      AND NOT EXISTS (SELECT 1 FROM ProjetosSertao x WHERE x.p = m.projeto::text)
    GROUP BY m.tecnico_responsavel, m.id_propriedade
),

PropriedadesSobrepostasGlobal AS (
    SELECT tecnico_responsavel,
           COUNT(DISTINCT id_propriedade) AS total_propriedades_com_multiplos_projetos
    FROM HistoricoCompletoProjetos
    WHERE total_projetos_por_propriedade > 1
    GROUP BY tecnico_responsavel
),

-- ══════════════════════════════════════════════════════════
-- 2B. STATUS MAIS RECENTE DE CADA PROPRIEDADE (GLOBAL)
-- ══════════════════════════════════════════════════════════
UltimoStatusPropriedade AS (
    SELECT DISTINCT ON (a.tecnico_responsavel, a.id_propriedade)
           a.tecnico_responsavel,
           a.id_propriedade,
           a.vinculo_status
    FROM Fonte a
    WHERE a.tecnico_responsavel IS NOT NULL
      AND EXISTS (SELECT 1 FROM VisitasComRank v
                  WHERE v.tecnico_responsavel = a.tecnico_responsavel
                    AND v.id_propriedade = a.id_propriedade)
    ORDER BY a.tecnico_responsavel, a.id_propriedade, a.dt_visita_original DESC
),

PropriedadesAtivasInativas AS (
    -- Só conta as propriedades VISITADAS no período (distintas — a mesma
    -- propriedade visitada em vários meses conta uma vez) e no máximo 30 por
    -- técnico. Antes contava o histórico inteiro e passava de 30 (ex.: 78).
    -- 'SEM VÍNCULO' conta junto com 'ATIVA': não significa propriedade
    -- desativada, e sim ausência de registro na tabela auxiliar
    -- sisateg_vinculo_propriedade (comum em projetos novos).
    SELECT u.tecnico_responsavel,
           LEAST(30, COUNT(DISTINCT CASE WHEN u.vinculo_status IN ('ATIVA', 'SEM VÍNCULO') THEN u.id_propriedade END)) AS prop_ativas,
           COUNT(DISTINCT CASE WHEN u.vinculo_status = 'INATIVA' THEN u.id_propriedade END) AS prop_inativas
    FROM UltimoStatusPropriedade u
    WHERE EXISTS (
        SELECT 1 FROM VisitasComRank v
        WHERE v.tecnico_responsavel = u.tecnico_responsavel
          AND v.id_propriedade = u.id_propriedade
    )
    GROUP BY u.tecnico_responsavel
),

-- Orientações do PERÍODO INTEIRO (somadas mês a mês, sem o cap de 30 visitas).
OrientacoesPeriodo AS (
    SELECT v.tecnico_responsavel,
           SUM(COALESCE(CASE WHEN us.vinculo_status = 'ATIVA' THEN v.ori_total_geral ELSE 0 END, 0)) AS ori_total,
           SUM(COALESCE(CASE WHEN us.vinculo_status = 'ATIVA' THEN v.ori_concluida   ELSE 0 END, 0)) AS ori_concl
    FROM VisitasComRank v
    LEFT JOIN UltimoStatusPropriedade us
           ON v.id_propriedade = us.id_propriedade AND v.tecnico_responsavel = us.tecnico_responsavel
    GROUP BY v.tecnico_responsavel
),

-- ══════════════════════════════════════════════════════════
-- 2C. PROPRIEDADES INATIVAS DO PERÍODO (apenas deste projeto/período)
-- ══════════════════════════════════════════════════════════
PropriedadesInativasDoPeriodo AS (
    SELECT tecnico_responsavel,
           COUNT(DISTINCT CASE WHEN vinculo_status = 'INATIVA' THEN id_propriedade END) AS prop_inativas_periodo
    FROM VisitasComRank
    GROUP BY tecnico_responsavel
),

-- ══════════════════════════════════════════════════════════
-- 3. ÚLTIMO SUPERVISOR ATUAL / ANTERIOR / PROJETO / ATIVIDADE
--    (usando TODAS as visitas do período, SEM cap — precisa
--     refletir a visita mais recente de fato, não a 30ª mais antiga)
-- ══════════════════════════════════════════════════════════
{cte_supervisor_atual}

UltimoSupervisorAnteriorPorTecnico AS (
    SELECT DISTINCT ON (tecnico_responsavel)
        tecnico_responsavel,
        supervisor_anterior AS ultimo_supervisor_anterior
    FROM VisitasComRank
    WHERE supervisor_anterior IS NOT NULL
    ORDER BY tecnico_responsavel, dt_visita_original DESC
),

UltimoProjetoPorTecnico AS (
    SELECT DISTINCT ON (tecnico_responsavel)
        tecnico_responsavel,
        projeto AS ultimo_projeto
    FROM VisitasComRank
    WHERE projeto IS NOT NULL
    ORDER BY tecnico_responsavel, dt_visita_original DESC
),

UltimaAtividadePorTecnico AS (
    SELECT DISTINCT ON (tecnico_responsavel)
        tecnico_responsavel,
        atividade AS ultima_atividade
    FROM VisitasComRank
    WHERE atividade IS NOT NULL
    ORDER BY tecnico_responsavel, dt_visita_original DESC
),

-- ══════════════════════════════════════════════════════════
-- 4. RESUMO — usando VisitasCap (máx 30 visitas por técnico)
-- ══════════════════════════════════════════════════════════
ResumoTecnicos AS (
    SELECT
        vc.tecnico_responsavel,
        pai.prop_ativas AS propriedades_ativas,
        -- Só as inativas do PERÍODO escolhido (antes, sem inativa no período, caía
        -- para as do ano inteiro e punia o técnico por meses anteriores).
        COALESCE(pip.prop_inativas_periodo, 0) AS propriedades_inativas,
        COUNT(DISTINCT vc.id_propriedade)                                                 AS total_propriedades_distintas,
        COUNT(*)                                                                        AS total_de_visitas,
        COUNT(DISTINCT date_trunc('month', vc.dt_visita_original))                       AS meses_com_visita,
        COUNT(CASE WHEN vc.visita_presencial = 'SIM' THEN 1 END)                          AS total_visitas_presenciais,
        COUNT(CASE WHEN vc.visita_valida = 'Valida' AND vc.visita_presencial = 'SIM' THEN 1 END) AS total_visitas_validas,
        COALESCE(op.ori_total, 0) AS total_orientacoes_geral,
        COALESCE(op.ori_concl, 0) AS total_orientacoes_concluidas
    FROM VisitasCap vc
    LEFT JOIN OrientacoesPeriodo op ON vc.tecnico_responsavel = op.tecnico_responsavel
    LEFT JOIN PropriedadesAtivasInativas pai ON vc.tecnico_responsavel = pai.tecnico_responsavel
    LEFT JOIN PropriedadesInativasDoPeriodo pip ON vc.tecnico_responsavel = pip.tecnico_responsavel
    LEFT JOIN UltimoStatusPropriedade usp ON vc.id_propriedade = usp.id_propriedade AND vc.tecnico_responsavel = usp.tecnico_responsavel
    GROUP BY vc.tecnico_responsavel, pai.prop_ativas, pip.prop_inativas_periodo, op.ori_total, op.ori_concl
),

Taxas AS (
    SELECT
        r.tecnico_responsavel,
        r.propriedades_ativas,
        r.propriedades_inativas,
        ROUND(r.total_de_visitas::NUMERIC / GREATEST(r.meses_com_visita, 1), 1)          AS total_de_visitas,
        ROUND(r.total_visitas_presenciais::NUMERIC / GREATEST(r.meses_com_visita, 1), 1) AS total_visitas_presenciais,
        ROUND(r.total_visitas_validas::NUMERIC / GREATEST(r.meses_com_visita, 1), 1)     AS total_visitas_validas,
        r.total_orientacoes_geral,
        r.total_orientacoes_concluidas,
        CASE WHEN r.total_de_visitas > 0
             THEN r.total_visitas_validas::NUMERIC / r.total_de_visitas
             ELSE 0
        END AS taxa_validade,
        CASE WHEN r.total_orientacoes_geral > 0
             THEN r.total_orientacoes_concluidas::NUMERIC / r.total_orientacoes_geral
             ELSE 0
        END AS taxa_ori_concluidas,
        COALESCE(p.total_propriedades_com_multiplos_projetos, 0) AS qtd_multiplos_projetos
    FROM ResumoTecnicos r
    LEFT JOIN PropriedadesSobrepostasGlobal p ON r.tecnico_responsavel = p.tecnico_responsavel
    WHERE r.propriedades_ativas > 0
),

TaxasTodos AS (
    SELECT * FROM Taxas{_union_sem_visita}
),

NormalizadoBase AS (
    SELECT
        t.tecnico_responsavel,
        COALESCE(sa.ultimo_supervisor, tvm.supervisor) AS ultimo_supervisor,
        san.ultimo_supervisor_anterior,
        pr.ultimo_projeto,
        at.ultima_atividade,

        t.propriedades_ativas,
        t.propriedades_inativas,
        t.total_de_visitas,
        t.total_visitas_presenciais,
        t.total_visitas_validas,
        t.total_orientacoes_geral,
        t.total_orientacoes_concluidas,
        t.qtd_multiplos_projetos,

        ROUND(t.taxa_validade * 100,        1) AS pct_visitas_validas,
        ROUND(t.taxa_ori_concluidas * 100,  1) AS pct_ori_concluidas,

        -- ══════════════════════════════════════════════════════
        -- TABELA FIXA DE CRITÉRIOS (não é mais min-max relativo).
        -- Cada critério vira nota 5–10 conforme faixa fixa (arredondado
        -- para baixo / "floor"), depois dividido por 10 para manter a
        -- escala 0–1 usada no resto do app (nota_final segue como média).
        -- ══════════════════════════════════════════════════════

        -- Propriedades Ativas: 30=10, 29=9, 28=8, 27=7, 26=6, ≤25=5
        (CASE WHEN FLOOR(t.propriedades_ativas) >= 25
              THEN LEAST(10, FLOOR(t.propriedades_ativas) - 20)
              ELSE GREATEST(0, FLOOR(t.propriedades_ativas) * 0.2) END) / 10.0 AS n_prop_ativas,

        -- Total de Visitas: 30=10, 29=9, 28=8, 27=7, 26=6, ≤25=5
        (CASE WHEN FLOOR(t.total_visitas_presenciais) >= 25
              THEN LEAST(10, FLOOR(t.total_visitas_presenciais) - 20)
              ELSE GREATEST(0, FLOOR(t.total_visitas_presenciais) * 0.2) END) / 10.0 AS n_total_visitas,

        -- Total de Orientações: faixas fixas com larguras diferentes
        (CASE
            WHEN t.total_orientacoes_geral >= 220 THEN 10
            WHEN t.total_orientacoes_geral >= 200 THEN 9
            WHEN t.total_orientacoes_geral >= 180 THEN 8
            WHEN t.total_orientacoes_geral >= 170 THEN 7
            WHEN t.total_orientacoes_geral >= 165 THEN 6
            ELSE 5.0 * GREATEST(0, t.total_orientacoes_geral) / 164.0
        END) / 10.0 AS n_ori_geral,

        -- Visitas Válidas (%): 100%=10, 90-99%=9, 80-89%=8, 70-79%=7 ... piso 5
        LEAST(10, GREATEST(0, (t.taxa_validade * 100) / 10)) / 10.0 AS n_taxa_validade,

        -- Orientações Concluídas (%): mesma regra de faixa por dezena
        LEAST(10, GREATEST(0, (t.taxa_ori_concluidas * 100) / 10)) / 10.0 AS n_taxa_ori_concluidas,

        -- Propriedades Inativas (invertido): 0=10, 1=9, 2=8, 3=7, 4=6, ≥5=5
        LEAST(10, GREATEST(0, 10 - FLOOR(t.propriedades_inativas))) / 10.0 AS n_prop_inativas,

        -- Repetição de Projeto: binário — 0 repetições=10, 1 ou mais=5
        (CASE WHEN t.qtd_multiplos_projetos = 0 THEN 10 ELSE 5 END) / 10.0 AS n_multi_projetos

    FROM TaxasTodos t
    LEFT JOIN UltimoSupervisorAtualPorTecnico    sa  ON t.tecnico_responsavel = sa.tecnico_responsavel
{_join_tvm}
    LEFT JOIN UltimoSupervisorAnteriorPorTecnico san ON t.tecnico_responsavel = san.tecnico_responsavel
    LEFT JOIN UltimoProjetoPorTecnico            pr  ON t.tecnico_responsavel = pr.tecnico_responsavel
    LEFT JOIN UltimaAtividadePorTecnico          at  ON t.tecnico_responsavel = at.tecnico_responsavel
),

-- Técnico sem nenhuma visita no período (veio da lista da avaliação): nota 0.
Normalizado AS (
    SELECT
        tecnico_responsavel,
        ultimo_supervisor,
        ultimo_supervisor_anterior,
        ultimo_projeto,
        ultima_atividade,
        propriedades_ativas,
        propriedades_inativas,
        total_de_visitas,
        total_visitas_presenciais,
        total_visitas_validas,
        total_orientacoes_geral,
        total_orientacoes_concluidas,
        qtd_multiplos_projetos,
        pct_visitas_validas,
        pct_ori_concluidas,
        CASE WHEN total_de_visitas = 0 THEN 0 ELSE n_prop_ativas END AS n_prop_ativas,
        CASE WHEN total_de_visitas = 0 THEN 0 ELSE n_total_visitas END AS n_total_visitas,
        CASE WHEN total_de_visitas = 0 THEN 0 ELSE n_ori_geral END AS n_ori_geral,
        CASE WHEN total_de_visitas = 0 THEN 0 ELSE n_taxa_validade END AS n_taxa_validade,
        CASE WHEN total_de_visitas = 0 THEN 0 ELSE n_taxa_ori_concluidas END AS n_taxa_ori_concluidas,
        CASE WHEN total_de_visitas = 0 THEN 0 ELSE n_prop_inativas END AS n_prop_inativas,
        CASE WHEN total_de_visitas = 0 THEN 0 ELSE n_multi_projetos END AS n_multi_projetos
    FROM NormalizadoBase{_filtro_saiu}
)
SELECT
    tecnico_responsavel,
    ultimo_supervisor,
    ultimo_supervisor_anterior,
    ultimo_projeto,
    ultima_atividade,
    propriedades_ativas,
    propriedades_inativas,
    total_de_visitas,
    total_visitas_presenciais,
    total_visitas_validas,
    total_orientacoes_geral,
    total_orientacoes_concluidas,
    qtd_multiplos_projetos,
    pct_visitas_validas,
    pct_ori_concluidas,
    ROUND(CAST(n_prop_ativas         AS NUMERIC), 4) AS n_prop_ativas,
    ROUND(CAST(n_total_visitas       AS NUMERIC), 4) AS n_total_visitas,
    ROUND(CAST(n_ori_geral           AS NUMERIC), 4) AS n_ori_geral,
    ROUND(CAST(n_taxa_validade       AS NUMERIC), 4) AS n_taxa_validade,
    ROUND(CAST(n_taxa_ori_concluidas AS NUMERIC), 4) AS n_taxa_ori_concluidas,
    ROUND(CAST(n_prop_inativas       AS NUMERIC), 4) AS n_prop_inativas,
    ROUND(CAST(n_multi_projetos      AS NUMERIC), 4) AS n_multi_projetos,
    ROUND(CAST(
        (COALESCE(n_prop_ativas,0)+COALESCE(n_total_visitas,0)+COALESCE(n_ori_geral,0)+
         COALESCE(n_taxa_validade,0)+COALESCE(n_taxa_ori_concluidas,0)+
         COALESCE(n_prop_inativas,0)+COALESCE(n_multi_projetos,0)) / 7.0
    AS NUMERIC), 4) AS nota_final,

    DENSE_RANK() OVER (
        PARTITION BY ultimo_supervisor
        ORDER BY (COALESCE(n_prop_ativas,0)+COALESCE(n_total_visitas,0)+COALESCE(n_ori_geral,0)+
                  COALESCE(n_taxa_validade,0)+COALESCE(n_taxa_ori_concluidas,0)+
                  COALESCE(n_prop_inativas,0)+COALESCE(n_multi_projetos,0)) / 7.0 DESC
    ) AS pos,

    DENSE_RANK() OVER (
        PARTITION BY ultimo_projeto
        ORDER BY (COALESCE(n_prop_ativas,0)+COALESCE(n_total_visitas,0)+COALESCE(n_ori_geral,0)+
                  COALESCE(n_taxa_validade,0)+COALESCE(n_taxa_ori_concluidas,0)+
                  COALESCE(n_prop_inativas,0)+COALESCE(n_multi_projetos,0)) DESC
    ) AS pos_projeto,

    DENSE_RANK() OVER (
        PARTITION BY ultima_atividade
        ORDER BY (COALESCE(n_prop_ativas,0)+COALESCE(n_total_visitas,0)+COALESCE(n_ori_geral,0)+
                  COALESCE(n_taxa_validade,0)+COALESCE(n_taxa_ori_concluidas,0)+
                  COALESCE(n_prop_inativas,0)+COALESCE(n_multi_projetos,0)) DESC
    ) AS pos_atividade,

    DENSE_RANK() OVER (
        PARTITION BY ultimo_supervisor_anterior
        ORDER BY (COALESCE(n_prop_ativas,0)+COALESCE(n_total_visitas,0)+COALESCE(n_ori_geral,0)+
                  COALESCE(n_taxa_validade,0)+COALESCE(n_taxa_ori_concluidas,0)+
                  COALESCE(n_prop_inativas,0)+COALESCE(n_multi_projetos,0)) / 7.0 DESC
    ) AS pos_sup_anterior

FROM Normalizado
ORDER BY ultimo_supervisor, pos;
    """
    try:
        with engine.connect() as conn:
            return pd.read_sql(text(query), conn)
    except Exception as e:
        st.error(f"❌ Erro ao buscar dados: {e}")
        return pd.DataFrame()


@st.cache_data(ttl=600, show_spinner=False)
def buscar_avaliacoes_subjetivas(dt_inicio: str, dt_fim: str):
    """
    Busca a nota da avaliação subjetiva (lançada pelo supervisor no Sistema
    de Avaliação, tabela avaliacoes_tecnicos) para cada técnico, com a
    média dos meses de referência dentro do período selecionado no painel.
    Mesma base (painel_ateg) do restante do painel — não precisa de outra
    conexão. Se o técnico não tiver avaliação nesse período, ele
    simplesmente não aparece aqui (fica nulo depois do merge).
    """
    engine = get_engine()
    query = text("""
        SELECT
            tecnico AS tecnico_responsavel,
            ROUND(AVG(nota_final)::numeric, 2) AS avaliacao_subjetiva,
            COUNT(*) AS qtd_avaliacoes_subjetivas
        FROM public.avaliacoes_tecnicos
        WHERE mes_referencia BETWEEN :dt_inicio AND :dt_fim
        GROUP BY tecnico;
    """)
    try:
        with engine.connect() as conn:
            return pd.read_sql(query, conn, params={"dt_inicio": dt_inicio, "dt_fim": dt_fim})
    except Exception:
        # Se a tabela não existir nesta base (ex: ambiente sem o Sistema de
        # Avaliação), o painel continua funcionando normalmente, só sem a coluna.
        return pd.DataFrame(columns=["tecnico_responsavel", "avaliacao_subjetiva", "qtd_avaliacoes_subjetivas"])


import unicodedata
import re as _re


def _norm_nome(v):
    """Nome sem acento, maiúsculo e sem espaços repetidos (para comparar bases)."""
    s = unicodedata.normalize("NFKD", str(v if v is not None else ""))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return _re.sub(r"\s+", " ", s).strip().upper()


@st.cache_data(ttl=600, show_spinner=False)
def buscar_todas_avaliacoes():
    """Todas as avaliações lançadas (técnico, supervisor, mês) — usada só para explicar
    o MOTIVO de um técnico estar 'sem avaliação' no período."""
    try:
        with get_engine().connect() as conn:
            return pd.read_sql(text("SELECT tecnico, supervisor, mes_referencia FROM public.avaliacoes_tecnicos"), conn)
    except Exception:
        return pd.DataFrame(columns=["tecnico", "supervisor", "mes_referencia"])


@st.cache_data(ttl=600, show_spinner=False)
def buscar_vinculos_todos():
    try:
        with get_engine().connect() as conn:
            return pd.read_sql(text("SELECT tecnico, supervisor, data_inicio, data_desvinculacao, motivo_desvinculacao FROM public.vinculo_tecnico"), conn)
    except Exception:
        return pd.DataFrame(columns=["tecnico", "supervisor", "data_inicio", "data_desvinculacao", "motivo_desvinculacao"])


def motivo_vinculo(tecnico, dt_inicio, dt_fim):
    """Descredenciamento (técnico desativado) ou troca de supervisor perto do período — explica a falta de avaliação."""
    vv = buscar_vinculos_todos()
    if vv.empty:
        return ""
    vv = vv[vv["tecnico"].map(_norm_nome) == _norm_nome(tecnico)].copy()
    if vv.empty:
        return ""
    vv["_d"] = pd.to_datetime(vv["data_desvinculacao"], errors="coerce")
    vv["_i"] = pd.to_datetime(vv["data_inicio"], errors="coerce")
    di = pd.Timestamp(dt_inicio)
    fim_mes = (pd.Timestamp(dt_fim) + pd.offsets.MonthEnd(0))
    partes = []
    desat = vv[vv["motivo_desvinculacao"].astype(str).str.startswith("Técnico desativado") & vv["_d"].notna()]
    if not desat.empty:
        d = desat["_d"].max()
        partes.append(f"Técnico desativado/descredenciado em {d.strftime('%d/%m/%Y')}")
    troca = vv[vv["motivo_desvinculacao"].astype(str).str.startswith("Mudança de supervisor") & vv["_d"].notna()
               & (vv["_d"] >= di - pd.Timedelta(days=62)) & (vv["_d"] <= fim_mes + pd.Timedelta(days=31))]
    for _, r in troca.sort_values("_d").iterrows():
        novo_sup = vv[(vv["_i"] >= r["_d"] - pd.Timedelta(days=3)) & (vv["supervisor"] != r["supervisor"])]
        para = f" para {novo_sup.sort_values('_i').iloc[0]['supervisor']}" if not novo_sup.empty else ""
        partes.append(f"Trocou de supervisor em {r['_d'].strftime('%d/%m/%Y')} (de {r['supervisor']}{para})")
    return "; ".join(partes)


def motivo_sem_avaliacao(tecnico, supervisor, dt_inicio, dt_fim):
    """Explica em uma frase por que o técnico não tem nota de avaliação no período."""
    _vinc = motivo_vinculo(tecnico, dt_inicio, dt_fim)
    _base = _motivo_aval_base(tecnico, supervisor, dt_inicio, dt_fim)
    return (_vinc + " | " + _base) if _vinc else _base


def _motivo_aval_base(tecnico, supervisor, dt_inicio, dt_fim):
    ev = buscar_todas_avaliacoes()
    if ev.empty:
        return "Nenhuma avaliação encontrada na tabela de avaliações"
    ev = ev.copy()
    ev["_t"] = ev["tecnico"].map(_norm_nome)
    ev["_s"] = ev["supervisor"].map(_norm_nome)
    ev["_m"] = pd.to_datetime(ev["mes_referencia"], errors="coerce")
    di, dfim = pd.Timestamp(dt_inicio), pd.Timestamp(dt_fim)
    no_per = ev[(ev["_m"] >= di) & (ev["_m"] <= dfim)]
    do_tec = ev[ev["_t"] == _norm_nome(tecnico)]
    do_tec_per = do_tec[(do_tec["_m"] >= di) & (do_tec["_m"] <= dfim)]
    if not do_tec_per.empty:
        nomes = ", ".join(sorted(set(do_tec_per["tecnico"].astype(str))))
        return f"Tem avaliação, mas o nome está escrito diferente ({nomes}) — não casou com o nome das visitas"
    if not do_tec.empty:
        meses = ", ".join(sorted({m.strftime("%m/%Y") for m in do_tec["_m"].dropna()}))
        sups = ", ".join(sorted(set(do_tec["supervisor"].astype(str))))
        return f"Não foi avaliado neste período; só tem avaliação em {meses} (supervisor: {sups})"
    sup_per = no_per[no_per["_s"] == _norm_nome(supervisor)]
    if sup_per.empty:
        return "O supervisor não lançou nenhuma avaliação neste período"
    n = sup_per["_t"].nunique()
    return f"O supervisor avaliou {n} técnico(s) no período, mas não lançou avaliação para este técnico"


@st.cache_data(ttl=600, show_spinner=False)
def buscar_avaliados_periodo(dt_inicio: str, dt_fim: str):
    """
    Todos os técnicos AVALIADOS pelo supervisor no período (tabela
    avaliacoes_tecnicos), com a última visita registrada e, se houver, a data
    em que o técnico saiu (uma linha por avaliação/mês). Usada na aba "Avaliados sem visitas no mês".
    """
    _n = ("trim(regexp_replace(translate(upper({c}), "
          "'ÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ', 'AAAAAEEEEIIIIOOOOOUUUUC'), '\\s+', ' ', 'g'))")
    # Lento antes: uma subconsulta por avaliação varrendo a tabela de visitas inteira
    # (normalizando o nome em cada linha). Agora: UMA passada agrupada por nome.
    query = text(f"""
        WITH ult_raw AS (
            SELECT tecnico_responsavel AS t, MAX(dt_visita_original) AS ultima_visita
            FROM public.acompanhamento_mensal_visitas
            GROUP BY tecnico_responsavel
        ),
        ult AS (
            SELECT {_n.format(c='t')} AS k, MAX(ultima_visita) AS ultima_visita
            FROM ult_raw GROUP BY 1
        ),
        sai AS (
            SELECT {_n.format(c='tecnico')} AS k, MAX(data_desvinculacao) AS saiu_em
            FROM public.vinculo_tecnico
            WHERE motivo_desvinculacao LIKE 'Técnico desativado%'
            GROUP BY 1
        )
        SELECT a.supervisor,
               a.tecnico,
               a.mes_referencia,
               a.nota_final AS avaliacao,
               u.ultima_visita,
               sa.saiu_em
        FROM public.avaliacoes_tecnicos a
        LEFT JOIN ult u  ON u.k  = {_n.format(c='a.tecnico')}
        LEFT JOIN sai sa ON sa.k = {_n.format(c='a.tecnico')}
        WHERE a.mes_referencia BETWEEN :di AND :df
    """)
    engine = get_engine()
    with engine.connect() as conn:
        return pd.read_sql(query, conn, params={"di": dt_inicio, "df": dt_fim})


@st.cache_data(ttl=600, show_spinner=False)
def buscar_conflitos_propriedades():
    engine = get_engine()
    query = """
    WITH UltimoSupervisor AS (
        SELECT DISTINCT ON (tecnico_responsavel)
               tecnico_responsavel, supervisor_atual
        FROM public.acompanhamento_mensal_visitas
        ORDER BY tecnico_responsavel, dt_visita DESC
    ),
    ProjetosValidos AS (
        SELECT *
        FROM public.acompanhamento_mensal_visitas
        WHERE regexp_replace(
                  translate(upper(coalesce(projeto::text, '')), 'ÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ', 'AAAAAEEEEIIIIOOOOOUUUUC'),
                  '\\s+', ' ', 'g'
              ) NOT LIKE '%SERTAO EMPREENDEDOR%'
    )
    SELECT
        u.supervisor_atual,
        t.tecnico_responsavel,
        t.id_propriedade,
        t.imovel,
        t.cpf_produtor,
        string_agg(DISTINCT t.projeto::text, ', ') as projetos_vinculados,
        COUNT(DISTINCT t.projeto) as qtd_projetos
    FROM ProjetosValidos t
    JOIN UltimoSupervisor u ON t.tecnico_responsavel = u.tecnico_responsavel
    GROUP BY u.supervisor_atual,t.tecnico_responsavel,t.id_propriedade,t.imovel,t.cpf_produtor
    HAVING COUNT(DISTINCT t.projeto) > 1
    """
    with engine.connect() as conn:
        return pd.read_sql(text(query), conn)


# =====================================
# CONFIG
# =====================================
st.set_page_config(page_title="Ranking ATeG", page_icon="🏆", layout="wide", initial_sidebar_state="collapsed")

# ══════════════════════════════════════════════════════════
# TRAVA DE ACESSO — usa a MESMA tabela de login do Sistema de
# Avaliação de Técnicos (usuarios_supervisores), pra supervisor
# usar um único usuário/senha nos dois sistemas. Colunas:
# id, supervisor, login, senha_hash (bcrypt), tipo
# ('supervisor' ou 'coordenador'), precisa_trocar_senha,
# criado_em, atualizado_em.
# ══════════════════════════════════════════════════════════
import bcrypt

def _hash_senha(senha):
    return bcrypt.hashpw(senha.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def _verificar_senha(senha_digitada, senha_hash):
    return bcrypt.checkpw(senha_digitada.encode("utf-8"), senha_hash.encode("utf-8"))

def _buscar_usuario(login):
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(
            text("""
                SELECT id, supervisor, login, senha_hash, tipo, precisa_trocar_senha
                FROM usuarios_supervisores WHERE login = :login
            """),
            {"login": login},
        ).mappings().fetchone()
    return dict(row) if row else None

def _atualizar_senha(login, nova_senha):
    novo_hash = _hash_senha(nova_senha)
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            text("""
                UPDATE usuarios_supervisores
                SET senha_hash = :novo_hash, precisa_trocar_senha = FALSE, atualizado_em = NOW()
                WHERE login = :login
            """),
            {"novo_hash": novo_hash, "login": login},
        )

_AUTH_STYLE = """<style>
@import url('https://fonts.googleapis.com/css2?family=Sora:wght@600;700&family=Manrope:wght@400;600;700&display=swap');
html, body, [data-testid="stAppViewContainer"]{ background:#f5f7f4; }
html, body, [class*="css"], .stApp, button, input{ font-family:'Manrope',system-ui,sans-serif !important; }
header[data-testid="stHeader"], div[data-testid="stToolbar"], #MainMenu, footer{ display:none !important; }
.auth-hero{ max-width:420px; margin:11vh auto 6px; text-align:center; }
.auth-mark{ width:58px; height:58px; margin:0 auto 16px; display:flex; align-items:center; justify-content:center;
  font-size:1.7rem; border-radius:18px; color:#fff; background:linear-gradient(135deg,#14532d,#2f7d4f);
  box-shadow:0 10px 24px -12px rgba(20,83,45,.7); }
.auth-hero h2{ margin:0; font-size:1.5rem; font-weight:700; color:#14261a; font-family:'Sora',sans-serif !important; }
.auth-hero p{ margin:8px 0 20px; font-size:.84rem; color:#7d8f83; }
div[data-testid="stTextInput"] label{ font-size:.63rem !important; font-weight:700 !important; text-transform:uppercase !important; letter-spacing:.1em !important; color:#7d8f83 !important; }
div[data-testid="stTextInput"] input{ border:1px solid #e3ebe2 !important; border-radius:10px !important; background:#fff !important; font-weight:600 !important; }
div[data-testid="stTextInput"] input:focus{ border-color:#2f7d4f !important; box-shadow:0 0 0 3px rgba(47,125,79,.15) !important; }
.stButton button{ background:#14532d !important; color:#fff !important; border:1px solid #14532d !important; border-radius:10px !important; font-weight:600 !important; }
.stButton button:hover{ background:#2f7d4f !important; border-color:#2f7d4f !important; }
</style>"""

def _logo_instituicao_base64():
    """Logo da instituição (arquivo logo_instituicao.png ao lado do app.py), em base64."""
    import base64
    try:
        caminho = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo_instituicao.png")
        with open(caminho, "rb") as f:
            return base64.b64encode(f.read()).decode()
    except Exception:
        return ""


_LOGIN_STYLE = """<style>
.login-head{ background:linear-gradient(160deg,#0f4c2e 0%,#14532d 55%,#1d6b3d 100%); border-radius:16px 16px 0 0;
  padding:16px 20px 14px; text-align:center; max-width:560px; margin:0 auto; }
.login-head .logo-box{ background:#fff; display:inline-block; border-radius:10px; padding:6px 12px; margin-bottom:10px; }
.login-head .logo-box img{ height:34px; width:auto; display:block; }
.login-head h1{ margin:0; line-height:1.2; color:#fff; font-size:1.3rem; font-weight:700; font-family:'Sora',sans-serif !important; }
.login-head p{ margin:2px 0 0; line-height:1.2; color:#cfe3d5; font-size:.78rem; }
.block-container{ padding-top:1.2rem !important; }
.st-key-login_card{ background:#fff; border-radius:0 0 16px 16px; padding:18px 28px 26px; max-width:560px; margin:0 auto;
  border:1px solid #e3ebe2; border-top:none; box-shadow:0 14px 30px -22px rgba(20,38,26,.5); }
.login-bemvindo{ font-size:1.05rem; font-weight:700; color:#14261a; margin:0; }
.login-sub{ font-size:.8rem; color:#6b7d71; margin:2px 0 8px; }
.login-seguro-topo{ font-size:.74rem; color:#2f7d4f; font-weight:600; margin:0 0 10px; }
</style>"""


def _tela_login():
    # Toda a tela de login fica dentro de um único espaço: ao entrar, ele é apagado na hora,
    # senão o quadro de login fica "fantasma" na tela enquanto o ranking carrega.
    _tela = st.empty()
    with _tela.container():
        _conteudo_login(_tela)
    st.stop()


def _conteudo_login(_tela):
    st.markdown(_AUTH_STYLE, unsafe_allow_html=True)
    st.markdown(_LOGIN_STYLE, unsafe_allow_html=True)

    _logo = _logo_instituicao_base64()
    _logo_html = (
        f'<div class="logo-box"><img src="data:image/png;base64,{_logo}" alt="FAEC / SENAR Ceará"></div>'
        if _logo else ""
    )

    col1, col2, col3 = st.columns([1, 1.7, 1])
    with col2:
        st.markdown(f"""
        <div class="login-head">
            {_logo_html}
            <h1>🏆 Ranking ATeG</h1>
            <p>Desempenho, evolução e resultados</p>
        </div>
        """, unsafe_allow_html=True)

        with st.container(key="login_card"):
            st.markdown("""
            <p class="login-bemvindo">Bem-vindo!</p>
            <p class="login-sub">Entre com suas credenciais para acessar o ranking.</p>
            <p class="login-seguro-topo">🔒 Acesso seguro e restrito</p>
            """, unsafe_allow_html=True)
            login_digitado = st.text_input("Usuário", key="campo_usuario", placeholder="Digite seu usuário")
            senha_digitada = st.text_input("Senha", type="password", key="campo_senha", placeholder="Digite sua senha")
            entrar = st.button("Entrar no sistema  →", use_container_width=True)

        if entrar:
            try:
                dados_usuario = _buscar_usuario(login_digitado.strip().lower())
            except Exception as e:
                st.error(f"Não foi possível checar o login agora: {e}")
                st.stop()

            senha_ok = dados_usuario and _verificar_senha(senha_digitada, dados_usuario["senha_hash"])
            if senha_ok:
                st.session_state["autenticado"] = True
                st.session_state["usuario_logado"] = dados_usuario["login"]
                st.session_state["admin"] = dados_usuario["tipo"] == "coordenador"
                st.session_state["supervisor_logado"] = dados_usuario["supervisor"]
                st.session_state["precisa_trocar_senha"] = bool(dados_usuario["precisa_trocar_senha"])
                _tela.empty()  # tira o login da tela antes de carregar o ranking
                st.rerun()
            else:
                st.error("Usuário ou senha incorretos.")

def _tela_trocar_senha(obrigatoria=True):
    st.markdown(_AUTH_STYLE, unsafe_allow_html=True)
    st.markdown("""
    <div class="auth-hero">
        <div class="auth-mark">🔑</div>
        <h2>Trocar senha</h2>
        <p>Defina uma senha nova para continuar.</p>
    </div>
    """, unsafe_allow_html=True)
    if obrigatoria:
        st.info("Este é seu primeiro acesso (ou a senha foi resetada) — defina uma senha nova antes de continuar.")

    col1, col2, col3 = st.columns([1, 1.4, 1])
    with col2:
        nova_senha = st.text_input("Nova senha", type="password", key="campo_nova_senha")
        confirmar_senha = st.text_input("Confirme a nova senha", type="password", key="campo_confirma_senha")
        if st.button("Salvar nova senha", use_container_width=True):
            if len(nova_senha) < 6:
                st.error("A senha precisa ter pelo menos 6 caracteres.")
            elif nova_senha != confirmar_senha:
                st.error("As senhas digitadas não conferem.")
            elif nova_senha == "123456":
                st.error("Escolha uma senha diferente da senha padrão.")
            else:
                _atualizar_senha(st.session_state["usuario_logado"], nova_senha)
                st.session_state["precisa_trocar_senha"] = False
                st.success("Senha alterada com sucesso!")
                st.rerun()
        if not obrigatoria and st.button("Cancelar", use_container_width=True):
            st.session_state["mostrar_troca_senha"] = False
            st.rerun()
    st.stop()

def _checar_login():
    if not st.session_state.get("autenticado"):
        _tela_login()
    if st.session_state.get("precisa_trocar_senha"):
        _tela_trocar_senha(obrigatoria=True)
    if st.session_state.get("mostrar_troca_senha"):
        _tela_trocar_senha(obrigatoria=False)

_checar_login()

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Sora:wght@500;600;700&family=Manrope:wght@400;500;600;700&display=swap');

/* Durante um carregamento demorado, esconde os restos da tela anterior (ex.: login
   desbotado). Cargas rápidas (< ~1s) não piscam. */
@keyframes ghostfade { to { opacity: 0; } }
[data-stale="true"] { animation: ghostfade .25s ease 1s forwards; }

/* Tela de carregamento */
.carregando{ display:flex; align-items:center; gap:16px; background:#fff; border:1px solid #e3ebe2;
  border-left:4px solid #2f7d4f; border-radius:14px; padding:18px 22px; margin:18px 0;
  box-shadow:0 4px 18px rgba(20,83,45,.08); }
.carregando .spin{ width:26px; height:26px; border:3px solid #dbe8dd; border-top-color:#14532d;
  border-radius:50%; animation:girar .8s linear infinite; flex-shrink:0; }
.carregando b{ color:#14261a; font-size:.95rem; }
.carregando span.sub{ display:block; color:#7d8f83; font-size:.78rem; margin-top:2px; }
@keyframes girar { to { transform: rotate(360deg); } }

/* ═══════════ VERDE AGRO — design tokens ═══════════ */
:root{
  --bg:#f5f7f4; --surface:#ffffff; --surface-2:#eef2ec; --line:#e3ebe2;
  --ink:#14261a; --ink-2:#4c5f51; --ink-3:#7d8f83;
  --brand:#2f7d4f; --brand-dark:#14532d; --brand-soft:#e6f0e8; --brand-tint:#cfe3d5;
  --gold:#b98a2f; --danger:#b4462f; --amber:#c98a1e;
  --shadow-sm:0 1px 2px rgba(20,38,26,.06);
  --shadow-md:0 4px 14px -6px rgba(20,38,26,.16), 0 1px 2px rgba(20,38,26,.05);
  --r:12px;
}

html, body, [data-testid="stAppViewContainer"] { background: var(--bg); }
html, body, [class*="css"], .stApp, button, input, select, textarea {
  font-family:'Manrope','Segoe UI',system-ui,sans-serif !important;
  -webkit-font-smoothing:antialiased;
}
h1,h2,h3,h4,.page-header h1,.metric-card .value,.rank-score{
  font-family:'Sora','Manrope',system-ui,sans-serif !important;
  letter-spacing:-0.015em;
}
[data-testid="stAppViewContainer"] > .main > .block-container { max-width: 1240px; padding: 0 1.75rem 2.5rem; margin-top:0 !important; padding-top:0 !important; }
[data-testid="stAppViewContainer"] { padding-top: 0 !important; margin-top: 0 !important; }
.main { padding-top: 0 !important; margin-top: 0 !important; }
.main .block-container { padding-top: 0 !important; margin-top: 0 !important; }
section[data-testid="stMain"] > div { padding-top: 0 !important; }
header[data-testid="stHeader"] { display: none !important; height: 0 !important; }
div[data-testid="stDecoration"], div[data-testid="stToolbar"], div[data-testid="stStatusWidget"], #MainMenu, footer { display:none !important; }
.stApp { margin-top: 0 !important; padding-top: 0 !important; }

/* ═══════════ HEADER ═══════════ */
.page-header{
  position:relative; overflow:hidden;
  background:linear-gradient(120deg,#0f3d24 0%,#1d5c37 48%,#2f7d4f 100%);
  color:#fff; padding:22px 26px; margin:0 -1.75rem 18px; border-radius:0;
  display:flex; align-items:center; justify-content:space-between; gap:20px;
  box-shadow:0 8px 24px -14px rgba(20,83,45,.55);
}
.page-header::after{
  content:""; position:absolute; inset:0; pointer-events:none;
  background:
    radial-gradient(520px 180px at 88% -40%, rgba(255,255,255,.20), transparent 70%),
    repeating-linear-gradient(90deg, rgba(255,255,255,.05) 0 1px, transparent 1px 34px);
}
.page-header > *{ position:relative; z-index:1; }
.sessao-chips{ display:flex; flex-wrap:wrap; gap:8px; margin:4px 0 12px; }
.sessao-chips .chip{ display:inline-flex; align-items:center; gap:6px; font-size:.76rem; font-weight:600; color:#14532d;
  background:#e8f1ea; border:1px solid #d3e3d7; border-radius:999px; padding:5px 12px; }
.sessao-chips .chip.suave{ color:#4c5f51; background:#f1f4f0; border-color:#e3ebe2; font-weight:500; }
.page-header h1{ margin:0; font-size:1.45rem; font-weight:700; }
.page-header p{ margin:6px 0 0; font-size:.78rem; line-height:1.45; color:rgba(255,255,255,.78); max-width:74ch; }
.badge{
  background:rgba(255,255,255,.14); border:1px solid rgba(255,255,255,.28);
  padding:6px 13px; border-radius:999px; font-size:.68rem; font-weight:600;
  letter-spacing:.06em; text-transform:uppercase; white-space:nowrap; backdrop-filter:blur(4px);
}

/* ═══════════ MÉTRICAS ═══════════ */
.metric-strip{ display:grid; grid-template-columns:repeat(5,1fr); gap:12px; margin-bottom:18px; }
.metric-card{
  position:relative; background:var(--surface); border:1px solid var(--line);
  border-radius:var(--r); padding:14px 16px 15px; box-shadow:var(--shadow-sm);
  border-top:none; overflow:hidden; transition:box-shadow .2s ease, transform .2s ease;
}
.metric-card::before{ content:""; position:absolute; left:0; top:0; bottom:0; width:3px; background:var(--brand); }
.metric-card:hover{ box-shadow:var(--shadow-md); transform:translateY(-1px); }
.metric-card.green::before  { background:var(--brand); }
.metric-card.red::before    { background:var(--danger); }
.metric-card.yellow::before { background:var(--amber); }
.metric-card.purple::before { background:#5d7f46; }
.metric-card .label{ font-size:.63rem; font-weight:600; color:var(--ink-3); margin-bottom:6px; text-transform:uppercase; letter-spacing:.09em; }
.metric-card .value{ font-size:1.6rem; font-weight:700; color:var(--ink); line-height:1; font-variant-numeric:tabular-nums; }

/* ═══════════ TÍTULOS DE SEÇÃO ═══════════ */
.section-title{
  display:flex; align-items:center; gap:9px;
  font-size:.7rem; font-weight:700; text-transform:uppercase; letter-spacing:.12em;
  color:var(--brand-dark); margin:14px 0 10px;
}
.section-title::after{ content:""; flex:1; height:1px; background:linear-gradient(90deg,var(--line),transparent); }

/* ═══════════ RANKING ═══════════ */
.rank-row{
  background:var(--surface); border:1px solid var(--line); border-left:3px solid var(--line);
  border-radius:10px; padding:11px 14px; margin-bottom:7px;
  box-shadow:var(--shadow-sm); display:flex; align-items:center; gap:12px;
  transition:box-shadow .18s ease, border-color .18s ease;
}
.rank-row:hover{ box-shadow:var(--shadow-md); border-left-color:var(--brand); }
.rank-row.gold  { border-left-color:var(--gold);  background:linear-gradient(90deg,#fbf6e9,var(--surface) 55%); }
.rank-row.silver{ border-left-color:#9aa79d;      background:linear-gradient(90deg,#f2f5f1,var(--surface) 55%); }
.rank-row.bronze{ border-left-color:#a4693a;      background:linear-gradient(90deg,#f8efe6,var(--surface) 55%); }
.rank-pos  { font-size:.95rem; font-weight:700; width:38px; text-align:center; flex-shrink:0; color:var(--ink-2); font-variant-numeric:tabular-nums; }
.rank-name { flex:1; font-size:.87rem; font-weight:600; color:var(--ink); }
.rank-score{ font-size:1.05rem; font-weight:700; color:var(--brand-dark); flex-shrink:0; font-variant-numeric:tabular-nums; }
.rank-bar  { flex-shrink:0; width:80px; background:var(--surface-2); border-radius:999px; height:6px; overflow:hidden; }
.rank-bar-fill{ height:100%; border-radius:999px; background:linear-gradient(90deg,var(--brand-dark),var(--brand)); }

/* ═══════════ DETALHES ═══════════ */
.detail-grid{ display:grid; grid-template-columns:repeat(auto-fill,minmax(158px,1fr)); gap:9px; margin:10px 0; }
.detail-cell{
  background:var(--surface); border:1px solid var(--line); border-left:3px solid var(--line);
  border-radius:9px; padding:10px 12px; box-shadow:var(--shadow-sm);
}
.detail-cell.pos{ border-left-color:var(--brand); }
.detail-cell.neg{ border-left-color:var(--danger); }
.detail-cell.pen{ border-left-color:var(--amber); }
.detail-cell.tot{ border-left-color:var(--brand-dark); background:var(--brand-soft); }
.detail-cell .d-label{ font-size:.63rem; font-weight:600; color:var(--ink-3); text-transform:uppercase; letter-spacing:.06em; margin-bottom:4px; }
.detail-cell .d-qty  { font-size:1.05rem; font-weight:700; color:var(--ink); font-variant-numeric:tabular-nums; }
.detail-cell .d-pts  { font-size:.66rem; color:var(--ink-2); margin-top:1px; }
.score-bar-wrap{ margin-top:6px; background:var(--surface-2); border-radius:999px; height:5px; overflow:hidden; }
.score-bar-fill{ height:100%; border-radius:999px; }

/* ═══════════ CONTROLES ═══════════ */
div[data-testid="stSelectbox"] label, div[data-testid="stTextInput"] label{
  font-size:.63rem !important; font-weight:700 !important; text-transform:uppercase !important;
  letter-spacing:.1em !important; color:var(--ink-2) !important;
}
div[data-testid="stSelectbox"] > div > div, div[data-testid="stTextInput"] input{
  border:1px solid var(--line) !important; border-radius:10px !important;
  background:var(--surface) !important; font-weight:600 !important; font-size:.88rem !important;
  color:var(--ink) !important; box-shadow:var(--shadow-sm) !important;
  transition:border-color .16s ease, box-shadow .16s ease !important;
}
div[data-testid="stSelectbox"] > div > div:focus-within, div[data-testid="stTextInput"] input:focus{
  border-color:var(--brand) !important; box-shadow:0 0 0 3px rgba(47,125,79,.15) !important;
}
.stButton button, div[data-testid="stBaseButton-secondary"] button{
  background:var(--brand-dark) !important; color:#fff !important; border:1px solid var(--brand-dark) !important;
  border-radius:10px !important; font-weight:600 !important; font-size:.82rem !important;
  padding:.5rem 1rem !important; box-shadow:var(--shadow-sm) !important; transition:all .16s ease !important;
}
.stButton button:hover, div[data-testid="stBaseButton-secondary"] button:hover{
  background:var(--brand) !important; border-color:var(--brand) !important;
  transform:translateY(-1px); box-shadow:var(--shadow-md) !important;
}
div[data-testid="stDownloadButton"] button{
  background:var(--surface) !important; color:var(--brand-dark) !important;
  border:1px solid var(--brand-tint) !important;
}
div[data-testid="stDownloadButton"] button:hover{ background:var(--brand-soft) !important; }

/* Botões secundários (não são a ação principal da tela) — mais discretos */
div.st-key-btn_atualizar button{
  background:transparent !important; color:var(--ink-2) !important;
  border:1px solid var(--line) !important; font-weight:500 !important;
  font-size:.74rem !important; padding:.3rem .7rem !important; min-height:30px !important;
  box-shadow:none !important;
}
div.st-key-btn_atualizar button:hover{
  background:var(--surface-2) !important; border-color:var(--brand) !important;
  color:var(--brand-dark) !important; transform:none !important; box-shadow:none !important;
}
div.st-key-btn_sair button{
  background:var(--brand-soft) !important; color:var(--brand-dark) !important;
  border:1px solid var(--brand-tint) !important; font-weight:600 !important;
  font-size:.74rem !important; padding:.3rem .7rem !important; min-height:30px !important;
  box-shadow:none !important;
}
div.st-key-btn_sair button:hover{
  background:var(--brand-tint) !important; border-color:var(--brand) !important;
  color:var(--brand-dark) !important; transform:none !important; box-shadow:none !important;
}

.cap-aviso{
  background:#fdf7e7; border:1px solid #ecd9a4; border-left:3px solid var(--amber);
  border-radius:10px; padding:10px 14px; font-size:.76rem; color:#7a5711; margin-bottom:10px;
}

/* ═══════════ ABAS ═══════════ */
div[data-testid="stTabs"] div[role="tablist"]{
  gap:4px; background:var(--surface-2); border:1px solid var(--line);
  padding:5px; border-radius:12px; display:inline-flex !important;
}
div[data-testid="stTabs"] > div:first-child{ border-bottom:none !important; margin-bottom:16px !important; }
button[data-baseweb="tab"]{
  font-size:.8rem !important; font-weight:600 !important; padding:8px 18px !important;
  border-radius:9px !important; color:var(--ink-2) !important; background:transparent !important;
  border:none !important; margin:0 !important; transition:all .18s ease !important;
}
button[data-baseweb="tab"]:hover{ background:rgba(47,125,79,.10) !important; color:var(--brand-dark) !important; }
button[data-baseweb="tab"][aria-selected="true"]{
  background:var(--surface) !important; color:var(--brand-dark) !important;
  box-shadow:var(--shadow-sm), inset 0 -2px 0 var(--brand) !important;
}
div[data-baseweb="tab-highlight"], div[data-baseweb="tab-border"]{ display:none !important; }
div[role="tabpanel"]{ padding-top:4px !important; }

/* ═══════════ TABELAS / EXPANDERS / DIVISORES ═══════════ */
div[data-testid="stDataFrame"]{ border:1px solid var(--line); border-radius:var(--r); overflow:hidden; box-shadow:var(--shadow-sm); }
.stExpander{ margin-bottom:8px !important; }
details, div[data-testid="stExpander"] > details{
  background:var(--surface) !important; border:1px solid var(--line) !important;
  border-radius:var(--r) !important; box-shadow:var(--shadow-sm) !important;
}
div[data-testid="stExpander"] summary{ font-weight:600 !important; font-size:.84rem !important; color:var(--ink) !important; }
hr{ margin:16px 0 !important; border:none !important; border-top:1px solid var(--line) !important; }
div[data-testid="stCaptionContainer"] p{ color:var(--ink-3) !important; font-size:.76rem !important; }
::selection{ background:var(--brand-tint); color:var(--brand-dark); }
::-webkit-scrollbar{ width:10px; height:10px; }
::-webkit-scrollbar-thumb{ background:#c6d3c7; border-radius:999px; border:2px solid var(--bg); }
::-webkit-scrollbar-thumb:hover{ background:#a9bcac; }

/* ═══════════ DENSIDADE COMPACTA ═══════════ */
[data-testid="stAppViewContainer"] > .main > .block-container{ padding-bottom:1.25rem !important; }
div[data-testid="stVerticalBlock"]{ gap:.4rem !important; }
div[data-testid="stHorizontalBlock"]{ gap:.55rem !important; }
div[data-testid="stElementContainer"]{ margin-bottom:0 !important; }
div[data-testid="stWidgetLabel"]{ margin-bottom:1px !important; }
div[data-testid="stWidgetLabel"] p{ margin-bottom:0 !important; line-height:1.1 !important; }
div[data-testid="stSelectbox"] label, div[data-testid="stTextInput"] label{ margin-bottom:1px !important; }
div[data-testid="stSelectbox"] > div > div{ min-height:34px !important; }
div[data-testid="stSelectbox"] div[data-baseweb="select"] > div{ padding-top:1px !important; padding-bottom:1px !important; }
div[data-testid="stTextInput"] input{ padding:.34rem .6rem !important; }
.stButton button, div[data-testid="stBaseButton-secondary"] button,
div[data-testid="stDownloadButton"] button{ padding:.36rem .85rem !important; min-height:34px !important; }
div[data-testid="stMetric"]{ padding:.25rem 0 !important; }
.cap-aviso{ padding:7px 12px !important; margin:2px 0 6px !important; font-size:.72rem !important; }
.page-header{ padding:14px 22px !important; margin-bottom:10px !important; }
.page-header h1{ font-size:1.25rem !important; }
.page-header p{ margin-top:3px !important; font-size:.74rem !important; }
.metric-strip{ gap:9px !important; margin-bottom:10px !important; }
.metric-card{ padding:10px 12px 11px !important; }
.section-title{ margin:9px 0 6px !important; }
.rank-row{ padding:8px 12px !important; margin-bottom:5px !important; }
.detail-grid{ gap:7px !important; margin:6px 0 !important; }
.detail-cell{ padding:8px 10px !important; }
div[data-testid="stTabs"] > div:first-child{ margin-bottom:9px !important; }
button[data-baseweb="tab"]{ padding:6px 14px !important; }
div[role="tabpanel"]{ padding-top:0 !important; }
.stExpander{ margin-bottom:5px !important; }
hr{ margin:9px 0 !important; }
div[data-testid="stCaptionContainer"] p{ margin-bottom:0 !important; }

/* ═══════════ LOGIN ═══════════ */
.auth-hero{ max-width:420px; margin:11vh auto 6px; text-align:center; }
.auth-mark{
  width:58px; height:58px; margin:0 auto 16px; display:flex; align-items:center; justify-content:center;
  font-size:1.7rem; border-radius:18px; color:#fff;
  background:linear-gradient(135deg,#14532d,#2f7d4f);
  box-shadow:0 10px 24px -12px rgba(20,83,45,.7);
}
.auth-hero h2{ margin:0; font-size:1.5rem; font-weight:700; color:#14261a; }
.auth-hero p{ margin:8px 0 20px; font-size:.84rem; color:#7d8f83; }

@media (max-width:1100px){
  .metric-strip{ grid-template-columns:repeat(2,1fr); }
  .page-header{ flex-direction:column; align-items:flex-start; }
}
</style>
""", unsafe_allow_html=True)

import calendar
from datetime import date

st.markdown("""
<div class="page-header">
    <div>
        <h1>🏆 Ranking de Performance ATeG</h1>
        <p>Notas de 0 a 10 por faixa em 7 indicadores objetivos, mais a avaliação do supervisor, todos com o mesmo peso · máx. 30 visitas por técnico por mês</p>
    </div>
    <span class="badge">Nota 0 a 100%</span>
</div>
""", unsafe_allow_html=True)

col_user, col_logout = st.columns([5, 1])
with col_user:
    _rotulo_sessao = "Administrador (vê todos os supervisores)" if st.session_state.get("admin") else f"Supervisor: {st.session_state.get('supervisor_logado')}"
    _usa, _qtd, _banco = fonte_do_supervisor()
    _chips = f'<span class="chip">👤 {_rotulo_sessao}</span>'
    if _usa and _qtd > 0:
        _chips += f'<span class="chip suave">🧭 Supervisor pela planilha do Relatório Mensal · {_qtd:,} relatórios</span>'.replace(",", ".")
    st.markdown(f'<div class="sessao-chips">{_chips}</div>', unsafe_allow_html=True)
    if not (_usa and _qtd > 0):
        st.warning(
            f"Supervisor ainda vindo da API: a tabela supervisor_tecnico_periodo "
            f"não foi encontrada (ou está vazia) no banco '{_banco}'."
        )
with col_logout:
    if st.button("Sair", use_container_width=True, key="btn_sair"):
        for _k in ("autenticado", "usuario_logado", "admin", "supervisor_logado", "precisa_trocar_senha", "mostrar_troca_senha"):
            st.session_state.pop(_k, None)
        st.rerun()

pagina = st.selectbox("📋 Página", ["Ranking Técnicos", "Ranking de Supervisores", "Repeticao Projetos"])

if pagina == "Gestão de Propriedades Multi-Projeto":
    df_conf = buscar_conflitos_propriedades()
    c1, c2 = st.columns(2)
    with c1:
        sup_lista = ["Todos"] + sorted(df_conf["supervisor_atual"].dropna().astype(str).unique().tolist())
        sup_sel = st.selectbox("Filtrar por Supervisor", sup_lista)
    with c2:
        if sup_sel != "Todos":
            tec_lista = ["Todos"] + sorted(df_conf[df_conf["supervisor_atual"] == sup_sel]["tecnico_responsavel"].dropna().astype(str).unique().tolist())
        else:
            tec_lista = ["Todos"] + sorted(df_conf["tecnico_responsavel"].dropna().astype(str).unique().tolist())
        tec_sel = st.selectbox("Filtrar por Técnico", tec_lista)
    if sup_sel != "Todos":
        df_conf = df_conf[df_conf["supervisor_atual"] == sup_sel]
    if tec_sel != "Todos":
        df_conf = df_conf[df_conf["tecnico_responsavel"] == tec_sel]
    st.markdown(f"""
    <div class="metric-strip">
        <div class="metric-card green">
            <div class="label">Propriedades em Conflito</div>
            <div class="value">{len(df_conf)}</div>
        </div>
    </div>
    """, unsafe_allow_html=True)
    st.dataframe(df_conf, use_container_width=True, hide_index=True)
    st.stop()


# ── FILTROS DE PERÍODO ──────────────────────────────────────────────────────
MESES = {1:"Janeiro",2:"Fevereiro",3:"Março",4:"Abril",5:"Maio",6:"Junho",
         7:"Julho",8:"Agosto",9:"Setembro",10:"Outubro",11:"Novembro",12:"Dezembro"}

hoje = date.today()

# Mês/ano anterior (mês passado) — padrão para inicial e final
if hoje.month > 1:
    mes_anterior = hoje.month - 1
    ano_do_mes_anterior = hoje.year
else:
    mes_anterior = 12
    ano_do_mes_anterior = hoje.year - 1

# Lista de anos sempre inclui o ano atual e o ano do mês anterior (evita quebrar na virada do ano)
ANOS = sorted(set([2024, 2025, 2026, hoje.year, ano_do_mes_anterior]))
idx_ano_anterior = ANOS.index(ano_do_mes_anterior)

# Mês final só pode ir até o mês atual (não deixa escolher mês futuro),
# exceto no caso de virada de ano (janeiro), onde o mês anterior é dezembro do ano passado
_capped = [m for m in MESES.keys() if m <= hoje.month]
opcoes_mes_fim = _capped if mes_anterior in _capped else list(MESES.keys())

col_mi, col_ai, col_mf, col_af, col_btn = st.columns([2, 1.2, 2, 1.2, 1])
with col_mi:
    mes_ini = st.selectbox("📅 Mês inicial", options=list(MESES.keys()), format_func=lambda x: MESES[x], index=mes_anterior - 1)
with col_ai:
    ano_ini = st.selectbox("Ano inicial", options=ANOS, index=idx_ano_anterior)
with col_mf:
    mes_fim = st.selectbox("📅 Mês final", options=opcoes_mes_fim, format_func=lambda x: MESES[x], index=opcoes_mes_fim.index(mes_anterior))
with col_af:
    ano_fim = st.selectbox("Ano final", options=ANOS, index=idx_ano_anterior)
with col_btn:
    st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
    if st.button("🔄 Atualizar", use_container_width=True, key="btn_atualizar"):
        st.cache_data.clear()
        st.rerun()

dt_inicio = f"{ano_ini}-{mes_ini:02d}-01"
dt_fim    = f"{ano_fim}-{mes_fim:02d}-{calendar.monthrange(ano_fim, mes_fim)[1]}"

# ── DADOS ───────────────────────────────────────────────────────────────────
_ph_carregando = st.empty()
_ph_carregando.markdown(
    f'''<div class="carregando"><div class="spin"></div>
    <div><b>Carregando o ranking de {MESES[mes_ini]}/{ano_ini}{"" if (mes_ini, ano_ini) == (mes_fim, ano_fim) else f" a {MESES[mes_fim]}/{ano_fim}"}…</b>
    <span class="sub">Calculando as notas dos técnicos. Isso pode levar alguns segundos.</span></div></div>''',
    unsafe_allow_html=True)
df = buscar_dados(dt_inicio, dt_fim)
_ph_carregando.empty()
if df is None or df.empty:
    st.warning("Nenhum dado encontrado para o período selecionado.")
    st.stop()

# ── RESTRIÇÃO POR SUPERVISOR ─────────────────────────────────────────────────
# Usuário comum só enxerga os técnicos do seu próprio supervisor (comparado
# com o nome salvo em ultimo_supervisor). Admin continua vendo tudo.
if not st.session_state.get("admin", False):
    supervisor_logado = st.session_state.get("supervisor_logado")
    df = df[df["ultimo_supervisor"].astype(str).str.strip() == str(supervisor_logado).strip()]
    if df.empty:
        st.warning(
            f"Nenhum dado encontrado para o supervisor **{supervisor_logado}** no período selecionado. "
            "Verifique se o nome cadastrado no login bate exatamente com o nome do supervisor no sistema."
        )
        st.stop()

# ── Avaliação subjetiva (Sistema de Avaliação) — junta pelo nome do técnico,
#    comparando de forma normalizada (maiúsculas/sem espaço nas pontas) pra
#    não perder o vínculo por causa de diferença de caixa/espaço entre bases.
df_aval_subj = buscar_avaliacoes_subjetivas(dt_inicio, dt_fim)
if not df_aval_subj.empty:
    df["_chave_tecnico"] = df["tecnico_responsavel"].apply(_norm_nome)
    df_aval_subj = df_aval_subj.copy()
    df_aval_subj["_chave_tecnico"] = df_aval_subj["tecnico_responsavel"].apply(_norm_nome)
    # O mesmo técnico pode estar escrito de duas formas na tabela de avaliações (maiúsculas, acento, espaço) ou ter
    # avaliações de supervisores diferentes: junta numa linha só (média ponderada), senão o técnico aparece duplicado no ranking.
    df_aval_subj["avaliacao_subjetiva"] = pd.to_numeric(df_aval_subj["avaliacao_subjetiva"], errors="coerce")
    df_aval_subj["qtd_avaliacoes_subjetivas"] = pd.to_numeric(df_aval_subj["qtd_avaliacoes_subjetivas"], errors="coerce").fillna(1)
    df_aval_subj["_peso"] = df_aval_subj["avaliacao_subjetiva"] * df_aval_subj["qtd_avaliacoes_subjetivas"]
    df_aval_subj = df_aval_subj.groupby("_chave_tecnico", as_index=False).agg(
        _peso=("_peso", "sum"), qtd_avaliacoes_subjetivas=("qtd_avaliacoes_subjetivas", "sum"))
    df_aval_subj["avaliacao_subjetiva"] = (df_aval_subj["_peso"] / df_aval_subj["qtd_avaliacoes_subjetivas"]).round(2)
    df = df.merge(
        df_aval_subj[["_chave_tecnico", "avaliacao_subjetiva", "qtd_avaliacoes_subjetivas"]],
        on="_chave_tecnico", how="left",
    ).drop(columns=["_chave_tecnico"])
else:
    df["avaliacao_subjetiva"] = pd.NA
    df["qtd_avaliacoes_subjetivas"] = 0

# Trava final: um técnico só pode aparecer uma vez no ranking, mesmo que alguma junção traga duas linhas dele.
df = df.sort_values("total_de_visitas", ascending=False, na_position="last").drop_duplicates(subset=["tecnico_responsavel"], keep="first").reset_index(drop=True)

cols_num = ["n_prop_ativas","n_total_visitas","n_ori_geral","n_taxa_validade",
            "n_taxa_ori_concluidas","n_prop_inativas","n_multi_projetos",
            "nota_final","total_visitas_presenciais","total_de_visitas",
            "avaliacao_subjetiva","qtd_avaliacoes_subjetivas"]
for c in cols_num:
    if c in df.columns:
        df[c] = pd.to_numeric(df[c], errors="coerce")

# ── Nota final agora com até 8 critérios (7 objetivos + avaliação subjetiva) ─
# A consulta SQL calcula nota_final/posições só com os 7 critérios objetivos
# (a avaliação subjetiva não existe lá dentro — vem de outra tabela, buscada
# à parte acima). Por isso recalculamos aqui, em Python, incluindo a
# avaliação com o MESMO peso dos demais critérios QUANDO ela existe. Se o
# técnico ainda não tem avaliação lançada nesse período, esse critério fica
# de fora da conta SÓ pra ele (a média volta a ser dos 7 objetivos) — não
# tratamos "sem avaliação" como nota 0, pra não penalizar quem ainda não
# foi avaliado.
df["n_avaliacao_subjetiva"] = df["avaliacao_subjetiva"].apply(
    lambda v: max(0.0, min(1.0, safe_float(v) / 10.0))
)
_criterios_base = ["n_prop_ativas","n_total_visitas","n_ori_geral","n_taxa_validade",
                    "n_taxa_ori_concluidas","n_prop_inativas","n_multi_projetos"]

def _nota_final_com_avaliacao(row):
    # Sem avaliação do supervisor = 0 nesse critério (ele continua entrando na média)
    cols_validos = list(_criterios_base) + ["n_avaliacao_subjetiva"]
    media = sum(safe_float(row[c]) for c in cols_validos) / len(cols_validos)
    return round(media, 4)

df["nota_final"] = df.apply(_nota_final_com_avaliacao, axis=1)

# Reordena as posições (equivalente ao DENSE_RANK antes feito no SQL), agora
# com a nota_final já incluindo a avaliação subjetiva. dropna=False pra
# tratar supervisor/projeto/atividade em branco como um grupo só, igual o
# Postgres faz com PARTITION BY sobre uma coluna com NULL.
df["pos"] = df.groupby("ultimo_supervisor", dropna=False)["nota_final"].rank(method="dense", ascending=False).astype(int)
df["pos_projeto"] = df.groupby("ultimo_projeto", dropna=False)["nota_final"].rank(method="dense", ascending=False).astype(int)
df["pos_atividade"] = df.groupby("ultima_atividade", dropna=False)["nota_final"].rank(method="dense", ascending=False).astype(int)
df["pos_sup_anterior"] = df.groupby("ultimo_supervisor_anterior", dropna=False)["nota_final"].rank(method="dense", ascending=False).astype(int)

# Técnicos que estão na classificação (usado na aba "Avaliados sem visitas no mês")
_nomes_rank = set(df["tecnico_responsavel"].map(_norm_nome))

# ── AVISO CAP (mostrado depois da busca, para não competir com ela) ─────────
tecnicos_com_cap = (df["total_de_visitas"] >= 30).sum()
_cap_html = (
    f'<div class="cap-aviso">⚠️ <strong>Cap de 30 visitas ativo:</strong> '
    f'{tecnicos_com_cap} técnico(s) atingiram o limite em todos os meses — só as primeiras 30 visitas '
    f'de cada mês (por data) foram consideradas no cálculo.</div>'
) if tecnicos_com_cap > 0 else ""

# ── BUSCA/FILTRO DE TÉCNICO ────────────────────────────────────────────────────
st.markdown("---")
st.markdown("""
<style>
.busca-destaque{display:flex;align-items:center;gap:10px;margin:2px 0 6px}
.busca-destaque .ico{background:#14532d;color:#fff;border-radius:10px;width:34px;height:34px;
    display:flex;align-items:center;justify-content:center;font-size:1.05rem}
.busca-destaque .tit{font-weight:700;color:#14261a;font-size:1.02rem;line-height:1.15}
.busca-destaque .sub{color:#3d4f43;font-size:0.85rem}
.st-key-busca_tecnico_input [data-baseweb="input"]{
    height:52px;border:2px solid #2f7d4f !important;border-radius:12px !important;
    background:#fff !important;box-shadow:0 2px 8px rgba(20,83,45,.12)}
.st-key-busca_tecnico_input [data-baseweb="input"]:focus-within{
    border-color:#14532d !important;box-shadow:0 0 0 3px rgba(47,125,79,.22)}
.st-key-busca_tecnico_input [data-baseweb="base-input"]{background:transparent !important}
.st-key-busca_tecnico_input input{font-size:1.05rem;padding-left:16px}
.st-key-busca_tecnico_input label{display:none}
.contador-tec{height:52px;border-radius:12px;background:#fff;border:1px solid #dfe8df;border-left:4px solid #2f7d4f;
    display:flex;align-items:center;justify-content:space-between;padding:0 16px;box-shadow:0 1px 4px rgba(20,38,26,.06)}
.contador-tec .l{font-size:0.72rem;letter-spacing:.06em;text-transform:uppercase;color:#5b6b60;font-weight:600}
.contador-tec .v{font-size:1.5rem;font-weight:800;color:#14261a;line-height:1}
</style>
<div class="busca-destaque">
  <div class="ico">🔍</div>
  <div>
    <div class="tit">Procure um técnico e veja a posição dele</div>
    <div class="sub">Digite o nome (ou só um pedaço) e aperte Enter</div>
  </div>
</div>
""", unsafe_allow_html=True)
col_search, col_count = st.columns([3, 1])
with col_search:
    busca_tecnico = st.text_input(
        "Buscar técnico",
        placeholder="Ex.: Antônio, Moisés, Tiago...",
        key="busca_tecnico_input",
        label_visibility="collapsed",
    )
with col_count:
    _qtd_tecnicos = len(df) if not busca_tecnico.strip() else int(df["tecnico_responsavel"].map(_norm_nome).str.contains(_norm_nome(busca_tecnico), na=False, regex=False).sum())
    st.markdown(f"""
    <div class="contador-tec"><span class="l">👥 Técnicos</span><span class="v">{_qtd_tecnicos}</span></div>
    """, unsafe_allow_html=True)

# ── Tabela de posições de TODOS os técnicos (para baixar em Excel) ───────────
# Montada ANTES do filtro da busca, para o arquivo sempre sair completo.
import io as _io
_g_geral = recalcular_scores(df.copy())            # posição entre TODOS os técnicos
_pos_geral = dict(zip(_g_geral["tecnico_responsavel"], _g_geral["pos"].astype(int)))
_df_pos_todos = pd.concat(                         # posição dentro de cada supervisor
    [recalcular_scores(_g) for _, _g in df.groupby("ultimo_supervisor", dropna=False)],
    ignore_index=True,
)
_df_pos_todos["_tam_grupo"] = _df_pos_todos.groupby("ultimo_supervisor", dropna=False)["tecnico_responsavel"].transform("count")
_df_pos_todos = _df_pos_todos.sort_values(["ultimo_supervisor", "pos", "tecnico_responsavel"])
_xl_pos = pd.DataFrame({
    "Supervisor": _df_pos_todos["ultimo_supervisor"],
    "Posição geral": _df_pos_todos["tecnico_responsavel"].map(_pos_geral).astype(int),
    "Técnico": _df_pos_todos["tecnico_responsavel"],
    "Posição no supervisor": _df_pos_todos["pos"].astype(int),
    "Nota Final": (pd.to_numeric(_df_pos_todos["nota_final"], errors="coerce") * 10).round(2),
    "Avaliação (Supervisor)": pd.to_numeric(_df_pos_todos["avaliacao_subjetiva"], errors="coerce").round(1),
    "Propriedades Ativas": pd.to_numeric(_df_pos_todos["propriedades_ativas"], errors="coerce").fillna(0).astype(int),
    "Propriedades Inativas": pd.to_numeric(_df_pos_todos["propriedades_inativas"], errors="coerce").fillna(0).astype(int),
    "Visitas": pd.to_numeric(_df_pos_todos["total_visitas_presenciais"], errors="coerce").fillna(0).astype(int),
    "% Visitas Válidas": pd.to_numeric(_df_pos_todos["pct_visitas_validas"], errors="coerce").round(1),
    "Orientações": pd.to_numeric(_df_pos_todos["total_orientacoes_geral"], errors="coerce").fillna(0).astype(int),
    "% Orientações Concluídas": pd.to_numeric(_df_pos_todos["pct_ori_concluidas"], errors="coerce").round(1),
    "Total de técnicos no supervisor": _df_pos_todos["_tam_grupo"].astype(int),
    "Aviso": [
        " / ".join(x for x in (
            "Sem avaliação do supervisor" if pd.isna(av) else "",
            f"Poucas visitas (menos de {POUCAS_VISITAS})" if safe_float(vis) < POUCAS_VISITAS else "",
        ) if x)
        for av, vis in zip(_df_pos_todos["avaliacao_subjetiva"], _df_pos_todos["total_visitas_presenciais"])
    ],
})
_xl_pos["Motivo sem avaliação"] = [
    motivo_sem_avaliacao(_t, _s, dt_inicio, dt_fim) if pd.isna(_av) else ""
    for _t, _s, _av in zip(_xl_pos["Técnico"], _xl_pos["Supervisor"], _xl_pos["Avaliação (Supervisor)"])
]
_xl_pos = _xl_pos.sort_values(["Posição geral", "Técnico"]).reset_index(drop=True)
_xl_pos = _xl_pos[["Posição geral", "Técnico", "Supervisor", "Posição no supervisor", "Total de técnicos no supervisor",
                   "Nota Final", "Avaliação (Supervisor)", "Propriedades Ativas", "Propriedades Inativas", "Visitas",
                   "% Visitas Válidas", "Orientações", "% Orientações Concluídas", "Aviso", "Motivo sem avaliação"]]
_c_xl, _c_pend = st.columns([1.3, 2])
_slot_xl = _c_xl.empty()      # preenchido mais abaixo, DEPOIS dos filtros (Excel e lista seguem o filtro escolhido)
_slot_pend = _c_pend.empty()


def _preencher_excel_filtrado(_nomes_filtro):
    """Mostra o botão do Excel e a lista 'sem avaliação' só com os técnicos do filtro atual."""
    _f = _xl_pos[_xl_pos["Técnico"].map(_norm_nome).isin(_nomes_filtro)].reset_index(drop=True)
    _buf = _io.BytesIO()
    _f.to_excel(_buf, index=False, sheet_name="Posições", engine="openpyxl")
    _buf.seek(0)
    with _slot_xl.container():
        st.download_button(
            f"📊 Baixar Excel das posições ({len(_f)} técnicos)",
            data=_buf,
            file_name="posicao_tecnicos.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            help=f"Posição dos técnicos do filtro escolhido. Avisos no arquivo: sem avaliação do supervisor (com o motivo) e poucas visitas (menos de {POUCAS_VISITAS} no mês).",
            use_container_width=True,
        )
    _sa = _f[_f["Aviso"].str.contains("Sem avaliação", na=False)]
    with _slot_pend.container():
        if not _sa.empty:
            with st.expander(f"⚠️ {len(_sa)} sem avaliação do supervisor"):
                st.caption("Nota calculada só com os 7 critérios objetivos até o supervisor lançar a avaliação.")
                st.dataframe(_sa[["Supervisor", "Técnico", "Posição no supervisor", "Nota Final", "Motivo sem avaliação"]],
                             use_container_width=True, hide_index=True)

# ── Envia o resultado ao painel de visitas SOZINHO (sem botão) ────────────────────────────
# Só quando um ADMIN abre o ranking (o usuário comum vê só o próprio supervisor, o resultado sairia incompleto).
# Mês encerrado: envia uma vez por sessão. Mês em andamento (parcial): reenvia a cada 30 minutos.
# Abrir o mesmo período de novo substitui o que já estava no painel.
import time as _time
_hoje = date.today()
_parcial = pd.to_datetime(dt_fim).date() >= _hoje
if st.session_state.get("admin", False) and pd.to_datetime(dt_inicio).date() <= _hoje:
    _chave_pub = f"pub_painel_{dt_inicio}_{dt_fim}"
    _ult = st.session_state.get(_chave_pub)          # (quantidade, instante) do último envio
    if _ult is None or (_parcial and _time.time() - _ult[1] > 1800):
        try:
            _ult = (publicar_resultado_painel_visitas(_xl_pos, dt_inicio, dt_fim), _time.time())
        except Exception as _e_pub:
            _ult = (-1, _time.time())
            st.warning(f"Não consegui enviar o resultado ao painel de visitas: {_e_pub}")
        st.session_state[_chave_pub] = _ult
    if _ult[0] >= 0:
        st.markdown(
            f'<div style="margin:6px 0 10px;padding:10px 14px;border-radius:10px;background:#e7f4ea;border:1px solid #9fcfa9;'
            f'color:#14532d;font-size:0.9rem;line-height:1.4;min-height:20px">✅ <strong>Resultado {"PARCIAL (mês em andamento) " if _parcial else ""}'
            f'enviado ao painel de visitas</strong> ({_ult[0]} técnicos).</div>', unsafe_allow_html=True)

if _cap_html:
    st.markdown(_cap_html, unsafe_allow_html=True)

if busca_tecnico.strip():
    # IMPORTANTE: o filtro da busca NÃO corta mais o df aqui. A posição de cada
    # técnico precisa ser calculada com o GRUPO COMPLETO (supervisor) e só
    # depois a lista é filtrada para mostrar quem foi pesquisado — senão o
    # técnico pesquisado ficava sozinho no grupo e virava sempre "1º lugar".
    _mask_busca = df["tecnico_responsavel"].map(_norm_nome).str.contains(_norm_nome(busca_tecnico), na=False, regex=False)
    if not _mask_busca.any():
        st.warning(f"❌ Nenhum técnico encontrado com '{busca_tecnico}'")
        st.stop()
    _c_info, _c_limpar = st.columns([4, 1])
    with _c_info:
        st.info(f"✅ {int(_mask_busca.sum())} técnico(s) encontrado(s) para '{busca_tecnico}'")
    with _c_limpar:
        st.button("✖ Limpar busca", key="btn_limpar_busca", use_container_width=True,
                  on_click=lambda: st.session_state.update({"busca_tecnico_input": ""}))
    # Resumo da posição de quem foi pesquisado (posição real, dentro do supervisor)
    _res = _xl_pos[_xl_pos["Técnico"].map(_norm_nome).str.contains(_norm_nome(busca_tecnico), na=False, regex=False)]
    st.dataframe(
        _res[["Técnico", "Posição geral", "Supervisor", "Posição no supervisor", "Total de técnicos no supervisor", "Nota Final", "Avaliação (Supervisor)"]],
        use_container_width=True, hide_index=True,
        column_config={
            "Posição no supervisor": st.column_config.NumberColumn(format="%d º"),
            "Posição geral": st.column_config.NumberColumn(format="%d º", help=f"Posição real entre todos os {len(_xl_pos)} técnicos"),
            "Nota Final": st.column_config.NumberColumn(format="%.2f"),
            "Avaliação (Supervisor)": st.column_config.NumberColumn(format="%.1f"),
        },
    )
st.markdown("---")

# ══════════════════════════════════════════════════════════════════════════
# PÁGINA: RANKING DE SUPERVISORES (mesmos parâmetros dos técnicos, agregados)
# ══════════════════════════════════════════════════════════════════════════
if pagina == "Ranking de Supervisores":
    _preencher_excel_filtrado(set(_xl_pos["Técnico"].map(_norm_nome)))   # nesta página o Excel sai completo
    st.markdown('<p class="section-title" style="margin-top:4px">🏆 Ranking de Supervisores — Performance da Equipe</p>', unsafe_allow_html=True)

    # ── FILTRO — mesmas opções da página de Técnicos ────────────────────────
    col_tipo_sup, col_val_sup, col_val2_sup = st.columns([1.5, 3, 3])

    with col_tipo_sup:
        modo_sup = st.selectbox("🔎 Filtrar por", [
            "Supervisor Atual",
            "Supervisor Anterior",
            "Projeto",
            "Atividade",
            "Projeto → Atividade",
        ], key="modo_sup_rank")

    df_proj_pool_sup = None
    proj_sel_sup2 = None

    with col_val_sup:
        if modo_sup == "Supervisor Atual":
            col_sup = "ultimo_supervisor"
            rotulo_sup, rotulo_sup_plural = "Supervisor Atual", "Supervisores Atuais"
            df_pool_sup = df.copy()
            st.caption("Considerando todos os técnicos do período selecionado.")

        elif modo_sup == "Supervisor Anterior":
            col_sup = "ultimo_supervisor_anterior"
            rotulo_sup, rotulo_sup_plural = "Supervisor Anterior", "Supervisores Anteriores"
            df_pool_sup = df.copy()
            st.caption("Considerando todos os técnicos do período selecionado.")

        elif modo_sup == "Projeto":
            col_sup = "ultimo_supervisor"
            projetos_sup = ["Todos"] + sorted(df["ultimo_projeto"].dropna().astype(str).unique())
            proj_sel_sup = st.selectbox("📁 Projeto", projetos_sup, key="proj_sup_rank")
            if proj_sel_sup == "Todos":
                df_pool_sup = df.copy()
                rotulo_sup, rotulo_sup_plural = "Supervisor", "Supervisores — Projeto: Todos"
            else:
                df_pool_sup = df[df["ultimo_projeto"] == proj_sel_sup].copy()
                rotulo_sup, rotulo_sup_plural = "Supervisor", f"Supervisores — Projeto: {proj_sel_sup}"

        elif modo_sup == "Atividade":
            col_sup = "ultimo_supervisor"
            atividades_sup = ["Todos"] + sorted(df["ultima_atividade"].dropna().astype(str).unique())
            atv_sel_sup = st.selectbox("🌱 Atividade", atividades_sup, key="atv_sup_rank")
            if atv_sel_sup == "Todos":
                df_pool_sup = df.copy()
                rotulo_sup, rotulo_sup_plural = "Supervisor", "Supervisores — Atividade: Todos"
            else:
                df_pool_sup = df[df["ultima_atividade"] == atv_sel_sup].copy()
                rotulo_sup, rotulo_sup_plural = "Supervisor", f"Supervisores — Atividade: {atv_sel_sup}"

        elif modo_sup == "Projeto → Atividade":
            col_sup = "ultimo_supervisor"
            projetos_sup2 = ["Todos"] + sorted(df["ultimo_projeto"].dropna().astype(str).unique())
            proj_sel_sup2 = st.selectbox("📁 Projeto", projetos_sup2, key="proj_sup_rank2")
            if proj_sel_sup2 == "Todos":
                df_proj_pool_sup = df.copy()
            else:
                df_proj_pool_sup = df[df["ultimo_projeto"] == proj_sel_sup2]
            df_pool_sup = df_proj_pool_sup.copy()
            rotulo_sup, rotulo_sup_plural = "Supervisor", f"Supervisores — {proj_sel_sup2}"

    with col_val2_sup:
        if modo_sup == "Projeto → Atividade":
            atividades_proj_sup = ["Todos"] + sorted(df_proj_pool_sup["ultima_atividade"].dropna().astype(str).unique())
            if len(atividades_proj_sup) > 1 or proj_sel_sup2 == "Todos":
                atv_sel_sup2 = st.selectbox("🌱 Atividade", atividades_proj_sup, key="atv_sup_rank2")
                if atv_sel_sup2 == "Todos":
                    df_pool_sup = df_proj_pool_sup.copy()
                    rotulo_sup_plural = f"Supervisores — {proj_sel_sup2} / Todos"
                else:
                    df_pool_sup = df_proj_pool_sup[df_proj_pool_sup["ultima_atividade"] == atv_sel_sup2].copy()
                    rotulo_sup_plural = f"Supervisores — {proj_sel_sup2} / {atv_sel_sup2}"
            else:
                st.warning("Nenhuma atividade encontrada para este projeto.")
                df_pool_sup = pd.DataFrame()
        else:
            st.empty()

    if df_pool_sup is None or df_pool_sup.empty:
        st.warning("Nenhum técnico encontrado para este filtro.")
        st.stop()

    df_base_sup = df_pool_sup[df_pool_sup[col_sup].notna() & (df_pool_sup[col_sup].astype(str).str.strip() != "")].copy()
    if df_base_sup.empty:
        st.warning(f"Nenhum {rotulo_sup.lower()} encontrado para este filtro.")
        st.stop()

    # ── Agrega os indicadores dos técnicos por supervisor (mesmos parâmetros) ──
    agg_sup = df_base_sup.groupby(col_sup).agg(
        qtd_tecnicos=("tecnico_responsavel", "nunique"),
        propriedades_ativas=("propriedades_ativas", "sum"),
        propriedades_inativas=("propriedades_inativas", "sum"),
        total_visitas_presenciais=("total_visitas_presenciais", "sum"),
        total_visitas_validas=("total_visitas_validas", "sum"),
        total_de_visitas=("total_de_visitas", "sum"),
        total_orientacoes_geral=("total_orientacoes_geral", "sum"),
        total_orientacoes_concluidas=("total_orientacoes_concluidas", "sum"),
        qtd_multiplos_projetos=("qtd_multiplos_projetos", "sum"),
        avaliacao_subjetiva=("avaliacao_subjetiva", "mean"),
    ).reset_index().rename(columns={col_sup: "supervisor"})
    agg_sup["avaliacao_subjetiva"] = agg_sup["avaliacao_subjetiva"].round(2)

    agg_sup["pct_visitas_validas"] = agg_sup.apply(
        lambda r: round((r["total_visitas_validas"] / r["total_visitas_presenciais"]) * 100, 1)
        if r["total_visitas_presenciais"] > 0 else 0.0, axis=1)
    agg_sup["pct_ori_concluidas"] = agg_sup.apply(
        lambda r: round((r["total_orientacoes_concluidas"] / r["total_orientacoes_geral"]) * 100, 1)
        if r["total_orientacoes_geral"] > 0 else 0.0, axis=1)

    # ── Mesma tabela fixa de critérios (nota 5–10 por faixa) usada para os técnicos ──
    df_supv = recalcular_scores(agg_sup).sort_values("nota_final", ascending=False).reset_index(drop=True)

    # ── Melhor técnico de cada supervisor (quem puxa a equipe pra cima) ──
    idx_melhor = df_base_sup.groupby(col_sup)["nota_final"].idxmax()
    melhor_tec_map = df_base_sup.loc[idx_melhor].set_index(col_sup)[
        ["tecnico_responsavel", "nota_final"]
    ].to_dict("index")


    tab1_sup, tab_dist_sup, tab2_sup = st.tabs(["🏆 Ranking", "📊 Distribuição de Propriedades x Orientações", "🔎 Detalhes por Supervisor"])
    with tab1_sup:
        # ── Métricas gerais ──
        st.markdown(f"""
        <div class="metric-strip">
            <div class="metric-card">
                <div class="label">👥 {rotulo_sup_plural}</div>
                <div class="value">{len(df_supv)}</div>
            </div>
            <div class="metric-card green">
                <div class="label">🏆 Melhor Equipe</div>
                <div class="value">{safe_float(df_supv['nota_final'].max())*100:.1f}%</div>
            </div>
            <div class="metric-card red">
                <div class="label">📉 Pior Equipe</div>
                <div class="value">{safe_float(df_supv[df_supv['total_de_visitas'] > 0]['nota_final'].min())*100:.1f}%</div>
            </div>
            <div class="metric-card yellow">
                <div class="label">✅ Média Visitas Válidas</div>
                <div class="value">{safe_float(df_supv[df_supv['total_de_visitas'] > 0]['pct_visitas_validas'].mean()):.1f}%</div>
            </div>
            <div class="metric-card purple">
                <div class="label">✔️ Média Orient. Concl.</div>
                <div class="value">{safe_float(df_supv[df_supv['total_de_visitas'] > 0]['pct_ori_concluidas'].mean()):.1f}%</div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        col_rank_sup, col_chart_sup = st.columns([1, 1], gap="medium")

        with col_rank_sup:
            st.markdown(f'<p class="section-title">Classificação das Equipes — {rotulo_sup}</p>', unsafe_allow_html=True)
            for _, row in df_supv.iterrows():
                pos  = int(row["pos"])
                nota = safe_float(row["nota_final"])
                pct  = nota * 100
                medalha = "🥇" if pos==1 else "🥈" if pos==2 else "🥉" if pos==3 else f"#{pos}"
                classe  = "gold" if pos==1 else "silver" if pos==2 else "bronze" if pos==3 else ""
                sup_nome = row["supervisor"]
                melhor   = melhor_tec_map.get(sup_nome)
                melhor_str = (
                    f"🌟 Melhor técnico: {melhor['tecnico_responsavel']} ({safe_float(melhor['nota_final'])*100:.0f}%)"
                    if melhor else ""
                )
                st.markdown(f"""
                <div class="rank-row {classe}">
                    <span class="rank-pos">{medalha}</span>
                    <span class="rank-name">{sup_nome} <span style="font-size:0.72rem;color:#7d8f83">({int(row['qtd_tecnicos'])} técnico(s))</span></span>
                    <div class="rank-bar"><div class="rank-bar-fill" style="width:{pct:.1f}%"></div></div>
                    <span class="rank-score">{pct:.1f}%</span>
                </div>
                <div style="font-size:0.74rem;color:#4c5f51;margin:-4px 0 8px 54px">{melhor_str}</div>
                """, unsafe_allow_html=True)

        with col_chart_sup:
            st.markdown('<p class="section-title">Score por indicador</p>', unsafe_allow_html=True)
            indicadores_sup = {
                "n_prop_ativas":         "Prop. Ativas",
                "n_prop_inativas":       "Prop. Inativas",
                "n_total_visitas":       "Total Visitas",
                "n_taxa_validade":       "Visitas Válidas",
                "n_ori_geral":           "Total Orientacões",
                "n_taxa_ori_concluidas": "Orientacoes Concluídas",
                "n_multi_projetos":      "Repetição-Projeto",
                "n_avaliacao_subjetiva": "Avaliação do Supervisor",
            }
            # Coluna absoluta correspondente a cada indicador normalizado (usada como rótulo da célula)
            colunas_absolutas_sup = {
                "n_prop_ativas":         ("propriedades_ativas",        "{:.0f}"),
                "n_total_visitas":       ("total_visitas_presenciais",  "{:.0f}"),
                "n_ori_geral":           ("total_orientacoes_geral",    "{:.0f}"),
                "n_taxa_validade":       ("total_visitas_validas",      "{:.0f}"),
                "n_taxa_ori_concluidas": ("total_orientacoes_concluidas","{:.0f}"),
                "n_prop_inativas":       ("propriedades_inativas",      "{:.0f}"),
                "n_multi_projetos":      ("qtd_multiplos_projetos",     "{:.0f}"),
                "n_avaliacao_subjetiva": ("avaliacao_subjetiva",        "{:.1f}"),
            }

            fig_sup = montar_heatmap(df_supv, "supervisor", indicadores_sup, colunas_absolutas_sup, abreviar=True)
            st.plotly_chart(fig_sup, use_container_width=True)

    with tab_dist_sup:
        st.markdown('<p class="section-title" style="margin-top:8px">Distribuição</p>', unsafe_allow_html=True)
        col_a_sup, col_b_sup = st.columns(2, gap="medium")

        # ── Preparar dados e calcular altura sincronizada ──
        comp_sup = df_supv[["supervisor","propriedades_ativas","propriedades_inativas"]].sort_values("propriedades_ativas", ascending=True)
        ori_sup = df_supv[["supervisor","total_orientacoes_geral","total_orientacoes_concluidas","pct_ori_concluidas"]].sort_values("total_orientacoes_geral", ascending=True)
        
        # ── Altura fixa máxima: 28px por supervisor, mínimo 320, máximo 600 ──
        n_max_sup = max(len(comp_sup), len(ori_sup))
        chart_height = min(600, max(320, n_max_sup * 28 + 80))

        _cfg_sup = {"displayModeBar": False, "scrollZoom": False}

        with col_a_sup:
            fig2_sup = go.Figure(data=[
                go.Bar(name="Ativas",   x=comp_sup["propriedades_ativas"],   y=comp_sup["supervisor"],
                       orientation="h", marker_color="#2f7d4f",
                       text=comp_sup["propriedades_ativas"], textposition="inside", insidetextanchor="end", textfont=dict(size=10,color="white")),
                go.Bar(name="Inativas", x=comp_sup["propriedades_inativas"], y=comp_sup["supervisor"],
                       orientation="h", marker_color="#e0a898",
                       text=comp_sup["propriedades_inativas"], textposition="inside", insidetextanchor="end", textfont=dict(size=10,color="#6b2718")),
            ])
            fig2_sup.update_layout(barmode="group", height=chart_height,
                title_text="Propriedades — Ativas vs Inativas (equipe)", title_font_size=12,
                margin=dict(l=0,r=10,t=36,b=10), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                legend=dict(orientation="h",y=1.08,x=0,font_size=10), font=dict(size=11, color="#14261a"),
                xaxis=dict(showgrid=True,gridcolor="#eef2ec",zeroline=False),
                yaxis=dict(showgrid=False, automargin=True, tickfont=dict(size=9)),
                bargap=0.2, bargroupgap=0.05)
            st.plotly_chart(fig2_sup, use_container_width=True, config=_cfg_sup)

        with col_b_sup:
            fig3_sup = go.Figure(data=[
                go.Bar(name="Total", x=ori_sup["total_orientacoes_geral"], y=ori_sup["supervisor"],
                       orientation="h", marker=dict(color="#cfe3d5"),
                       hovertemplate="%{y}<br>Total: %{x}<extra></extra>"),
                go.Bar(name="Concluídas", x=ori_sup["total_orientacoes_concluidas"], y=ori_sup["supervisor"],
                       orientation="h", marker=dict(color="#2f7d4f"),
                       text=[f"{int(v)}  ({safe_float(p):.0f}%)" for v,p in zip(ori_sup["total_orientacoes_concluidas"], ori_sup["pct_ori_concluidas"])],
                       textposition="inside", insidetextanchor="end", textfont=dict(size=10,color="white"),
                       hovertemplate="%{y}<br>Concluídas: %{x}<extra></extra>"),
            ])
            fig3_sup.update_layout(barmode="overlay", height=chart_height,
                title_text="Orientações — Total vs Concluídas (equipe)", title_font_size=12,
                margin=dict(l=0,r=10,t=36,b=10), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                legend=dict(orientation="h",y=1.08,x=0,font_size=10), font=dict(size=11, color="#14261a"),
                xaxis=dict(showgrid=True,gridcolor="#eef2ec",zeroline=False),
                yaxis=dict(showgrid=False, automargin=True, tickfont=dict(size=9)), bargap=0.25)
            st.plotly_chart(fig3_sup, use_container_width=True, config=_cfg_sup)

    with tab2_sup:
        # ── Detalhes por supervisor (com ranking dos técnicos da equipe) ──
        st.markdown(f'<p class="section-title" style="margin-top:8px">Detalhes por {rotulo_sup}</p>', unsafe_allow_html=True)

        _lideres_sup = {}
        for _col in indicadores_sup:
            _max_val = df_supv[_col].max()
            _lideres_sup[_col] = set(df_supv.loc[df_supv[_col] == _max_val, "supervisor"].tolist())

        for _, row in df_supv.iterrows():
            pos  = int(row["pos"])
            nota = safe_float(row["nota_final"])
            medalha = "🥇" if pos==1 else "🥈" if pos==2 else "🥉" if pos==3 else f"#{pos}"
            sup_nome = row["supervisor"]

            sem_avaliacao_sup = pd.isna(row['avaliacao_subjetiva'])
            _indicadores_sup_efetivos = {c: n for c, n in indicadores_sup.items() if not (sem_avaliacao_sup and c == "n_avaliacao_subjetiva")}
            qtd_criterios_sup = len(_indicadores_sup_efetivos)

            lider_em  = [nome for col, nome in _indicadores_sup_efetivos.items() if sup_nome in _lideres_sup[col]]
            qtd_lider = len(lider_em)
            _aval_equipe_str = "Não avaliado" if sem_avaliacao_sup else f"{safe_float(row['avaliacao_subjetiva']):.1f}"
            if sem_avaliacao_sup:
                _aval_equipe_nota = "não conta na média (equipe sem avaliação lançada)"
                _aval_equipe_bar = "<!-- sem avaliação -->"
            else:
                _aval_equipe_nota = f"nota: {safe_float(row['n_avaliacao_subjetiva'])*10:.1f} · nota do supervisor no Sistema de Avaliação"
                _aval_equipe_bar = score_bar(row['n_avaliacao_subjetiva'], '#4c7a3a')

            with st.expander(
                f"{medalha} {sup_nome}  ·  nota {nota*10:.2f}  ·  {int(row['qtd_tecnicos'])} técnico(s)  ·  líder em {qtd_lider}/{qtd_criterios_sup} indicadores"
            ):
                st.markdown(f"""
                <div class="detail-grid">
                    <div class="detail-cell pos">
                        <div class="d-label">🚜 Prop. Ativas (equipe)</div>
                        <div class="d-qty">{int(safe_float(row['propriedades_ativas']))}</div>
                        <div class="d-pts">nota: {safe_float(row['n_prop_ativas'])*10:.1f}</div>
                        {score_bar(row['n_prop_ativas'], '#2f7d4f')}
                    </div>
                    <div class="detail-cell pos">
                        <div class="d-label">📅 Total Visitas (equipe)</div>
                        <div class="d-qty">{int(safe_float(row['total_visitas_presenciais']))}</div>
                        <div class="d-pts">nota: {safe_float(row['n_total_visitas'])*10:.1f}</div>
                        {score_bar(row['n_total_visitas'], '#2f7d4f')}
                    </div>
                    <div class="detail-cell pos">
                        <div class="d-label">📋 Total Orientações (equipe)</div>
                        <div class="d-qty">{int(safe_float(row['total_orientacoes_geral']))}</div>
                        <div class="d-pts">nota: {safe_float(row['n_ori_geral'])*10:.1f}</div>
                        {score_bar(row['n_ori_geral'], '#2f7d4f')}
                    </div>
                    <div class="detail-cell pos">
                        <div class="d-label">✅ Taxa Visitas Válidas</div>
                        <div class="d-qty">{safe_float(row['pct_visitas_validas']):.0f}%</div>
                        <div class="d-pts">nota: {safe_float(row['n_taxa_validade'])*10:.1f}</div>
                        {score_bar(row['n_taxa_validade'], '#2f7d4f')}
                    </div>
                    <div class="detail-cell pos">
                        <div class="d-label">✔️ Taxa Orient. Concluídas</div>
                        <div class="d-qty">{safe_float(row['pct_ori_concluidas']):.0f}%</div>
                        <div class="d-pts">nota: {safe_float(row['n_taxa_ori_concluidas'])*10:.1f}</div>
                        {score_bar(row['n_taxa_ori_concluidas'], '#2f7d4f')}
                    </div>
                    <div class="detail-cell neg">
                        <div class="d-label">🚫 Prop. Inativas (equipe)</div>
                        <div class="d-qty">{int(safe_float(row['propriedades_inativas']))}</div>
                        <div class="d-pts">nota: {safe_float(row['n_prop_inativas'])*10:.1f}</div>
                        {score_bar(row['n_prop_inativas'], '#b4462f')}
                    </div>
                    <div class="detail-cell pen">
                        <div class="d-label">⚠️ Repetição-Projeto (equipe)</div>
                        <div class="d-qty">{int(safe_float(row['qtd_multiplos_projetos']))}</div>
                        <div class="d-pts">nota: {safe_float(row['n_multi_projetos'])*10:.1f}</div>
                        {score_bar(row['n_multi_projetos'], '#c98a1e')}
                    </div>
                    <div class="detail-cell pos">
                        <div class="d-label">🧑‍⚖️ Avaliação (média da equipe)</div>
                        <div class="d-qty">{_aval_equipe_str}</div>
                        <div class="d-pts">{_aval_equipe_nota}</div>
                        {_aval_equipe_bar}
                    </div>
                    <div class="detail-cell tot">
                        <div class="d-label">🏆 Nota Final da Equipe</div>
                        <div class="d-qty" style="color:#2f7d4f;font-size:1.2rem">{nota*10:.2f}</div>
                        <div class="d-pts">Posição #{pos} · líder em {qtd_lider}/{qtd_criterios_sup}</div>
                        {score_bar(nota, '#2f7d4f')}
                    </div>
                </div>
                """, unsafe_allow_html=True)

                st.markdown(
                    '<div style="font-size:0.78rem;font-weight:700;color:#4c5f51;margin:12px 0 6px">'
                    '🧑‍🌾 Técnicos da equipe (ordenados por desempenho)</div>',
                    unsafe_allow_html=True
                )
                df_tecs_sup = df_base_sup[df_base_sup[col_sup] == sup_nome].sort_values("nota_final", ascending=False)
                tabela_tecs = df_tecs_sup[[
                    "tecnico_responsavel","nota_final","propriedades_ativas","propriedades_inativas",
                    "total_visitas_presenciais","pct_visitas_validas","total_orientacoes_geral","pct_ori_concluidas",
                    "avaliacao_subjetiva",
                ]].copy()
                tabela_tecs["nota_final"] = (pd.to_numeric(tabela_tecs["nota_final"], errors="coerce") * 100).round(1)
                tabela_tecs["avaliacao_subjetiva"] = pd.to_numeric(tabela_tecs["avaliacao_subjetiva"], errors="coerce").round(1)
                tabela_tecs.columns = [
                    "Técnico","Nota Final (%)","Ativas","Inativas","Visitas","% Válidas","Orientações","% Concluídas",
                    "Avaliação",
                ]
                st.dataframe(tabela_tecs, use_container_width=True, hide_index=True)

        # ── Tabela comparativa entre supervisores + downloads ──
        st.markdown(f'<p class="section-title" style="margin-top:12px">Comparativo entre {rotulo_sup_plural}</p>', unsafe_allow_html=True)
        comp_sup = df_supv[[
            "pos","supervisor","nota_final","qtd_tecnicos",
            "propriedades_ativas","propriedades_inativas",
            "total_visitas_presenciais","pct_visitas_validas",
            "total_orientacoes_geral","total_orientacoes_concluidas","pct_ori_concluidas",
            "qtd_multiplos_projetos",
            "avaliacao_subjetiva",
        ]].copy()
        comp_sup.columns = [
            "Pos","Supervisor","Nota Final","Qtd. Técnicos",
            "Ativas","Inativas",
            "Total Visitas","% Válidas",
            "Total Orient.","Orient. Concluídas","% Concluídas",
            "Repet.-Proj.",
            "Avaliação (média da equipe)",
        ]
        comp_sup["Pos"] = comp_sup["Pos"].astype(int)
        comp_sup["Nota Final"] = (pd.to_numeric(comp_sup["Nota Final"], errors="coerce") * 100).round(1)
        comp_sup["Avaliação (média da equipe)"] = pd.to_numeric(comp_sup["Avaliação (média da equipe)"], errors="coerce").round(1)

        st.dataframe(comp_sup, use_container_width=True, hide_index=True,
            column_config={
                "Nota Final": st.column_config.NumberColumn(format="%.1f%%"),
                "Avaliação (média da equipe)": st.column_config.NumberColumn(format="%.1f"),
            })

        import io as _io
        import re as _re
        slug_sup = _re.sub(r"[^a-zA-Z0-9]+", "_", rotulo_sup_plural).strip("_").lower()
        csv_sup      = comp_sup.to_csv(index=False)
        xlsx_buf_sup = _io.BytesIO()
        comp_sup.to_excel(xlsx_buf_sup, index=False, engine="openpyxl")
        xlsx_buf_sup.seek(0)

        col_csv_sup, col_xlsx_sup = st.columns([1, 1])
        with col_csv_sup:
            st.download_button("📥 Baixar CSV", data=csv_sup,
                                file_name=f"ranking_{slug_sup}.csv",
                                mime="text/csv", use_container_width=True)
        with col_xlsx_sup:
            st.download_button("📊 Baixar Excel", data=xlsx_buf_sup,
                                file_name=f"ranking_{slug_sup}.xlsx",
                                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                use_container_width=True)

        st.stop()

# ── FILTRO SUPERVISOR / PROJETO / TÉCNICO ───────────────────────────────────
col_tipo, col_val, col_val2 = st.columns([1.5, 3, 3])
with col_tipo:
    modo = st.selectbox("🔎 Filtrar por", [
        "Supervisor Atual",
        "Supervisor Anterior",       # ← NOVO
        "Projeto",
        "Atividade",
        "Projeto → Atividade",
        "Técnico",
    ])

with col_val:
    if modo == "Supervisor Atual":
        opcoes = ["Todos"] + sorted(df["ultimo_supervisor"].dropna().astype(str).unique())
        sup = st.selectbox("👤 Supervisor Atual", opcoes)
        if sup == "Todos":
            df_sup = df.sort_values("pos")
        else:
            df_sup = df[df["ultimo_supervisor"] == sup].sort_values("pos")
        col_pos = "pos"

    elif modo == "Supervisor Anterior":
        opcoes_ant = sorted(df["ultimo_supervisor_anterior"].dropna().astype(str).unique())
        if not opcoes_ant:
            st.warning("Nenhum supervisor anterior encontrado no período.")
            st.stop()
        opcoes_ant = ["Todos"] + opcoes_ant
        sup = st.selectbox("👤 Supervisor Anterior", opcoes_ant)
        if sup == "Todos":
            df_sup = df[df["ultimo_supervisor_anterior"].notna()].sort_values("pos_sup_anterior")
        else:
            df_sup = df[df["ultimo_supervisor_anterior"] == sup].sort_values("pos_sup_anterior")
        col_pos = "pos_sup_anterior"

    elif modo == "Projeto":
        projetos = ["Todos"] + sorted(df["ultimo_projeto"].dropna().astype(str).unique())
        proj = st.selectbox("📁 Projeto", projetos)
        if proj == "Todos":
            df_sup = df.sort_values("pos_projeto")
        else:
            df_sup = df[df["ultimo_projeto"] == proj].sort_values("pos_projeto")
        col_pos = "pos_projeto"
        sup = proj

    elif modo == "Atividade":
        atividades = ["Todos"] + sorted(df["ultima_atividade"].dropna().astype(str).unique())
        atv = st.selectbox("🌱 Atividade", atividades)
        if atv == "Todos":
            df_sup = df.sort_values("pos_atividade")
        else:
            df_sup = df[df["ultima_atividade"] == atv].sort_values("pos_atividade")
        col_pos = "pos_atividade"
        sup = atv

    elif modo == "Projeto → Atividade":
        projetos = ["Todos"] + sorted(df["ultimo_projeto"].dropna().astype(str).unique())
        proj = st.selectbox("📁 Projeto", projetos)
        if proj == "Todos":
            df_proj = df.copy()
        else:
            df_proj = df[df["ultimo_projeto"] == proj]
        sup = proj
        col_pos = "pos_atividade"

    elif modo == "Técnico":
        tecnicos = ["Todos"] + sorted(df["tecnico_responsavel"].dropna().astype(str).unique())
        tec = st.selectbox("🧑‍🌾 Técnico", tecnicos)
        if tec == "Todos":
            df_sup = df.sort_values("pos")
        else:
            df_sup = df[df["tecnico_responsavel"] == tec].sort_values("pos")
        col_pos = "pos"
        sup = tec

with col_val2:
    if modo == "Projeto → Atividade":
        atividades_proj = ["Todos"] + sorted(df_proj["ultima_atividade"].dropna().astype(str).unique())
        if len(atividades_proj) > 1:
            atv = st.selectbox("🌱 Atividade", atividades_proj)
            if atv == "Todos":
                df_sup = df_proj.sort_values("pos_atividade")
                sup = f"{proj} / Todos"
            else:
                df_sup = df_proj[df_proj["ultima_atividade"] == atv].sort_values("pos_atividade")
                sup = f"{proj} / {atv}"
        else:
            st.warning("Nenhuma atividade encontrada para este projeto.")
            df_sup = pd.DataFrame()
    else:
        st.empty()

if col_pos != "pos":
    df_sup = df_sup.copy()
    df_sup["pos"] = df_sup[col_pos]

if df_sup.empty:
    st.warning("Nenhum técnico encontrado.")
    st.stop()

# ── RECALCULA SCORES NO GRUPO (função definida no topo do arquivo) ──────────
df_sup = recalcular_scores(df_sup)
# Desempate: com a mesma nota, quem fez MAIS orientações fica na frente (depois, ordem alfabética)
df_sup["_ori_qtd"] = pd.to_numeric(df_sup["total_orientacoes_geral"], errors="coerce").fillna(0)
df_sup = df_sup.sort_values(["nota_final", "_ori_qtd", "tecnico_responsavel"], ascending=[False, False, True]).reset_index(drop=True)
_pos_desempate, _ult_chave, _p_atual = [], None, 0
for _k in zip(df_sup["nota_final"], df_sup["_ori_qtd"]):
    if _k != _ult_chave:
        _p_atual += 1
        _ult_chave = _k
    _pos_desempate.append(_p_atual)
df_sup["pos"] = _pos_desempate

# Busca por técnico: filtra SÓ a exibição, depois de calcular as posições do grupo.
if busca_tecnico.strip():
    df_sup = df_sup[
        df_sup["tecnico_responsavel"].map(_norm_nome).str.contains(_norm_nome(busca_tecnico), na=False, regex=False)
    ].reset_index(drop=True)
    if df_sup.empty:
        st.warning("Esse técnico não está no grupo selecionado acima. Troque o filtro de supervisor para 'Todos'.")
        st.stop()

# Excel + lista "sem avaliação" obedecem ao filtro escolhido (supervisor/projeto/atividade/técnico + busca)
_preencher_excel_filtrado(set(df_sup["tecnico_responsavel"].map(_norm_nome)))


tab1_tec, tab_rank_sem, tab_dist_tec, tab2_tec, tab_sem_visita = st.tabs(["🏆 Ranking", "🏆 Ranking sem % Orient. Concl.", "📊 Distribuição de Propriedades x Orientações", "🔎 Detalhes por Técnico", "📭 Avaliados sem visitas"])
with tab1_tec:
    # ── MÉTRICAS ─────────────────────────────────────────────────────────────────
    media_validas = df_sup[df_sup["total_de_visitas"] > 0]["pct_visitas_validas"].mean()
    media_ori     = df_sup[df_sup["total_de_visitas"] > 0]["pct_ori_concluidas"].mean()
    st.markdown(f"""
    <div class="metric-strip">
        <div class="metric-card">
            <div class="label">👥 Técnicos</div>
            <div class="value">{len(df_sup)}</div>
        </div>
        <div class="metric-card green">
            <div class="label">🏆 Melhor Score</div>
            <div class="value">{safe_float(df_sup['nota_final'].max())*100:.1f}%</div>
        </div>
        <div class="metric-card red">
            <div class="label">📉 Pior Score</div>
            <div class="value">{safe_float(df_sup[df_sup['total_de_visitas'] > 0]['nota_final'].min())*100:.1f}%</div>
        </div>
        <div class="metric-card yellow">
            <div class="label">✅ Média Visitas Válidas</div>
            <div class="value">{safe_float(media_validas):.1f}%</div>
        </div>
        <div class="metric-card purple">
            <div class="label">✔️ Média Orient. Concl.</div>
            <div class="value">{safe_float(media_ori):.1f}%</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # ── Quantos técnicos desenhar na tela ────────────────────────────────────────
    # Desenhar centenas de cartões/gráficos a cada clique é o que mais pesa no
    # carregamento. Por padrão mostra os primeiros; "Mostrar todos" libera a lista.
    # (O Excel e a busca sempre usam TODOS os técnicos.)
    _LIMITE_TELA = 40
    _n_render = len(df_sup) if (busca_tecnico.strip() or st.session_state.get("mostrar_todos_tec")) else _LIMITE_TELA
    if len(df_sup) > _n_render:
        st.markdown("""<style>
        .st-key-barra_limite{ background:linear-gradient(135deg,#0f4c2e 0%,#14532d 60%,#1d6b3d 100%); border:1px solid #1d6b3d;
            border-radius:14px; padding:12px 18px; margin:4px 0 14px; box-shadow:0 10px 22px -10px rgba(20,83,45,.8); }
        .st-key-barra_limite p, .st-key-barra_limite span{ margin:0; font-size:.88rem; color:#f3d98b !important; }
        .st-key-barra_limite strong{ color:#ffe9a8 !important; }
        .st-key-btn_mostrar_todos button{ background:linear-gradient(180deg,#f6d776,#e0a82e) !important; color:#14532d !important;
            border:none !important; border-radius:999px !important; height:42px; font-weight:800 !important; font-size:.88rem !important;
            box-shadow:0 8px 18px -6px rgba(0,0,0,.55); transition:transform .12s, box-shadow .12s; }
        .st-key-barra_limite .st-key-btn_mostrar_todos button p,
        .st-key-barra_limite .st-key-btn_mostrar_todos button span,
        .st-key-barra_limite .st-key-btn_mostrar_todos button div{ color:#14532d !important; font-weight:800 !important; }
        .st-key-btn_mostrar_todos button:hover{ transform:translateY(-2px); box-shadow:0 12px 22px -6px rgba(0,0,0,.6);
            background:linear-gradient(180deg,#ffe28a,#eab637) !important; color:#0f3d24 !important; }
        </style>""", unsafe_allow_html=True)
        with st.container(key="barra_limite"):
            _c_lim1, _c_lim2 = st.columns([2.6, 1], vertical_alignment="center")
            with _c_lim1:
                st.markdown(f"👁️ Mostrando os **{_n_render} primeiros** de **{len(df_sup)}** técnicos. "
                            f"Para achar um específico, use a busca.")
            with _c_lim2:
                st.button(f"Ver todos os {len(df_sup)} ↓", key="btn_mostrar_todos", use_container_width=True,
                          on_click=lambda: st.session_state.update({"mostrar_todos_tec": True}))
    elif len(df_sup) > _LIMITE_TELA and st.session_state.get("mostrar_todos_tec") and not busca_tecnico.strip():
        st.button(f"Mostrar só os {_LIMITE_TELA} primeiros ↑", key="btn_mostrar_menos",
                  on_click=lambda: st.session_state.update({"mostrar_todos_tec": False}))

    # ── RANKING + HEATMAP ────────────────────────────────────────────────────────
    col_rank, col_chart = st.columns([1, 1], gap="medium")

    with col_rank:
        st.markdown('<p class="section-title">Classificação</p>', unsafe_allow_html=True)
        # cada linha tem altura fixa (ALTURA_LINHA_RANK px) e é a mesma do heatmap ao lado: o nome fica alinhado com a linha dele
        _linhas_rank = []
        for _, row in df_sup.head(_n_render).iterrows():
            pos  = int(row["pos"])
            nota = safe_float(row["nota_final"])
            pct  = nota * 100
            medalha = "🥇" if pos==1 else "🥈" if pos==2 else "🥉" if pos==3 else f"#{pos}"
            classe  = "gold" if pos==1 else "silver" if pos==2 else "bronze" if pos==3 else ""
            cap_tag = " ⏱️" if safe_float(row["total_de_visitas"]) == 30 else (" · sem visitas no mês" if safe_float(row["total_de_visitas"]) == 0 else "")
            _linhas_rank.append(
                f'<div class="rank-row {classe}"><span class="rank-pos">{medalha}</span>'
                f'<span class="rank-name">{row["tecnico_responsavel"]}{cap_tag}</span>'
                f'<div class="rank-bar"><div class="rank-bar-fill" style="width:{pct:.1f}%"></div></div>'
                f'<span class="rank-score">{pct:.1f}%</span></div>'
            )
        st.markdown(
            f'<style>.rank-alinhado .rank-row{{height:{ALTURA_LINHA_RANK - 4}px !important;box-sizing:border-box;margin:0 0 4px 0 !important;padding:0 12px !important}}</style>'
            f'<div class="rank-alinhado"><div style="height:50px"></div>' + "".join(_linhas_rank) + '</div>',
            unsafe_allow_html=True,
        )

    with col_chart:
        st.markdown('<p class="section-title">Score por indicador</p>', unsafe_allow_html=True)
        indicadores = {
            "n_prop_ativas":         "Prop. Ativas",
            "n_prop_inativas":       "Prop. Inativas",
            "n_total_visitas":       "Total Visitas",
            "n_taxa_validade":       "Visitas Váliadas",
            "n_ori_geral":           "Total Orientacões",
            "n_taxa_ori_concluidas": "Orientacoes Concluídas",
            "n_multi_projetos":      "Repetição-Projeto",
            "n_avaliacao_subjetiva": "Avaliação do Supervisor",
        }
        # Coluna absoluta correspondente a cada indicador normalizado (usada como rótulo da célula)
        colunas_absolutas = {
            "n_prop_ativas":         ("propriedades_ativas",        "{:.0f}"),
            "n_total_visitas":       ("total_visitas_presenciais",  "{:.0f}"),
            "n_ori_geral":           ("total_orientacoes_geral",    "{:.0f}"),
            "n_taxa_validade":       ("total_visitas_validas",      "{:.0f}"),
            "n_taxa_ori_concluidas": ("total_orientacoes_concluidas","{:.0f}"),
            "n_prop_inativas":       ("propriedades_inativas",      "{:.0f}"),
            "n_multi_projetos":      ("qtd_multiplos_projetos",     "{:.0f}"),
            "n_avaliacao_subjetiva": ("avaliacao_subjetiva",        "{:.1f}"),
        }

        chart_df = df_sup.head(_n_render).copy()  # df_sup já está na ordem do ranking (com o desempate)
        fig = montar_heatmap(chart_df, "tecnico_responsavel", indicadores, colunas_absolutas, abreviar=True, altura_linha=ALTURA_LINHA_RANK)
        st.plotly_chart(fig, use_container_width=True)

with tab_rank_sem:
    # Mesmo ranking da aba anterior, mas a nota é a média SEM o critério "% orientações concluídas"
    # (os outros critérios, incluindo Total de Orientações e a avaliação do supervisor, continuam iguais).
    st.markdown(f'<div style="font-size:.85rem;color:#5c6f63;line-height:1.45;margin:2px 0 26px;padding:6px 2px;min-height:34px">{"Mesmo ranking, refeito sem o critério “% orientações concluídas”. A nota é a média dos demais critérios; quem não tem avaliação do supervisor conta 0 nesse critério. Em caso de empate, fica na frente quem fez mais orientações."}</div><div style="height:6px"></div>', unsafe_allow_html=True)
    _df_sem = df_sup.copy()
    _crit_sem = ["n_prop_ativas", "n_total_visitas", "n_ori_geral", "n_taxa_validade", "n_prop_inativas", "n_multi_projetos"]
    def _nota_sem_ori(row):
        # Nesta aba, quem não tem avaliação do supervisor fica com 0 nesse critério (não é mais ignorado)
        cols = list(_crit_sem) + ["n_avaliacao_subjetiva"]
        return round(sum(safe_float(row[c]) for c in cols) / len(cols), 4)
    _df_sem["nota_final"] = _df_sem.apply(_nota_sem_ori, axis=1)
    # Desempate: com a mesma nota, quem fez MAIS orientações fica na frente (depois, ordem alfabética)
    _df_sem["_ori_qtd"] = pd.to_numeric(_df_sem["total_orientacoes_geral"], errors="coerce").fillna(0)
    _df_sem = _df_sem.sort_values(["nota_final", "_ori_qtd", "tecnico_responsavel"], ascending=[False, False, True]).reset_index(drop=True)
    _chaves = list(zip(_df_sem["nota_final"], _df_sem["_ori_qtd"]))
    _pos_sem, _ult, _p = [], None, 0
    for _k in _chaves:
        if _k != _ult:
            _p += 1
            _ult = _k
        _pos_sem.append(_p)
    _df_sem["pos"] = _pos_sem
    _media_val_sem = _df_sem[_df_sem["total_de_visitas"] > 0]["pct_visitas_validas"].mean()
    st.markdown(f"""
    <div class="metric-strip">
        <div class="metric-card"><div class="label">👥 Técnicos</div><div class="value">{len(_df_sem)}</div></div>
        <div class="metric-card green"><div class="label">🏆 Melhor Score</div><div class="value">{safe_float(_df_sem['nota_final'].max())*100:.1f}%</div></div>
        <div class="metric-card red"><div class="label">📉 Pior Score</div><div class="value">{safe_float(_df_sem[_df_sem['total_de_visitas'] > 0]['nota_final'].min())*100:.1f}%</div></div>
        <div class="metric-card yellow"><div class="label">✅ Média Visitas Válidas</div><div class="value">{safe_float(_media_val_sem):.1f}%</div></div>
    </div>
    """, unsafe_allow_html=True)
    if len(_df_sem) > _n_render:
        st.markdown("""<style>
        .st-key-barra_limite_sem{ background:linear-gradient(135deg,#0f4c2e 0%,#14532d 60%,#1d6b3d 100%); border:1px solid #1d6b3d;
            border-radius:14px; padding:12px 18px; margin:4px 0 14px; box-shadow:0 10px 22px -10px rgba(20,83,45,.8); }
        .st-key-barra_limite_sem p, .st-key-barra_limite_sem span{ margin:0; font-size:.88rem; color:#f3d98b !important; }
        .st-key-barra_limite_sem strong{ color:#ffe9a8 !important; }
        .st-key-btn_mostrar_todos_sem button{ background:linear-gradient(180deg,#f6d776,#e0a82e) !important; color:#14532d !important;
            border:none !important; border-radius:999px !important; height:42px; font-weight:800 !important; font-size:.88rem !important;
            box-shadow:0 8px 18px -6px rgba(0,0,0,.55); }
        .st-key-barra_limite_sem .st-key-btn_mostrar_todos_sem button p,
        .st-key-barra_limite_sem .st-key-btn_mostrar_todos_sem button span,
        .st-key-barra_limite_sem .st-key-btn_mostrar_todos_sem button div{ color:#14532d !important; font-weight:800 !important; }
        </style>""", unsafe_allow_html=True)
        with st.container(key="barra_limite_sem"):
            _c_lim1s, _c_lim2s = st.columns([2.6, 1], vertical_alignment="center")
            with _c_lim1s:
                st.markdown(f"👁️ Mostrando os **{_n_render} primeiros** de **{len(_df_sem)}** técnicos. "
                            f"Para achar um específico, use a busca.")
            with _c_lim2s:
                st.button(f"Ver todos os {len(_df_sem)} ↓", key="btn_mostrar_todos_sem", use_container_width=True,
                          on_click=lambda: st.session_state.update({"mostrar_todos_tec": True}))
    elif len(_df_sem) > _LIMITE_TELA and st.session_state.get("mostrar_todos_tec") and not busca_tecnico.strip():
        st.button(f"Mostrar só os {_LIMITE_TELA} primeiros ↑", key="btn_mostrar_menos_sem",
                  on_click=lambda: st.session_state.update({"mostrar_todos_tec": False}))

    _col_rank_s, _col_chart_s = st.columns([1, 1], gap="medium")
    with _col_rank_s:
        st.markdown('<p class="section-title">Classificação</p>', unsafe_allow_html=True)
        _linhas_s = []
        for _, row in _df_sem.head(_n_render).iterrows():
            pos  = int(row["pos"])
            pct  = safe_float(row["nota_final"]) * 100
            medalha = "🥇" if pos==1 else "🥈" if pos==2 else "🥉" if pos==3 else f"#{pos}"
            classe  = "gold" if pos==1 else "silver" if pos==2 else "bronze" if pos==3 else ""
            cap_tag = " ⏱️" if safe_float(row["total_de_visitas"]) == 30 else (" · sem visitas no mês" if safe_float(row["total_de_visitas"]) == 0 else "")
            _linhas_s.append(
                f'<div class="rank-row {classe}"><span class="rank-pos">{medalha}</span>'
                f'<span class="rank-name">{row["tecnico_responsavel"]}{cap_tag}</span>'
                f'<div class="rank-bar"><div class="rank-bar-fill" style="width:{pct:.1f}%"></div></div>'
                f'<span class="rank-score">{pct:.1f}%</span></div>'
            )
        st.markdown(
            f'<style>.rank-alinhado .rank-row{{height:{ALTURA_LINHA_RANK - 4}px !important;box-sizing:border-box;margin:0 0 4px 0 !important;padding:0 12px !important}}</style>'
            f'<div class="rank-alinhado"><div style="height:50px"></div>' + "".join(_linhas_s) + '</div>',
            unsafe_allow_html=True,
        )
    with _col_chart_s:
        st.markdown('<p class="section-title">Score por indicador</p>', unsafe_allow_html=True)
        _ind_sem = {k: v for k, v in indicadores.items() if k != "n_taxa_ori_concluidas"}
        _abs_sem = {k: v for k, v in colunas_absolutas.items() if k != "n_taxa_ori_concluidas"}
        _chart_sem = _df_sem.head(_n_render).copy()
        _fig_sem = montar_heatmap(_chart_sem, "tecnico_responsavel", _ind_sem, _abs_sem, abreviar=True, altura_linha=ALTURA_LINHA_RANK)
        st.plotly_chart(_fig_sem, use_container_width=True, key="heatmap_rank_sem_ori")

with tab_dist_tec:
    # ── GRÁFICOS SECUNDÁRIOS ─────────────────────────────────────────────────────
    st.markdown('<p class="section-title" style="margin-top:8px">Distribuição</p>', unsafe_allow_html=True)
    col_a, col_b = st.columns(2, gap="medium")

    # ── Preparar dados e calcular altura sincronizada ──
    comp = df_sup[["tecnico_responsavel","propriedades_ativas","propriedades_inativas"]].sort_values("propriedades_ativas", ascending=True)
    ori = df_sup[["tecnico_responsavel","total_orientacoes_geral","total_orientacoes_concluidas","pct_ori_concluidas"]].sort_values("total_orientacoes_geral", ascending=True)
    
    # ── Altura fixa máxima: 28px por técnico, mínimo 320, máximo 600 ──
    n_max = max(len(comp), len(ori))
    chart_height = min(600, max(320, n_max * 28 + 80))

    _cfg = {"displayModeBar": False, "scrollZoom": False}

    with col_a:
        fig2 = go.Figure(data=[
            go.Bar(name="Ativas",   x=comp["propriedades_ativas"],   y=comp["tecnico_responsavel"],
                   orientation="h", marker_color="#2f7d4f",
                   text=comp["propriedades_ativas"], textposition="inside", insidetextanchor="end", textfont=dict(size=10,color="white")),
            go.Bar(name="Inativas", x=comp["propriedades_inativas"], y=comp["tecnico_responsavel"],
                   orientation="h", marker_color="#e0a898",
                   text=comp["propriedades_inativas"], textposition="inside", insidetextanchor="end", textfont=dict(size=10,color="#6b2718")),
        ])
        fig2.update_layout(barmode="group", height=chart_height,
            title_text="Propriedades — Ativas vs Inativas", title_font_size=12,
            margin=dict(l=0,r=10,t=36,b=10), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            legend=dict(orientation="h",y=1.08,x=0,font_size=10), font=dict(size=11, color="#14261a"),
            xaxis=dict(showgrid=True,gridcolor="#eef2ec",zeroline=False),
            yaxis=dict(showgrid=False, automargin=True, tickfont=dict(size=9)),
            bargap=0.2, bargroupgap=0.05)
        st.plotly_chart(fig2, use_container_width=True, config=_cfg)

    with col_b:
        fig3 = go.Figure(data=[
            go.Bar(name="Total", x=ori["total_orientacoes_geral"], y=ori["tecnico_responsavel"],
                   orientation="h", marker=dict(color="#cfe3d5"),
                   hovertemplate="%{y}<br>Total: %{x}<extra></extra>"),
            go.Bar(name="Concluídas", x=ori["total_orientacoes_concluidas"], y=ori["tecnico_responsavel"],
                   orientation="h", marker=dict(color="#2f7d4f"),
                   text=[f"{int(v)}  ({p}%)" for v,p in zip(ori["total_orientacoes_concluidas"], ori["pct_ori_concluidas"])],
                   textposition="inside", insidetextanchor="end", textfont=dict(size=10,color="white"),
                   hovertemplate="%{y}<br>Concluídas: %{x}<extra></extra>"),
        ])
        fig3.update_layout(barmode="overlay", height=chart_height,
            title_text="Orientações — Total vs Concluídas", title_font_size=12,
            margin=dict(l=0,r=10,t=36,b=10), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            legend=dict(orientation="h",y=1.08,x=0,font_size=10), font=dict(size=11, color="#14261a"),
            xaxis=dict(showgrid=True,gridcolor="#eef2ec",zeroline=False),
            yaxis=dict(showgrid=False, automargin=True, tickfont=dict(size=9)), bargap=0.25)
        st.plotly_chart(fig3, use_container_width=True, config=_cfg)

with tab2_tec:
    # ── DETALHES POR TÉCNICO ─────────────────────────────────────────────────────
    st.markdown('<p class="section-title" style="margin-top:8px">Detalhes por Técnico</p>', unsafe_allow_html=True)

    _ind_cols = {
        "n_prop_ativas":         "Prop. Ativas",
        "n_total_visitas":       "Total Visitas",
        "n_ori_geral":           "Orientações",
        "n_taxa_validade":       "Taxa Válidas",
        "n_taxa_ori_concluidas": "Taxa Concluídas",
        "n_prop_inativas":       "Prop. Inativas",
        "n_multi_projetos":      "Repetição-Projeto",
        "n_avaliacao_subjetiva": "Avaliação do Supervisor",
    }
    _lideres = {}
    for _col in _ind_cols:
        _max_val = df_sup[_col].max()
        _lideres[_col] = set(df_sup.loc[df_sup[_col] == _max_val, "tecnico_responsavel"].tolist())

    for _, row in df_sup.head(_n_render).iterrows():
        pos  = int(row["pos"])
        nota = safe_float(row["nota_final"])
        medalha  = "🥇" if pos==1 else "🥈" if pos==2 else "🥉" if pos==3 else f"#{pos}"
        tec_nome = row["tecnico_responsavel"]
        cap_info = " ⏱️ cap 30" if safe_float(row["total_de_visitas"]) == 30 else ""
        sup_ant  = row.get("ultimo_supervisor_anterior", None)
        sup_ant_str = f" · Sup. anterior: {sup_ant}" if pd.notna(sup_ant) and str(sup_ant).strip() else ""

        # Se o técnico não tem avaliação subjetiva lançada nesse período, ela
        # não conta nem na média (já refletido em nota_final) nem aqui na
        # explicação/contagem de indicadores — os badges e o "X/N" se ajustam
        # sozinhos pra 7 em vez de 8.
        sem_avaliacao = pd.isna(row["avaliacao_subjetiva"])
        _ind_cols_efetivos = {c: n for c, n in _ind_cols.items() if not (sem_avaliacao and c == "n_avaliacao_subjetiva")}
        qtd_criterios = len(_ind_cols_efetivos)

        lider_em     = [nome for col, nome in _ind_cols_efetivos.items() if tec_nome in _lideres[col]]
        atras_em     = [nome for col, nome in _ind_cols_efetivos.items() if tec_nome not in _lideres[col]]
        badges_lider = "".join([f'<span style="background:#cfe3d5;color:#14532d;border-radius:12px;padding:2px 8px;font-size:0.72rem;margin:2px;display:inline-block">🏆 {n}</span>' for n in lider_em])
        badges_atras = "".join([f'<span style="background:#f6e6e1;color:#6b2718;border-radius:12px;padding:2px 8px;font-size:0.72rem;margin:2px;display:inline-block">📉 {n}</span>' for n in atras_em])

        n_scores   = [safe_float(row[c]) * 10 for c in _ind_cols_efetivos]
        explicacao = " + ".join([f"{v:.1f}" for v in n_scores])
        qtd_lider  = len(lider_em)
        penalidade_html = (
            "&nbsp;&nbsp;<span style=\"background:#f6ead0;color:#7a5711;border-radius:8px;"
            "padding:1px 7px;font-size:0.7rem\">⚠️ repetição de projeto (nota 5 neste critério)</span>"
            if safe_float(row["qtd_multiplos_projetos"]) > 0 else ""
        )

        with st.expander(
            f"{medalha} {tec_nome}{cap_info}{'  ⚠️ sem avaliação' if sem_avaliacao else ''}{'  🔸 poucas visitas' if safe_float(row['total_visitas_presenciais']) < POUCAS_VISITAS else ''}  ·  nota {nota*10:.2f}  "
            f"·  Válidas {safe_float(row['pct_visitas_validas']):.0f}%  "
            f"·  Orient. {safe_float(row['pct_ori_concluidas']):.0f}%{sup_ant_str}"
        ):
            painel_html = (
                '<div style="background:#f5f7f4;border-radius:8px;padding:10px 14px;margin-bottom:12px;border:1px solid #e3ebe2">'
                '<div style="font-size:0.75rem;color:#7d8f83;margin-bottom:6px;font-weight:600">📊 COMO A NOTA '
                + f"{nota*10:.2f} FOI CALCULADA</div>"
                + '<div style="font-size:0.78rem;color:#4c5f51;margin-bottom:8px">'
                + f"Média das {qtd_criterios} notas: ({explicacao}) ÷ {qtd_criterios} = <strong>{nota*10:.2f}</strong>"
                + penalidade_html
                + '</div>'
                + f'<div style="font-size:0.75rem;color:#7d8f83;margin-bottom:4px;font-weight:600">✅ MELHOR DO GRUPO NESTES INDICADORES ({qtd_lider}/{qtd_criterios}) — nota 10:</div>'
                + '<div style="margin-bottom:6px">'
                + (badges_lider if badges_lider else '<span style="color:#9aa79d;font-size:0.75rem">Nenhum</span>')
                + '</div>'
                + '<div style="font-size:0.75rem;color:#7d8f83;margin-bottom:4px;font-weight:600">⚠️ NÃO É O MELHOR DO GRUPO NESTES INDICADORES:</div>'
                + '<div>'
                + (badges_atras if badges_atras else '<span style="color:#2f7d4f;font-size:0.75rem">🏆 Melhor do grupo em todos os indicadores!</span>')
                + '</div></div>'
            )
            st.markdown(painel_html, unsafe_allow_html=True)

            _melhor_aval = df_sup['avaliacao_subjetiva'].max()
            _melhor_aval_str = "—" if pd.isna(_melhor_aval) else f"{safe_float(_melhor_aval):.1f}"
            _tec_aval_str = "Não avaliado" if pd.isna(row['avaliacao_subjetiva']) else f"{safe_float(row['avaliacao_subjetiva']):.1f}"
            if pd.isna(row['avaliacao_subjetiva']):
                _tec_aval_nota = "não conta na média (ainda sem avaliação lançada)"
                _tec_aval_bar = "<!-- sem avaliação -->"
            else:
                _tec_aval_nota = f"nota: {safe_float(row['n_avaliacao_subjetiva'])*10:.1f} · melhor: {_melhor_aval_str}"
                _tec_aval_bar = score_bar(row['n_avaliacao_subjetiva'], '#4c7a3a')

            st.markdown(f"""
            <div class="detail-grid">
                <div class="detail-cell pos">
                    <div class="d-label">🚜 Prop. Ativas {"🏆" if tec_nome in _lideres["n_prop_ativas"] else ""}</div>
                    <div class="d-qty">{int(safe_float(row['propriedades_ativas']))}</div>
                    <div class="d-pts">nota: {safe_float(row['n_prop_ativas'])*10:.1f} · melhor: {df_sup['propriedades_ativas'].max():.0f}</div>
                    {score_bar(row['n_prop_ativas'], '#2f7d4f')}
                </div>
                <div class="detail-cell pos">
                    <div class="d-label">📅 Total Visitas {"🏆" if tec_nome in _lideres["n_total_visitas"] else ""} {"⏱️" if safe_float(row['total_de_visitas'])==30 else ""}</div>
                    <div class="d-qty">{int(safe_float(row['total_visitas_presenciais']))} <span style="font-size:0.72rem;color:#7d8f83">(de {int(safe_float(row['total_de_visitas']))} contadas)</span></div>
                    <div class="d-pts">nota: {safe_float(row['n_total_visitas'])*10:.1f} · melhor: {df_sup['total_visitas_presenciais'].max():.0f}</div>
                    {score_bar(row['n_total_visitas'], '#2f7d4f')}
                </div>
                <div class="detail-cell pos">
                    <div class="d-label">📋 Total Orientações {"🏆" if tec_nome in _lideres["n_ori_geral"] else ""}</div>
                    <div class="d-qty">{int(safe_float(row['total_orientacoes_geral']))}</div>
                    <div class="d-pts">nota: {safe_float(row['n_ori_geral'])*10:.1f} · melhor: {df_sup['total_orientacoes_geral'].max():.0f}</div>
                    {score_bar(row['n_ori_geral'], '#2f7d4f')}
                </div>
                <div class="detail-cell pos">
                    <div class="d-label">✅ Taxa Visitas Válidas {"🏆" if tec_nome in _lideres["n_taxa_validade"] else ""}</div>
                    <div class="d-qty">{safe_float(row['pct_visitas_validas']):.0f}%</div>
                    <div class="d-pts">nota: {safe_float(row['n_taxa_validade'])*10:.1f} · melhor: {df_sup['pct_visitas_validas'].max():.0f}%</div>
                    {score_bar(row['n_taxa_validade'], '#2f7d4f')}
                </div>
                <div class="detail-cell pos">
                    <div class="d-label">✔️ Taxa Orient. Concluídas {"🏆" if tec_nome in _lideres["n_taxa_ori_concluidas"] else ""}</div>
                    <div class="d-qty">{safe_float(row['pct_ori_concluidas']):.0f}%</div>
                    <div class="d-pts">nota: {safe_float(row['n_taxa_ori_concluidas'])*10:.1f} · melhor: {df_sup['pct_ori_concluidas'].max():.0f}%</div>
                    {score_bar(row['n_taxa_ori_concluidas'], '#2f7d4f')}
                </div>
                <div class="detail-cell neg">
                    <div class="d-label">🚫 Prop. Inativas {"🏆" if tec_nome in _lideres["n_prop_inativas"] else ""}</div>
                    <div class="d-qty">{int(safe_float(row['propriedades_inativas']))}</div>
                    <div class="d-pts">nota: {safe_float(row['n_prop_inativas'])*10:.1f} · menor: {df_sup['propriedades_inativas'].min():.0f}</div>
                    {score_bar(row['n_prop_inativas'], '#b4462f')}
                </div>
                <div class="detail-cell pen">
                    <div class="d-label">⚠️ Repetição-Projeto {"🏆" if tec_nome in _lideres["n_multi_projetos"] else ""}</div>
                    <div class="d-qty">{int(safe_float(row['qtd_multiplos_projetos']))}</div>
                    <div class="d-pts">nota: {safe_float(row['n_multi_projetos'])*10:.1f} · menor: {df_sup['qtd_multiplos_projetos'].min():.0f}</div>
                    {score_bar(row['n_multi_projetos'], '#c98a1e')}
                </div>
                <div class="detail-cell pos">
                    <div class="d-label">🧑‍⚖️ Avaliação {"🏆" if tec_nome in _lideres["n_avaliacao_subjetiva"] else ""}</div>
                    <div class="d-qty">{_tec_aval_str}</div>
                    <div class="d-pts">{_tec_aval_nota}</div>
                    {_tec_aval_bar}
                </div>
                <div class="detail-cell tot">
                    <div class="d-label">🏆 Nota Final — média dos {qtd_criterios}</div>
                    <div class="d-qty" style="color:#2f7d4f;font-size:1.2rem">{nota*10:.2f}</div>
                    <div class="d-pts">Posição #{pos} · líder em {qtd_lider}/{qtd_criterios} indicadores</div>
                    {score_bar(nota, '#2f7d4f')}
                </div>
            </div>
            """, unsafe_allow_html=True)

    # ── TABELA COMPARATIVA ───────────────────────────────────────────────────────
    st.markdown('<p class="section-title" style="margin-top:12px">Comparativo da Equipe</p>', unsafe_allow_html=True)

    comp_df = df_sup[[
        "pos","tecnico_responsavel","nota_final",
        "propriedades_ativas","n_prop_ativas",
        "propriedades_inativas","n_prop_inativas",
        "total_visitas_presenciais","n_total_visitas",
        "pct_visitas_validas","n_taxa_validade",
        "total_orientacoes_geral","total_orientacoes_concluidas","n_ori_geral",
        "pct_ori_concluidas","n_taxa_ori_concluidas",
        "qtd_multiplos_projetos","n_multi_projetos",
        "total_de_visitas",
        "avaliacao_subjetiva",
    ]].copy()

    comp_df.columns = [
        "Pos","Técnico","Nota Final",
        "Ativas","Nota Ativas",
        "Inativas","Nota Inativas",
        "Total Visitas Presenciais","Nota Visitas",
        "% Válidas","Nota Taxa Válidas",
        "Total Orient.","Orient. Concluídas","Nota Orient.",
        "% Concluídas","Nota Taxa Concl.",
        "Repet.-Proj.","Nota Repet.-Proj.",
        "Visitas Contadas (máx 30)",
        "Avaliação (Supervisor)",
    ]

    comp_df["Pos"] = comp_df["Pos"].astype(int)
    comp_df["Nota Final"] = (pd.to_numeric(comp_df["Nota Final"], errors="coerce")*10).round(2)
    for c in ["Ativas","Inativas","Total Visitas Presenciais","Total Orient.","Orient. Concluídas","Repet.-Proj.","Visitas Contadas (máx 30)"]:
        comp_df[c] = pd.to_numeric(comp_df[c], errors="coerce").fillna(0).astype(int)
    for c in ["Nota Ativas","Nota Inativas","Nota Visitas","Nota Taxa Válidas",
              "Nota Orient.","Nota Taxa Concl.","Nota Repet.-Proj."]:
        comp_df[c] = (pd.to_numeric(comp_df[c], errors="coerce")*10).round(1)
    comp_df["Avaliação (Supervisor)"] = pd.to_numeric(comp_df["Avaliação (Supervisor)"], errors="coerce").round(1)

    st.dataframe(comp_df, use_container_width=True, hide_index=True,
        column_config={
            "Nota Final": st.column_config.NumberColumn(format="%.2f"),
            "Avaliação (Supervisor)": st.column_config.NumberColumn(format="%.1f"),
        })

    import io
    csv      = comp_df.to_csv(index=False)
    xlsx_buf = io.BytesIO()
    comp_df.to_excel(xlsx_buf, index=False, engine="openpyxl")
    xlsx_buf.seek(0)

    col_csv, col_xlsx = st.columns([1, 1])
    with col_csv:
        st.download_button("📥 Baixar CSV",   data=csv,      file_name=f"ranking_{sup}.csv",  mime="text/csv",                use_container_width=True)
    with col_xlsx:
        st.download_button("📊 Baixar Excel", data=xlsx_buf, file_name=f"ranking_{sup}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)


# ══════════════════════════════════════════════════════════════════════════
# ABA: AVALIADOS SEM VISITAS NO MÊS (não entram na classificação)
# ══════════════════════════════════════════════════════════════════════════
with tab_sem_visita:
    import html as _html
    st.markdown("""<style>
.sv-help{ font-size:.8rem; color:#7d8f83; margin:-4px 0 14px; line-height:1.4; }
.sv-sup{ display:flex; align-items:center; gap:8px; font-family:'Sora',sans-serif; font-size:.78rem; font-weight:700;
  letter-spacing:.06em; text-transform:uppercase; color:#14532d; margin:20px 0 8px; }
.sv-sup .n{ background:#14532d; color:#fff; border-radius:999px; padding:1px 9px; font-size:.7rem; letter-spacing:0; }
.sv-row{ display:flex; align-items:center; gap:12px; flex-wrap:wrap; background:#fff; border:1px solid #e3ebe2;
  border-left:4px solid #c9d6cc; border-radius:12px; padding:10px 14px; margin-bottom:6px; transition:box-shadow .15s; }
.sv-row:hover{ box-shadow:0 4px 14px rgba(20,83,45,.08); }
.sv-row.saiu{ border-left-color:#c96a4d; } .sv-row.sem{ border-left-color:#d9a441; } .sv-row.prop{ border-left-color:#5b9e6f; }
.sv-main{ flex:1 1 220px; min-width:0; }
.sv-name{ display:block; font-weight:600; font-size:.87rem; color:#14261a; }
.sv-sub{ display:block; font-size:.72rem; color:#7d8f83; margin-top:1px; }
.sv-mes{ font-size:.74rem; font-weight:600; color:#4c5f51; background:#eef2ec; border-radius:999px; padding:3px 10px; font-variant-numeric:tabular-nums; }
.sv-badge{ font-size:.72rem; font-weight:700; border-radius:999px; padding:4px 11px; white-space:nowrap; }
.sv-badge.saiu{ background:#f8e3dc; color:#8a3a22; } .sv-badge.sem{ background:#fbf0d6; color:#7a5a12; } .sv-badge.prop{ background:#dcefe2; color:#1d5a35; }
.sv-nota{ font-family:'Sora',sans-serif; font-weight:700; font-size:1.05rem; color:#14532d; min-width:58px; text-align:right; font-variant-numeric:tabular-nums; }
.sv-nota small{ display:block; font-family:'Manrope',sans-serif; font-size:.6rem; font-weight:600; color:#9aa79d; letter-spacing:.06em; text-transform:uppercase; }
.sv-nota.vazio{ font-size:.74rem; color:#9aa79d; font-weight:600; }
</style>""", unsafe_allow_html=True)

    st.markdown('<p class="section-title" style="margin-top:8px">📭 Avaliados sem visitas no mês</p>', unsafe_allow_html=True)
    st.markdown('<p class="sv-help">Técnicos que o supervisor avaliou no período, mas que não aparecem na classificação '
                '(sem visitas no período ou sem propriedades ativas). Eles não entram no ranking.</p>', unsafe_allow_html=True)
    try:
        with st.spinner("Carregando avaliações..."):
            df_av = buscar_avaliados_periodo(dt_inicio, dt_fim)
    except Exception as _e:
        df_av = pd.DataFrame()
        st.warning(f"Não foi possível buscar as avaliações: {_e}")

    if df_av.empty:
        st.info("Nenhuma avaliação encontrada no período.")
    else:
        df_av = df_av[~df_av["tecnico"].map(_norm_nome).isin(_nomes_rank)].copy()

        # mesmo recorte de supervisor usado no ranking
        if not st.session_state.get("admin", False):
            df_av = df_av[df_av["supervisor"].map(_norm_nome) == _norm_nome(st.session_state.get("supervisor_logado"))]
        elif modo == "Supervisor Atual" and sup != "Todos":
            df_av = df_av[df_av["supervisor"].map(_norm_nome) == _norm_nome(sup)]
        if busca_tecnico.strip():
            df_av = df_av[df_av["tecnico"].str.contains(busca_tecnico, case=False, na=False)]

        if df_av.empty:
            st.success("Todos os técnicos avaliados neste recorte aparecem na classificação.")
        else:
            df_av = df_av.copy()
            df_av["_ult"] = pd.to_datetime(df_av["ultima_visita"], errors="coerce")
            df_av["_saiu"] = pd.to_datetime(df_av["saiu_em"], errors="coerce")
            df_av["_mes"] = pd.to_datetime(df_av["mes_referencia"], errors="coerce")
            df_av["_nota"] = pd.to_numeric(df_av["avaliacao"], errors="coerce")
            _ini, _fim = pd.Timestamp(dt_inicio), pd.Timestamp(dt_fim)

            def _situacao(r):
                if pd.notna(r["_saiu"]):
                    return "saiu", f"Saiu em {r['_saiu']:%d/%m/%Y}"
                if pd.isna(r["_ult"]):
                    return "sem", "Nenhuma visita registrada"
                if _ini <= r["_ult"] <= _fim:
                    return "prop", "Sem propriedade ativa"
                return "sem", "Sem visitas no período"

            _sit = df_av.apply(_situacao, axis=1)
            df_av["_tipo"] = [t for t, _ in _sit]
            df_av["_txt"] = [x for _, x in _sit]
            df_av = df_av.sort_values(["supervisor", "_mes", "_nota"], ascending=[True, True, False], na_position="last")

            _tec = df_av.drop_duplicates("tecnico")
            st.markdown(f"""<div class="metric-strip">
<div class="metric-card"><div class="label">👥 Técnicos</div><div class="value">{len(_tec)}</div></div>
<div class="metric-card red"><div class="label">🚪 Saíram</div><div class="value">{int((_tec['_tipo'] == 'saiu').sum())}</div></div>
<div class="metric-card yellow"><div class="label">📭 Sem visitas</div><div class="value">{int((_tec['_tipo'] == 'sem').sum())}</div></div>
<div class="metric-card green"><div class="label">🏠 Sem prop. ativa</div><div class="value">{int((_tec['_tipo'] == 'prop').sum())}</div></div>
</div>""", unsafe_allow_html=True)

            for _sup_nome, _g in df_av.groupby("supervisor", sort=True, dropna=False):
                _linhas = []
                for _, r in _g.iterrows():
                    _nota = r["_nota"]
                    _nota_html = (f'<div class="sv-nota">{_nota:.1f}'.replace(".", ",") + '<small>nota</small></div>') \
                        if pd.notna(_nota) else '<div class="sv-nota vazio">Sem nota</div>'
                    _ult = f"{r['_ult']:%d/%m/%Y}" if pd.notna(r["_ult"]) else "nunca"
                    _mes = f"{r['_mes']:%m/%Y}" if pd.notna(r["_mes"]) else "—"
                    _linhas.append(
                        f'<div class="sv-row {r["_tipo"]}">'
                        f'<div class="sv-main"><span class="sv-name">{_html.escape(str(r["tecnico"]))}</span>'
                        f'<span class="sv-sub">Última visita: {_ult}</span></div>'
                        f'<span class="sv-mes">Avaliação {_mes}</span>'
                        f'<span class="sv-badge {r["_tipo"]}">{_html.escape(r["_txt"])}</span>'
                        f'{_nota_html}</div>'
                    )
                st.markdown(
                    f'<div class="sv-sup">👤 {_html.escape(str(_sup_nome))} <span class="n">{_g["tecnico"].nunique()}</span></div>'
                    + "".join(_linhas),
                    unsafe_allow_html=True)
