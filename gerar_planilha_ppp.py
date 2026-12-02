import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
import datetime

wb = openpyxl.Workbook()

# Metadados obrigatórios
wb.properties.creator = "Thiago Porto"
wb.properties.title = "Avaliação Técnica - Modelagem Econômico-Financeira PPP Curitiba"
wb.properties.description = "Resolução técnica com memória de cálculo auditável - Processo Seletivo Omatic Consulting (Dez/2026)"

# Paleta de Cores e Estilos (Wall Street / Project Finance)
NAVY = "0A192F"
SOFT_BLUE = "E8EEF5"
INPUT_BG = "F2F4F8"
WHITE = "FFFFFF"
BLACK = "000000"
BLUE_INPUT = "0000FF"
GREEN_LINK = "008000"
GRAY_BORDER = "D0D7DE"
DARK_GRAY = "4A5568"

FONT_FAMILY = "Calibri"

f_title = Font(name=FONT_FAMILY, size=14, bold=True, color=NAVY)
f_subtitle = Font(name=FONT_FAMILY, size=11, bold=True, color=NAVY)
f_header = Font(name=FONT_FAMILY, size=10, bold=True, color=WHITE)
f_regular = Font(name=FONT_FAMILY, size=10, bold=False, color=BLACK)
f_bold = Font(name=FONT_FAMILY, size=10, bold=True, color=BLACK)
f_input = Font(name=FONT_FAMILY, size=10, bold=False, color=BLUE_INPUT)
f_input_bold = Font(name=FONT_FAMILY, size=10, bold=True, color=BLUE_INPUT)
f_link = Font(name=FONT_FAMILY, size=10, bold=False, color=GREEN_LINK)
f_link_bold = Font(name=FONT_FAMILY, size=10, bold=True, color=GREEN_LINK)
f_note = Font(name=FONT_FAMILY, size=9, italic=True, color=DARK_GRAY)

fill_header = PatternFill(start_color=NAVY, end_color=NAVY, fill_type="solid")
fill_total = PatternFill(start_color=SOFT_BLUE, end_color=SOFT_BLUE, fill_type="solid")
fill_input = PatternFill(start_color=INPUT_BG, end_color=INPUT_BG, fill_type="solid")
fill_white = PatternFill(start_color=WHITE, end_color=WHITE, fill_type="solid")

thin_side = Side(style="thin", color=GRAY_BORDER)
thin_black = Side(style="thin", color=BLACK)
double_black = Side(style="double", color=BLACK)

border_cell = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
border_input = Border(left=thin_black, right=thin_black, top=thin_black, bottom=thin_black)
border_total = Border(top=thin_black, bottom=double_black, left=thin_side, right=thin_side)

align_left = Alignment(horizontal="left", vertical="center", wrap_text=True)
align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
align_right = Alignment(horizontal="right", vertical="center", wrap_text=True)

# Formatos Numéricos
FMT_CURR = '"R$ "#,##0.00'
FMT_CURR4 = '"R$ "#,##0.0000'
FMT_PCT = '0.00%'
FMT_PCT3 = '0.000%'
FMT_MULT = '0.00"x"'
FMT_INT = '#,##0'

# Criação das 5 Abas
ws1 = wb.active
ws1.title = "01_Resumo_Executivo"
ws2 = wb.create_sheet("02_Premissas_e_WACC")
ws3 = wb.create_sheet("03_Depreciacao_e_DRE_20Anos")
ws4 = wb.create_sheet("04_Divida_ICSD_e_Viabilidade")
ws5 = wb.create_sheet("05_Capacidade_Fiscal_e_Revisao")

for ws in [ws2, ws3, ws4, ws5]:
    ws.views.sheetView[0].showGridLines = True
ws1.views.sheetView[0].showGridLines = False

def style_header_row(ws, row, max_col):
    for c in range(1, max_col + 1):
        cell = ws.cell(row=row, column=c)
        cell.font = f_header
        cell.fill = fill_header
        cell.alignment = align_center
        cell.border = border_cell

def style_total_row(ws, row, max_col, is_link=False):
    for c in range(1, max_col + 1):
        cell = ws.cell(row=row, column=c)
        cell.font = f_link_bold if (is_link and c > 1) else f_bold
        cell.fill = fill_total
        cell.border = border_total

# ==============================================================================
# ABA 2: 02_Premissas_e_WACC
# ==============================================================================
ws2["A1"] = "PREMISSAS DO PROJETO & CÁLCULO DO CUSTO DE CAPITAL (WACC)"
ws2["A1"].font = f_title
ws2["A2"] = "PPP Administrativa de Modernização e Operação de Infraestrutura Urbana — Município de Curitiba (PR)"
ws2["A2"].font = f_note

# Tabela 1: Premissas Gerais (Linhas 4 a 18)
ws2["A4"] = "1. PREMISSAS OPERACIONAIS, FINANCEIRAS E TRIBUTÁRIAS"
ws2["A4"].font = f_subtitle

headers_p = ["Premissa", "Valor", "Unidade / Observação"]
for idx, h in enumerate(headers_p, 1):
    ws2.cell(row=5, column=idx, value=h)
style_header_row(ws2, 5, 3)

premissas = [
    ("Prazo de Operação do Contrato", 20, FMT_INT, "Anos (investimento integral em t=0; operação Anos 1 a 20)"),
    ("CAPEX Total (t=0)", "=SUM(B23:B26)", FMT_CURR, "R$ milhões (calculado pela soma dos ativos abaixo)"),
    ("Contraprestação Anual (Ano 1)", 12.00, FMT_CURR, "R$ milhões/ano (pagamentos ao final de cada ano)"),
    ("Custos Operacionais / OPEX (Ano 1)", 4.00, FMT_CURR, "R$ milhões/ano"),
    ("Reajuste Anual (Receita e OPEX, a partir do Ano 2)", 0.04, FMT_PCT, "% a.a."),
    ("Participação de Capital Próprio (E/V)", 0.40, FMT_PCT, "% da estrutura de capital inicial"),
    ("Participação de Dívida (D/V)", "=1-B11", FMT_PCT, "% da estrutura de capital inicial"),
    ("Capital Próprio Inicial (Equity)", "=B7*B11", FMT_CURR, "R$ milhões"),
    ("Dívida Inicial (Debt)", "=B7*B12", FMT_CURR, "R$ milhões"),
    ("Custo Nominal da Dívida (Kd)", 0.13, FMT_PCT, "% a.a."),
    ("Retorno Nominal Exigido pelo Acionista (Ke)", 0.18, FMT_PCT, "% a.a."),
    ("IRPJ e CSLL (Alíquota Combinada)", 0.34, FMT_PCT, "% sobre o LAIR (Lucro Real)"),
    ("Inflação Projetada (IPCA)", 0.04, FMT_PCT, "% a.a."),
    ("Prazo Total da Dívida", 10, FMT_INT, "Anos"),
    ("Carência de Principal da Dívida", 2, FMT_INT, "Anos (Anos 1 e 2 pagam apenas juros)"),
    ("Prazo de Amortização da Dívida", "=B19-B20", FMT_INT, "Anos (Anos 3 a 10)"),
    ("TIR Nominal Estimada do Acionista (Terceiro)", 0.19, FMT_PCT, "% a.a. (informação não validada)"),
]

# Ajuste de linhas: começar na linha 6
for i, (nome, val, fmt, obs) in enumerate(premissas, start=6):
    c1 = ws2.cell(row=i, column=1, value=nome)
    c2 = ws2.cell(row=i, column=2, value=val)
    c3 = ws2.cell(row=i, column=3, value=obs)
    c1.font = f_regular
    c1.alignment = align_left
    c1.border = border_cell
    c3.font = f_note
    c3.alignment = align_left
    c3.border = border_cell
    c2.number_format = fmt
    c2.alignment = align_right
    if isinstance(val, str) and val.startswith("="):
        c2.font = f_regular
        c2.border = border_cell
    else:
        c2.font = f_input
        c2.fill = fill_input
        c2.border = border_input

# Corrigir referências de fórmula na tabela acima (pois CAPEX está em B7, E/V em B11, D/V em B12, etc.)
# Vamos conferir as linhas exatas:
# 6: Prazo Operação (20)
# 7: CAPEX Total (=SUM(B26:B29)) -> tabela de ativos vai começar na linha 26!
# 8: Contraprestação (12)
# 9: OPEX (4)
# 10: Reajuste (4%)
# 11: E/V (40%)
# 12: D/V (=1-B11)
# 13: Equity (=B7*B11)
# 14: Debt (=B7*B12)
# 15: Kd (13%)
# 16: Ke (18%)
# 17: IRPJ/CSLL (34%)
# 18: Inflação (4%)
# 19: Prazo Dívida (10)
# 20: Carência (2)
# 21: Amortização (=B19-B20)
# 22: TIR Terceiro (19%)
ws2["B7"].value = "=SUM(B26:B29)"

# Tabela 2: Composição do Investimento (CAPEX) - Linhas 24 a 30
ws2["A24"] = "2. COMPOSIÇÃO DO INVESTIMENTO INICIAL (CAPEX t=0)"
ws2["A24"].font = f_subtitle

headers_capex = ["Classe de Ativo", "Valor (R$ mi)", "Vida Útil (Anos)", "Depreciação Anual (R$ mi)", "Observação"]
for idx, h in enumerate(headers_capex, 1):
    ws2.cell(row=25, column=idx, value=h)
style_header_row(ws2, 25, 5)

ativos = [
    ("Equipamentos elétricos", 20.00, 10, "=B26/C26", "Deprecia integralmente nos Anos 1 a 10"),
    ("Infraestrutura civil", 15.00, 25, "=B27/C27", "Deprecia Anos 1 a 20 (saldo residual R$ 3,00 mi ao fim do Ano 20)"),
    ("Equipamentos de automação", 10.00, 5, "=B28/C28", "Deprecia integralmente nos Anos 1 a 5"),
    ("Terreno", 5.00, "Indeterminada", 0.00, "Ativo não depreciável (CPC 27 / IAS 16)"),
]

for idx, (nome, val, vu, dep, obs) in enumerate(ativos, start=26):
    ws2.cell(row=idx, column=1, value=nome).font = f_regular
    ws2.cell(row=idx, column=1).alignment = align_left
    ws2.cell(row=idx, column=1).border = border_cell

    c_val = ws2.cell(row=idx, column=2, value=val)
    c_val.font = f_input
    c_val.fill = fill_input
    c_val.border = border_input
    c_val.number_format = FMT_CURR
    c_val.alignment = align_right

    c_vu = ws2.cell(row=idx, column=3, value=vu)
    c_vu.font = f_input
    c_vu.fill = fill_input
    c_vu.border = border_input
    c_vu.alignment = align_center
    if isinstance(vu, int):
        c_vu.number_format = FMT_INT

    c_dep = ws2.cell(row=idx, column=4, value=dep)
    c_dep.font = f_regular
    c_dep.border = border_cell
    c_dep.number_format = FMT_CURR
    c_dep.alignment = align_right

    c_obs = ws2.cell(row=idx, column=5, value=obs)
    c_obs.font = f_note
    c_obs.border = border_cell
    c_obs.alignment = align_left

# Total CAPEX (Linha 30)
ws2.cell(row=30, column=1, value="TOTAL CAPEX (t=0)").alignment = align_left
ws2.cell(row=30, column=2, value="=SUM(B26:B29)").number_format = FMT_CURR
ws2.cell(row=30, column=2).alignment = align_right
ws2.cell(row=30, column=3, value="—").alignment = align_center
ws2.cell(row=30, column=4, value="=SUM(D26:D29)").number_format = FMT_CURR
ws2.cell(row=30, column=4).alignment = align_right
ws2.cell(row=30, column=5, value="Depreciação anual cheia nos Anos 1 a 5").alignment = align_left
style_total_row(ws2, 30, 5)

# Tabela 3: Cálculo do WACC (Questão 1) - Linhas 32 a 38
ws2["A32"] = "3. QUESTÃO 1 — CÁLCULO DO CUSTO DE CAPITAL (WACC)"
ws2["A32"].font = f_subtitle

headers_wacc = ["Métrica de Custo de Capital", "Valor", "Fórmula / Critério"]
for idx, h in enumerate(headers_wacc, 1):
    ws2.cell(row=33, column=idx, value=h)
style_header_row(ws2, 33, 3)

wacc_rows = [
    ("Custo da Dívida Líquido de Impostos Kd*(1-T)", "=B15*(1-B17)", FMT_PCT3, "Benefício fiscal da dívida no Lucro Real (34%)"),
    ("WACC Nominal Base (Lucro Real, com benefício fiscal)", "=B11*B16+B12*B34", FMT_PCT3, "E/V*Ke + D/V*Kd*(1-T) -> RECOMENDADO para fluxo nominal"),
    ("WACC Nominal Alternativo (Lucro Presumido, sem benefício fiscal)", "=B11*B16+B12*B15", FMT_PCT3, "E/V*Ke + D/V*Kd (sem tax shield da dívida)"),
    ("WACC Real Deflacionado (Equação de Fisher)", "=(1+B35)/(1+B18)-1", FMT_PCT3, "(1 + WACC_nom) / (1 + Inflação) - 1"),
]

for idx, (nome, form, fmt, crit) in enumerate(wacc_rows, start=34):
    c1 = ws2.cell(row=idx, column=1, value=nome)
    c2 = ws2.cell(row=idx, column=2, value=form)
    c3 = ws2.cell(row=idx, column=3, value=crit)
    c1.font = f_bold if idx == 35 else f_regular
    c1.alignment = align_left
    c1.border = border_cell
    c2.font = f_bold if idx == 35 else f_regular
    c2.number_format = fmt
    c2.alignment = align_right
    c2.border = border_cell
    c3.font = f_note
    c3.alignment = align_left
    c3.border = border_cell
    if idx == 35:
        c1.fill = fill_total
        c2.fill = fill_total
        c3.fill = fill_total

ws2["A39"] = "Justificativa Técnica (Questão 1): Deve-se utilizar o WACC Nominal Base (12,348% ou 12,35% a.a.) em regime de Lucro Real, pois tanto a contraprestação quanto o OPEX são reajustados a 4,00% a.a. (fluxo de caixa em moeda nominal/corrente). Descontar fluxos nominais pela taxa real (8,03%) superestimaria o VPL."
ws2["A39"].font = f_regular
ws2["A39"].alignment = align_left
ws2.merge_cells("A39:E40")
ws2.row_dimensions[39].height = 34
ws2.row_dimensions[40].height = 34

# ==============================================================================
# ABA 3: 03_Depreciacao_e_DRE_20Anos
# ==============================================================================
ws3["A1"] = "PROJEÇÃO OPERACIONAL, DEPRECIAÇÃO, DRE E FLUXO DE CAIXA (ANOS 1 A 20)"
ws3["A1"].font = f_title
ws3["A2"] = "Valores em R$ milhões | Regime Tributário de Referência: Lucro Real (IRPJ/CSLL = 34%)"
ws3["A2"].font = f_note

headers_dre = [
    "Ano", "Receita (Contraprestação)", "OPEX", "EBITDA",
    "Depr. Elétricos (10a)", "Depr. Civil (25a)", "Depr. Automação (5a)", "Depreciação Total",
    "EBIT (LAJIR)", "Despesa de Juros", "LAIR", "IRPJ / CSLL (34%)",
    "Lucro Líquido", "CFADS (EBITDA - IR)", "Serviço da Dívida (SAC)", "ICSD (SAC)"
]
for idx, h in enumerate(headers_dre, 1):
    ws3.cell(row=4, column=idx, value=h)
style_header_row(ws3, 4, len(headers_dre))
ws3.row_dimensions[4].height = 30

for ano in range(1, 21):
    r = 4 + ano
    ws3.cell(row=r, column=1, value=ano).alignment = align_center
    ws3.cell(row=r, column=1).font = f_bold
    ws3.cell(row=r, column=1).number_format = FMT_INT

    # Receita
    if ano == 1:
        ws3.cell(row=r, column=2, value="='02_Premissas_e_WACC'!B8").font = f_link
        ws3.cell(row=r, column=3, value="='02_Premissas_e_WACC'!B9").font = f_link
    else:
        ws3.cell(row=r, column=2, value=f"=B{r-1}*(1+'02_Premissas_e_WACC'!$B$10)").font = f_regular
        ws3.cell(row=r, column=3, value=f"=C{r-1}*(1+'02_Premissas_e_WACC'!$B$10)").font = f_regular

    # EBITDA
    ws3.cell(row=r, column=4, value=f"=B{r}-C{r}").font = f_regular

    # Depreciação por classe
    ws3.cell(row=r, column=5, value=f"=IF(A{r}<='02_Premissas_e_WACC'!$C$26,'02_Premissas_e_WACC'!$D$26,0)").font = f_regular
    ws3.cell(row=r, column=6, value=f"=IF(A{r}<='02_Premissas_e_WACC'!$C$27,'02_Premissas_e_WACC'!$D$27,0)").font = f_regular
    ws3.cell(row=r, column=7, value=f"=IF(A{r}<='02_Premissas_e_WACC'!$C$28,'02_Premissas_e_WACC'!$D$28,0)").font = f_regular
    ws3.cell(row=r, column=8, value=f"=SUM(E{r}:G{r})").font = f_bold

    # EBIT
    ws3.cell(row=r, column=9, value=f"=D{r}-H{r}").font = f_regular

    # Juros (linkado à aba 04 nos anos 1 a 10, 0 depois)
    if ano <= 10:
        ws3.cell(row=r, column=10, value=f"='04_Divida_ICSD_e_Viabilidade'!D{4+ano}").font = f_link
        ws3.cell(row=r, column=15, value=f"='04_Divida_ICSD_e_Viabilidade'!F{4+ano}").font = f_link
    else:
        ws3.cell(row=r, column=10, value=0.0).font = f_regular
        ws3.cell(row=r, column=15, value=0.0).font = f_regular

    # LAIR
    ws3.cell(row=r, column=11, value=f"=I{r}-J{r}").font = f_regular
    # IRPJ/CSLL
    ws3.cell(row=r, column=12, value=f"=MAX(0,K{r})*'02_Premissas_e_WACC'!$B$17").font = f_regular
    # Lucro Líquido
    ws3.cell(row=r, column=13, value=f"=K{r}-L{r}").font = f_regular
    # CFADS
    ws3.cell(row=r, column=14, value=f"=D{r}-L{r}").font = f_bold
    # ICSD
    ws3.cell(row=r, column=16, value=f'=IF(O{r}>0,N{r}/O{r},"—")').font = f_bold

    for c in range(2, 16):
        ws3.cell(row=r, column=c).number_format = FMT_CURR
        ws3.cell(row=r, column=c).alignment = align_right
        ws3.cell(row=r, column=c).border = border_cell
    ws3.cell(row=r, column=16).number_format = FMT_MULT
    ws3.cell(row=r, column=16).alignment = align_center
    ws3.cell(row=r, column=16).border = border_cell
    ws3.cell(row=r, column=1).border = border_cell

    # Destacar Anos 1, 6, 11 e 20
    if ano in [1, 6, 11, 20]:
        for c in range(1, 17):
            ws3.cell(row=r, column=c).fill = fill_total

# Totais 20 Anos (Linha 25)
ws3.cell(row=25, column=1, value="TOTAL").alignment = align_center
for c in range(2, 16):
    col_ltr = get_column_letter(c)
    cell = ws3.cell(row=25, column=c, value=f"=SUM({col_ltr}5:{col_ltr}24)")
    cell.number_format = FMT_CURR
    cell.alignment = align_right
ws3.cell(row=25, column=16, value="=MIN(P5:P14)").number_format = FMT_MULT
ws3.cell(row=25, column=16).alignment = align_center
style_total_row(ws3, 25, 16)

ws3["A27"] = "Questão 2 — Efeitos da Depreciação: (1) Na DRE: reduz o EBIT e o Lucro Líquido; (2) No Caixa: por ser despesa não-desembolsável, não sai do caixa e gera benefício fiscal (Tax Shield = 34% da depreciação), reduzindo o IRPJ/CSLL pago e aumentando o CFADS; (3) No ICSD: como CFADS = EBITDA - IRPJ/CSLL, o menor imposto pago eleva o CFADS e melhora o ICSD."
ws3["A27"].font = f_regular
ws3["A27"].alignment = align_left
ws3.merge_cells("A27:P28")
ws3.row_dimensions[27].height = 34
ws3.row_dimensions[28].height = 34

# ==============================================================================
# ABA 4: 04_Divida_ICSD_e_Viabilidade
# ==============================================================================
ws4["A1"] = "CRONOGRAMA DA DÍVIDA (SAC), ICSD NO ANO 3 E ANÁLISE DE VIABILIDADE"
ws4["A1"].font = f_title
ws4["A2"] = "Dívida Inicial: R$ 30,00 mi | Prazo: 10 anos | Carência de Principal: 2 anos | Taxa: 13,00% a.a."
ws4["A2"].font = f_note

ws4["A4"] = "1. CRONOGRAMA DE SERVIÇO DA DÍVIDA — SISTEMA SAC (ANOS 1 A 10)"
ws4["A4"].font = f_subtitle

headers_div = ["Ano", "Saldo Inicial (R$ mi)", "Juros 13% (R$ mi)", "Amortização SAC (R$ mi)", "Serviço da Dívida (R$ mi)", "Saldo Final (R$ mi)"]
# Nota: na aba 03 referenciamos D{4+ano} para Juros e F{4+ano} para Serviço da Dívida.
# Vamos alinhar as colunas exatamente:
# Col A: Ano | Col B: Saldo Inicial | Col C: Amortização? Não, vamos colocar:
# Col A: Ano | Col B: Saldo Inicial | Col C: Taxa | Col D: Juros | Col E: Amortização | Col F: Serviço da Dívida | Col G: Saldo Final
headers_div = ["Ano", "Saldo Inicial", "Taxa Kd", "Juros", "Amortização (SAC)", "Serviço da Dívida", "Saldo Final"]
for idx, h in enumerate(headers_div, 1):
    ws4.cell(row=4, column=idx, value=h)
style_header_row(ws4, 4, 7)

for ano in range(1, 11):
    r = 4 + ano
    ws4.cell(row=r, column=1, value=ano).alignment = align_center
    ws4.cell(row=r, column=1).font = f_bold
    ws4.cell(row=r, column=1).number_format = FMT_INT

    if ano == 1:
        ws4.cell(row=r, column=2, value="='02_Premissas_e_WACC'!B14").font = f_link
    else:
        ws4.cell(row=r, column=2, value=f"=G{r-1}").font = f_regular

    ws4.cell(row=r, column=3, value="='02_Premissas_e_WACC'!$B$15").font = f_link
    ws4.cell(row=r, column=4, value=f"=B{r}*C{r}").font = f_regular
    ws4.cell(row=r, column=5, value=f"=IF(A{r}<='02_Premissas_e_WACC'!$B$20,0,'02_Premissas_e_WACC'!$B$14/'02_Premissas_e_WACC'!$B$21)").font = f_regular
    ws4.cell(row=r, column=6, value=f"=D{r}+E{r}").font = f_bold
    ws4.cell(row=r, column=7, value=f"=B{r}-E{r}").font = f_regular

    for c in [2, 4, 5, 6, 7]:
        ws4.cell(row=r, column=c).number_format = FMT_CURR
        ws4.cell(row=r, column=c).alignment = align_right
        ws4.cell(row=r, column=c).border = border_cell
    ws4.cell(row=r, column=3).number_format = FMT_PCT
    ws4.cell(row=r, column=3).alignment = align_right
    ws4.cell(row=r, column=3).border = border_cell
    ws4.cell(row=r, column=1).border = border_cell

    if ano == 3:
        for c in range(1, 8):
            ws4.cell(row=r, column=c).fill = fill_total

# Totais Dívida (Linha 15)
ws4.cell(row=15, column=1, value="TOTAL").alignment = align_center
ws4.cell(row=15, column=4, value="=SUM(D5:D14)").number_format = FMT_CURR
ws4.cell(row=15, column=5, value="=SUM(E5:E14)").number_format = FMT_CURR
ws4.cell(row=15, column=6, value="=SUM(F5:F14)").number_format = FMT_CURR
style_total_row(ws4, 15, 7)

# Tabela 2: Demonstração do ICSD no Ano 3 (Questão 3)
ws4["A17"] = "2. QUESTÃO 3 — DEMONSTRAÇÃO DO ICSD NO ANO 3"
ws4["A17"].font = f_subtitle

icsd_demo = [
    ("EBITDA Ano 3", "='03_Depreciacao_e_DRE_20Anos'!D7", FMT_CURR, "Receita (12,9792) - OPEX (4,3264)"),
    ("(-) IRPJ / CSLL Ano 3 (34%)", "=-'03_Depreciacao_e_DRE_20Anos'!L7", FMT_CURR, "34% sobre LAIR de R$ 0,1528 mi"),
    ("(=) CFADS Ano 3 (Fluxo Disponível p/ Serviço da Dívida)", "=B18+B19", FMT_CURR, "EBITDA - Impostos Pagos"),
    ("Serviço da Dívida Ano 3 (SAC: Juros + Amortização)", "=F7", FMT_CURR, "R$ 3,90 mi (juros) + R$ 3,75 mi (amortização)"),
    ("ICSD Ano 3 (Sistema SAC)", "=B20/B21", FMT_MULT, "CFADS / Serviço da Dívida (SAC)"),
    ("Referência Comparativa: Serviço da Dívida (Tabela Price)", "=PMT('02_Premissas_e_WACC'!B15,'02_Premissas_e_WACC'!B21,-'02_Premissas_e_WACC'!B14)", FMT_CURR, "Prestação constante nos Anos 3 a 10"),
    ("Referência Comparativa: ICSD Ano 3 (Tabela Price)", "=B20/B23", FMT_MULT, "CFADS / Serviço da Dívida (Price)"),
]

for idx, (label, form, fmt, obs) in enumerate(icsd_demo, start=18):
    c1 = ws4.cell(row=idx, column=1, value=label)
    c2 = ws4.cell(row=idx, column=2, value=form)
    c3 = ws4.cell(row=idx, column=3, value=obs)
    c1.font = f_bold if idx == 22 else f_regular
    c1.alignment = align_left
    c1.border = border_cell
    c2.font = f_link if "03_" in str(form) else (f_bold if idx == 22 else f_regular)
    c2.number_format = fmt
    c2.alignment = align_right
    c2.border = border_cell
    c3.font = f_note
    c3.alignment = align_left
    c3.border = border_cell
    if idx == 22:
        c1.fill = fill_total
        c2.fill = fill_total
        c3.fill = fill_total

# Questão 4: Viabilidade
ws4["A26"] = "3. QUESTÃO 4 — ANÁLISE DE VIABILIDADE (TIR INFORMADA = 19,00% a.a.)"
ws4["A26"].font = f_subtitle

ws4["A27"] = "TIR Nominal Estimada (Terceiro)"
ws4["B27"] = "='02_Premissas_e_WACC'!B22"
ws4["B27"].font = f_link
ws4["B27"].number_format = FMT_PCT
ws4["A28"] = "Retorno Exigido pelo Acionista (Ke)"
ws4["B28"] = "='02_Premissas_e_WACC'!B16"
ws4["B28"].font = f_link
ws4["B28"].number_format = FMT_PCT
ws4["A29"] = "Spread (TIR - Ke)"
ws4["B29"] = "=B27-B28"
ws4["B29"].font = f_bold
ws4["B29"].number_format = FMT_PCT

ws4["A31"] = (
    "Conclusão (Questão 4): NÃO é possível concluir que o projeto é viável apenas com a TIR de 19,00% a.a. "
    "Motivos: (1) Trata-se de estimativa de terceiro não validada e sem memória de cálculo auditável; "
    "(2) A margem sobre o Ke (18,00%) é de apenas +1,00 p.p., altamente sensível a desvios de CAPEX, OPEX ou atrasos; "
    "(3) O ICSD no Ano 3 (1,12x no SAC) está abaixo de covenants bancários usuais (1,20x–1,30x); "
    "(4) Não há previsão explícita de CAPEX de reposição (automação a cada 5 anos e elétricos aos 10 anos)."
)
ws4["A31"].font = f_regular
ws4["A31"].alignment = align_left
ws4.merge_cells("A31:G33")
ws4.row_dimensions[31].height = 34
ws4.row_dimensions[32].height = 34
ws4.row_dimensions[33].height = 34

# ==============================================================================
# ABA 5: 05_Capacidade_Fiscal_e_Revisao
# ==============================================================================
ws5["A1"] = "CAPACIDADE FISCAL DO MUNICÍPIO DE CURITIBA (QUESTÃO 5) & REVISÃO (QUESTÃO 6)"
ws5["A1"].font = f_title
ws5["A2"] = "Dados Públicos Auditados — RREO Anexo 3 (6º Bimestre/2025, Siconfi) | Consulta em 02/12/2026"
ws5["A2"].font = f_note

ws5["A4"] = "1. QUESTÃO 5 — CAPACIDADE FISCAL E ART. 28 DA LEI Nº 11.079/2004"
ws5["A4"].font = f_subtitle

headers_fisc = ["Parâmetro Fiscal", "Valor", "Fonte / Observação"]
for idx, h in enumerate(headers_fisc, 1):
    ws5.cell(row=5, column=idx, value=h)
style_header_row(ws5, 5, 3)

fisc_rows = [
    ("RCL Realizada Curitiba 2025 (R$)", 12691118948.93, '"R$ "#,##0.00', "RREO Anexo 3 (6º Bim/2025) - Rubrica: RECEITA CORRENTE LÍQUIDA (III) = (I - II)"),
    ("RCL Realizada Curitiba 2025 (R$ milhões)", "=B6/1000000", FMT_CURR4, "Conversão dinâmica para R$ milhões"),
    ("Contraprestação Anual Ano 1 (R$ milhões)", "='02_Premissas_e_WACC'!B8", FMT_CURR, "Premissa do estudo de caso"),
    ("Proporção da Contraprestação sobre a RCL (%)", "=B8/B7", FMT_PCT3, "Contraprestação Ano 1 / RCL 2025"),
    ("Limite Legal Art. 28 da Lei nº 11.079/2004 (%)", 0.05, FMT_PCT, "Limite máximo de 5,00% da RCL para o conjunto das PPPs"),
    ("Margem Teórica Isolada frente ao Limite (%)", "=B10-B9", FMT_PCT3, "Folga teórica considerando apenas este projeto isolado"),
]

for idx, (nome, val, fmt, obs) in enumerate(fisc_rows, start=6):
    c1 = ws5.cell(row=idx, column=1, value=nome)
    c2 = ws5.cell(row=idx, column=2, value=val)
    c3 = ws5.cell(row=idx, column=3, value=obs)
    c1.font = f_bold if idx == 9 else f_regular
    c1.alignment = align_left
    c1.border = border_cell
    c2.number_format = fmt
    c2.alignment = align_right
    c3.font = f_note
    c3.alignment = align_left
    c3.border = border_cell
    if isinstance(val, (int, float)):
        c2.font = f_input
        c2.fill = fill_input
        c2.border = border_input
    elif "02_" in str(val):
        c2.font = f_link
        c2.border = border_cell
    else:
        c2.font = f_bold if idx == 9 else f_regular
        c2.border = border_cell
    if idx == 9:
        c1.fill = fill_total
        c2.fill = fill_total
        c3.fill = fill_total

ws5["A13"] = "Fontes Oficiais Auditadas:"
ws5["A13"].font = f_bold
ws5["A14"] = "Ente: Município de Curitiba/PR (CNPJ 76.417.005/0001-86) | Exercício 2025 (6º Bimestre / Jan–Dez 2025) | Homologado no Siconfi | Data de consulta: 02/12/2026"
ws5["A15"] = "Portal Contas Públicas: https://www.curitiba.pr.gov.br/contaspublicas/2025/183"
ws5["A16"] = "PDF RREO Anexo 3: https://mid.curitiba.pr.gov.br/contaspublicas/2025/06/An3_RREO_6Bim25.pdf"
ws5["A17"] = "PDF Recibo Siconfi: https://mid.curitiba.pr.gov.br/contaspublicas/2025/06/Recibo-RREO.pdf"
for r in range(14, 18):
    ws5.cell(row=r, column=1).font = f_note

ws5["A19"] = (
    "Conclusão (Questão 5): Embora a contraprestação do Ano 1 (0,095% da RCL) seja muito inferior ao teto de 5,00% do art. 28 da Lei nº 11.079/2004, "
    "o resultado NÃO é suficiente por si só para concluir pela capacidade de contratação, pois o limite legal aplica-se ao somatório de TODAS as PPPs vigentes "
    "e exige verificação adicional de espaço orçamentário (LOA/LDO/PPA), LRF e estrutura de garantias públicas."
)
ws5["A19"].font = f_regular
ws5["A19"].alignment = align_left
ws5.merge_cells("A19:C21")
ws5.row_dimensions[19].height = 34
ws5.row_dimensions[20].height = 34
ws5.row_dimensions[21].height = 34

ws5["A23"] = "2. QUESTÃO 6 — CHECKLIST DE REVISÃO (INFORMAÇÕES ADICIONAIS SOLICITADAS)"
ws5["A23"].font = f_subtitle

checklist = [
    ("1. CAPEX de Reposição", "Previsão de reinvestimento para equipamentos de automação (vida útil 5 anos) e elétricos (10 anos) ao longo dos 20 anos."),
    ("2. Estrutura de Financiamento", "Confirmação do sistema de amortização (SAC vs Price), covenants de ICSD mínimo, DSRA (conta reserva) e custos de estruturação."),
    ("3. Regime Tributário e Impostos", "Definição do regime (Lucro Real vs Presumido), incidência de PIS/COFINS e ISS sobre a contraprestação pública."),
    ("4. Matriz de Riscos e Garantias", "Alocação de riscos de demanda, construção e reajuste; garantias de pagamento do ente público (FGP/vinculação de receitas)."),
    ("5. Estoque de PPPs em Curitiba", "Levantamento do comprometimento atual da RCL com outras PPPs vigentes para validação integral do art. 28 da Lei nº 11.079/2004."),
]
for idx, (item, desc) in enumerate(checklist, start=24):
    ws5.cell(row=idx, column=1, value=item).font = f_bold
    ws5.cell(row=idx, column=1).border = border_cell
    ws5.cell(row=idx, column=2, value=desc).font = f_regular
    ws5.cell(row=idx, column=2).alignment = align_left
    ws5.cell(row=idx, column=2).border = border_cell
    ws5.merge_cells(start_row=idx, start_column=2, end_row=idx, end_column=3)
    ws5.row_dimensions[idx].height = 24

# ==============================================================================
# ABA 1: 01_Resumo_Executivo
# ==============================================================================
ws1["A1"] = "AVALIAÇÃO TÉCNICA — MODELAGEM ECONÔMICO-FINANCEIRA (PPP CURITIBA)"
ws1["A1"].font = f_title
ws1["A2"] = "Candidato: Thiago Porto | Processo Seletivo: Omatic Consulting (Modelador Econômico-Financeiro) | Dezembro/2026"
ws1["A2"].font = f_note

ws1["A4"] = "QUADRO SÍNTESE DE RESULTADOS (100% VINCULADO POR FÓRMULAS)"
ws1["A4"].font = f_subtitle

headers_res = ["Indicador / Questão", "Resultado", "Unidade / Referência"]
for idx, h in enumerate(headers_res, 1):
    ws1.cell(row=5, column=idx, value=h)
style_header_row(ws1, 5, 3)

resumo_rows = [
    ("Q1. WACC Nominal Base (Lucro Real, com benefício fiscal)", "='02_Premissas_e_WACC'!B35", FMT_PCT, "Recomendado (fluxo de caixa em termos nominais)"),
    ("Q1. WACC Nominal Alternativo (Lucro Presumido)", "='02_Premissas_e_WACC'!B36", FMT_PCT, "Sem benefício fiscal da dívida"),
    ("Q1. WACC Real Deflacionado (Equação de Fisher)", "='02_Premissas_e_WACC'!B37", FMT_PCT, "Deflacionado pela inflação projetada de 4,00% a.a."),
    ("Q2. Depreciação Anual — Ano 1", "='03_Depreciacao_e_DRE_20Anos'!H5", FMT_CURR, "Elétricos (2,00) + Civil (0,60) + Automação (2,00)"),
    ("Q2. Depreciação Anual — Ano 6", "='03_Depreciacao_e_DRE_20Anos'!H10", FMT_CURR, "Elétricos (2,00) + Civil (0,60)"),
    ("Q2. Depreciação Anual — Ano 11", "='03_Depreciacao_e_DRE_20Anos'!H15", FMT_CURR, "Apenas Infraestrutura Civil (0,60)"),
    ("Q2. Depreciação Anual — Ano 20", "='03_Depreciacao_e_DRE_20Anos'!H24", FMT_CURR, "Apenas Infraestrutura Civil (0,60)"),
    ("Q3. ICSD Ano 3 (CFADS / Serviço da Dívida SAC)", "='04_Divida_ICSD_e_Viabilidade'!B22", FMT_MULT, "CFADS R$ 8,60 mi / Serviço da Dívida R$ 7,65 mi"),
    ("Q4. TIR Nominal Estimada vs Ke Nominal", "='04_Divida_ICSD_e_Viabilidade'!B29", FMT_PCT, "Spread de +1,00 p.p. (insuficiente para atestar viabilidade)"),
    ("Q5. RCL Realizada Curitiba 2025 (R$ milhões)", "='05_Capacidade_Fiscal_e_Revisao'!B7", FMT_CURR, "RREO Anexo 3 (6º Bim/2025 - Siconfi)"),
    ("Q5. Proporção Contraprestação Ano 1 / RCL 2025", "='05_Capacidade_Fiscal_e_Revisao'!B9", FMT_PCT3, "Abaixo do teto de 5% (Art. 28 Lei 11.079/04), mas não conclusivo isoladamente"),
]

for idx, (label, form, fmt, obs) in enumerate(resumo_rows, start=6):
    c1 = ws1.cell(row=idx, column=1, value=label)
    c2 = ws1.cell(row=idx, column=2, value=form)
    c3 = ws1.cell(row=idx, column=3, value=obs)
    c1.font = f_regular
    c1.alignment = align_left
    c1.border = border_cell
    c2.font = f_link_bold
    c2.number_format = fmt
    c2.alignment = align_right
    c2.border = border_cell
    c3.font = f_note
    c3.alignment = align_left
    c3.border = border_cell

# Ajuste de larguras de coluna em todas as abas
col_widths = {
    ws1: {1: 48, 2: 18, 3: 55},
    ws2: {1: 48, 2: 18, 3: 22, 4: 24, 5: 52},
    ws3: {i: 16 for i in range(1, 17)},
    ws4: {1: 46, 2: 18, 3: 48, 4: 18, 5: 18, 6: 20, 7: 18},
    ws5: {1: 44, 2: 20, 3: 62},
}
col_widths[ws3][1] = 10

for ws, widths in col_widths.items():
    for col_idx, width in widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = width

# ==============================================================================
# ABA 6: 06_Sensibilidades_Adicionais
# ==============================================================================
ws6 = wb.create_sheet("06_Sensibilidades_Adicionais")
ws6.views.sheetView[0].showGridLines = True

ws6["A1"] = "ANÁLISES DE SENSIBILIDADE ADICIONAIS (SOLICITAÇÃO COMPLEMENTAR)"
ws6["A1"].font = f_title
ws6["A2"] = "Cenário 1: IRPJ/CSLL = 25% (vs. 34%) | Cenário 2: Prazo Contratual = 25 anos (vs. 20 anos)"
ws6["A2"].font = f_note

ws6["A4"] = "1. QUADRO COMPARATIVO DE RESULTADOS (100% FÓRMULAS NATIVAS)"
ws6["A4"].font = f_subtitle

headers_s6 = ["Indicador", "Caso Base (34% | 20a)", "Cenário 1 (IR 25%)", "Var. Cenário 1", "Cenário 2 (Prazo 25a)", "Var. Cenário 2"]
for idx, h in enumerate(headers_s6, 1):
    ws6.cell(row=5, column=idx, value=h)
style_header_row(ws6, 5, 6)

# Parâmetros auxiliares na aba 6 (linha 15)
ws6["A14"] = "Parâmetros de Estresse"
ws6["A14"].font = f_subtitle
ws6["A15"] = "IRPJ/CSLL Cenário 1"
ws6["B15"] = 0.25
ws6["B15"].font = f_input
ws6["B15"].fill = fill_input
ws6["B15"].border = border_input
ws6["B15"].number_format = FMT_PCT

# Tabela de fluxos Cenário 1 (Anos 0 a 20 -> linhas 18 a 38) e Cenário 2 (Anos 0 a 25 -> linhas 18 a 43)
ws6["A17"] = "2. MEMÓRIA DE CÁLCULO — FLUXOS DE CAIXA (R$ milhões)"
ws6["A17"].font = f_subtitle

headers_f6 = [
    "Ano",
    "C1: IR 25% (FCFF)", "C1: IR 25% (FCFE)", "C1: CFADS", "C1: ICSD",
    "C2: 25 Anos (FCFF)", "C2: 25 Anos (FCFE)", "C2: Deprec. Civil"
]
for idx, h in enumerate(headers_f6, 1):
    ws6.cell(row=18, column=idx, value=h)
style_header_row(ws6, 18, 8)

# Ano 0 (linha 19)
ws6.cell(row=19, column=1, value=0).alignment = align_center
ws6.cell(row=19, column=2, value="=-'02_Premissas_e_WACC'!B7").font = f_link
ws6.cell(row=19, column=3, value="=-'02_Premissas_e_WACC'!B13").font = f_link
ws6.cell(row=19, column=6, value="=-'02_Premissas_e_WACC'!B7").font = f_link
ws6.cell(row=19, column=7, value="=-'02_Premissas_e_WACC'!B13").font = f_link
for c in [2, 3, 6, 7]:
    ws6.cell(row=19, column=c).number_format = FMT_CURR
    ws6.cell(row=19, column=c).border = border_cell

for t in range(1, 26):
    r = 19 + t
    ws6.cell(row=r, column=1, value=t).alignment = align_center
    ws6.cell(row=r, column=1).font = f_bold
    ws6.cell(row=r, column=1).border = border_cell

    # Cenário 1 (apenas até Ano 20)
    if t <= 20:
        r3 = 4 + t
        # FCFF = EBITDA - MAX(0, EBIT)*25%
        ws6.cell(row=r, column=2, value=f"='03_Depreciacao_e_DRE_20Anos'!D{r3}-MAX(0,'03_Depreciacao_e_DRE_20Anos'!I{r3})*$B$15").font = f_regular
        # CFADS = EBITDA - MAX(0, LAIR)*25%
        ws6.cell(row=r, column=4, value=f"='03_Depreciacao_e_DRE_20Anos'!D{r3}-MAX(0,'03_Depreciacao_e_DRE_20Anos'!K{r3})*$B$15").font = f_regular
        # FCFE = CFADS - Serviço Dívida
        ws6.cell(row=r, column=3, value=f"=D{r}-'03_Depreciacao_e_DRE_20Anos'!O{r3}").font = f_regular
        # ICSD
        ws6.cell(row=r, column=5, value=f"=IF('03_Depreciacao_e_DRE_20Anos'!O{r3}>0,D{r}/'03_Depreciacao_e_DRE_20Anos'!O{r3},\"—\")").font = f_regular
        for c in [2, 3, 4]:
            ws6.cell(row=r, column=c).number_format = FMT_CURR
            ws6.cell(row=r, column=c).border = border_cell
        ws6.cell(row=r, column=5).number_format = FMT_MULT
        ws6.cell(row=r, column=5).alignment = align_center
        ws6.cell(row=r, column=5).border = border_cell

    # Cenário 2 (Anos 1 a 25)
    if t <= 20:
        r3 = 4 + t
        ws6.cell(row=r, column=6, value=f"='03_Depreciacao_e_DRE_20Anos'!D{r3}-MAX(0,'03_Depreciacao_e_DRE_20Anos'!I{r3})*'02_Premissas_e_WACC'!$B$17").font = f_link
        ws6.cell(row=r, column=7, value=f"='03_Depreciacao_e_DRE_20Anos'!N{r3}-'03_Depreciacao_e_DRE_20Anos'!O{r3}").font = f_link
        ws6.cell(row=r, column=8, value=f"='03_Depreciacao_e_DRE_20Anos'!F{r3}").font = f_link
    else:
        # Anos 21 a 25: Receita e OPEX crescem 4% a.a. sobre o ano anterior
        # EBITDA_t = EBITDA_20 * (1+4%)^(t-20), Deprec = 0.60, Dívida = 0
        ws6.cell(row=r, column=8, value="='02_Premissas_e_WACC'!$D$27").font = f_link
        ws6.cell(row=r, column=6, value=f"=('03_Depreciacao_e_DRE_20Anos'!$D$24*(1+'02_Premissas_e_WACC'!$B$10)^({t}-20))-MAX(0,('03_Depreciacao_e_DRE_20Anos'!$D$24*(1+'02_Premissas_e_WACC'!$B$10)^({t}-20))-H{r})*'02_Premissas_e_WACC'!$B$17").font = f_regular
        ws6.cell(row=r, column=7, value=f"=F{r}").font = f_regular

    for c in [6, 7, 8]:
        ws6.cell(row=r, column=c).number_format = FMT_CURR
        ws6.cell(row=r, column=c).border = border_cell

# Preencher Quadro Comparativo (Linhas 6 a 12)
comp_rows = [
    ("WACC Nominal", "='02_Premissas_e_WACC'!B35", "='02_Premissas_e_WACC'!B11*'02_Premissas_e_WACC'!B16+'02_Premissas_e_WACC'!B12*'02_Premissas_e_WACC'!B15*(1-B15)", "=C6-B6", "=B6", "=E6-B6", FMT_PCT),
    ("WACC Real (Fisher)", "='02_Premissas_e_WACC'!B37", "=(1+C6)/(1+'02_Premissas_e_WACC'!B18)-1", "=C7-B7", "=B7", "=E7-B7", FMT_PCT),
    ("ICSD Ano 3 (SAC)", "='04_Divida_ICSD_e_Viabilidade'!B22", "=E22", "=C8-B8", "=B8", "=E8-B8", FMT_MULT),
    ("VPL do Projeto (FCFF)", "=-'02_Premissas_e_WACC'!B7+NPV(B6,'03_Depreciacao_e_DRE_20Anos'!D5:D24-'03_Depreciacao_e_DRE_20Anos'!I5:I24*'02_Premissas_e_WACC'!B17)", "=B19+NPV(C6,B20:B39)", "=C9-B9", "=F19+NPV(E6,F20:F44)", "=E9-B9", FMT_CURR),
    ("TIR do Projeto (FCFF)", "=IRR(F19:F39)", "=IRR(B19:B39)", "=C10-B10", "=IRR(F19:F44)", "=E10-B10", FMT_PCT),
    ("VPL do Acionista (FCFE)", "=G19+NPV('02_Premissas_e_WACC'!B16,G20:G39)", "=C19+NPV('02_Premissas_e_WACC'!B16,C20:C39)", "=C11-B11", "=G19+NPV('02_Premissas_e_WACC'!B16,G20:G44)", "=E11-B11", FMT_CURR),
    ("TIR do Acionista (FCFE)", "=IRR(G19:G39)", "=IRR(C19:C39)", "=C12-B12", "=IRR(G19:G44)", "=E12-B12", FMT_PCT),
]

for idx, (lbl, f_base, f_c1, f_v1, f_c2, f_v2, fmt) in enumerate(comp_rows, start=6):
    ws6.cell(row=idx, column=1, value=lbl).font = f_bold
    ws6.cell(row=idx, column=1).border = border_cell
    for c_i, f_val in enumerate([f_base, f_c1, f_v1, f_c2, f_v2], start=2):
        cell = ws6.cell(row=idx, column=c_i, value=f_val)
        cell.font = f_regular
        cell.number_format = fmt
        cell.alignment = align_right
        cell.border = border_cell

# Ajuste simples de VPL Base (sem array formula para compatibilidade total com LibreOffice/Excel)
ws6["B9"].value = "=F19+NPV(B6,F20:F39)"

for col_i, w in {1: 28, 2: 20, 3: 20, 4: 16, 5: 20, 6: 16, 7: 20, 8: 18}.items():
    ws6.column_dimensions[get_column_letter(col_i)].width = w

output_path = r"D:\PROJETOS\Avaliacao_Tecnica_Modelagem_PPP_Thiago_Porto.xlsx"
wb.save(output_path)
print("Planilha gerada com sucesso em:", output_path)
